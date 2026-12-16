import unittest

from tests.log_server import LogServer
from tests.tail_process import POLL_INTERVAL_SECONDS, TailProcess


class AppendedLinesTestCase:
    supports_range = None

    def setUp(self):
        self.server = LogServer(supports_range=self.supports_range).start()
        self.tail = None

    def tearDown(self):
        if self.tail:
            self.tail.stop()
        self.server.stop()

    def start_tail(self, initial_content):
        self.server.replace(initial_content)
        self.tail = TailProcess(self.server.url)

    def test_prints_appended_lines_only_once(self):
        self.start_tail(b"line1\nline2\n")
        self.assertEqual(self.tail.read_lines(2), ["line1\n", "line2\n"])

        self.server.append(b"line3\n")

        self.assertEqual(self.tail.read_lines(1), ["line3\n"])
        self.assertEqual(self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2), [])

    def test_cuts_multibyte_content_at_byte_offsets(self):
        self.start_tail("grüezi\n".encode())
        self.assertEqual(self.tail.read_lines(1), ["grüezi\n"])

        self.server.append("chäsfondue\n".encode())

        self.assertEqual(self.tail.read_lines(1), ["chäsfondue\n"])


class ServerWithRangeSupportTest(AppendedLinesTestCase, unittest.TestCase):
    supports_range = True


class ServerWithoutRangeSupportTest(AppendedLinesTestCase, unittest.TestCase):
    supports_range = False


if __name__ == "__main__":
    unittest.main()
