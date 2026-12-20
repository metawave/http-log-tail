import unittest

from tests.chunked_log_server import ChunkedLogServer
from tests.tail_process import POLL_INTERVAL_SECONDS, TailProcess


class ChunkedServerTestCase:
    sends_etag = None

    def setUp(self):
        self.server = ChunkedLogServer(sends_etag=self.sends_etag).start()
        self.server.replace(b"line1\nline2\n")
        self.tail = TailProcess(self.server.url)

    def tearDown(self):
        self.tail.stop()
        self.server.stop()

    def test_prints_initial_and_appended_lines_only_once(self):
        self.assertEqual(self.tail.read_lines(2), ["line1\n", "line2\n"])

        self.server.append(b"line3\n")

        self.assertEqual(self.tail.read_lines(1), ["line3\n"])
        self.assertEqual(self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2), [])

    def test_prints_truncated_file_from_the_start(self):
        self.assertEqual(self.tail.read_lines(2), ["line1\n", "line2\n"])

        self.server.replace(b"new1\n")

        self.assertEqual(self.tail.read_lines(1), ["new1\n"])

    def test_reports_missing_content_length_once_on_stderr(self):
        self.assertEqual(self.tail.read_lines(2), ["line1\n", "line2\n"])

        errors = self.tail.read_errors(wait=POLL_INTERVAL_SECONDS * 2)

        self.assertEqual(len([e for e in errors if "Content-Length" in e]), 1)


class ChunkedServerWithEtagTest(ChunkedServerTestCase, unittest.TestCase):
    sends_etag = True

    def test_asks_for_unchanged_content_conditionally(self):
        self.assertEqual(self.tail.read_lines(2), ["line1\n", "line2\n"])
        self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2)

        conditional = [r for r in self.server.get_requests() if "If-None-Match" in r]

        self.assertTrue(conditional)
        self.assertEqual(self.tail.pending_lines(wait=0.1), [])


class ChunkedServerWithoutEtagTest(ChunkedServerTestCase, unittest.TestCase):
    sends_etag = False


if __name__ == "__main__":
    unittest.main()
