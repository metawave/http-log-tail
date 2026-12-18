import unittest

from tests.log_server import LogServer
from tests.tail_process import POLL_INTERVAL_SECONDS, TailProcess


class LogRotationTest(unittest.TestCase):
    def setUp(self):
        self.server = LogServer().start()
        self.server.replace(b"line1\nline2\n")
        self.tail = TailProcess(self.server.url)
        self.assertEqual(self.tail.read_lines(2), ["line1\n", "line2\n"])

    def tearDown(self):
        self.tail.stop()
        self.server.stop()

    def wait_one_poll(self):
        self.assertEqual(self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2), [])

    def test_prints_appended_lines(self):
        self.server.append(b"line3\n")

        self.assertEqual(self.tail.read_lines(1), ["line3\n"])

    def test_prints_truncated_file_from_the_start(self):
        self.server.replace(b"")
        self.wait_one_poll()

        self.server.append(b"new1\n")

        self.assertEqual(self.tail.read_lines(1), ["new1\n"])

    def test_prints_replaced_file_that_grows_beyond_the_old_size(self):
        self.server.replace(b"new1\n")
        self.assertEqual(self.tail.read_lines(1), ["new1\n"])

        self.server.append(b"new2\nnew3\nnew4\n")

        self.assertEqual(self.tail.read_lines(3), ["new2\n", "new3\n", "new4\n"])


if __name__ == "__main__":
    unittest.main()
