# Tells Chrome and Edge, for the current user, that the filtering application is in this folder:
#
#     powershell -ExecutionPolicy Bypass -File install.ps1
#
# With -Uninstall, undoes it. Copies nothing, and needs no administrator rights.
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'

# For both browsers, also if one is not installed: it may be later
$keys = 'Google\Chrome', 'Microsoft\Edge' |
    ForEach-Object { "HKCU:\Software\$_\NativeMessagingHosts\com.url_filter.app" }

if ($Uninstall) {
    foreach ($key in $keys) { if (Test-Path $key) { Remove-Item $key } }
    Write-Host 'Uninstalled. Remove the extension in chrome://extensions or edge://extensions, then delete this folder.'
    exit 0
}

foreach ($key in $keys) {
    New-Item -Force $key | Out-Null
    Set-Item $key (Join-Path $PSScriptRoot 'com.url_filter.app.json')
}

Write-Host 'Installed. Keep this folder where it is.'
Write-Host 'In chrome://extensions or edge://extensions, turn on Developer mode, choose "Load unpacked" and select:'
Write-Host "    $(Join-Path $PSScriptRoot 'extension')"
Write-Host 'If the extension is already loaded from there, press its reload button instead.'
