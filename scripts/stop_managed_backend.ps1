$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pidFile = Join-Path $root 'data\runtime\backend.pid'
if (!(Test-Path $pidFile)) { Write-Host 'No managed backend PID found.'; exit 0 }
$id = 0
if (![int]::TryParse((Get-Content $pidFile -Raw).Trim(),[ref]$id)) { Remove-Item $pidFile; exit 1 }
$proc = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
if ($null -ne $proc -and $proc.CommandLine -match 'uvicorn' -and $proc.CommandLine -match 'app.main:app' -and $proc.CommandLine -match [regex]::Escape($root)) {
    Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
    Write-Host "Stopped managed backend PID $id"
} else { Write-Host 'Managed backend no longer running.' }
Remove-Item $pidFile -Force
