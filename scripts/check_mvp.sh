#!/usr/bin/env bash
# Git Bash / MSYS2 UCRT64. A full run requires an explicit disposable account.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
if [[ $# == 1 && $1 == --cleanup-all ]]; then
    exec powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ./scripts/Start-IDMTests.ps1 -Mode CleanupAll
fi
if [[ $# == 2 && $1 == --cleanup ]]; then
    exec powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ./scripts/Start-IDMTests.ps1 -Mode Cleanup -PriorRun "$2"
fi
if [[ $# == 3 && $1 == --retry-docker && $2 == --confirm-disposable ]]; then
    exec powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ./scripts/Start-IDMTests.ps1 -Mode RetryDocker -ConfirmDisposable -PriorRun "$3"
fi
if [[ $# == 2 && $1 == --compose-s3 && $2 == --confirm-disposable ]]; then
    exec powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ./scripts/Start-IDMTests.ps1 -Mode ComposeS3 -ConfirmDisposable
fi
if [[ $# == 1 && $1 == --diagnose ]]; then
    exec powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ./scripts/Start-IDMTests.ps1 -Mode Diagnose
fi
if [[ $# == 1 && $1 == --enable-wsl-platform ]]; then
    exec powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ./scripts/Enable-IDMPlatform.ps1 -ConfirmEnable
fi
if [[ $# != 1 || $1 != --confirm-disposable ]]; then
    echo 'Usage: bash scripts/check_mvp.sh --confirm-disposable | --compose-s3 --confirm-disposable | --retry-docker --confirm-disposable RUN | --cleanup RUN | --cleanup-all | --diagnose | --enable-wsl-platform' >&2
    exit 2
fi
exec powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ./scripts/Start-IDMTests.ps1 -Mode Full -ConfirmDisposable -AutoVolume
