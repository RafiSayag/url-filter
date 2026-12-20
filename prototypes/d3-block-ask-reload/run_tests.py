"""Runs the prototype in a separate, temporary Chrome profile (Windows Python).

Start site.py in WSL first. Arguments: "load" uses the wait-for-load reload rule,
"real" also compares both rules on public sites, "only-real" does just that,
"heavy" skips the lighter sites and "swap" reverses the order of the rules.
"""
import json
import msvcrt
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
HERE = Path(__file__).parent
SITE = "http://localhost:8123"


class Chrome:
    """Minimal DevTools client over --remote-debugging-pipe."""

    def __init__(self, work):
        child_in, self.w = os.pipe()
        self.r, child_out = os.pipe()
        handles = [msvcrt.get_osfhandle(child_in), msvcrt.get_osfhandle(child_out)]
        for h in handles:
            os.set_handle_inheritable(h, True)
        self.proc = subprocess.Popen(
            [CHROME, "--headless=new", f"--user-data-dir={work / 'profile'}", "--no-first-run",
             "--no-default-browser-check", "--remote-debugging-pipe",
             f"--remote-debugging-io-pipes={handles[0]},{handles[1]}",
             "--enable-unsafe-extension-debugging",
             "--host-resolver-rules=MAP *.test 127.0.0.1", "about:blank"],
            startupinfo=subprocess.STARTUPINFO(lpAttributeList={"handle_list": handles}), close_fds=False)
        os.close(child_in)
        os.close(child_out)
        self.buf, self.n = b"", 0

    def call(self, method, params=None, session=None):
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        os.write(self.w, json.dumps(msg).encode() + b"\0")
        while True:
            while b"\0" not in self.buf:
                data = os.read(self.r, 65536)
                if not data:
                    raise RuntimeError("Chrome closed the connection")
                self.buf += data
            raw, self.buf = self.buf.split(b"\0", 1)
            reply = json.loads(raw)
            if reply.get("id") == self.n:
                if "error" in reply:
                    raise RuntimeError(f"{method}: {reply['error']}")
                return reply["result"]

    def attach(self, target):
        return self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]

    def eval(self, session, code):
        r = self.call("Runtime.evaluate", {"expression": code, "awaitPromise": True, "returnByValue": True}, session)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")


results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("PASS" if ok else "FAIL", "-", name, f"({detail})" if detail != "" else "", flush=True)


