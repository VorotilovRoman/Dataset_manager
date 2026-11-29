# Run storage/API/browser checks against the selected profile.
# If Vite is absent, start a *temporary* frontend; never stop a pre-existing one.
param([switch]$SkipBrowser)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontendDir = Join-Path $root 'frontend'
$runtimeDir = Join-Path $root 'data\runtime'
$python = Join-Path $root '.venv\Scripts\python.exe'
$frontendUrl = 'http://127.0.0.1:5173/'
$frontendProcess = $null
$startedFrontend = $false
$passed = $false
$previousNoUserSite = [Environment]::GetEnvironmentVariable('PYTHONNOUSERSITE', 'Process')
$env:PYTHONNOUSERSITE = '1'

function Check-Exit([string]$Description) {
    if ($LASTEXITCODE -ne 0) { throw "$Description FAILED (exit code $LASTEXITCODE)" }
}

function Test-FrontendReady {
    try {
        $response = Invoke-WebRequest -Uri $frontendUrl -UseBasicParsing -TimeoutSec 3
        return ($response.StatusCode -eq 200 -and
                $response.Content -match '<title>Image Dataset Manager</title>' -and
                $response.Content -match '<div\s+id=["'']root["'']\s*>\s*</div>' -and
                $response.Content -match 'src=["'']/src/main\.tsx["'']')
    } catch { return $false }
}

function Test-PortOpen([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $connection = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
        $waitHandle = $connection.AsyncWaitHandle
        try {
            if (-not $waitHandle.WaitOne(400)) { return $false }
            try { $client.EndConnect($connection); return $true }
            catch { return $false }
        } finally { $waitHandle.Close() }
    } finally { $client.Close() }
}

