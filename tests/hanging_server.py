import socket
import threading

from tests.log_server import LOG_PATH, LogServer


class HangingServer:
    """Accepts TCP connections but never answers, like a server that stopped responding."""

    def __init__(self):
        self._socket = socket.socket()
        self._socket.bind(("127.0.0.1", 0))
        self._socket.listen()
        self._connections = []
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._accept_connections, daemon=True)

    @property
    def url(self):
        host, port = self._socket.getsockname()
        return f"http://{host}:{port}{LOG_PATH}"

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stopped.set()
        self._socket.close()
        for connection in self._connections:
            connection.close()

    def _accept_connections(self):
        while not self._stopped.is_set():
            try:
                connection, _ = self._socket.accept()
            except OSError:
                return
            self._connections.append(connection)


class GetHangingLogServer(LogServer):
    """Answers HEAD requests normally, but never answers GET requests."""

    def _handler_class(self):
        base_handler = super()._handler_class()
        release = self._release = threading.Event()

        class Handler(base_handler):
            def do_GET(self):
                release.wait()

        return Handler

    def stop(self):
        self._release.set()
        super().stop()
