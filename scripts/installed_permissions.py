"""Protect a newly created state directory before writing secrets."""
import csv
import os
from pathlib import Path
import re
import subprocess


def protect_state(state: Path) -> None:
    if os.name != "nt":
        state.chmod(0o700)
        return
    # SID is locale independent. No shell or username interpolation.
    result = subprocess.run(["whoami.exe", "/user", "/fo", "csv", "/nh"],
                            capture_output=True, text=True, check=True, timeout=10)
    rows = list(csv.reader(result.stdout.splitlines()))
    if len(rows) != 1 or len(rows[0]) != 2 or not re.fullmatch(r"S-1-[0-9-]+", rows[0][1]):
        raise RuntimeError("Cannot determine current Windows account SID")
    sid = rows[0][1]
    subprocess.run(["icacls.exe", str(state), "/inheritance:r", "/grant:r",
                    "*" + sid + ":(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"],
                   capture_output=True, check=True, timeout=20)
