import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest
from chrome import BROWSERS, WINDOWS, Chrome, wait_for
from popup import Popup
from site_server import Site

if WINDOWS:
    import winreg

SERVER_DIR = Path(__file__).parent.parent.parent / "server"


def pytest_addoption(parser):
    parser.addoption("--package", required=True, metavar="FOLDER", help="the result of the container build")
    parser.addoption("--browser", choices=BROWSERS, default="chrome")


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
            if WINDOWS:  # where a virtual environment's python.exe starts another process
                subprocess.run(["taskkill", "/f", "/t", "/pid", str(self.process.pid)], capture_output=True)
            else:
                self.process.kill()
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
def chrome(request, server, site, installation):
    chrome = Chrome(
        request.config.getoption("--browser"),
        f"--host-resolver-rules=MAP localhost:8080 127.0.0.1:{server.port}, MAP *.test 127.0.0.1",
        f"--unsafely-treat-insecure-origin-as-secure={site.url('worker.test', '')}",  # for its service worker
        native_hosts=installation.native_hosts)
    yield chrome
    chrome.close()


class WindowsInstallation:
    """The product, installed by its own script from the archive, in a temporary home folder.

    The browser finds the application through the registry, which is shared with the user's
    own installation. Its values are put back at the end.
    """

    KEYS = [rf"Software\{browser}\NativeMessagingHosts\com.url_filter.app"
            for browser in (r"Google\Chrome", r"Microsoft\Edge")]
    native_hosts = None

    def __init__(self, package, home, browser):
        with zipfile.ZipFile(package / "url-filter-windows.zip") as archive:
            archive.extractall(home / "download")
        self.script = home / "download" / "url-filter" / "install.ps1"
        self.home = home
        self.target = home / "url-filter"
        self.executable = self.target / "application" / "url-filter.exe"

    def install(self, *args):
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(self.script), *args],
            env={**os.environ, "USERPROFILE": str(self.home)}, check=True, stdin=subprocess.DEVNULL)

    def uninstall(self):
        self.install("-Uninstall")

    def registered(self):
        """The registration for each browser, or None."""
        def value(key):
            try:
                return winreg.QueryValue(winreg.HKEY_CURRENT_USER, key)
            except FileNotFoundError:
                return None
        return [value(key) for key in self.KEYS]

    def register(self, values):
        for key, value, current in zip(self.KEYS, values, self.registered()):
            if value is not None:
                winreg.SetValue(winreg.HKEY_CURRENT_USER, key, winreg.REG_SZ, value)
            elif current is not None:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)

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


class LinuxInstallation:
    """The same on Linux, where each browser finds the application through its own file in the home folder."""

    FOLDERS = {"chrome": "google-chrome", "edge": "microsoft-edge"}

    def __init__(self, package, home, browser):
        with tarfile.open(package / "url-filter-linux.tar.gz") as archive:
            archive.extractall(home / "download", filter="data")
        self.script = home / "download" / "url-filter" / "install.sh"
        self.home = home
        self.target = home / ".local/share/url-filter"
        self.executable = self.target / "application" / "url-filter"
        folders = {name: home / ".config" / folder / "NativeMessagingHosts" for name, folder in self.FOLDERS.items()}
        self.native_hosts = folders[browser]
        self.manifests = [folder / "com.url_filter.app.json" for folder in folders.values()]

    def install(self, *args):
        subprocess.run(["sh", str(self.script), *args], env={**os.environ, "HOME": str(self.home)}, check=True)

    def uninstall(self):
        self.install("--uninstall")

    def registered(self):
        """The registration for each browser, or None."""
        return [manifest.read_text() if manifest.exists() else None for manifest in self.manifests]

    def register(self, values):
        for manifest, value in zip(self.manifests, values):
            if value is not None:
                manifest.write_text(value)
            else:
                manifest.unlink(missing_ok=True)

    def processes(self):
        found = []
        for link in Path("/proc").glob("[0-9]*/exe"):
            try:
                if link.readlink() == self.executable:
                    found.append(int(link.parent.name))
            except OSError:
                pass  # it has ended, or belongs to another user
        return found

    def kill(self):
        for pid in self.processes():
            os.kill(pid, signal.SIGKILL)


@pytest.fixture(scope="session")
def installation(request, tmp_path_factory):
    package = Path(request.config.getoption("--package")).resolve()
    installation = (WindowsInstallation if WINDOWS else LinuxInstallation)(
        package, tmp_path_factory.mktemp("home"), request.config.getoption("--browser"))
    before = installation.registered()
    try:
        installation.install()
        yield installation
    finally:
        installation.register(before)


@pytest.fixture
def extension_id(chrome, installation):
    return chrome.load_extension(installation.target / "extension")


@pytest.fixture
def popup(chrome, extension_id):
    return Popup(chrome, extension_id)


@pytest.fixture
def logged_in(popup):
    popup.login("student", "student-demo")
    popup.expect("account", "")
    return popup
