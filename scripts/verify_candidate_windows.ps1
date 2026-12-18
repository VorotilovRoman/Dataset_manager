# Read-only identity / optional offline preflight. Windows PowerShell 5.1.
# Copy this trusted script separately from the candidate and record the expected
# manifest hash independently. No installation or network changes are performed.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Candidate,
    [Parameter(Mandatory = $true)][ValidatePattern('^[a-f0-9]{40}$')][string]$Commit,
    [Parameter(Mandatory = $true)][ValidatePattern('^[a-f0-9]{64}$')][string]$ManifestSha256,
    [switch]$RequireCleanOffline
)
$ErrorActionPreference = 'Stop'
function Assert-Ordinary([string]$Path, [bool]$Directory) {
    $item = Get-Item -LiteralPath $Path -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        ($item.PSIsContainer -ne $Directory)) {
        throw 'Expected ordinary candidate directory or file'
    }
}
function Assert-Hash([string]$Path, [string]$Expected) {
    Assert-Ordinary $Path $false
    if ($Expected -cnotmatch '^[a-f0-9]{64}$' -or
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Expected) {
        throw 'Candidate digest mismatch'
    }
}
try {
    if ($Commit -cnotmatch '^[a-f0-9]{40}$' -or $ManifestSha256 -cnotmatch '^[a-f0-9]{64}$') {
        throw 'Expected lowercase full source and manifest SHA'
    }
    Assert-Ordinary $Candidate $true
    $version = 'candidate-' + $Commit.Substring(0, 12)
    $archive = "Dataset_manager-$version.zip"
    $setup = "DatasetManager-$version-Setup.exe"
    $names = @($archive, $setup, 'license-inventory.json', "$archive.sha256", "$setup.sha256")
    $manifestName = 'candidate-manifest.json'
    $entries = @(Get-ChildItem -LiteralPath $Candidate -Force | ForEach-Object { $_.Name })
    if ($entries.Count -ne 6) { throw 'Unexpected candidate file set' }
    foreach ($name in ($names + $manifestName)) {
        if ($entries -cnotcontains $name) { throw 'Unexpected candidate file set' }
    }
    $manifestPath = Join-Path $Candidate $manifestName
    Assert-Hash $manifestPath $ManifestSha256
    if ((Get-Item -LiteralPath $manifestPath).Length -gt 16777216) { throw 'Oversize manifest' }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $fields = @('format', 'commit', 'version', 'previous_commit', 'previous_zip_sha256', 'artifacts',
        'runtime_archive_sha256', 'iscc_sha256', 'bundle_manifest_sha256', 'local_evidence',
        'passed_steps', 'node_policy', 'full_windows_acceptance', 'license_review', 'publication_authorized')
    $manifestFields = @($manifest.PSObject.Properties | ForEach-Object { $_.Name })
    if ($manifestFields.Count -ne $fields.Count) { throw 'Unexpected manifest fields' }
    foreach ($field in $fields) {
        if ($manifestFields -cnotcontains $field) { throw 'Unexpected manifest fields' }
    }
    if ($manifest.previous_commit -isnot [string] -or $manifest.previous_commit -cnotmatch '^[a-f0-9]{40}$' -or
        $manifest.previous_commit -ceq $Commit -or
        @('exact', 'allow-newer-same-major') -cnotcontains $manifest.node_policy) {
        throw 'Unexpected candidate build identity'
    }
    foreach ($field in @('previous_zip_sha256', 'runtime_archive_sha256', 'iscc_sha256', 'bundle_manifest_sha256')) {
        $value = $manifest.PSObject.Properties[$field].Value
        if ($value -isnot [string] -or $value -cnotmatch '^[a-f0-9]{64}$') {
            throw 'Unexpected candidate build digest'
        }
    }
    if (($manifest.format -isnot [int] -and $manifest.format -isnot [long]) -or
        ($manifest.passed_steps -isnot [int] -and $manifest.passed_steps -isnot [long]) -or
        $manifest.format -ne 1 -or $manifest.commit -cne $Commit -or $manifest.version -cne $version -or
        $manifest.local_evidence -cne 'PASS' -or $manifest.passed_steps -ne 35 -or
        $manifest.full_windows_acceptance -cne 'NOT_RUN' -or $manifest.license_review -cne 'NOT_REVIEWED' -or
        $manifest.publication_authorized -isnot [bool] -or $manifest.publication_authorized) {
        throw 'Unexpected candidate identity or scope'
    }
    $props = @($manifest.artifacts.PSObject.Properties)
    if ($props.Count -ne 5) { throw 'Unexpected artifact inventory' }
    foreach ($name in $names) {
        $property = @($props | Where-Object { $_.Name -ceq $name })
        if ($property.Count -ne 1 -or $property[0].Value -isnot [string]) { throw 'Missing artifact digest' }
        Assert-Hash (Join-Path $Candidate $name) $property[0].Value
    }
    foreach ($name in @($archive, $setup)) {
        $expected = $manifest.artifacts.PSObject.Properties[$name].Value + '  ' + $name
        $sidecar = (Get-Content -LiteralPath (Join-Path $Candidate "$name.sha256") -Raw -Encoding ASCII).Trim()
        if ($sidecar -cne $expected) { throw 'Candidate sidecar mismatch' }
    }
    $preflight = 'NOT_RUN'
    $build = $null
    if ($RequireCleanOffline) {
        $os = Get-CimInstance -ClassName Win32_OperatingSystem
        if (-not [Environment]::Is64BitProcess -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -or
            $os.ProductType -ne 1 -or [int]$os.BuildNumber -lt 10240 -or
            [version]$os.Version -lt [version]'10.0') {
            throw 'Expected x64 Windows 10/11 client and 64-bit PowerShell'
        }
        $build = $os.BuildNumber
        $tools = @(Get-Command -Name python.exe,py.exe,node.exe,npm.cmd,git.exe -ErrorAction SilentlyContinue)
        if ($tools.Count -gt 0) { throw 'Build tool or Windows execution alias present on PATH' }
        $up = @(Get-NetAdapter -IncludeHidden | Where-Object { $_.Status -eq 'Up' })
        if ($up.Count -gt 0) { throw 'Active network adapter detected; use isolated disposable VM' }
        $preflight = 'OBSERVED_PASS'
    }
    [ordered]@{
        status = 'CANDIDATE_IDENTITY_PASS'
        commit = $Commit
        manifest_sha256 = $ManifestSha256
        clean_offline_preflight = $preflight
        windows_build = $build
        full_windows_acceptance = 'NOT_RUN'
        publication_authorized = $false
    } | ConvertTo-Json
} catch {
    Write-Error -Message ('[CANDIDATE FAIL] ' + $_.Exception.Message) -ErrorAction Continue
    exit 1
}
exit 0