def main():
    work = Path(tempfile.mkdtemp(prefix="d3-proto-"))
    shutil.copytree(HERE / "extension", work / "extension")
    c = Chrome(work)
    try:
        print(c.call("Browser.getVersion")["product"])
        ext = c.call("Extensions.loadUnpacked", {"path": str(work / "extension")})["id"]
        worker = None
        for _ in range(50):
            time.sleep(0.2)
            worker = next((t["targetId"] for t in c.call("Target.getTargets")["targetInfos"]
                           if t["type"] == "service_worker" and ext in t["url"]), None)
            if worker:
                break
        sw = c.attach(worker)
        time.sleep(1)

        mark = 0  # ignore requests that the site saw before the current step

        def policy(logged_in, mode, *domains):
            c.eval(sw, f"proto.setState({json.dumps({'loggedIn': logged_in, 'mode': mode, 'domains': domains})})")

        def visit(url, wait):
            t = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            s = c.attach(t)
            c.call("Page.enable", {}, s)
            start = time.time()
            c.call("Page.navigate", {"url": url}, s)
            time.sleep(wait)
            return t, s, start

        def page(s):
            return c.eval(s, "({url: location.href, title: document.title, h1: document.querySelector('h1')?.textContent, ok: Object.keys(window.ok ?? {}).sort()})")

        def tab(url_part):
            return c.eval(sw, "(() => { const t = [...proto.tabs.values()].filter(t => t.url.includes(%s)).pop();"
                              "return t && {reloads: t.reloads, needsReload: t.needsReload, allowed: [...t.allowed], denied: [...t.denied]} })()"
                          % json.dumps(url_part))

        def seen():
            return json.load(urllib.request.urlopen(SITE + "/seen"))[mark:]

        def compare():
            """Both reload rules, with a high limit to see what the sites really need."""
            print("\nsite,rule,visit,reloads,button,domains,seconds_to_last_reload,finished,addresses")
            c.eval(sw, "proto.config.maxReloads = 10")
            for url in ["https://github.com/", "https://stackoverflow.com/", "https://www.bbc.com/", "https://www.ynet.co.il/"]:
                host = url.split("/")[2]
                if "heavy" in sys.argv and host in ("github.com", "stackoverflow.com"):
                    continue
                for rule in (("load", "quiet") if "swap" in sys.argv else ("quiet", "load")):
                    c.eval(sw, f"proto.config.waitForLoad = {json.dumps(rule == 'load')}")
                    policy(True, "deny")
                    for n in ("first", "second"):
                        before = c.eval(sw, "proto.log.length")
                        tgt, s, start = visit("about:blank", 0)
                        if n == "first":
                            c.call("Network.clearBrowserCache", {}, s)
                            c.call("Network.clearBrowserCookies", {}, s)
                        c.call("Page.navigate", {"url": url}, s)
                        start, last, changed, done, now, urls = time.time(), 0, 0, False, None, []
                        while time.time() - start < 45 and not done:
                            time.sleep(0.2)
                            # The newest tab, whatever address it was redirected to
                            now = c.eval(sw, "(() => { const id = Math.max(...proto.tabs.keys()); const t = proto.tabs.get(id);"
                                             "return t && {url: t.url, reloads: t.reloads, needsReload: t.needsReload, done: Date.now() > t.deadline + 1000} })()")
                            if now and now["url"] not in urls:
                                urls.append(now["url"])
                            if now and now["reloads"] != last:
                                last, changed = now["reloads"], time.time() - start
                            # Finished: loaded, and past the time when automatic reloads are allowed
                            done = bool(now) and now["done"]
                        asked = c.eval(sw, "proto.log.length") - before
                        print(f"{host},{rule},{n},{now and now['reloads']},{now and now['needsReload']},{asked},{changed:.1f},{done},{' > '.join(u[:40] for u in urls)}", flush=True)
                        c.call("Target.closeTarget", {"targetId": tgt})

        if "only-real" in sys.argv:
            return compare()
        if "load" in sys.argv:
            c.eval(sw, "proto.config.waitForLoad = true")

        mark = len(seen())

        # Before login
        _, s, _ = visit("http://a.test:8123/", 1.5)
        check("before login, a page visit is blocked with the cause shown", page(s)["h1"] == "Please log in", page(s)["h1"])
        check("before login, nothing reached the site", not any(x[1] == "a.test" for x in seen()))
        own = c.eval(sw, f"fetch('{SITE}/ping').then(r => 'HTTP ' + r.status, e => String(e))")
        check("extension reaches the web server in WSL while all is blocked", own == "HTTP 200", own)
        _, s, _ = visit("http://localhost:8123/page", 1.5)
        check("a page visit to the web server is still blocked", page(s)["h1"] == "Please log in", page(s)["h1"])

        # Allow list
        policy(True, "allow", "a.test", "cdn1.test", "cdn2.test", "cdn3.test", "frame.test", "api.test", "post.test")
        _, s, _ = visit("http://a.test:8123/p?x=1&y=http://b.test/", 6)
        p, t = page(s), tab("a.test")
        check("an allowed page opens, with its full address", p["url"].endswith("/p?x=1&y=http://b.test/"), p["url"])
        want = ["ads.a.test", "api.test", "cdn1.test", "cdn2.test", "cdn3.test"]
        check("allowed content appears after reloading", p["ok"] == want, p["ok"])
        check("embedded frame loads", any(x[1] == "frame.test" for x in seen()))
        check("unlisted domain stays blocked", "ads.test" in t["denied"] and not any(x[1] == "ads.test" for x in seen()))
        print("     reloads used:", t["reloads"])
        _, s, _ = visit("http://a.test:8123/", 2)
        check("second visit needs no reload", tab("a.test")["reloads"] == 0 and page(s)["ok"] == want, tab("a.test")["reloads"])
        _, s, _ = visit("http://other.test:8123/", 1.5)
        check("an unlisted page shows the blocked page", page(s)["h1"] == "Blocked by policy", page(s)["h1"])
        _, s, _ = visit("http://a.test:8123/#part", 1.5)
        check("the #fragment survives when already approved", page(s)["url"].endswith("#part"), page(s)["url"])

        # Form to an unchecked domain
        _, s, _ = visit("http://a.test:8123/", 1.5)
        c.eval(s, "document.querySelector('form').submit()")
        time.sleep(2)
        methods = [x[0] for x in seen() if x[1] == "post.test"]
        print("     form to an unchecked domain arrived as:", methods)

        # Deny list: approving a domain must not approve its subdomains
        policy(True, "deny", "ads.test", "ads.a.test")
        mark += len(seen())
        _, s, _ = visit("http://a.test:8123/#frag", 6)
        t = tab("a.test")
        check("deny list: subdomain is checked separately", "ads.a.test" in t["denied"] and not any(x[1] == "ads.a.test" for x in seen()), t["denied"])
        check("the #fragment survives the checking page", page(s)["url"].endswith("#frag"), page(s)["url"])
        _, s, _ = visit("http://loop.test:8123/", 9)
        t = tab("loop.test")
        check("endless new domains stop at the reload limit", t["reloads"] == 3 and t["needsReload"], t["reloads"])
        _, s, _ = visit("http://late.test:8123/", 8.5)
        t = tab("late.test")
        check("a late new domain asks instead of reloading", t["reloads"] == 0 and t["needsReload"], t)

        # Logout
        policy(False, "allow")
        _, s, _ = visit("http://a.test:8123/", 1.5)
        check("after logout everything is blocked again", page(s)["h1"] == "Please log in", page(s)["h1"])

        if "real" in sys.argv:
            compare()
        print(f"\n{sum(results)} of {len(results)} checks passed")
    finally:
        try:
            c.call("Browser.close")
        except Exception:
            pass
        try:
            c.proc.wait(10)
        except subprocess.TimeoutExpired:
            c.proc.kill()
        shutil.rmtree(work, ignore_errors=True)


main()
