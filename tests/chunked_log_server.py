import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.log_server import LOG_PATH


class ChunkedLogServer:
    """Serves a log file with Transfer-Encoding: chunked and without Content-Length, optionally with an ETag."""

    def __init__(self, sends_etag=True):
        self.sends_etag = sends_etag
        self.content = b""
        self.requests = []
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

    def get_requests(self):
        with self._lock:
            return [headers for method, headers in self.requests if method == "GET"]

    def _handler_class(self):
        log_server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_HEAD(self):
                log_server._record("HEAD", self.headers)
                self._send_headers(200, log_server._etag(log_server.snapshot()))
                self.end_headers()

            def do_GET(self):
                log_server._record("GET", self.headers)
                content = log_server.snapshot()
                etag = log_server._etag(content)
                if etag and self.headers.get("If-None-Match") == etag:
                    self.send_response(304)
                    self.send_header("ETag", etag)
                    self.end_headers()
                    return
                self._send_headers(200, etag)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                if content:
                    self.wfile.write(b"%X\r\n" % len(content) + content + b"\r\n")
                self.wfile.write(b"0\r\n\r\n")

            def _send_headers(self, status, etag):
                self.send_response(status)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                if etag:
                    self.send_header("ETag", etag)

            def log_message(self, format, *args):
                pass

        return Handler

    def _record(self, method, headers):
        with self._lock:
            self.requests.append((method, dict(headers)))

    def _etag(self, content):
        if not self.sends_etag:
            return None
        return '"' + hashlib.sha1(content).hexdigest() + '"'
