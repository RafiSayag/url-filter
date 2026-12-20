"""Starts the application and talks to it the way Chrome does.

Used by the tests, and by hand: each input line is one JSON request, and each reply
is printed as one line.

    python3 tests/native_client.py path/to/url-filter < requests.txt

Uses only the standard library.
"""
import json
import queue
import struct
import subprocess
import sys
import threading

# Chrome passes the calling extension's origin, and on Windows also a window handle.
CHROME_ARGS = ["chrome-extension://abcdefghijklmnopabcdefghijklmnop/", "--parent-window=0"]


def frame(body: bytes) -> bytes:
    return struct.pack("=I", len(body)) + body


class NativeClient:
    def __init__(self, path, args=CHROME_ARGS):
        self.process = subprocess.Popen([str(path), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.replies = queue.Queue()  # reply bodies, then the unframed rest of the output
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        out = self.process.stdout
        while True:
            header = out.read(4)
            if len(header) < 4:
                self.replies.put(("end", header))
                return
            length = struct.unpack("=I", header)[0]
            body = out.read(length)
            if len(body) < length:
                self.replies.put(("end", header + body))
                return
            self.replies.put(("reply", body))

    def write(self, data: bytes):
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def send_text(self, text: str):
        self.write(frame(text.encode()))

    def receive(self, timeout=60):
        kind, body = self.replies.get(timeout=timeout)
        if kind == "end":
            raise EOFError(f"the application closed its output; unframed bytes: {body!r}")
        return json.loads(body)

    def ask(self, policy, domain, id=1, timeout=60):
        self.send_text(json.dumps({"id": id, "policy": policy, "domain": domain}))
        return self.receive(timeout)

    def finish(self, timeout=60):
        """Ends the input. Returns the exit code, and fails if anything else was written."""
        try:
            self.process.stdin.close()
        except OSError:
            pass  # the application has already exited
        code = self.process.wait(timeout)
        kind, rest = self.replies.get(timeout=timeout)
        assert (kind, rest) == ("end", b""), f"unexpected output: {rest!r}"
        return code

    def kill(self):
        self.process.kill()
        self.process.wait()


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    client = NativeClient(sys.argv[1])
    for line in sys.stdin:
        if line.strip():
            client.send_text(line.strip())
            print(json.dumps(client.receive()), flush=True)
    sys.exit(client.finish())


if __name__ == "__main__":
    main()
