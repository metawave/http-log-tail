import unittest

from tests.head_rejecting_log_server import HeadRejectingLogServer
from tests.tail_process import POLL_INTERVAL_SECONDS, TailProcess


class HeadRejectedTestCase:
    head_status = None

    def setUp(self):
        self.server = HeadRejectingLogServer(head_status=self.head_status).start()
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

    def test_reports_unsupported_head_once_and_stops_sending_head(self):
        self.assertEqual(self.tail.read_lines(2), ["line1\n", "line2\n"])
        self.server.append(b"line3\n")
        self.assertEqual(self.tail.read_lines(1), ["line3\n"])

        errors = self.tail.read_errors(wait=POLL_INTERVAL_SECONDS * 2)

        self.assertEqual(len([e for e in errors if "HEAD" in e]), 1)
        self.assertEqual([e for e in errors if "405" in e or "501" in e or "Content-Length" in e], [])
        self.assertEqual(self.server.head_requests(), 1)
        self.assertGreater(self.server.get_requests(), 1)
        self.assertTrue(self.tail.is_running())


class HeadNotAllowedTest(HeadRejectedTestCase, unittest.TestCase):
    head_status = 405


class HeadNotImplementedTest(HeadRejectedTestCase, unittest.TestCase):
    head_status = 501


class HeadRejectedWithoutRangeSupportTest(HeadRejectedTestCase, unittest.TestCase):
    head_status = 405

    def setUp(self):
        self.server = HeadRejectingLogServer(head_status=self.head_status, supports_range=False).start()
        self.server.replace(b"line1\nline2\n")
        self.tail = TailProcess(self.server.url)


class OtherHeadErrorsTest(unittest.TestCase):
    def setUp(self):
        self.server = HeadRejectingLogServer(head_status=404).start()
        self.server.replace(b"line1\nline2\n")
        self.tail = TailProcess(self.server.url)

    def tearDown(self):
        self.tail.stop()
        self.server.stop()

    def test_still_reports_other_head_errors_and_retries_head(self):
        first = self.tail.read_error(timeout=5)
        second = self.tail.read_error(timeout=POLL_INTERVAL_SECONDS + 5)

        self.assertIn("404", first)
        self.assertIn("404", second)
        self.assertGreaterEqual(self.server.head_requests(), 2)
        self.assertEqual(self.server.get_requests(), 0)
        self.assertEqual(self.tail.pending_lines(wait=0.1), [])
        self.assertTrue(self.tail.is_running())


if __name__ == "__main__":
    unittest.main()
