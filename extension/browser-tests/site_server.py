"""Web sites for the tests. One server answers for every name that ends with .test.

/page loads what its query says: img, fetch, frame and ws name hosts to load from; late
does so after 8 seconds; loop loads from a new subdomain of the host every time; go
navigates to a host by script. The page records what worked in window.ok and window.failed.
"""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

IMAGE = '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><rect width="9" height="9"/></svg>'
PAGE = """<!doctype html><title>page</title><h1>page</h1>
<form method="post" action="/page?img=form-img.test"><input name="x" value="1"></form>
<script>
window.ok = [];
window.failed = [];
const query = new URLSearchParams(location.search);
const base = (host, scheme = "http") => `${scheme}://${host}:${location.port}`;
function img(host, name = host) {
  const image = new Image();
  image.onload = () => ok.push(name);
  image.onerror = () => failed.push(name);
  image.src = base(host) + "/image.svg";
  document.body.append(image);
}
const actions = {
  img,
  fetch: (host) => fetch(base(host) + "/data").then(() => ok.push(host), () => failed.push(host)),
  frame: (host) => {
    const frame = document.createElement("iframe");
    frame.src = base(host) + "/frame";
    document.body.append(frame);
  },
  ws: (host) => new WebSocket(base(host, "ws") + "/socket"),
  // Well over the 3 seconds in visits.ts, which start only when the page has finished loading
  late: (host) => setTimeout(() => img(host), 8000),
  loop: (host) => img(`r${Math.random().toString(36).slice(2)}.${host}`, "loop"),
  go: (host) => { location.href = base(host) + "/page"; },
};
for (const [action, host] of query) actions[action]?.(host);
</script>"""
WORKER_PAGE = """<!doctype html><title>page</title>
<script>navigator.serviceWorker.register("/worker.js").then(() => navigator.serviceWorker.ready)
  .then(() => window.ready = true)</script>"""
WORKER = """addEventListener("activate", (e) => e.waitUntil(clients.claim()));
addEventListener("fetch", (e) => e.respondWith(
  new Response("<title>from the worker</title>", {headers: {"Content-Type": "text/html"}})));"""


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        host = self.headers.get("Host", "").split(":")[0]
        url = urlsplit(self.path)
        self.server.seen.append((self.command, host, url.path))
        if url.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", f"http://{parse_qs(url.query)['to'][0]}:{self.server.server_port}/page")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body, kind = {
            "/page": (PAGE, "text/html"),
            "/image.svg": (IMAGE, "image/svg+xml"),
            "/worker": (WORKER_PAGE, "text/html"),
            "/worker.js": (WORKER, "text/javascript"),
        }.get(url.path, ("text", "text/html"))
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        if url.path != "/page":
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.do_GET()

    def log_message(self, *args):
        pass


class Site:
    def __init__(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.seen = []
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def url(self, host, path="/page"):
        return f"http://{host}:{self.port}{path}"

    def count(self, host, path="/page", method="GET"):
        """How many such requests have arrived."""
        return self.server.seen.count((method, host, path))

    def close(self):
        self.server.shutdown()
        self.server.server_close()
