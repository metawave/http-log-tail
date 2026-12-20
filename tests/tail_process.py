import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "http-tail.py"
POLL_INTERVAL_SECONDS = 1


class TailProcess:
    """Runs http-tail.py as a subprocess and collects its stdout lines in the background."""

    def __init__(self, url, unbuffered=True, extra_args=()):
        env = dict(os.environ)
        env.pop("PYTHONUNBUFFERED", None)
        if unbuffered:
            env["PYTHONUNBUFFERED"] = "1"
        self._process = subprocess.Popen(
            [sys.executable, str(SCRIPT), url, "--interval", str(POLL_INTERVAL_SECONDS), *extra_args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self._lines = queue.Queue()
        self._errors = queue.Queue()
        threading.Thread(target=self._collect_lines, daemon=True).start()
        threading.Thread(target=self._collect_errors, daemon=True).start()

    def _collect_lines(self):
        for line in self._process.stdout:
            self._lines.put(line.decode("utf-8"))

    def _collect_errors(self):
        for line in self._process.stderr:
            self._errors.put(line.decode("utf-8"))

    def read_lines(self, count, timeout=5):
        return [self._lines.get(timeout=timeout) for _ in range(count)]

    def read_error(self, timeout=5):
        return self._errors.get(timeout=timeout)

    def pending_lines(self, wait):
        try:
            first = self._lines.get(timeout=wait)
        except queue.Empty:
            return []
        rest = []
        while not self._lines.empty():
            rest.append(self._lines.get_nowait())
        return [first] + rest

    def is_running(self):
        return self._process.poll() is None

    def stop(self):
        self._process.kill()
        self._process.wait()
        self._process.stdout.close()
        self._process.stderr.close()
