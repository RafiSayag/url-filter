"""Test pages for the prototype. Every *.test name is served from this one server."""
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8123
IMG = '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><rect width="9" height="9"/></svg>'
HEAD = "<!doctype html><title>page</title><script>window.ok = {}</script>"
U = "http://{}:%d" % PORT


def img(host):
    return f"""<img src="{U.format(host)}/i.svg" onload="ok['{host}']=1">"""


PAGES = {
    "a.test": HEAD + img("cdn1.test") + img("ads.test") + img("ads.a.test")
    + f'<script src="{U.format("cdn2.test")}/s.js"></script>'
    + f'<iframe src="{U.format("frame.test")}/"></iframe>'
    + f"""<script>fetch("{U.format('api.test')}/j").then(() => ok["api.test"] = 1, () => 0)</script>"""
    + f'<form method="post" action="{U.format("post.test")}/"><input name="x" value="1"></form>',
    "loop.test": HEAD + f"""<script>document.write('<img src="{U.format("' + Math.random().toString(36).slice(2) + '.rnd.test")}/i.svg">')</script>""",
    "late.test": HEAD + f"""<script>setTimeout(() => {{ new Image().src = "{U.format('later.test')}/i.svg" }}, 6000)</script>""",
}
seen = []


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, body, kind):
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        host = self.headers.get("Host", "").split(":")[0]
        if self.path == "/seen":
            return self.reply(json.dumps(seen), "application/json")
        seen.append([self.command, host, self.path, time.time()])
        if self.path == "/i.svg":
            return self.reply(IMG, "image/svg+xml")
        if self.path == "/s.js":
            return self.reply(f"""ok["cdn2.test"]=1; document.body.insertAdjacentHTML("beforeend", `{img('cdn3.test')}`)""", "text/javascript")
        self.reply(PAGES.get(host, HEAD + host), "text/html")

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.do_GET()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
