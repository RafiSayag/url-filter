# Installs the URL filter for the current user, or updates it:
#
#     powershell -ExecutionPolicy Bypass -File install.ps1
#
# With -Uninstall, removes it. Needs no administrator rights.
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'

$target = Join-Path $env:USERPROFILE 'url-filter'
# Where Chrome and Edge look for the application
$keys = 'Google\Chrome', 'Microsoft\Edge' |
    ForEach-Object { "HKCU:\Software\$_\NativeMessagingHosts\com.url_filter.app" }

# Removes only what this script installs. A running application cannot be replaced.
try {
    foreach ($folder in 'application', 'extension') {
        $path = Join-Path $target $folder
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force }
    }
} catch {
    Write-Host "Cannot replace the files in $target. Log out in the extension or close the browser, then try again."
    Write-Host $_
    exit 1
}

if ($Uninstall) {
    foreach ($key in $keys) { if (Test-Path $key) { Remove-Item $key } }
    Write-Host 'Uninstalled. Remove the extension in chrome://extensions or edge://extensions.'
    exit 0
}

$application = Join-Path $target 'application'
New-Item -ItemType Directory -Force $application | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'url-filter.exe') $application
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'com.url_filter.app.json') $application
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'extension') (Join-Path $target 'extension') -Recurse

# For both browsers, also if one is not installed: it may be later
foreach ($key in $keys) {
    New-Item -Force $key | Out-Null
    Set-Item $key (Join-Path $application 'com.url_filter.app.json')
}

Write-Host "Installed in $target"
Write-Host 'In chrome://extensions or edge://extensions, turn on Developer mode, choose "Load unpacked" and select:'
Write-Host "    $(Join-Path $target 'extension')"
Write-Host 'If the extension is already loaded from there, press its reload button instead.'
