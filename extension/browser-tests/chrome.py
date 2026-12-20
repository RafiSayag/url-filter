"""Runs Chrome on Windows with a temporary profile, and controls it.

Talks the DevTools protocol over a pipe, the only way that still allows loading an
extension from a folder into an ordinary Chrome.
"""
import json
import msvcrt
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

CHROME = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe"


def wait_for(condition, what, timeout=15):
    """The first true result of the condition."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = condition()
        if result:
            return result
        time.sleep(0.1)
    raise TimeoutError(f"waited {timeout} s for: {what}")


class Page:
    def __init__(self, chrome, target):
        self.chrome, self.target = chrome, target
        self.session = chrome.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]

    def eval(self, code):
        reply = self.chrome.call("Runtime.evaluate", {"expression": code, "awaitPromise": True, "returnByValue": True},
                                 self.session)
        if "exceptionDetails" in reply:
            raise RuntimeError(reply["exceptionDetails"])
        return reply["result"].get("value")

    def value(self, code):
        """Like eval(), but None while the page is being replaced by another."""
        try:
            return self.eval(code)
        except RuntimeError:
            return None

    def go(self, url):
        """Like typing an address. Does not wait for the page."""
        self.chrome.call("Page.navigate", {"url": url, "transitionType": "typed"}, self.session)

    def wait_until(self, code, what=None, timeout=15):
        try:
            return wait_for(lambda: self.value(code), what or code, timeout)
        except TimeoutError as error:
            state = self.value("[location.href, document.title, window.ok, window.failed]")
            raise TimeoutError(f"{error}; the page is {state}") from None

    def wait_for_title(self, title):
        self.wait_until(f"document.title === {json.dumps(title)} && document.readyState === 'complete'",
                        f"title '{title}'")

    def close(self):
        self.chrome.call("Target.closeTarget", {"targetId": self.target})


class Chrome:
    def __init__(self, *args):
        self.work = Path(tempfile.mkdtemp(prefix="url-filter-chrome-"))
        child_in, self._write = os.pipe()
        self._read, child_out = os.pipe()
        handles = [msvcrt.get_osfhandle(child_in), msvcrt.get_osfhandle(child_out)]
        for handle in handles:
            os.set_handle_inheritable(handle, True)
        self.process = subprocess.Popen(
            [str(CHROME), "--headless=new", f"--user-data-dir={self.work / 'profile'}", "--no-first-run",
             "--no-default-browser-check", "--remote-debugging-pipe",
             f"--remote-debugging-io-pipes={handles[0]},{handles[1]}", "--enable-unsafe-extension-debugging",
             *args, "about:blank"],
            startupinfo=subprocess.STARTUPINFO(lpAttributeList={"handle_list": handles}), close_fds=True)
        os.close(child_in)
        os.close(child_out)
        self._buffer, self._id = b"", 0

    def call(self, method, params=None, session=None):
        self._id += 1
        message = {"id": self._id, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        os.write(self._write, json.dumps(message).encode() + b"\0")
        while True:
            while b"\0" not in self._buffer:
                data = os.read(self._read, 65536)
                if not data:
                    raise RuntimeError("Chrome closed the connection")
                self._buffer += data
            raw, self._buffer = self._buffer.split(b"\0", 1)
            reply = json.loads(raw)
            if reply.get("id") == self._id:
                if "error" in reply:
                    raise RuntimeError(f"{method}: {reply['error']}")
                return reply["result"]

    def load_extension(self, path):
        """Returns the extension's ID."""
        return self.call("Extensions.loadUnpacked", {"path": str(path)})["id"]

    def open(self, url, background=False):
        """In a new tab. In the background, the current tab stays the active one."""
        page = Page(self, self.call("Target.createTarget", {"url": url, "background": background})["targetId"])
        page.wait_until("document.readyState === 'complete' && location.href !== 'about:blank'", f"{url} to load")
        return page

    def restart_background(self, extension_id):
        """Stops the extension's background. The next event starts it again, often at once."""
        old = self.background(extension_id)
        self.call("Target.closeTarget", {"targetId": old})
        wait_for(lambda: self.background(extension_id) != old, "the background to stop")

    def background(self, extension_id):
        """The DevTools target of the extension's background. None while it is stopped."""
        return next((t["targetId"] for t in self.call("Target.getTargets")["targetInfos"]
                     if t["type"] == "service_worker" and extension_id in t["url"]), None)

    def close(self):
        try:
            self.call("Browser.close")
            self.process.wait(10)
        except Exception:
            self.process.kill()
            self.process.wait()
        shutil.rmtree(self.work, ignore_errors=True)
