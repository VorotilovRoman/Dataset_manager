"""Run Qt regression in fresh processes; native shutdown failures are failures."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "frontend_2" / "tests"


def plan(mode):
    if mode == "isolate":
        return [(p.name, 3) for p in sorted(TESTS.glob("test_*.py"))]
    if mode == "full":
        return [("test_gallery_ui.py", 20), ("test_*.py", 3)]
    return [("test_gallery_ui.py", 3), ("test_*.py", 1)]


def execute(mode, *, run=subprocess.run):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
               PYTHONNOUSERSITE="1", PYTHONUNBUFFERED="1",
               PYTHONFAULTHANDLER="1")
    results = []
    for pattern, repeats in plan(mode):
        for index in range(1, repeats + 1):
            print(f"[QT STABILITY] START {pattern} {index}/{repeats}", flush=True)
            command = [sys.executable, "-X", "faulthandler", "-m", "unittest",
                       "discover", "-s", str(TESTS), "-p", pattern, "-v"]
            try:
                rc = run(command, cwd=ROOT, env=env, timeout=180).returncode
                status = str(rc)
            except subprocess.TimeoutExpired:
                rc, status = 1, "TIMEOUT"
            except OSError as exc:
                rc, status = 1, type(exc).__name__
            results.append((pattern, index, rc, status))
            print(f"[QT STABILITY] {'PASS' if rc == 0 else 'FAIL'} "
                  f"{pattern} run={index} exit={status}", flush=True)
    passed = sum(rc == 0 for _, _, rc, _ in results)
    print("[QT STABILITY] SUMMARY", flush=True)
    for pattern, index, rc, status in results:
        print(f"  {pattern} run={index} exit={status}", flush=True)
    print(f"[QT STABILITY] TOTAL={len(results)} PASS={passed} "
          f"FAIL={len(results)-passed}", flush=True)
    return 0 if results and passed == len(results) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--full", action="store_true")
    group.add_argument("--isolate", action="store_true")
    args = parser.parse_args()
    return execute("isolate" if args.isolate else "full" if args.full else "quick")


if __name__ == "__main__":
    raise SystemExit(main())
