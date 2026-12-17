"""Protect a newly created state directory before writing secrets."""
import base64
import csv
import json
import os
from pathlib import Path
import re
import subprocess


def account_sid() -> str:
    # SID is locale independent. No shell or username interpolation.
    result = subprocess.run(["whoami.exe", "/user", "/fo", "csv", "/nh"],
                            capture_output=True, text=True, check=True, timeout=10)
    rows = list(csv.reader(result.stdout.splitlines()))
    if len(rows) != 1 or len(rows[0]) != 2 or not re.fullmatch(r"S-1-[0-9-]+", rows[0][1]):
        raise RuntimeError("Cannot determine current Windows account SID")
    return rows[0][1]


def protect_state(state: Path) -> None:
    if os.name != "nt":
        state.chmod(0o700)
        return
    sid = account_sid()
    subprocess.run(["icacls.exe", str(state), "/inheritance:r", "/grant:r",
                    "*" + sid + ":(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"],
                   capture_output=True, check=True, timeout=20)


# Inspect effective inherited and explicit DACL entries by SID. This is not a
# complete Windows security audit (owner, privilege elevation, SACL or remote
# filesystem policy); it is a fail-closed check of the private local DACL.
AUDIT = r"""
$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 emits a top-level JSON array as one pipeline object.
# A named property avoids nested-array behavior on both 5.1 and newer shells.
$request = ConvertFrom-Json -InputObject $env:IDM_ACL_PATHS
$paths = $request.paths
if ($null -eq $paths -or $paths.Count -lt 1) { throw 'Missing audit paths' }
$sid = $env:IDM_ACL_SID
$allowed = @($sid, 'S-1-5-18') | Select-Object -Unique
$full = [System.Security.AccessControl.FileSystemRights]::FullControl
$checked = 0
foreach ($entry in $paths) {
    $item = Get-Item -LiteralPath $entry.path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unsafe path' }
    $acl = Get-Acl -LiteralPath $entry.path
    if ($entry.protected -and -not $acl.AreAccessRulesProtected) { throw 'Unprotected root' }
    $rules = @($acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))
    $granted = @{}
    foreach ($rule in $rules) {
        $identity = $rule.IdentityReference.Value
        if ($identity -notin $allowed -or $rule.AccessControlType -ne 'Allow') {
            throw 'Unexpected DACL entry'
        }
        if (($rule.PropagationFlags -band [System.Security.AccessControl.PropagationFlags]::InheritOnly) -eq 0) {
            if (-not $granted.ContainsKey($identity)) { $granted[$identity] = 0 }
            $granted[$identity] = [int]$granted[$identity] -bor [int]$rule.FileSystemRights
        }
    }
    foreach ($identity in $allowed) {
        if (-not $granted.ContainsKey($identity) -or
            (([int]$granted[$identity] -band [int]$full) -ne [int]$full)) { throw 'Missing required DACL rights' }
    }
    $checked++
}
Write-Output $checked
"""


def acl_request(paths: list[Path]) -> str:
    """Object envelope keeps path entries distinct in Windows PowerShell 5.1."""
    return json.dumps({"paths": [{"path": str(path), "protected": i == 0}
                                 for i, path in enumerate(paths)]}, ensure_ascii=True)


def assert_private_acl(root: Path, *children: Path) -> int:
    """Audit a protected root and explicitly selected descendants, never read contents."""
    if os.name != "nt":
        raise RuntimeError("Windows DACL inspection requires Windows")
    root = root.absolute()
    if not root.is_dir() or root.resolve(strict=True) != root:
        raise ValueError("Unsafe private root")
    paths = [root]
    for path in children:
        path = path.absolute()
        if (not path.is_relative_to(root) or path == root or path in paths
                or path.resolve(strict=True) != path or not (path.is_file() or path.is_dir())):
            raise ValueError("Unsafe private descendant")
        paths.append(path)
    env = dict(os.environ, IDM_ACL_SID=account_sid(),
               IDM_ACL_PATHS=acl_request(paths))
    encoded = base64.b64encode(AUDIT.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                             "-EncodedCommand", encoded], env=env, capture_output=True,
                            text=True, check=False, timeout=30)
    if result.returncode != 0 or result.stdout.strip() != str(len(paths)):
        raise RuntimeError("Private Windows DACL check failed")
    return len(paths)


def audit_state(state: Path) -> dict:
    paths = [state / ".env", state / "data", state / "data" / "runtime", state / "config"]
    for name in ("installation-owner.json", "logs", "backups"):
        path = state / name
        if path.exists() or path.is_symlink():
            paths.append(path)
    # Report only a safe status and count; no paths, credentials, or ACL details.
    return {"status": "PASS", "scope": "private DACL", "checked_paths": assert_private_acl(state, *paths)}
