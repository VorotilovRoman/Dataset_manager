# Portable first-run setup for Windows / PyCharm.
# All paths are derived from the script location; do not copy .venv between PCs.
param([switch]$SkipChromium)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$venvRoot = Join-Path $root '.venv'
$python = Join-Path $venvRoot 'Scripts\python.exe'

function Test-LocalVenv {
    if (-not (Test-Path -LiteralPath $python)) { return $false }
    try {
        & $python -c 'import sys; assert sys.prefix != sys.base_prefix; assert sys.version_info >= (3, 11)' *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

$previousNoUserSite = [Environment]::GetEnvironmentVariable('PYTHONNOUSERSITE', 'Process')
$env:PYTHONNOUSERSITE = '1'
Push-Location $root
try {
    if (-not (Test-Path (Join-Path $root '.env'))) {
        Copy-Item (Join-Path $root '.env.example') (Join-Path $root '.env')
        Write-Host '[Setup] Created local .env. Set API_TOKEN before starting the backend.'
    }

    if (-not (Test-LocalVenv)) {
        if (Test-Path -LiteralPath $venvRoot) {
            $suffix = Get-Date -Format 'yyyyMMdd-HHmmss'
            $stale = Join-Path $root ('.venv.invalid-' + $suffix)
            Move-Item -LiteralPath $venvRoot -Destination $stale
            Write-Host "[Setup] Invalid or copied .venv saved as $(Split-Path $stale -Leaf)"
        }
        $candidates = @(
            @{ Name = 'py'; Args = @('-3.12', '-m', 'venv', $venvRoot) },
            @{ Name = 'py'; Args = @('-3', '-m', 'venv', $venvRoot) },
            @{ Name = 'python'; Args = @('-m', 'venv', $venvRoot) }
        )
        foreach ($candidate in $candidates) {
            if (-not (Get-Command $candidate.Name -ErrorAction SilentlyContinue)) { continue }
            try {
                $candidateCommand = [string]$candidate.Name
                $candidateArgs = [string[]]$candidate.Args
                & $candidateCommand @candidateArgs
            } catch {
                Write-Host "[Setup] $($candidate.Name) did not create .venv: $($_.Exception.Message)"
            }
            if (Test-LocalVenv) { break }
        }
    }
    if (-not (Test-LocalVenv)) {
        throw '[Setup] Valid .venv not found. Install Python 3.12 and retry.'
    }

    # Repair PyCharm-generated duplicates (e.g. "Backend (FastAPI).run.xml")
    # before checking portability. Backups are preserved under gitignored data/.
    & $python (Join-Path $root 'scripts\repair_run_configs.py')
    if ($LASTEXITCODE -ne 0) { throw '[Setup] PyCharm run configuration repair failed.' }

    & $python -m pip install --upgrade "pip==26.3.1"
    if ($LASTEXITCODE -ne 0) { throw '[Setup] pip upgrade failed.' }
    & $python -m pip install -r (Join-Path $root 'backend\requirements-dev.txt')
    if ($LASTEXITCODE -ne 0) { throw '[Setup] Backend dependencies failed.' }
    & $python -m pip install -r (Join-Path $root 'frontend_2\requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw '[Setup] PySide6 dependencies failed.' }

    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw '[Setup] pip check failed.' }

    # Fail fast on outdated or user-site packages. Requirements already mandate
    # AnyIO >=4.15 and httpx2 >=2, but a reused .venv can retain stale imports.
    & $python (Join-Path $root 'scripts\check_test_dependencies.py')
    if ($LASTEXITCODE -ne 0) {
        throw '[Setup] Test dependencies invalid. Run scripts\fix_test_dependencies.cmd.'
    }

    if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
        throw '[Setup] npm.cmd not found. Install Node.js and reopen the terminal.'
    }
    Push-Location (Join-Path $root 'frontend')
    try {
        & npm.cmd ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw '[Setup] npm ci failed.' }
        if (-not $SkipChromium) {
            if (-not (Get-Command npx.cmd -ErrorAction SilentlyContinue)) {
                throw '[Setup] npx.cmd not found.'
            }
            & npx.cmd playwright install chromium
            if ($LASTEXITCODE -ne 0) { throw '[Setup] Playwright Chromium install failed.' }
        }
    } finally {
        Pop-Location
    }

    & $python (Join-Path $root 'scripts\check_portability.py')
    if ($LASTEXITCODE -ne 0) { throw '[Setup] Portability verification failed.' }

    Write-Host '[Setup] Complete. Use this project interpreter in PyCharm:'
    Write-Host "        $python"
    Write-Host '[Setup] Use scripts\fix_portability.cmd for future PyCharm run-config repairs.'
    Write-Host '[Setup] Keep local .env and storage profiles on this PC; do not commit them.'
} finally {
    [Environment]::SetEnvironmentVariable('PYTHONNOUSERSITE', $previousNoUserSite, 'Process')
    Pop-Location
}
