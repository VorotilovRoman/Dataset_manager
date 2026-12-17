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


# Python >=3.12.4 mkdir(mode=0o700) installs its own explicit DACL on Windows.
# /inheritance:r and /grant:r cannot remove arbitrary pre-existing explicit ACEs.
# Replace only the access section of a NEW EMPTY directory's descriptor.
PROTECT = r"""
$ErrorActionPreference = 'Stop'
try {
    $path = $env:IDM_PRIVATE_DIR
    $sid = $env:IDM_ACL_SID
    if ($sid -notmatch '^S-1-[0-9-]+


# Inspect effective inherited and explicit DACL entries by SID. This is not a
# complete Windows security audit (owner, privilege elevation, SACL or remote
# filesystem policy); it is a fail-closed check of the private local DACL.
AUDIT = r"""
$ErrorActionPreference = 'Stop'
$code = 'INVALID_REQUEST'
$checked = 0
try {
    # Object envelope avoids Windows PowerShell 5.1 array pipeline semantics.
    $request = ConvertFrom-Json -InputObject $env:IDM_ACL_PATHS
    $paths = $request.paths
    if ($null -eq $paths -or $paths.Count -lt 1) { throw 'Missing audit paths' }
    $sid = $env:IDM_ACL_SID
    $allowed = @($sid, 'S-1-5-18') | Select-Object -Unique
    $full = [System.Security.AccessControl.FileSystemRights]::FullControl
    foreach ($entry in $paths) {
        $code = 'PATH_READ_FAILED'
        $item = Get-Item -LiteralPath $entry.path -Force
        $code = 'REPARSE_POINT'
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unsafe path' }
        $code = 'ACL_READ_FAILED'
        $acl = Get-Acl -LiteralPath $entry.path
        $code = 'ROOT_INHERITANCE'
        if ($entry.protected -and -not $acl.AreAccessRulesProtected) { throw 'Unprotected root' }
        $code = 'ACL_READ_FAILED'
        $rules = @($acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))
        $granted = @{}
        foreach ($rule in $rules) {
            $identity = $rule.IdentityReference.Value
            $code = 'UNEXPECTED_ACE'
            if ($identity -notin $allowed -or $rule.AccessControlType -ne 'Allow') {
                throw 'Unexpected DACL entry'
            }
            if (($rule.PropagationFlags -band [System.Security.AccessControl.PropagationFlags]::InheritOnly) -eq 0) {
                $code = 'ACL_READ_FAILED'
                if (-not $granted.ContainsKey($identity)) { $granted[$identity] = 0 }
                $granted[$identity] = [int]$granted[$identity] -bor [int]$rule.FileSystemRights
            }
        }
        $code = 'MISSING_FULL_CONTROL'
        foreach ($identity in $allowed) {
            if (-not $granted.ContainsKey($identity) -or
                (([int]$granted[$identity] -band [int]$full) -ne [int]$full)) {
                throw 'Missing required DACL rights'
            }
        }
        $checked++
    }
    Write-Output $checked
    exit 0
} catch {
    # Never print PowerShell exception text, paths, SID or raw ACL entries.
    Write-Output ('IDM_ACL_FAIL:' + $code + ':' + $checked)
    exit 1
}
"""


class PrivateACLError(RuntimeError):
    """Only fixed diagnostic codes and numeric path indices may cross the boundary."""


ACL_CODES = frozenset(("INVALID_REQUEST", "PATH_READ_FAILED", "REPARSE_POINT",
                       "ACL_READ_FAILED", "ROOT_INHERITANCE", "UNEXPECTED_ACE",
                       "MISSING_FULL_CONTROL"))


def check_acl_result(result, count: int) -> int:
    stdout = result.stdout.strip()
    if result.returncode == 0 and stdout == str(count):
        return count
    match = re.fullmatch(r"IDM_ACL_FAIL:([A-Z_]+):([0-9]{1,6})", stdout)
    if result.returncode == 1 and match and match[1] in ACL_CODES and int(match[2]) < count:
        raise PrivateACLError(f"Private Windows DACL check failed: {match[1]} (path index {int(match[2])})")
    raise PrivateACLError("Private Windows DACL check failed: AUDIT_PROTOCOL_ERROR")


def safe_acl_failure(exc) -> str | None:
    """Allow only the fixed ACL diagnostic grammar; never log arbitrary exceptions."""
    if not isinstance(exc, PrivateACLError):
        return None
    message = str(exc)
    match = re.fullmatch(r"Private Windows DACL check failed: ([A-Z_]+) \(path index ([0-9]{1,6})\)", message)
    if match and match[1] in ACL_CODES:
        return message
    if message in ("Private Windows DACL check failed: AUDIT_PROTOCOL_ERROR",
                   "Private Windows DACL initialization failed: PROTECT_FAILED"):
        return message
    return "Private Windows DACL check failed: AUDIT_PROTOCOL_ERROR"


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
    return check_acl_result(result, len(paths))


def audit_state(state: Path) -> dict:
    paths = [state / ".env", state / "data", state / "data" / "runtime", state / "config"]
    for name in ("installation-owner.json", "logs", "backups"):
        path = state / name
        if path.exists() or path.is_symlink():
            paths.append(path)
    # Report only a safe status and count; no paths, credentials, or ACL details.
    return {"status": "PASS", "scope": "private DACL", "checked_paths": assert_private_acl(state, *paths)}
) { throw 'Invalid SID' }
    $item = Get-Item -LiteralPath $path -Force
    if (-not $item.PSIsContainer -or
        ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unsafe directory' }
    if (@(Get-ChildItem -LiteralPath $path -Force).Count -ne 0) { throw 'Directory not empty' }
    $sddl = 'D:P(A;OICI;FA;;;' + $sid + ')'
    if ($sid -ne 'S-1-5-18') { $sddl += '(A;OICI;FA;;;SY)' }
    $acl = New-Object System.Security.AccessControl.DirectorySecurity
    $acl.SetSecurityDescriptorSddlForm($sddl, [System.Security.AccessControl.AccessControlSections]::Access)
    $acl.SetAccessRuleProtection($true, $false)
    $item.SetAccessControl($acl)
    Write-Output 'IDM_PRIVATE_DACL_OK'
    exit 0
} catch {
    Write-Output 'IDM_PRIVATE_DACL_FAIL'
    exit 1
}
"""