function Ensure-Frontend {
    if (Test-FrontendReady) {
        Write-Host '[Frontend] Existing Image Dataset Manager frontend found on 127.0.0.1:5173; it will be left running.'
        return
    }
    if (Test-PortOpen 5173) {
        throw 'Port 5173 is occupied, but it is not serving this project. Stop the other server; no process was terminated.'
    }
    $vite = Join-Path $frontendDir 'node_modules\vite\bin\vite.js'
    if (-not (Test-Path $vite)) {
        throw 'Vite is not installed. Run: cd frontend; npm install; cd ..'
    }
    $node = Get-Command 'node.exe' -ErrorAction SilentlyContinue
    if ($null -eq $node) {
        throw 'Node.js was not found in PATH. Install Node.js, then reopen the PyCharm terminal.'
    }
    New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
    # Launch Vite directly as one Node process (not npm.cmd -> cmd.exe -> node.exe).
    # --strictPort prevents a false PASS on an unexpected fallback port.
    $script:frontendProcess = Start-Process -FilePath $node.Source `
        -ArgumentList @('node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', '5173', '--strictPort') `
        -WorkingDirectory $frontendDir -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $runtimeDir 'test-frontend.stdout.log') `
        -RedirectStandardError (Join-Path $runtimeDir 'test-frontend.stderr.log')
    $script:startedFrontend = $true
    Write-Host "[Frontend] Starting temporary Vite (PID $($script:frontendProcess.Id))..."
    for ($i = 0; $i -lt 45; $i++) {
        if (Test-FrontendReady) {
            Write-Host '[Frontend] Ready at http://127.0.0.1:5173/'
            return
        }
        if ($script:frontendProcess.HasExited) {
            throw 'Temporary Vite process exited. Check data\runtime\test-frontend.stderr.log.'
        }
        Start-Sleep -Seconds 1
    }
    throw 'Frontend did not become ready within 45 seconds. Check data\runtime\test-frontend.stderr.log.'
}

try {
    if (-not (Test-Path $python)) { throw 'Missing .venv. Run scripts\setup_windows.ps1 first.' }
    if (-not (Test-Path (Join-Path $root '.env'))) { throw 'Missing .env. Run scripts\setup_windows.ps1 first.' }

    & $python (Join-Path $root 'scripts\check_test_dependencies.py')
    Check-Exit 'Python test dependency preflight'
    Write-Host '[1/3] Python unit, contract and API tests...'
    & $python -m pytest (Join-Path $root 'backend\tests') -q
    Check-Exit 'Python tests'

    Ensure-Frontend
    Write-Host '[2/3] Live backend + frontend HTTP + selected storage checks...'
    & $python (Join-Path $PSScriptRoot 'verify_stack.py') --root $root
    Check-Exit 'Live API / frontend HTTP smoke test'

    if ($SkipBrowser) {
        Write-Host '[3/3] Browser E2E SKIPPED (-SkipBrowser). This is not a full browser PASS.'
    } else {
        $npm = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue
        if ($null -eq $npm) { throw 'npm.cmd not found in PATH. Install Node.js/npm.' }
        if (-not (Test-Path (Join-Path $frontendDir 'node_modules\@playwright\test'))) {
            throw 'Playwright is not installed. Run: cd frontend; npm install; npx playwright install chromium'
        }
        $envFile = Join-Path $root '.env'
        $line = Get-Content -Path $envFile -Encoding UTF8 | Where-Object { $_ -match '^\s*API_TOKEN=' } | Select-Object -Last 1
        if (-not $line) { throw 'Missing API_TOKEN in .env' }
        $token = ($line -split '=', 2)[1].Trim().Trim('"').Trim("'")
        if ($token.Length -lt 12) { throw 'API_TOKEN in .env is too short.' }
        $profile = (& $python (Join-Path $PSScriptRoot 'storage_profiles.py') active --root $root).Trim()
        Check-Exit 'Read selected storage profile'
        if ($profile -notin @('sqlite', 'postgres', 's3')) { throw "Unknown active storage profile '$profile'" }

        # Preserve caller's environment, including any existing E2E variables.
        $oldToken = [Environment]::GetEnvironmentVariable('IDM_E2E_TOKEN', 'Process')
        $oldProfile = [Environment]::GetEnvironmentVariable('IDM_E2E_PROFILE', 'Process')
        $oldCatalog = [Environment]::GetEnvironmentVariable('IDM_E2E_CATALOG', 'Process')
        try {
            $env:IDM_E2E_CATALOG = '0' # Never mutate an existing developer catalog.
            $env:IDM_E2E_TOKEN = $token
            $env:IDM_E2E_PROFILE = $profile
            Write-Host '[3/3] Playwright: real React button click and API response...'
            Push-Location $frontendDir
            try {
                & $npm.Source run test:e2e
                Check-Exit 'Browser frontend-to-backend E2E test'
            } finally { Pop-Location }
        } finally {
            [Environment]::SetEnvironmentVariable('IDM_E2E_TOKEN', $oldToken, 'Process')
            [Environment]::SetEnvironmentVariable('IDM_E2E_PROFILE', $oldProfile, 'Process')
            [Environment]::SetEnvironmentVariable('IDM_E2E_CATALOG', $oldCatalog, 'Process')
        }
    }
    $passed = $true
} catch {
    [Console]::Error.WriteLine("Storage test suite FAILED: $($_.Exception.Message)")
} finally {
    if ($startedFrontend -and $null -ne $frontendProcess) {
        try {
            # Only the Node/Vite process started by this test is stopped.
            if (-not $frontendProcess.HasExited) {
                Stop-Process -InputObject $frontendProcess -Force -ErrorAction Stop
            }
            Write-Host '[Frontend] Temporary Vite stopped; pre-existing frontend sessions were not touched.'
        } catch {
            [Console]::Error.WriteLine("Warning: could not stop test-started Vite PID $($frontendProcess.Id): $($_.Exception.Message)")
        } finally { $frontendProcess.Dispose() }
    }
    [Environment]::SetEnvironmentVariable('PYTHONNOUSERSITE', $previousNoUserSite, 'Process')
}
if ($passed) {
    if ($SkipBrowser) {
        Write-Host 'Storage HTTP/pytest checks PASSED; browser E2E SKIPPED.'
    } else {
        Write-Host 'Storage test suite PASSED (Python + live HTTP + browser).'
    }
    exit 0
}
exit 1
