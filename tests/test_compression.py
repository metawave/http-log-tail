import gzip
import queue
import re
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.tail_process import POLL_INTERVAL_SECONDS, TailProcess

LOG_PATH = "/debug.log"


class CompressingLogServer:
    """Serves a log file and gzips responses when the client accepts gzip or when forced."""

    def __init__(self, force_gzip=False, explicit_identity=False):
        self.force_gzip = force_gzip
        self.explicit_identity = explicit_identity
        self.content = b""
        self.accept_encodings = []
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

    def record_accept_encoding(self, value):
        with self._lock:
            self.accept_encodings.append(value)

    def recorded_accept_encodings(self):
        with self._lock:
            return list(self.accept_encodings)

    def _handler_class(self):
        log_server = self

        class Handler(BaseHTTPRequestHandler):
            def do_HEAD(self):
                self._serve(with_body=False)

            def do_GET(self):
                self._serve(with_body=True)

            def _serve(self, with_body):
                accept_encoding = self.headers.get("Accept-Encoding")
                log_server.record_accept_encoding(accept_encoding)

                content = log_server.snapshot()
                should_gzip = log_server.force_gzip or "gzip" in (accept_encoding or "").lower()

                if should_gzip:
                    compressed = gzip.compress(content)
                    self._send(200, compressed, {"Content-Encoding": "gzip"}, with_body=with_body)
                    return

                extra_headers = {"Content-Encoding": "identity"} if log_server.explicit_identity else {}
                start = self._requested_start() if with_body else None
                if start is None:
                    self._send(200, content, extra_headers, with_body=with_body)
                elif start >= len(content):
                    self._send(416, b"", extra_headers, with_body=with_body)
                else:
                    extra_headers["Content-Range"] = f"bytes {start}-{len(content) - 1}/{len(content)}"
                    self._send(206, content[start:], extra_headers, with_body=with_body)

            def _requested_start(self):
                match = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range", ""))
                return int(match.group(1)) if match else None

            def _send(self, status, body, extra_headers, with_body):
                self.send_response(status)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                for name, value in extra_headers.items():
                    self.send_header(name, value)
                self.end_headers()
                if with_body:
                    self.wfile.write(body)

            def log_message(self, format, *args):
                pass

        return Handler


class CompressionTest(unittest.TestCase):
    def setUp(self):
        self.server = None
        self.tail = None

    def tearDown(self):
        if self.tail:
            self.tail.stop()
        if self.server:
            self.server.stop()

    def test_requests_identity_encoding_and_avoids_false_rotation(self):
        self.server = CompressingLogServer().start()
        line1 = ("line1 " * 20) + "\n"
        line2 = ("line2 " * 20) + "\n"
        line3 = ("line3 " * 20) + "\n"
        self.server.replace((line1 + line2).encode())

        self.tail = TailProcess(self.server.url)
        self.assertEqual(self.tail.read_lines(2), [line1, line2])

        self.assertEqual(self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2), [])
        with self.assertRaises(queue.Empty):
            self.tail.read_error(timeout=0.2)

        self.server.append(line3.encode())
        self.assertEqual(self.tail.read_lines(1), [line3])
        self.assertEqual(self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2), [])

        encodings = self.server.recorded_accept_encodings()
        self.assertTrue(encodings)
        self.assertTrue(all(value == "identity" for value in encodings), encodings)

    def test_warns_when_server_returns_compressed_response_anyway(self):
        self.server = CompressingLogServer(force_gzip=True).start()
        line = ("compressed line " * 20) + "\n"
        self.server.replace(line.encode())

        self.tail = TailProcess(self.server.url)
        self.assertEqual(self.tail.read_lines(1), [line])

        warning = self.tail.read_error(timeout=5)
        self.assertIn("Content-Encoding: gzip", warning)

    def test_does_not_warn_for_explicit_identity_content_encoding(self):
        self.server = CompressingLogServer(explicit_identity=True).start()
        self.server.replace(b"line1\n")

        self.tail = TailProcess(self.server.url)
        self.assertEqual(self.tail.read_lines(1), ["line1\n"])
        self.assertEqual(self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2), [])
        with self.assertRaises(queue.Empty):
            self.tail.read_error(timeout=0.2)


if __name__ == "__main__":
    unittest.main()
