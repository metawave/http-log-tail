import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.log_server import LOG_PATH


class HeadRejectingLogServer:
    """Serves a log file via GET, optionally ignoring Range headers, but answers HEAD with an error status."""

    def __init__(self, head_status=405, supports_range=True):
        self.head_status = head_status
        self.supports_range = supports_range
        self.content = b""
        self.methods = []
        self._lock = threading.Lock()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler_class())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self):
        host, port = self._server.server_address
        return f"http://{host}:{port}{LOG_PATH}"

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._server.shutdown()
        self._server.server_close()

    def replace(self, content):
        with self._lock:
            self.content = content

    def append(self, content):
        with self._lock:
            self.content += content

    def snapshot(self):
        with self._lock:
            return self.content

    def head_requests(self):
        with self._lock:
            return self.methods.count("HEAD")

    def get_requests(self):
        with self._lock:
            return self.methods.count("GET")

    def _record(self, method):
        with self._lock:
            self.methods.append(method)

    def _handler_class(self):
        log_server = self

        class Handler(BaseHTTPRequestHandler):
            def do_HEAD(self):
                log_server._record("HEAD")
                self._send(log_server.head_status, b"", with_body=False)

            def do_GET(self):
                log_server._record("GET")
                content = log_server.snapshot()
                start = self._requested_start()
                if start is None:
                    self._send(200, content)
                elif start >= len(content):
                    self._send(416, b"")
                else:
                    self._send(206, content[start:], {"Content-Range": f"bytes {start}-{len(content) - 1}/{len(content)}"})

            def _requested_start(self):
                match = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range", ""))
                if not log_server.supports_range or not match:
                    return None
                return int(match.group(1))

            def _send(self, status, body, extra_headers=None, with_body=True):
                self.send_response(status)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                for name, value in (extra_headers or {}).items():
                    self.send_header(name, value)
                self.end_headers()
                if with_body:
                    self.wfile.write(body)

            def log_message(self, format, *args):
                pass

        return Handler
