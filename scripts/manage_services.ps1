# Safe inspection and explicit stop/restart of local project services.
# Windows PowerShell 5.1+. Foreign processes and unknown Docker containers are NEVER killed.
[CmdletBinding()]
param(
    [ValidateSet('status','stop','restart')][string]$Action = 'status',
    [ValidateSet('all','frontend','backend','postgres','s3')][string]$Service = 'all'
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$profilePath = Join-Path $root 'config\storage-profiles.local.json'
$backendPidFile = Join-Path $root 'data\runtime\backend.pid'

function PortOwners([int]$Port) {
    @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
      Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { $_ -gt 0 })
}
function ProcessInfo([int]$PidValue) {
    Get-CimInstance Win32_Process -Filter "ProcessId=$PidValue" -ErrorAction SilentlyContinue
}
function IsOwnVite($Process) {
    if ($null -eq $Process) { return $false }
    $command = [string]$Process.CommandLine
    $path = [regex]::Escape((Join-Path $root 'frontend'))
    return ($Process.Name -eq 'node.exe' -and $command -match $path -and
       $command -match '(?i)(node_modules[\/\\]vite[\/\\]bin[\/\\]vite\.js)')
}
function IsOwnBackend($Process, [int]$PidValue) {
    if ($null -eq $Process -or !(Test-Path -LiteralPath $backendPidFile)) { return $false }
    $stored = 0
    if (![int]::TryParse((Get-Content $backendPidFile -Raw).Trim(), [ref]$stored)) { return $false }
    $command = [string]$Process.CommandLine
    return ($stored -eq $PidValue -and $command -match [regex]::Escape($root) -and
            $command -match 'uvicorn' -and $command -match 'app\.main:app')
}
function VerifyOwnPort([int]$Port, [string]$Kind) {
    $owners = @(PortOwners $Port)
    foreach ($pidValue in $owners) {
        $proc = ProcessInfo $pidValue
        $owned = if ($Kind -eq 'frontend') { IsOwnVite $proc } else { IsOwnBackend $proc $pidValue }
        if (!$owned) {
            $name = if ($null -ne $proc) { $proc.Name } else { 'unknown' }
            throw "Port $Port occupied by unmanaged PID $pidValue ($name). Stop it yourself after inspecting its command line."
        }
    }
    return $owners
}
function PrintPort([int]$Port, [string]$Kind) {
    $owners = @(PortOwners $Port)
    if (!$owners.Count) { Write-Host "[$Kind] $Port: free"; return }
    foreach ($pidValue in $owners) {
        $proc = ProcessInfo $pidValue
        $name = if ($null -ne $proc) { $proc.Name } else { 'unknown' }
        $owned = if ($Kind -eq 'frontend') { IsOwnVite $proc } elseif ($Kind -eq 'backend') {
            IsOwnBackend $proc $pidValue
        } else { $false }
        $tag = if ($owned) { 'project-managed' } else { 'unknown/unmanaged' }
        Write-Host "[$Kind] $Port: PID=$pidValue process=$name ($tag)"
    }
}
function DockerInfo([string]$Mode) {
    if (!(Test-Path $profilePath)) { return $null }
    $profiles = Get-Content -LiteralPath $profilePath -Raw | ConvertFrom-Json
    $profile = $profiles.$Mode
    if ($null -eq $profile) { throw "Missing $Mode local profile" }
    $name = [string]$profile.container
    $volume = [string]$profile.volume
    if (!$name.StartsWith('idm-') -or !$volume.StartsWith('idm-')) {
        throw "Refusing non-project Docker resource for $Mode"
    }
    $inspect = & docker container inspect $name --format '{{json .}}' 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    $info = ($inspect -join '') | ConvertFrom-Json
    $target = if ($Mode -eq 'postgres') { '/var/lib/postgresql/data' } else { '/data' }
    $found = @($info.Mounts | Where-Object {
        $_.Type -eq 'volume' -and $_.Name -eq $volume -and $_.Destination -eq $target
    })
    if ($info.Name -ne "/$name" -or $info.Config.Image -ne $profile.image -or
        $found.Count -ne 1) {
        throw "$name exists but does not match the configured image and named data volume; refusing changes"
    }
    $expectedPort = 0
    $internalPort = if ($Mode -eq 'postgres') { '5432/tcp' } else { '9000/tcp' }
    if ($Mode -eq 'postgres') {
        $url = [string]$profile.database_url
        if ($url -notmatch '^postgresql\\+psycopg://[^/]+@(?:127\\.0\\.0\\.1|localhost):(?<port>\\d+)/') {
            throw 'Configured PostgreSQL URL is not strictly local'
        }
        $expectedPort = [int]$Matches['port']
    } else {
        $endpoint = [string]$profile.endpoint_url
        if ($endpoint -notmatch '^http://(?:127\\.0\\.0\\.1|localhost):(?<port>\\d+)
    if ($LASTEXITCODE -ne 0 -or @($users | Where-Object { $_ -and $_ -ne $name }).Count) {
        throw "Volume $volume is shared with other containers; refusing changes"
    }
    return @{ Name=$name; Info=$info }
}
function StopDocker([string]$Mode) {
    $verified = DockerInfo $Mode
    if ($null -eq $verified) { Write-Host "[$Mode] no configured container"; return }
    if ($verified.Info.State.Running) {
        Write-Host "[$Mode] stopping verified container $($verified.Name)..."
        & docker stop --time 20 $verified.Name
        if ($LASTEXITCODE -ne 0) { throw "Could not stop $($verified.Name)" }
    }
}
function RestartDocker([string]$Mode) {
    $verified = DockerInfo $Mode
    if ($null -eq $verified) { throw "[$Mode] no configured container. Use scripts\switch_$Mode.cmd" }
    & docker restart --time 20 $verified.Name
    if ($LASTEXITCODE -ne 0) { throw "Could not restart $($verified.Name)" }
}
function StopFrontend {
    $owners = @(VerifyOwnPort 5173 'frontend')
    foreach ($pidValue in $owners) {
        Write-Host "[frontend] terminating verified Vite PID $pidValue"
        Stop-Process -Id $pidValue -Force -ErrorAction Stop
    }
}
function StopBackend {
    $owners = @(VerifyOwnPort 8000 'backend')
    if ($owners.Count) {
        & (Join-Path $PSScriptRoot 'stop_managed_backend.cmd')
        if ($LASTEXITCODE -ne 0) { throw 'Managed backend stop failed' }
        Start-Sleep -Milliseconds 500
        if (@(PortOwners 8000).Count) { throw 'Port 8000 remains occupied' }
    }
}
function Status {
    PrintPort 5173 'frontend'
    PrintPort 8000 'backend'
    PrintPort 5433 'postgres'
    PrintPort 9000 's3-api'
    PrintPort 9001 's3-console'
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        foreach ($mode in @('postgres','s3')) {
            try {
                $info = DockerInfo $mode
                if ($info) {
                    $state = if ($info.Info.State.Running) { 'running' } else { 'stopped' }
                    Write-Host "[$mode] $($info.Name): $state (validated profile)"
                }
            } catch { Write-Warning "[$mode] $($_.Exception.Message)" }
        }
    }
    Write-Host 'For details: Get-CimInstance Win32_Process -Filter "ProcessId=<PID>" | Select-Object Name,CommandLine'
}

try {
    if ($Action -eq 'status') { Status; exit 0 }
    if ($Action -eq 'restart' -and $Service -eq 'all') {
        throw 'Restart-all is intentionally disabled: choose frontend/backend/postgres/s3 to avoid restarting unused databases'
    }
    $targets = if ($Service -eq 'all') { @('frontend','backend','postgres','s3') } else { @($Service) }
    # Preflight every requested target before touching any process.
    foreach ($item in $targets) {
        switch ($item) {
            'frontend' { $null = VerifyOwnPort 5173 'frontend' }
            'backend' { $null = VerifyOwnPort 8000 'backend' }
            default { if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker CLI unavailable' }; $null = DockerInfo $item }
        }
    }
    if ($Action -eq 'stop') {
        foreach ($item in $targets) {
            switch ($item) {
                'frontend' { StopFrontend }
                'backend' { StopBackend }
                default { StopDocker $item }
            }
        }
        Write-Host "[Services] Stop completed for $Service"
        exit 0
    }
    if ($Service -eq 'frontend') {
        StopFrontend
        Start-Process -FilePath 'cmd.exe' -ArgumentList @('/c', ('"' + (Join-Path $PSScriptRoot 'start_frontend.cmd') + '"')) -WorkingDirectory $root
    } elseif ($Service -eq 'backend') {
        StopBackend
        $python = Join-Path $root '.venv\Scripts\python.exe'
        if (!(Test-Path $python)) { throw 'Missing .venv Python' }
        $mode = (& $python (Join-Path $PSScriptRoot 'storage_profiles.py') active --root $root).Trim()
        if ($LASTEXITCODE -ne 0 -or $mode -notin @('sqlite','postgres','s3')) {
            throw 'No selected local storage profile'
        }
        & (Join-Path $PSScriptRoot 'switch_storage.ps1') -Mode $mode
        if ($LASTEXITCODE -ne 0) { throw 'Backend restart failed' }
    } else {
        RestartDocker $Service
        Write-Host "[$Service] Container restarted. Check/restart a manually running backend if it lost its connection."
    }
    Write-Host "[Services] Restart completed for $Service"
    exit 0
} catch {
    Write-Error $_.Exception.Message
    exit 1
}
) {
            throw 'Configured S3 URL is not strictly local'
        }
        $expectedPort = [int]$Matches['port']
    }
    $bindingProp = $info.HostConfig.PortBindings.PSObject.Properties[$internalPort]
    if ($null -eq $bindingProp) { throw "$name has no configured local port binding" }
    $matchedPort = @($bindingProp.Value | Where-Object {
        $_.HostPort -eq [string]$expectedPort -and $_.HostIp -eq '127.0.0.1'
    })
    if ($matchedPort.Count -ne 1) { throw "$name host port differs from configured local profile" }
    if ($Mode -eq 's3') {
        $console = $info.HostConfig.PortBindings.PSObject.Properties['9001/tcp']
        if ($null -eq $console -or @($console.Value | Where-Object {
            $_.HostPort -eq '9001' -and $_.HostIp -eq '127.0.0.1'
        }).Count -ne 1) { throw "$name console binding is not local 9001" }
    }
    $users = @(& docker ps -a --filter "volume=$volume" --format '{{.Names}}')
    if ($LASTEXITCODE -ne 0 -or @($users | Where-Object { $_ -and $_ -ne $name }).Count) {
        throw "Volume $volume is shared with other containers; refusing changes"
    }
    return @{ Name=$name; Info=$info }
}
function StopDocker([string]$Mode) {
    $verified = DockerInfo $Mode
    if ($null -eq $verified) { Write-Host "[$Mode] no configured container"; return }
    if ($verified.Info.State.Running) {
        Write-Host "[$Mode] stopping verified container $($verified.Name)..."
        & docker stop --time 20 $verified.Name
        if ($LASTEXITCODE -ne 0) { throw "Could not stop $($verified.Name)" }
    }
}
function RestartDocker([string]$Mode) {
    $verified = DockerInfo $Mode
    if ($null -eq $verified) { throw "[$Mode] no configured container. Use scripts\switch_$Mode.cmd" }
    & docker restart --time 20 $verified.Name
    if ($LASTEXITCODE -ne 0) { throw "Could not restart $($verified.Name)" }
}
function StopFrontend {
    $owners = @(VerifyOwnPort 5173 'frontend')
    foreach ($pidValue in $owners) {
        Write-Host "[frontend] terminating verified Vite PID $pidValue"
        Stop-Process -Id $pidValue -Force -ErrorAction Stop
    }
}
function StopBackend {
    $owners = @(VerifyOwnPort 8000 'backend')
    if ($owners.Count) {
        & (Join-Path $PSScriptRoot 'stop_managed_backend.cmd')
        if ($LASTEXITCODE -ne 0) { throw 'Managed backend stop failed' }
        Start-Sleep -Milliseconds 500
        if (@(PortOwners 8000).Count) { throw 'Port 8000 remains occupied' }
    }
}
function Status {
    PrintPort 5173 'frontend'
    PrintPort 8000 'backend'
    PrintPort 5433 'postgres'
    PrintPort 9000 's3-api'
    PrintPort 9001 's3-console'
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        foreach ($mode in @('postgres','s3')) {
            try {
                $info = DockerInfo $mode
                if ($info) {
                    $state = if ($info.Info.State.Running) { 'running' } else { 'stopped' }
                    Write-Host "[$mode] $($info.Name): $state (validated profile)"
                }
            } catch { Write-Warning "[$mode] $($_.Exception.Message)" }
        }
    }
    Write-Host 'For details: Get-CimInstance Win32_Process -Filter "ProcessId=<PID>" | Select-Object Name,CommandLine'
}

