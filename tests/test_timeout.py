import subprocess
import sys
import unittest

from tests.hanging_server import GetHangingLogServer, HangingServer
from tests.tail_process import POLL_INTERVAL_SECONDS, SCRIPT, TailProcess


class TimeoutTest(unittest.TestCase):
    def setUp(self):
        self.hanging_server = HangingServer().start()
        self.tail = None

    def tearDown(self):
        if self.tail:
            self.tail.stop()
        self.hanging_server.stop()

    def test_reports_timeouts_on_stderr_and_keeps_polling(self):
        self.tail = TailProcess(self.hanging_server.url, extra_args=["--timeout", "0.5"])

        first = self.tail.read_error(timeout=5)
        second = self.tail.read_error(timeout=POLL_INTERVAL_SECONDS + 5)

        self.assertIn("timed out", first)
        self.assertIn("timed out", second)
        self.assertTrue(self.tail.is_running())

    def test_times_out_a_get_request_that_never_answers(self):
        server = GetHangingLogServer().start()
        server.replace(b"line1\n")
        self.tail = TailProcess(server.url, extra_args=["--timeout", "0.5"])
        try:
            self.assertIn("timed out", self.tail.read_error(timeout=5))
            self.assertTrue(self.tail.is_running())
        finally:
            self.tail.stop()
            self.tail = None
            server.stop()

    def test_rejects_a_non_positive_timeout(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "http://127.0.0.1/debug.log", "--timeout", "0"],
            capture_output=True,
            text=True,
            timeout=5,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a positive number", result.stderr)


if __name__ == "__main__":
    unittest.main()
