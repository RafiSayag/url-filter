import json
import os
import shutil
import socket
import subprocess
import sys
import winreg
import zipfile
from pathlib import Path

import pytest
from chrome import Chrome, wait_for
from popup import Popup
from site_server import Site

SERVER_DIR = Path(__file__).parent.parent.parent / "server"


def pytest_addoption(parser):
    parser.addoption("--package", required=True, metavar="FOLDER", help="the result of the container build")


class WebServer:
    """The real web server, with its own copy of the demo users.

    Uses a free port, so that the user's own server can keep running. The extension still
    asks for localhost:8080, which the test Chrome sends to this port.
    """

    def __init__(self, folder):
        self.users_file = folder / "users.json"
        shutil.copy(SERVER_DIR / "users.json", self.users_file)
        self.process = None
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]

    def is_up(self):
        with socket.socket() as s:
            s.settimeout(0.5)
            return s.connect_ex(("127.0.0.1", self.port)) == 0

    def start(self, token_seconds=3600):
        self.process = subprocess.Popen(
            [sys.executable, "-B", "-c", f"import web_server; web_server.PORT = {self.port}; web_server.main()",
             "--users", str(self.users_file), "--token-seconds", str(token_seconds)],
            env={**os.environ, "PYTHONPATH": str(SERVER_DIR), "URL_FILTER_SECRET": "browser-tests-" + "x" * 32},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_for(self.is_up, "the web server to start")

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

    def set_policy(self, **lists):
        """Gives the user 'student' a policy of their own."""
        def change(data):
            student = data["users"]["student"]
            student.pop("role", None)
            student["policy"] = {"version": 1, **lists}
        self.change_users(change)


@pytest.fixture
def server(tmp_path):
    server = WebServer(tmp_path)
    server.start()
    yield server
    server.stop()


@pytest.fixture
def site():
    site = Site()
    yield site
    site.close()


@pytest.fixture
def chrome(server, site):
    chrome = Chrome(
        f"--host-resolver-rules=MAP localhost:8080 127.0.0.1:{server.port}, MAP *.test 127.0.0.1",
        f"--unsafely-treat-insecure-origin-as-secure={site.url('worker.test', '')}")  # for its service worker
    yield chrome
    chrome.close()


class Installation:
    """The product, installed by its own script in a temporary home folder.

    Chrome finds the application through the registry, which is shared with the user's
    own installation. Its value is put back at the end.
    """

    KEY = r"Software\Google\Chrome\NativeMessagingHosts\com.url_filter.app"

    def __init__(self, package, home):
        with zipfile.ZipFile(Path(package) / "url-filter-windows.zip") as archive:
            archive.extractall(home / "download")
        self.script = home / "download" / "url-filter" / "install.ps1"
        self.home = home
        self.extension = home / "url-filter" / "extension"
        self.executable = home / "url-filter" / "application" / "url-filter.exe"

    def run_script(self, *args):
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(self.script), *args],
            env={**os.environ, "USERPROFILE": str(self.home)}, check=True, stdin=subprocess.DEVNULL)

    def registered(self):
        try:
            return winreg.QueryValue(winreg.HKEY_CURRENT_USER, self.KEY)
        except FileNotFoundError:
            return None

    def register(self, value):
        if value is not None:
            winreg.SetValue(winreg.HKEY_CURRENT_USER, self.KEY, winreg.REG_SZ, value)
        elif self.registered() is not None:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, self.KEY)

    def processes(self):
        """The process IDs of this installation's application, and of no other."""
        output = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-Process url-filter -ErrorAction SilentlyContinue | Where-Object Path -eq $env:EXE | ForEach-Object Id"],
            env={**os.environ, "EXE": str(self.executable)}, capture_output=True, text=True).stdout
        return [int(line) for line in output.split()]

    def kill(self):
        for pid in self.processes():
            subprocess.run(["taskkill", "/f", "/pid", str(pid)], capture_output=True)


@pytest.fixture(scope="session")
def installation(request, tmp_path_factory):
    installation = Installation(request.config.getoption("--package"), tmp_path_factory.mktemp("home"))
    before = installation.registered()
    try:
        installation.run_script()
        yield installation
    finally:
        installation.register(before)


@pytest.fixture
def extension_id(chrome, installation):
    return chrome.load_extension(installation.extension)


@pytest.fixture
def popup(chrome, extension_id):
    return Popup(chrome, extension_id)


@pytest.fixture
def logged_in(popup):
    popup.login("student", "student-demo")
    popup.expect("account", "")
    return popup