try {
    if ($Action -eq 'status') { Status; exit 0 }
    if ($Action -eq 'restart' -and $Service -eq 'all') {
        throw 'Restart-all is intentionally disabled: choose frontend/backend/postgres/s3 to avoid restarting unused databases'
    }
    $targets = if ($Service -eq 'all') { @('frontend','backend','postgres','s3') } else { @($Service) }
    # Preflight every requested target before touching any process.
    foreach ($item in $targets) {
        switch ($item) {
            'frontend' { $null = VerifyOwnPort 5173 'frontend' }
            'backend' { $null = VerifyOwnPort 8000 'backend' }
            default { if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker CLI unavailable' }; $null = DockerInfo $item }
        }
    }
    if ($Action -eq 'stop') {
        foreach ($item in $targets) {
            switch ($item) {
                'frontend' { StopFrontend }
                'backend' { StopBackend }
                default { StopDocker $item }
            }
        }
        Write-Host "[Services] Stop completed for $Service"
        exit 0
    }
    if ($Service -eq 'frontend') {
        StopFrontend
        Start-Process -FilePath 'cmd.exe' -ArgumentList @('/c', ('"' + (Join-Path $PSScriptRoot 'start_frontend.cmd') + '"')) -WorkingDirectory $root
    } elseif ($Service -eq 'backend') {
        StopBackend
        $python = Join-Path $root '.venv\Scripts\python.exe'
        if (!(Test-Path $python)) { throw 'Missing .venv Python' }
        $mode = (& $python (Join-Path $PSScriptRoot 'storage_profiles.py') active --root $root).Trim()
        if ($LASTEXITCODE -ne 0 -or $mode -notin @('sqlite','postgres','s3')) {
            throw 'No selected local storage profile'
        }
        & (Join-Path $PSScriptRoot 'switch_storage.ps1') -Mode $mode
        if ($LASTEXITCODE -ne 0) { throw 'Backend restart failed' }
    } else {
        RestartDocker $Service
        Write-Host "[$Service] Container restarted. Check/restart a manually running backend if it lost its connection."
    }
    Write-Host "[Services] Restart completed for $Service"
    exit 0
} catch {
    Write-Error $_.Exception.Message
    exit 1
}
