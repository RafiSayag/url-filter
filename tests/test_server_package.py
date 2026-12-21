"""The demo server's archive: the start script installs what the server needs, then starts it."""
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

WINDOWS = sys.platform == "win32"


@pytest.fixture
def folder(request, tmp_path):
    package = request.config.getoption("--server-package")
    if not package:
        pytest.skip("no --server-package given")
    target = tmp_path / "demo server"  # with a space, as in many users' folders
    shutil.copytree(package, target)
    return target


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def login(port):
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/login", method="POST", headers={"Content-Type": "application/json"},
        data=json.dumps({"username": "student", "password": "student-demo"}).encode())
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def start(folder, port, log):
    """Runs the start script as a user would, and returns its output once the server answers."""
    if WINDOWS:
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   str(folder / "start-server.ps1"), "--port", str(port)]
    else:
        command = ["sh", str(folder / "start-server.sh"), "--port", str(port)]
    with open(log, "w") as output:
        process = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + 300  # the first start downloads the packages
        while True:
            if process.poll() is not None:
                pytest.fail(f"the start script ended:\n{log.read_text()}")
            try:
                assert "token" in login(port)
                return log.read_text()
            except (urllib.error.URLError, ConnectionError):
                if time.monotonic() > deadline:
                    pytest.fail(f"the server did not answer:\n{log.read_text()}")
                time.sleep(1)
    finally:
        if WINDOWS:  # PowerShell, and a virtual environment's python.exe, start other processes
            subprocess.run(["taskkill", "/f", "/t", "/pid", str(process.pid)], capture_output=True)
        else:
            process.kill()
        process.wait()


def test_first_and_second_start(folder, tmp_path):
    assert "First start" in start(folder, free_port(), tmp_path / "first.log")
    assert (folder / ".venv" / "ready").exists()
    assert "First start" not in start(folder, free_port(), tmp_path / "second.log")
