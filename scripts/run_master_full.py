"""Master baseline: two fresh installations and the unchanged 71-group functional gate.

Run from a clean, synced master checkout. Only disposable clones are installed.
No developer .env, virtual environment, node_modules, or database is copied.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build_checkout import clone_commands
from test_pc import ensure_node
from stage6_gate import ROOT, Log, git, guarded_sha, run_command, utc, write_summary

EXPECTED = 9
FULL_MARKER = "STAGE6 FULL GATE PASS - OWNER LOG REVIEW REQUIRED"
INSTALL_MARKER = "[Setup] Complete. Use this project interpreter in PyCharm:"


def isolated_env(runtime):
    """Keep OS/toolchain settings, not application or test overrides."""
    keep = {
        "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE",
        "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES",
        "COMMONPROGRAMFILES(X86)", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME",
        "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "USERNAME", "COMPUTERNAME",
        "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "OS",
        "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE",
        "REQUESTS_CA_BUNDLE",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    # Do not inherit the active developer venv in PATH.
    active = os.environ.get("VIRTUAL_ENV")
    if active:
        scripts = os.path.normcase(os.path.realpath(os.path.join(active, "Scripts")))
        for key in list(env):
            if key.upper() == "PATH":
                env[key] = os.pathsep.join(
                    p for p in env[key].split(os.pathsep)
                    if os.path.normcase(os.path.realpath(p.strip('"'))) != scripts
                )
    npm_config = runtime / "npmrc"
    npm_config.touch(exist_ok=True)
    env.update(PYTHONNOUSERSITE="1", PYTHONUNBUFFERED="1",
               PYTHONIOENCODING="utf-8", QT_QPA_PLATFORM="offscreen",
               PIP_CONFIG_FILE=os.devnull, PIP_NO_CACHE_DIR="1",
               PIP_DISABLE_PIP_VERSION_CHECK="1",
               npm_config_cache=str(runtime / "npm-cache"),
               npm_config_userconfig=str(npm_config),
               PLAYWRIGHT_BROWSERS_PATH=str(runtime / "browsers"),
               TEMP=str(runtime), TMP=str(runtime),
               IDM_MASTER_CLEAN_BUILD="1")
    # The clean checkout's generated .env is only its own local SQLite template.
    # Never allow the local service launcher to create/start developer containers.
    env.update(LOCAL_DOCKER_AUTOSTART="false", LOCAL_DOCKER_AUTOCREATE="false")
    return env


def desktop_mode():
    # Check the original environment before isolated_env drops Docker overrides.
    if any(os.getenv(key) for key in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY")):
        raise RuntimeError("Explicit Docker override detected. Use a local Docker Desktop terminal "
                           "without DOCKER_HOST, DOCKER_CONTEXT or DOCKER_TLS_VERIFY.")
    return "--start-desktop" if os.getenv("IDM_MASTER_START_DOCKER") == "1" else "--wait-desktop"


def prepare_tools(work, envs, log):
    # Windows CreateProcess resolves bare executable names with the parent PATH.
    # Keep the same tools first in the isolated setup and regression environments.
    log.write("[Tools] Checking Node.js 24.19.0 and npm.cmd")
    try:
        node_dir = ensure_node(work)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Node.js preparation failed ({type(exc).__name__}): {exc}") from exc
    paths = [str(node_dir)]
    if not shutil.which("docker.exe", path=envs[0].get("PATH", "")):
        for key, relative in (("ProgramFiles", "Docker/Docker/resources/bin"),
                              ("LOCALAPPDATA", "Programs/DockerDesktop/resources/bin")):
            if os.getenv(key):
                folder = Path(os.environ[key]) / relative
                if (folder / "docker.exe").is_file():
                    paths.append(str(folder))
                    break
        else:
            raise RuntimeError("docker.exe not found. Install Docker Desktop and start its Linux engine.")
    for env in envs:
        env["PATH"] = os.pathsep.join([*paths, env["PATH"]])
    os.environ["PATH"] = envs[0]["PATH"]
    log.write("[Tools] Node.js and Docker CLI found")
    return True


def check_clone(clone, sha, branch="master"):
    guarded_sha(clone, sha, branch=branch)
    for relative in (".env", ".venv", "frontend/node_modules", "data",
                     "config/storage-profiles.local.json"):
        if (clone / relative).exists():
            raise RuntimeError("Fresh clone unexpectedly contains " + relative)


def install_snapshot(root, output, env, log):
    py = str(root / ".venv" / "Scripts" / "python.exe")
    commands = [
        ([py, "scripts/check_test_dependencies.py"], "[DEPENDENCIES PASS] AnyIO >=4.15 and httpx2 >=2 are local; Pillow and python-multipart are local; deprecated TestClient/pytest plugin imports are absent.", root),
        ([py, "scripts/check_portability.py"], None, root),
        ([py, "-m", "pip", "check"], None, root),
        (["cmd.exe", "/d", "/c", "npm.cmd", "run", "build"], None, root / "frontend"),
        (["cmd.exe", "/d", "/c", "npm.cmd", "ls", "--all", "--json"], None, root / "frontend"),
        (["node", "-e", "const {chromium}=require('@playwright/test'); (async()=>{const b=await chromium.launch();try{const p=await b.newPage();await p.setContent('<h1>ok</h1>');if(await p.locator('h1').textContent()!=='ok')throw Error('browser');console.log('CHROMIUM PASS '+b.version())}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})"], None, root / "frontend"),
        ([py, "-c", "from PySide6.QtWidgets import QApplication,QLabel; app=QApplication([]); label=QLabel('ok'); label.show(); app.processEvents(); assert label.text()=='ok'; label.close(); print('QT PASS')"], "QT PASS", root),
        ([py, "-c", "import sys,json,platform,importlib.metadata as m; from pathlib import Path; assert sys.version_info[:2]==(3,12) and sys.prefix!=sys.base_prefix; d={}; exec('for p in m.distributions():\\n n=p.metadata[\\'Name\\'].lower().replace(\\'_\\',\\'-\\'); assert n not in d; d[n]=p.version'); Path(sys.argv[1]).write_text(json.dumps({'python':platform.python_version(),'packages':d},sort_keys=True),encoding='utf-8')", str(output)], None, root),
    ]
    # Capture each command independently; a zero exit from setup is not enough.
    for command, marker, cwd in commands:
        if not run_command(command, log, env=env, cwd=cwd, timeout=900, marker=marker)["passed"]:
            return False
    if not output.is_file():
        return False
    versions = json.loads(output.read_text(encoding="utf-8"))["packages"]
    return matches_windows_lock(versions, root / "backend" / "constraints.txt")


def matches_windows_lock(versions, path):
    # The isolated Windows clone installs backend, tests, pip and the complete Qt set.
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, separator, version = line.partition("==")
        if not separator or not version or name in pins:
            return False
        pins[name] = version
    pins.pop("uvloop", None)  # Unix-only uvicorn extra
    return bool(pins) and versions == pins


def verify_full(runtime, sha):
    """Accept only the newly generated nested summary, never historical output."""
    reports = list(runtime.glob("idm-stage6-*/summary.json"))
    if len(reports) != 1:
        return False
    data = json.loads(reports[0].read_text(encoding="utf-8"))
    groups = data.get("groups", {})
    if not isinstance(groups, dict):
        return False
    log_path = reports[0].with_name("stage6_full.log")
    markers = {f"[{profile}] CLEAN BUILD PASS" for profile in ("sqlite", "postgres", "s3")}
    if not log_path.is_file():
        return False
    with log_path.open(encoding="utf-8") as source:
        for line in source:
            markers.discard(line.strip())
    return (not markers and data.get("gate") == "6-K" and data.get("branch") == "master"
            and data.get("sha") == sha and data.get("verified_sha") == sha
            and data.get("expected_groups") == 71 and data.get("passed") is True
            and len(groups) == 71
            and all(g.get("passed") is True and not g.get("blocked")
                    and not g.get("timed_out") and not g.get("stream_error")
                    for g in groups.values()))


def snapshots_match(a, b):
    first = json.loads(a.read_text(encoding="utf-8"))
    second = json.loads(b.read_text(encoding="utf-8"))
    return bool(first.get("packages")) and first == second


def main():
    return run_gate(install_only=False)


def run_gate(*, install_only):
    branch = "master"
    label = "STAGE 6.5 INSTALL" if install_only else "MASTER FULL"
    prefix = "stage65-install" if install_only else "master"
    filename = "stage65_install.log" if install_only else "master_full.log"
    expected = 11 if install_only else EXPECTED
    if sys.argv[1:] or os.name != "nt":
        print("Run the Windows gate without arguments.")
        return 2
    if sys.version_info[:2] != (3, 12):
        print("Python 3.12 is required for the clean-install gate.")
        return 2
    base = Path(tempfile.gettempdir()).resolve()
    if base.is_relative_to(ROOT):
        print("TEMP must be outside the repository.")
        return 2
    directory = Path(tempfile.mkdtemp(prefix=f"idm-{prefix}-", dir=base))
    log = Log(directory / filename, os.environ)
    summary = {"gate": "6.5-B" if install_only else "master-baseline", "branch": branch,
               "expected_groups": expected, "sha": None,
               "start_utc": utc(), "groups": {}, "passed": False}
    work = directory / "work"
    work.mkdir()
    original_path = os.environ.get("PATH")
    print("LOG DIRECTORY=" + str(directory), flush=True)

    def failure(exc):
        if isinstance(exc, RuntimeError):
            return log.clean(str(exc))
        if isinstance(exc, subprocess.CalledProcessError):
            return f"Command failed (exit {exc.returncode})"
        return type(exc).__name__

    def group(name, fn):
        log.write("[" + branch.upper() + " START] " + name)
        error = None
        try:
            passed = bool(fn())
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            error = failure(exc)
            log.write("[" + branch.upper() + " ERROR] " + error)
            passed = False
        summary["groups"][name] = {"passed": passed}
        if error:
            summary["groups"][name]["error"] = error
        write_summary(directory / "progress.json", summary)
        log.write("[" + branch.upper() + " " + ("PASS" if passed else "FAIL") + "] " + name)
        return passed

    def command(argv, cwd, env, timeout=180, marker=None):
        result = run_command(argv, log, env=env, cwd=cwd, timeout=timeout, marker=marker)
        if not result["passed"]:
            tool = "npm.cmd" if "npm.cmd" in argv else Path(argv[0]).name
            log.write(f"[MASTER ERROR] {tool} failed (exit {result.get('exit_code')}, see previous output)")
        return result["passed"]

    try:
        sha = guarded_sha(ROOT, branch=branch)
        if git(ROOT, "rev-parse", "--is-shallow-repository") != "false":
            raise RuntimeError("full Git history required")
        summary["sha"] = sha
        log.write(label + " SHA=" + sha)
        # Each clone and package/browser cache is independently fresh.
        clones = [work / "a", work / "b"]
        runtimes = [directory / "runtime-a", directory / "runtime-b"]
        for rt in runtimes:
            rt.mkdir()
        envs = [isolated_env(rt) for rt in runtimes]
        if not group("preflight and runner contracts", lambda:
                     command([sys.executable, "-m", "unittest", "discover", "-s", "scripts",
                              "-p", "test_master_full_gate.py"], ROOT, envs[0]) and
                     (not install_only or command(
                         [sys.executable, "-m", "unittest", "discover", "-s", "scripts",
                          "-p", "test_stage65_install_gate.py"], ROOT, envs[0])) and
                     prepare_tools(work, envs, log) and
                     command(["node", "--version"], ROOT, envs[0]) and
                     command(["cmd.exe", "/d", "/c", "npm.cmd", "--version"], ROOT, envs[0]) and
                     command(["docker", "compose", "version"], ROOT, envs[0]) and
                     command([sys.executable, "-m", "scripts.stage3_docker_preflight", desktop_mode()],
                             ROOT, envs[0], timeout=420)):
            raise RuntimeError("preflight failed")

        for index, (clone, env) in enumerate(zip(clones, envs, strict=True), 1):
            def clone_step(clone=clone, env=env):
                for argv in clone_commands(ROOT, clone, branch):
                    if not command(argv, ROOT, dict(env, GIT_LFS_SKIP_SMUDGE="1"), timeout=900):
                        return False
                check_clone(clone, sha, branch)
                return True
            if not group(f"fresh clone {index}", clone_step):
                raise RuntimeError("fresh clone failed")
            if not group(f"clean setup {index}", lambda clone=clone, env=env:
                         command(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                  "-File", "scripts/setup_windows.ps1"], clone, env, 7200, INSTALL_MARKER)):
                raise RuntimeError("clean setup failed")
            def verify_install(clone=clone, index=index, env=env):
                guarded_sha(clone, sha, branch=branch)
                ok = install_snapshot(clone, directory / f"install-{index}.json", env, log)
                guarded_sha(clone, sha, branch=branch)
                return ok
            if not group(f"installed dependencies and GUI {index}", verify_install):
                raise RuntimeError("dependency or GUI verification failed")
        if not group("independent Python resolution parity", lambda:
                     snapshots_match(directory / "install-1.json", directory / "install-2.json")):
            raise RuntimeError("clean installations resolved different Python versions")
        summary["installed_versions"] = json.loads((directory / "install-1.json").read_text(encoding="utf-8"))
        # The 71-group runner includes actual Compose profiles/seed, both GUIs,
        # provider faults, large workload, migrations, backup and Git audit.
        def full():
            guarded_sha(clones[1], sha, branch="master")
            py = str(clones[1] / ".venv" / "Scripts" / "python.exe")
            ok = command([py, "scripts/run_stage6_full.py", "--master"],
                         clones[1], envs[1], timeout=86400, marker=FULL_MARKER)
            guarded_sha(clones[1], sha, branch="master")
            reports = list(runtimes[1].glob("idm-stage6-*/summary.json"))
            if len(reports) == 1:
                summary["functional_summary"] = json.loads(reports[0].read_text(encoding="utf-8"))
            return ok and verify_full(runtimes[1], sha)
        if install_only:
            summary["profiles"] = {}
            envs[1]["IDM_STAGE65_INSTALL"] = "1"
            for profile in ("sqlite", "postgres", "s3"):
                def matrix(profile=profile):
                    clone = clones[1]
                    guarded_sha(clone, sha, branch=branch)
                    py = str(clone / ".venv" / "Scripts" / "python.exe")
                    result = run_command(
                        [py, "scripts/test_stage1_matrix.py", "--profile", profile,
                         "--skip-unit", "--with-seed"], log, env=envs[1], cwd=clone,
                        timeout=7200, marker=f"[{profile}] CLEAN INSTALL PASS")
                    summary["profiles"][profile] = result
                    guarded_sha(clone, sha, branch=branch)
                    return result["passed"]
                group(f"clean Compose {profile}", matrix)
        elif not group("full Stage0-6 functional regression (71 groups)", full):
            raise RuntimeError("functional regression failed")
        guarded_sha(ROOT, sha, branch=branch)
        summary["verified_sha"] = sha
        summary["passed"] = (len(summary["groups"]) == expected and
                             all(g["passed"] for g in summary["groups"].values()))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        summary["error"] = failure(exc)
        log.write(label + " FAIL - " + summary["error"])
    finally:
        if original_path is not None:
            os.environ["PATH"] = original_path
        # Retain disposable clones on failure for diagnosis; never delete user data.
        # On success remove only the two clones we created, retaining logs/evidence.
        if summary["passed"]:
            try:
                shutil.rmtree(work)
                for rt in runtimes:
                    for name in ("npm-cache", "browsers"):
                        cache = rt / name
                        if cache.exists():
                            shutil.rmtree(cache)
            except OSError:
                summary["passed"] = False
                log.write("MASTER CLEANUP FAIL - inspect disposable work directory")
        summary["finish_utc"] = utc()
        write_summary(directory / "summary.json", summary)
        log.write(label + " GATE PASS - OWNER LOG REVIEW REQUIRED" if summary["passed"]
                  else label + " GATE FAIL")
        log.write("REQUIRED FILES: " + str(directory / filename) + " ; " + str(directory / "summary.json"))
        log.close()
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
