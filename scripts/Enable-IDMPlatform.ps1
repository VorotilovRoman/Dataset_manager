#requires -Version 5.1
# Explicit repair only. Never elevate the test runner or reboot the PC.
[CmdletBinding()]
param([switch]$ConfirmEnable)
$ErrorActionPreference = 'Stop'
if (!$ConfirmEnable) { throw 'Explicit -ConfirmEnable required.' }
if ($env:OS -ne 'Windows_NT') { throw 'Windows required.' }
$command = @'
$ErrorActionPreference = 'Stop'
try {
    $feature = Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform
    if ($feature.State -notin @('Enabled','EnablePending')) {
        Enable-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform -All -NoRestart | Out-Host
    }
    $after = Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform
    if ($after.State -notin @('Enabled','EnablePending')) { throw "Feature state: $($after.State)" }
    exit 0
} catch {
    Write-Host $_
    Read-Host 'Press Enter to close'
    exit 1
}
'@
$exe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
$child = Start-Process -FilePath $exe -Verb RunAs -Wait -PassThru -ArgumentList @('-NoProfile','-EncodedCommand',$encoded)
if ($child.ExitCode -ne 0) { throw 'Could not confirm VirtualMachinePlatform. Do not start QA yet.' }
Write-Host 'VirtualMachinePlatform enabled or pending. Save work and restart Windows before starting Docker Desktop.'
