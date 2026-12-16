import unittest

from tests.log_server import LogServer
from tests.tail_process import POLL_INTERVAL_SECONDS, TailProcess


class OutputBufferingTest(unittest.TestCase):
    def setUp(self):
        self.server = LogServer().start()
        self.server.replace(b"line1\n")
        self.tail = TailProcess(self.server.url, unbuffered=False)

    def tearDown(self):
        self.tail.stop()
        self.server.stop()

    def test_lines_reach_a_pipe_within_one_poll_interval(self):
        self.assertEqual(self.tail.read_lines(1, timeout=POLL_INTERVAL_SECONDS + 2), ["line1\n"])

        self.server.append(b"line2\n")

        self.assertEqual(self.tail.read_lines(1, timeout=POLL_INTERVAL_SECONDS + 2), ["line2\n"])


if __name__ == "__main__":
    unittest.main()
