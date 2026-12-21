# Starts the demo web server. The first time, it installs the packages that the server needs
# in the folder .venv here. Options are passed on to the server, such as --port 8081.
# Works in Windows PowerShell 5.1 and in PowerShell 7.
Set-Location -LiteralPath $PSScriptRoot

function Stop-WithError([string] $message) {
    Write-Host $message -ForegroundColor Red
    exit 1
}

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.venv\ready'))) {
    # "python" can be a stand-in that only offers to install Python, so each one is tried
    $system = $null
    foreach ($candidate in @{ Exe = 'py'; Args = @('-3') }, @{ Exe = 'python'; Args = @() }) {
        if (-not (Get-Command $candidate.Exe -CommandType Application -ErrorAction SilentlyContinue)) { continue }
        $arguments = $candidate.Args
        & $candidate.Exe @arguments -c 'import sys; sys.exit(sys.version_info < (3, 10))' *> $null
        if ($LASTEXITCODE -eq 0) { $system = $candidate; break }
    }
    if (-not $system) {
        Stop-WithError 'Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ and start this script again.'
    }

    Write-Host 'First start: installing the server''s packages in .venv. This takes a minute.'
    Remove-Item -LiteralPath (Join-Path $PSScriptRoot '.venv') -Recurse -Force -ErrorAction SilentlyContinue
    $arguments = $system.Args
    & $system.Exe @arguments -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        Remove-Item -LiteralPath (Join-Path $PSScriptRoot '.venv') -Recurse -Force -ErrorAction SilentlyContinue
        Stop-WithError 'Could not create .venv.'
    }
    & $python -m pip install --disable-pip-version-check -q -r server\requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Remove-Item -LiteralPath (Join-Path $PSScriptRoot '.venv') -Recurse -Force -ErrorAction SilentlyContinue
        Stop-WithError 'Could not install the packages. Check the internet connection and start again.'
    }
    New-Item -ItemType File (Join-Path $PSScriptRoot '.venv\ready') | Out-Null
}
& $python server\web_server.py @args
exit $LASTEXITCODE