def protect_state(state: Path) -> None:
    """Initialize a new empty private directory, never rewrite a live data tree."""
    state = state.absolute()
    if not state.is_dir() or state.resolve(strict=True) != state or any(state.iterdir()):
        raise ValueError("Private directory must be new, ordinary and empty")
    if os.name != "nt":
        state.chmod(0o700)
        return
    env = dict(os.environ, IDM_PRIVATE_DIR=str(state), IDM_ACL_SID=account_sid())
    encoded = base64.b64encode(PROTECT.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                             "-EncodedCommand", encoded], env=env, capture_output=True,
                            text=True, check=False, timeout=30)
    if result.returncode != 0 or result.stdout.strip() != "IDM_PRIVATE_DACL_OK":
        raise PrivateACLError("Private Windows DACL initialization failed: PROTECT_FAILED")
    # Fail before writing secrets, even if the Windows call returned success.
    assert_private_acl(state)


# Inspect effective inherited and explicit DACL entries by SID. This is not a
# complete Windows security audit (owner, privilege elevation, SACL or remote
# filesystem policy); it is a fail-closed check of the private local DACL.
AUDIT = r"""
$ErrorActionPreference = 'Stop'
$code = 'INVALID_REQUEST'
$checked = 0
try {
    # Object envelope avoids Windows PowerShell 5.1 array pipeline semantics.
    $request = ConvertFrom-Json -InputObject $env:IDM_ACL_PATHS
    $paths = $request.paths
    if ($null -eq $paths -or $paths.Count -lt 1) { throw 'Missing audit paths' }
    $sid = $env:IDM_ACL_SID
    $allowed = @($sid, 'S-1-5-18') | Select-Object -Unique
    $full = [System.Security.AccessControl.FileSystemRights]::FullControl
    foreach ($entry in $paths) {
        $code = 'PATH_READ_FAILED'
        $item = Get-Item -LiteralPath $entry.path -Force
        $code = 'REPARSE_POINT'
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unsafe path' }
        $code = 'ACL_READ_FAILED'
        $acl = Get-Acl -LiteralPath $entry.path
        $code = 'ROOT_INHERITANCE'
        if ($entry.protected -and -not $acl.AreAccessRulesProtected) { throw 'Unprotected root' }
        $code = 'ACL_READ_FAILED'
        $rules = @($acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))
        $granted = @{}
        foreach ($rule in $rules) {
            $identity = $rule.IdentityReference.Value
            $code = 'UNEXPECTED_ACE'
            if ($identity -notin $allowed -or $rule.AccessControlType -ne 'Allow') {
                throw 'Unexpected DACL entry'
            }
            if (($rule.PropagationFlags -band [System.Security.AccessControl.PropagationFlags]::InheritOnly) -eq 0) {
                $code = 'ACL_READ_FAILED'
                if (-not $granted.ContainsKey($identity)) { $granted[$identity] = 0 }
                $granted[$identity] = [int]$granted[$identity] -bor [int]$rule.FileSystemRights
            }
        }
        $code = 'MISSING_FULL_CONTROL'
        foreach ($identity in $allowed) {
            if (-not $granted.ContainsKey($identity) -or
                (([int]$granted[$identity] -band [int]$full) -ne [int]$full)) {
                throw 'Missing required DACL rights'
            }
        }
        $checked++
    }
    Write-Output $checked
    exit 0
} catch {
    # Never print PowerShell exception text, paths, SID or raw ACL entries.
    Write-Output ('IDM_ACL_FAIL:' + $code + ':' + $checked)
    exit 1
}
"""


class PrivateACLError(RuntimeError):
    """Only fixed diagnostic codes and numeric path indices may cross the boundary."""


ACL_CODES = frozenset(("INVALID_REQUEST", "PATH_READ_FAILED", "REPARSE_POINT",
                       "ACL_READ_FAILED", "ROOT_INHERITANCE", "UNEXPECTED_ACE",
                       "MISSING_FULL_CONTROL"))


def check_acl_result(result, count: int) -> int:
    stdout = result.stdout.strip()
    if result.returncode == 0 and stdout == str(count):
        return count
    match = re.fullmatch(r"IDM_ACL_FAIL:([A-Z_]+):([0-9]{1,6})", stdout)
    if result.returncode == 1 and match and match[1] in ACL_CODES and int(match[2]) < count:
        raise PrivateACLError(f"Private Windows DACL check failed: {match[1]} (path index {int(match[2])})")
    raise PrivateACLError("Private Windows DACL check failed: AUDIT_PROTOCOL_ERROR")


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
    return check_acl_result(result, len(paths))


def audit_state(state: Path) -> dict:
    paths = [state / ".env", state / "data", state / "data" / "runtime", state / "config"]
    for name in ("installation-owner.json", "logs", "backups"):
        path = state / name
        if path.exists() or path.is_symlink():
            paths.append(path)
    # Report only a safe status and count; no paths, credentials, or ACL details.
    return {"status": "PASS", "scope": "private DACL", "checked_paths": assert_private_acl(state, *paths)}
