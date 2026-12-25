#requires -Version 5.1
# Standalone: also works from Downloads before Git or Python is present.
[CmdletBinding()]
param(
    [ValidateSet('Full','Portable','Check','Diagnose','Cleanup','CleanupAll','RetryDocker','ComposeS3')][string]$Mode = 'Check',
    [string]$PriorRun,
    [switch]$InstallMissing,
    [switch]$AutoVolume,
    [switch]$ConfirmDisposable
)
$ErrorActionPreference = 'Stop'
$branch = 'master'
$url = 'https://github.com/VorotilovRoman/Dataset_manager.git'

function Find-ProgramFile([string]$Name, [string[]]$Candidates) {
    $cmd = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
    foreach ($item in $Candidates) {
        if ($item -and (Test-Path -LiteralPath $item -PathType Leaf)) { return $item }
    }
}

function Add-TestTool([string]$Name, [string[]]$Paths, [string]$Package, [string]$Version = '', [switch]$IgnorePath) {
    $program = $null
    if (!$IgnorePath) { $program = Find-ProgramFile $Name $Paths }
    if (!$program -and $InstallMissing) {
        $manager = Find-ProgramFile 'winget.exe' @("$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe")
        if (!$manager) { throw "Windows App Installer (winget) is required to install $Package." }
        $options = @('install','--id',$Package,'--exact','--source','winget')
        if ($Version) { $options += @('--version',$Version) }
        Write-Host "Installing missing prerequisite: $Package $Version"
        & $manager @options | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "winget failed: $Package ($LASTEXITCODE)" }
        if ($IgnorePath) { return }
        $program = Find-ProgramFile $Name $Paths
    }
    if ($program) {
        $env:PATH = (Split-Path -Parent $program) + ';' + $env:PATH
        Write-Host "Found $Name"
    } else {
        Write-Host "Missing $Name ($Package)"
    }
    return $program
}

function Find-TestPython {
    $locations = @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
                   "$env:ProgramFiles\Python312\python.exe")
    foreach ($key in @('HKCU:', 'HKLM:')) {
        $reg = Get-Item "$key\Software\Python\PythonCore\3.12\InstallPath" -ErrorAction SilentlyContinue
        if ($reg) { $locations += $reg.GetValue('ExecutablePath') }
    }
    $launcher = Find-ProgramFile 'py.exe' @("$env:WINDIR\py.exe", "$env:LOCALAPPDATA\Programs\Python\Launcher\py.exe")
    if ($launcher) {
        try {
            $located = & $launcher -3.12 -I -c 'import sys;print(sys.executable)' 2>$null
            if ($LASTEXITCODE -eq 0) { $locations += $located }
        } catch { Write-Host 'Python launcher has no usable 3.12 runtime' }
    }
    $locations += @(Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue |
                    Where-Object { $_.Source -notmatch 'WindowsApps' } | ForEach-Object { $_.Source })
    foreach ($python in $locations) {
        if (!$python -or !(Test-Path -LiteralPath $python -PathType Leaf)) { continue }
        try {
            & $python -I -c 'import sys,venv;sys.exit(0 if sys.version_info[:2]==(3,12) and sys.maxsize>2**32 else 1)' *> $null
            if ($LASTEXITCODE -eq 0) { return $python }
        } catch { continue }
    }
}

function Invoke-TestGit {
    $output = & $git @args
    if ($LASTEXITCODE -ne 0) { throw "Git failed: $($args[0]) ($LASTEXITCODE). Check access to the private repository." }
    return $output
}

function Test-ProjectCheckout([string]$Folder) {
    if (!(Test-Path -LiteralPath (Join-Path $Folder '.git'))) { return $false }
    $origin = Invoke-TestGit -C $Folder remote get-url origin
    if ($origin -notmatch '^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)VorotilovRoman/Dataset_manager(\.git)?/?$') { return $false }
    if ((Invoke-TestGit -C $Folder branch --show-current) -cne $branch) { return $false }
    if (Invoke-TestGit -C $Folder status --porcelain) { return $false }
    return $true
}

function Sync-TestSource {
    $folders = @((Get-Location).Path)
    if ((Split-Path -Leaf $PSScriptRoot) -eq 'scripts') { $folders += Split-Path -Parent $PSScriptRoot }
    $privateCopy = Join-Path $env:LOCALAPPDATA 'IDM-TestSource'
    foreach ($folder in ($folders + @($privateCopy))) {
        if (Test-ProjectCheckout $folder) {
            $fetch = @('-C',$folder,'fetch','--no-tags')
            if ((Invoke-TestGit -C $folder rev-parse --is-shallow-repository) -eq 'true') { $fetch += '--unshallow' }
            Invoke-TestGit @fetch origin "refs/heads/$branch" | Out-Host
            $head = Invoke-TestGit -C $folder rev-parse FETCH_HEAD
            Invoke-TestGit -C $folder merge --ff-only $head | Out-Host
            if ((Invoke-TestGit -C $folder rev-parse HEAD) -cne $head) { throw 'Local commits differ from origin. No reset performed.' }
            return $folder
        }
    }
    if (Test-Path -LiteralPath $privateCopy) { throw "Preserved occupied or modified QA directory: $privateCopy" }
    Write-Host 'Creating separate QA checkout. Sign in to GitHub if prompted.'
    Invoke-TestGit clone --single-branch --branch $branch $url $privateCopy | Out-Host
    if (!(Test-ProjectCheckout $privateCopy)) { throw 'Unexpected checkout after clone' }
    return $privateCopy
}

