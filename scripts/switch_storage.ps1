# Select storage, ensure its local Docker dependency, start and verify backend.
# Does not touch user data or replace any existing Docker container/volume.
param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('sqlite','postgres','s3')][string]$Mode,
    [switch]$NoBackend,
    [switch]$NoDocker
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $root '.venv\Scripts\python.exe'
$tool = Join-Path $PSScriptRoot 'storage_profiles.py'
$runtime = Join-Path $root 'data\runtime'
$pidFile = Join-Path $runtime 'backend.pid'
if (!(Test-Path $python)) { throw 'Missing .venv. Run scripts\setup_windows.ps1 first.' }
if (!(Test-Path (Join-Path $root '.env'))) { throw 'Missing .env. Run scripts\setup_windows.ps1 first.' }

function Check-Exit([string]$Description) {
    if ($LASTEXITCODE -ne 0) { throw "$Description failed (exit code $LASTEXITCODE)" }
}
function Port-In-Use([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect('127.0.0.1',$Port,$null,$null)
        if (!$async.AsyncWaitHandle.WaitOne(300)) { return $false }
        try { $client.EndConnect($async); return $true } catch { return $false }
    } finally { $client.Close() }
}
function Stop-ManagedBackend {
    if (!(Test-Path $pidFile)) { return }
    $id = 0
    if (![int]::TryParse((Get-Content $pidFile -Raw).Trim(),[ref]$id)) { Remove-Item $pidFile; return }
    $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
    if ($null -ne $processInfo -and $processInfo.CommandLine -match 'uvicorn' -and $processInfo.CommandLine -match 'app.main:app' -and $processInfo.CommandLine -match [regex]::Escape($root)) {
        Write-Host 'Stopping backend managed by storage switcher...'
        Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 600
    }
    Remove-Item $pidFile -Force
}

try {
    if (Test-Path (Join-Path $runtime 'storage-cutover.json')) { throw 'Verified cutover receipt exists. Use canonical cutover/rollback CLI; configuration was NOT changed.' }
    # Do not replace configuration under an unmanaged PyCharm backend.
    if (-not $NoBackend) {
        Stop-ManagedBackend
        if (Port-In-Use 8000) { throw 'Port 8000 is in use (possibly a PyCharm backend). Stop it with Ctrl+C before switching, then run this file again. Configuration was NOT changed.' }
    }
    & $python $tool init --root $root | Out-Null
    Check-Exit 'Initialize local storage profiles'
    # Shared preflight also runs from backend/run.py (PyCharm and start_backend.cmd).
    # Verify the TARGET profile before changing .env.
    $preflightArgs = @((Join-Path $PSScriptRoot 'preflight_storage.py'), '--mode', $Mode, '--allow-create')
    if ($NoDocker) { $preflightArgs += '--no-docker' }
    & $python @preflightArgs
    Check-Exit 'Storage preflight' 
    & $python $tool apply --mode $Mode --root $root
    Check-Exit 'Apply storage profile'
    if ($NoBackend) {
        Write-Host 'Profile configured. Restart backend manually (scripts\start_backend.cmd).'
        exit 0
    }

    New-Item -ItemType Directory -Path $runtime -Force | Out-Null
    # Environment variables inherited from IDE must not override the selected .env.
    foreach ($key in @('STORAGE_MODE','DATABASE_URL','S3_ENDPOINT_URL','S3_BUCKET','S3_REGION','S3_ACCESS_KEY','S3_SECRET_KEY','S3_PREFIX')) {
        Remove-Item "Env:$key" -ErrorAction SilentlyContinue
    }
    $args = @('-m','uvicorn','app.main:app','--app-dir','backend','--host','127.0.0.1','--port','8000')
    $proc = Start-Process -FilePath $python -ArgumentList $args -WorkingDirectory $root -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'backend.stdout.log') -RedirectStandardError (Join-Path $runtime 'backend.stderr.log')
    Set-Content -Path $pidFile -Value $proc.Id -Encoding ascii
    for ($i = 0; $i -lt 45; $i++) {
        if ($proc.HasExited) { throw 'Backend exited during startup. See data\runtime\backend.stderr.log.' }
        try {
            $ready = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/health/ready' -TimeoutSec 2
            if ($ready.status -eq 'ready') { break }
        } catch { Start-Sleep -Seconds 1 }
    }
    & $python (Join-Path $PSScriptRoot 'verify_stack.py') --skip-frontend --root $root
    Check-Exit 'Backend/API smoke test'
    Write-Host "Selected $Mode. Backend ready on http://127.0.0.1:8000; frontend can be started with scripts\start_frontend.cmd"
    exit 0
} catch {
    Write-Error $_
    exit 1
}
