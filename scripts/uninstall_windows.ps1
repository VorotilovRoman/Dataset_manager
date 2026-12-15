# External cleanup after Python and the dispatcher have exited.
# This file is copied into the installation root; no user data is removed.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$state = Join-Path $root 'state'
$active = Join-Path $root 'installation.json'
$legacyMarker = Join-Path $state 'uninstalled.json'
$externalMarker = Join-Path $root 'uninstalled.json'
$versions = Join-Path $root 'versions'

function Assert-Ordinary([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Redirected path: refusing cleanup.'
    }
    return $item
}

function Read-Receipt([string]$Path) {
    $null = Assert-Ordinary $Path
    return (Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json)
}

function Resolve-State($Doc) {
    if ($Doc.format -eq 1 -and $Doc.state -ceq 'state') {
        $candidate = Join-Path $root 'state'
    } elseif ($Doc.format -eq 2 -and $Doc.state_id -cmatch '^[a-f0-9]{32}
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
    if (Test-Path -LiteralPath $active) {
        $initial = Read-Receipt $active
    } elseif (Test-Path -LiteralPath $externalMarker) {
        $initial = Read-Receipt $externalMarker
    } else {
        $initial = Read-Receipt $legacyMarker
    }
    $state = Resolve-State $initial
    $marker = if ($initial.format -eq 2) { $externalMarker } else { $legacyMarker }
    $runtime = Join-Path $state 'data\runtime'
    $null = Assert-Ordinary $runtime
    $lockPath = Join-Path $runtime 'uninstall-cleanup.lock'
    if (Test-Path -LiteralPath $lockPath) { $null = Assert-Ordinary $lockPath }
    $cleanupLock = [IO.File]::Open($lockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    if (Test-Path -LiteralPath $active) {
        $doc = Read-Receipt $active
        if ((Resolve-State $doc) -ne $state -or $doc.format -ne $initial.format) {
            throw 'Installation state changed during lock acquisition'
        }
        $anchor = $doc.launcher_version
        if ($anchor -cnotmatch '^(v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)|candidate-[a-f0-9]{12})$') {
            throw 'Invalid launcher identity'
        }
        $app = Join-Path $versions $anchor
        $null = Assert-Ordinary $versions
        $null = Assert-Ordinary $app
        $python = Join-Path $app '.venv\Scripts\python.exe'
        $dispatcher = Join-Path $app 'scripts\installed_dispatch.py'
        $null = Assert-Ordinary (Join-Path $app '.venv')
        $null = Assert-Ordinary (Join-Path $app '.venv\Scripts')
        $null = Assert-Ordinary (Join-Path $app 'scripts')
        $null = Assert-Ordinary $python
        $null = Assert-Ordinary $dispatcher
        & $python $dispatcher deactivate
        if ($LASTEXITCODE -ne 0) { throw 'Backend or maintenance is busy; no code removed.' }
    }
    if (Test-Path -LiteralPath $active) { throw 'Installation still active.' }
    $doc = Read-Receipt $marker
    if ((Resolve-State $doc) -ne $state -or $doc.format -ne $initial.format -or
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
    $base = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
    if (Test-Path -LiteralPath $base) {
        foreach ($key in Get-ChildItem -LiteralPath $base) {
            if ($key.PSChildName -cnotmatch '^ImageDatasetManager-[a-f0-9]{24}$') { continue }
            $value = Get-ItemProperty -LiteralPath $key.PSPath
            if ($value.InstallLocation -eq $root -and
                $value.DisplayName -eq 'Image Dataset Manager' -and
                $value.UninstallString -like '*uninstall.cmd""') {
                Remove-Item -LiteralPath $key.PSPath -Force
            }
        }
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
 -and
              $Doc.state -match '^[A-Za-z]:\\') {
        $candidate = [IO.Path]::GetFullPath([string]$Doc.state)
        $code = [IO.Path]::GetFullPath($root).TrimEnd('\')
        $data = $candidate.TrimEnd('\')
        if ($candidate -ne $Doc.state -or $data -eq $code -or
            $data.StartsWith($code + '\', [StringComparison]::OrdinalIgnoreCase) -or
            $code.StartsWith($data + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Overlapping or noncanonical data directory'
        }
        $owner = Read-Receipt (Join-Path $candidate 'installation-owner.json')
        if ($owner.format -ne 1 -or $owner.state_id -cne $Doc.state_id -or $owner.code_root -ne $root) {
            throw 'Separate data directory owner mismatch'
        }
    } else { throw 'Invalid installation state format' }
    $item = Assert-Ordinary $candidate
    if (-not $item.PSIsContainer) { throw 'Invalid data directory' }
    while ($null -ne $item.Parent) {
        $item = Assert-Ordinary $item.Parent.FullName
    }
    return $candidate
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
    $lockPath = Join-Path $runtime 'uninstall-cleanup.lock'
    if (Test-Path -LiteralPath $lockPath) { $null = Assert-Ordinary $lockPath }
    $cleanupLock = [IO.File]::Open($lockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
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
        $null = Assert-Ordinary (Join-Path $app '.venv')
        $null = Assert-Ordinary (Join-Path $app '.venv\Scripts')
        $null = Assert-Ordinary (Join-Path $app 'scripts')
        $null = Assert-Ordinary $python
        $null = Assert-Ordinary $dispatcher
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
    $base = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
    if (Test-Path -LiteralPath $base) {
        foreach ($key in Get-ChildItem -LiteralPath $base) {
            if ($key.PSChildName -cnotmatch '^ImageDatasetManager-[a-f0-9]{24}$') { continue }
            $value = Get-ItemProperty -LiteralPath $key.PSPath
            if ($value.InstallLocation -eq $root -and
                $value.DisplayName -eq 'Image Dataset Manager' -and
                $value.UninstallString -like '*uninstall.cmd""') {
                Remove-Item -LiteralPath $key.PSPath -Force
            }
        }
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
