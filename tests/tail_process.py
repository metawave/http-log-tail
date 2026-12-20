import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "http-tail.py"
POLL_INTERVAL_SECONDS = 1


class TailProcess:
    """Runs http-tail.py as a subprocess and collects its stdout and stderr lines in the background."""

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
        threading.Thread(target=self._collect, args=(self._process.stdout, self._lines), daemon=True).start()
        threading.Thread(target=self._collect, args=(self._process.stderr, self._errors), daemon=True).start()

    def _collect(self, stream, lines):
        for line in stream:
            lines.put(line.decode("utf-8"))

    def read_lines(self, count, timeout=5):
        return [self._lines.get(timeout=timeout) for _ in range(count)]

    def read_errors(self, wait):
        errors = []
        try:
            errors.append(self._errors.get(timeout=wait))
        except queue.Empty:
            return errors
        while not self._errors.empty():
            errors.append(self._errors.get_nowait())
        return errors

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
