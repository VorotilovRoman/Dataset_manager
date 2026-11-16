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
function Ensure-Container([string]$Service) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker CLI not found. Install/start Docker Desktop or use -NoDocker.' }
    & docker info --format '{{.ServerVersion}}' *> $null
    Check-Exit 'Docker Engine connection'
    $json = & $python $tool docker-params --mode $Service --root $root
    Check-Exit 'Read Docker profile'
    $cfg = $json | ConvertFrom-Json
    $found = & docker container inspect --format '{{.State.Status}}' $cfg.container 2>$null
    if ($LASTEXITCODE -eq 0) {
        if ($found.Trim() -ne 'running') {
            & docker start $cfg.container | Out-Null
            Check-Exit "Start existing container $($cfg.container)"
        } else { Write-Host "Using running container: $($cfg.container)" }
    } else {
        Write-Host "Creating local container: $($cfg.container)"
        if ($Service -eq 'postgres') {
            $dockerArgs = @('run','-d','--name',$cfg.container,'-p',"127.0.0.1:$($cfg.host_port):5432",'-e',"POSTGRES_USER=$($cfg.db_user)",'-e',"POSTGRES_PASSWORD=$($cfg.db_password)",'-e',"POSTGRES_DB=$($cfg.db_name)",'-v',"$($cfg.volume):/var/lib/postgresql/data",$cfg.image)
        } else {
            $dockerArgs = @('run','-d','--name',$cfg.container,'-p',"127.0.0.1:$($cfg.host_port):9000",'-p',"127.0.0.1:$($cfg.console_port):9001",'-e',"MINIO_ROOT_USER=$($cfg.access_key)",'-e',"MINIO_ROOT_PASSWORD=$($cfg.secret_key)",'-v',"$($cfg.volume):/data",$cfg.image,'server','/data','--console-address',':9001')
        }
        & docker @dockerArgs | Out-Null
        Check-Exit "Create container $($cfg.container)"
    }
    for ($i = 0; $i -lt 45; $i++) {
        if ($Service -eq 'postgres') {
            & docker exec $cfg.container pg_isready -U $cfg.db_user -d $cfg.db_name *> $null
        } else {
            & docker exec $cfg.container silo healthcheck ready *> $null
        }
        if ($LASTEXITCODE -eq 0) { Write-Host "$Service service is ready"; return }
        Start-Sleep -Seconds 1
    }
    throw "$Service service did not become ready. Run: docker logs $($cfg.container)"
}

try {
    # Do not replace configuration under an unmanaged PyCharm backend.
    if (-not $NoBackend) {
        Stop-ManagedBackend
        if (Port-In-Use 8000) { throw 'Port 8000 is in use (possibly a PyCharm backend). Stop it with Ctrl+C before switching, then run this file again. Configuration was NOT changed.' }
    }
    & $python $tool init --root $root | Out-Null
    Check-Exit 'Initialize local storage profiles'
    if (($Mode -ne 'sqlite') -and (-not $NoDocker)) { Ensure-Container $Mode }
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