function Show-WSLPrerequisite {
    # Diagnostic only. Hyper-V or a remote Linux engine can work without WSL.
    try {
        $feature = Get-CimInstance -ClassName Win32_OptionalFeature -Filter "Name='VirtualMachinePlatform'" -OperationTimeoutSec 5 -ErrorAction Stop
        if ($feature.InstallState -in @(2,3)) {
            Write-Warning 'VirtualMachinePlatform is disabled or absent. For Docker Desktop with WSL 2, run bash scripts/check_mvp.sh --enable-wsl-platform from Git Bash, then restart Windows.'
        }
    } catch { Write-Verbose 'Windows optional feature status unavailable.' }
}

function Start-IDMChecks {
    if ($env:OS -ne 'Windows_NT' -or ![Environment]::Is64BitOperatingSystem) { throw 'Use 64-bit Windows or the Python portable runner.' }
    if ($AutoVolume -and $Mode -ne 'Full') { throw 'AutoVolume requires Full' }
    if ($Mode -in @('Full','RetryDocker','ComposeS3') -and !$ConfirmDisposable) { throw 'Full requires -ConfirmDisposable on a disposable test PC/account.' }
    $git = Add-TestTool 'git.exe' @("$env:ProgramFiles\Git\cmd\git.exe",
        "${env:ProgramFiles(x86)}\Git\cmd\git.exe","$env:LOCALAPPDATA\Programs\Git\cmd\git.exe") 'Git.Git'
    $python = Find-TestPython
    if (!$python -and $InstallMissing) {
        $null = Add-TestTool 'python.exe' @() 'Python.Python.3.12' -IgnorePath
        $python = Find-TestPython
    }
    if ($python) { Write-Host 'Found Python 3.12 x64' } else { Write-Host 'Missing Python 3.12 x64' }
    $ready = $git -and $python
    if ($Mode -eq 'CleanupAll') {
        if (!$ready) { throw 'CleanupAll requires Python 3.12 and Git.' }
        & $python -E -s -B (Join-Path $PSScriptRoot 'cleanup_qa_history.py') --cleanup-all
        if ($LASTEXITCODE -ne 0) { throw 'QA history scan incomplete.' }
        return
    }
    if ($Mode -eq 'Cleanup') {
        if (!$ready -or !$PriorRun) { throw 'Cleanup requires Python 3.12, Git and an explicit completed run.' }
        & $python -E -s -B (Join-Path $PSScriptRoot 'qa_retention.py') --completed $PriorRun
        if ($LASTEXITCODE -ne 0) { throw 'QA workspace cleanup incomplete. See the status above.' }
        return
    }
    if ($Mode -eq 'Diagnose') {
        if (!$python) { throw 'Python 3.12 required' }
        & $python -E -s -B (Join-Path $PSScriptRoot 'qa_triage.py')
        if ($LASTEXITCODE -ne 0) { throw 'QA diagnosis incomplete' }
        return
    }
    if ($Mode -in @('RetryDocker','ComposeS3')) {
        if (!$ready -or ($Mode -eq 'RetryDocker' -and !$PriorRun)) { throw 'Retry requires Python 3.12, Git and an explicit previous run.' }
        $docker = Add-TestTool 'docker.exe' @("$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe",
            "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe") 'Docker.DockerDesktop'
        if (!$docker) { throw 'Docker CLI unavailable' }
        if ($Mode -eq 'ComposeS3') {
            & $python -E -s -B (Join-Path $PSScriptRoot 'recheck_s3.py') --confirm-disposable
            if ($LASTEXITCODE -ne 0) { throw 'Compose S3 failed or incomplete. See the report above.' }
            return
        }
        & $python -E -s -B (Join-Path $PSScriptRoot 'retry_docker_qa.py') --confirm-disposable --prior $PriorRun
        if ($LASTEXITCODE -ne 0) { throw 'Diagnostic retry failed or incomplete. See the status above.' }
        return
    }
    if ($Mode -ne 'Portable') {
        Show-WSLPrerequisite
        $docker = Add-TestTool 'docker.exe' @("$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe",
            "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe") 'Docker.DockerDesktop'
        $iscc = Add-TestTool 'ISCC.exe' @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
            "$env:ProgramFiles\Inno Setup 6\ISCC.exe","$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") 'JRSoftware.InnoSetup' '6.7.3'
        $ready = $ready -and $docker -and $iscc
    }
    if (!$ready) { throw 'Missing prerequisites. Use -InstallMissing or supply the tools above.' }
    if ($Mode -eq 'Check') { Write-Host 'Host tools found. No tests run.'; return }
    $root = Sync-TestSource
    Write-Host "QA source: $root"
    Push-Location -LiteralPath $root
    try {
        $env:PYTHONNOUSERSITE = '1'
        $env:PYTHONPATH = $null
        $env:PYTHONHOME = $null
        $params = @('scripts/test_pc.py')
        if ($Mode -eq 'Full') { $params += @('--full','--confirm-disposable','--reclaim-legacy-qa') }
        if ($AutoVolume) { $params += '--auto-volume' }
        & $python @params
        if ($LASTEXITCODE -ne 0) { throw "QA failed or incomplete (exit $LASTEXITCODE). See the first failing step above." }
    } finally { Pop-Location }
}

if ($MyInvocation.InvocationName -ne '.') { Start-IDMChecks }
