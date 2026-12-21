#!/bin/sh
# Starts the demo web server. The first time, it installs the packages that the server needs
# in the folder .venv here. Options are passed on to the server, such as --port 8081.
cd "$(dirname "$0")" || exit 1

fail() {
    echo "$1" >&2
    exit 1
}

if [ ! -f .venv/ready ]; then
    command -v python3 >/dev/null || fail "Python 3.10 or newer is needed. Install python3 with your system's package manager."
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || fail "Python 3.10 or newer is needed."
    echo "First start: installing the server's packages in .venv. This takes a minute."
    rm -rf .venv
    if ! python3 -m venv .venv; then
        rm -rf .venv
        fail "Could not create .venv. On Debian or Ubuntu, install python3-venv first: sudo apt install python3-venv"
    fi
    if ! .venv/bin/python -m pip install --disable-pip-version-check -q -r server/requirements.txt; then
        rm -rf .venv
        fail "Could not install the packages. Check the internet connection and start again."
    fi
    touch .venv/ready
fi
exec .venv/bin/python server/web_server.py "$@"
