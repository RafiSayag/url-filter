import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from chrome import Chrome, wait_for

SERVER_DIR = Path(__file__).parent.parent.parent / "server"
PORT = 8080


def pytest_addoption(parser):
    parser.addoption("--extension", required=True, metavar="FOLDER", help="the built extension")


def port_is_open():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


class WebServer:
    """The real web server, with its own copy of the demo users."""

    def __init__(self, folder):
        self.users_file = folder / "users.json"
        shutil.copy(SERVER_DIR / "users.json", self.users_file)
        self.process = None

    def start(self, token_seconds=3600):
        assert not port_is_open(), f"port {PORT} is in use; stop the web server that is running"
        self.process = subprocess.Popen(
            [sys.executable, "-B", str(SERVER_DIR / "web_server.py"), "--users", str(self.users_file),
             "--token-seconds", str(token_seconds)],
            env={**os.environ, "URL_FILTER_SECRET": "browser-tests-" + "x" * 32},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_for(port_is_open, "the web server to start")

    def stop(self):
        if self.process:
            # On Windows, a virtual environment's python.exe starts another process
            subprocess.run(["taskkill", "/f", "/t", "/pid", str(self.process.pid)], capture_output=True)
            self.process.wait()
            self.process = None

    def change_users(self, change):
        data = json.loads(self.users_file.read_text())
        change(data)
        self.users_file.write_text(json.dumps(data))


@pytest.fixture
def server(tmp_path):
    server = WebServer(tmp_path)
    server.start()
    yield server
    server.stop()


@pytest.fixture
def chrome():
    chrome = Chrome()
    yield chrome
    chrome.close()


@pytest.fixture
def extension_id(chrome, request):
    return chrome.load_extension(request.config.getoption("--extension"))
