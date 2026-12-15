# External cleanup after Python and the dispatcher have exited.
# This file is copied into the installation root; no user data is removed.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$state = Join-Path $root 'state'
$active = Join-Path $root 'installation.json'
$marker = Join-Path $state 'uninstalled.json'
$versions = Join-Path $root 'versions'

function Assert-Ordinary([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Redirected path: refusing cleanup.'
    }
    return $item
}

function Assert-Tree([string]$Path) {
    $item = Assert-Ordinary $Path
    if (-not $item.PSIsContainer) { return }
    foreach ($child in Get-ChildItem -LiteralPath $Path -Force) {
        Assert-Tree $child.FullName
    }
}

function Remove-OwnedShortcuts {
    $shell = New-Object -ComObject WScript.Shell
    $programs = $shell.SpecialFolders.Item('Programs')
    $desktop = $shell.SpecialFolders.Item('Desktop')
    if (-not $programs -or -not $desktop) { throw 'Shell folders unavailable' }
    $entries = @(
        @{ Folder=$programs; Name='Image Dataset Manager - Web.lnk'; Target='start_web.cmd' },
        @{ Folder=$programs; Name='Image Dataset Manager - Desktop.lnk'; Target='start_desktop.cmd' },
        @{ Folder=$programs; Name='Image Dataset Manager - Both.lnk'; Target='start_both.cmd' },
        @{ Folder=$programs; Name='Image Dataset Manager - Stop.lnk'; Target='stop.cmd' },
        @{ Folder=$desktop; Name='Image Dataset Manager.lnk'; Target='start_both.cmd' }
    )
    foreach ($entry in $entries) {
        $link = Join-Path $entry.Folder $entry.Name
        if (-not (Test-Path -LiteralPath $link)) { continue }
        $item = Get-Item -LiteralPath $link -Force
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { continue }
        $existing = $shell.CreateShortcut($link)
        if ($existing.TargetPath -eq (Join-Path $root $entry.Target) -and
            $existing.Arguments -eq '' -and $existing.WorkingDirectory -eq $root) {
            Remove-Item -LiteralPath $link -Force
        }
    }
}

try {
    $null = Assert-Ordinary $root
    $null = Assert-Ordinary $state
    $runtime = Join-Path $state 'data\runtime'
    $null = Assert-Ordinary $runtime
    $cleanupLock = [IO.File]::Open((Join-Path $runtime 'uninstall-cleanup.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    if (Test-Path -LiteralPath $active) {
        $null = Assert-Ordinary $active
        $doc = Get-Content -LiteralPath $active -Raw -Encoding UTF8 | ConvertFrom-Json
        $anchor = $doc.launcher_version
        if ($anchor -cnotmatch '^(v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)|candidate-[a-f0-9]{12})$') {
            throw 'Invalid launcher identity'
        }
        $app = Join-Path $versions $anchor
        $null = Assert-Ordinary $versions
        $null = Assert-Ordinary $app
        $python = Join-Path $app '.venv\Scripts\python.exe'
        $dispatcher = Join-Path $app 'scripts\installed_dispatch.py'
        & $python $dispatcher deactivate
        if ($LASTEXITCODE -ne 0) { throw 'Backend or maintenance is busy; no code removed.' }
    }
    if (Test-Path -LiteralPath $active) { throw 'Installation still active.' }
    $null = Assert-Ordinary $marker
    $doc = Get-Content -LiteralPath $marker -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($doc.format -ne 1 -or $doc.state -ne 'state' -or
        $doc.commit -cnotmatch '^[a-f0-9]{40}$' -or
        $doc.launcher_version -cnotmatch '^(v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)|candidate-[a-f0-9]{12})$') {
        throw 'Invalid deactivation receipt'
    }
    if (Test-Path -LiteralPath $versions) {
        $null = Assert-Ordinary $versions
        foreach ($child in Get-ChildItem -LiteralPath $versions -Force) {
            if (-not $child.PSIsContainer -or $child.Name -cnotmatch '^(v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)|candidate-[a-f0-9]{12})$') {
                throw 'Unrecognized entry in versions; refusing cleanup'
            }
        }
        Assert-Tree $versions
        # Do not remove root, state, backups, Docker or remote providers.
        Set-Location -LiteralPath $root
        Remove-Item -LiteralPath $versions -Recurse -Force
    }
    Remove-OwnedShortcuts
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $hex = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($root.ToLowerInvariant()))).Replace('-', '').ToLowerInvariant()
    } finally { $sha.Dispose() }
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ImageDatasetManager-' + $hex.Substring(0,24)
    if (Test-Path -LiteralPath $key) {
        $value = Get-ItemProperty -LiteralPath $key -Name InstallLocation
        if ($value.InstallLocation -eq $root) { Remove-Item -LiteralPath $key -Force }
    }
    Write-Host '[UNINSTALL PASS] Application versions removed. State and backups preserved.'
    Write-Host "Retained state: $state"
    exit 0
} catch {
    Write-Error -Message ('[UNINSTALL FAILED] Close application windows and retry. State was not deleted. ' + $_.Exception.Message) -ErrorAction Continue
    exit 2
} finally {
    if ($null -ne $cleanupLock) { $cleanupLock.Dispose() }
}
