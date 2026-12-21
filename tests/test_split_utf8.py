import unittest

from tests.chunked_log_server import ChunkedLogServer
from tests.log_server import LogServer
from tests.tail_process import POLL_INTERVAL_SECONDS, TailProcess

# "Gr" followed by the first byte of "ü" (U+00FC, encoded as C3 BC)
FIRST_PART = b"Gr\xc3"
SECOND_PART = b"\xbcsse\n" + "Grüsse\n".encode()


class SplitUtf8TestCase:
    def create_server(self):
        raise NotImplementedError

    def setUp(self):
        self.server = self.create_server().start()
        self.tail = None

    def tearDown(self):
        if self.tail:
            self.tail.stop()
        self.server.stop()

    def start_tail(self, initial_content):
        self.server.replace(initial_content)
        self.tail = TailProcess(self.server.url)

    def wait_until_polled(self):
        """Gives the script enough time to fetch the current content before it changes again."""
        self.assertEqual(self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2), [])

    def test_joins_multibyte_character_split_across_two_polls(self):
        self.start_tail(b"start\n" + FIRST_PART)
        self.assertEqual(self.tail.read_lines(1), ["start\n"])
        self.wait_until_polled()

        self.server.append(SECOND_PART)

        self.assertEqual(self.tail.read_lines(2), ["Grüsse\n", "Grüsse\n"])
        self.assertEqual(self.tail.pending_lines(wait=POLL_INTERVAL_SECONDS * 2), [])

    def test_joins_four_byte_character_split_across_polls(self):
        rocket = "🚀".encode()
        self.start_tail(b"start\nlaunch " + rocket[:2])
        self.assertEqual(self.tail.read_lines(1), ["start\n"])
        self.wait_until_polled()

        self.server.append(rocket[2:3])
        self.wait_until_polled()
        self.server.append(rocket[3:] + b"\n")

        self.assertEqual(self.tail.read_lines(1), ["launch 🚀\n"])

    def test_replaces_invalid_byte_with_replacement_character(self):
        self.start_tail(b"start\n")
        self.assertEqual(self.tail.read_lines(1), ["start\n"])

        self.server.append(b"caf\xe9\n")

        self.assertEqual(self.tail.read_lines(1), ["caf\ufffd\n"])

    def test_replaces_incomplete_character_followed_by_invalid_byte(self):
        self.start_tail(b"start\n" + FIRST_PART)
        self.assertEqual(self.tail.read_lines(1), ["start\n"])
        self.wait_until_polled()

        self.server.append(b"X\n")

        self.assertEqual(self.tail.read_lines(1), ["Gr\ufffdX\n"])

    def test_discards_incomplete_character_when_file_is_rotated(self):
        self.start_tail(b"start\n" + FIRST_PART)
        self.assertEqual(self.tail.read_lines(1), ["start\n"])
        self.wait_until_polled()

        self.server.replace(b"")
        self.wait_until_polled()
        self.server.append("über\n".encode())

        # "Gr" was already printed before the rotation; only the buffered lead byte must be dropped
        self.assertEqual(self.tail.read_lines(1), ["Grüber\n"])


class SplitUtf8WithRangeSupportTest(SplitUtf8TestCase, unittest.TestCase):
    def create_server(self):
        return LogServer(supports_range=True)


class SplitUtf8WithoutRangeSupportTest(SplitUtf8TestCase, unittest.TestCase):
    def create_server(self):
        return LogServer(supports_range=False)


class SplitUtf8WithoutContentLengthTest(SplitUtf8TestCase, unittest.TestCase):
    def create_server(self):
        return ChunkedLogServer()


if __name__ == "__main__":
    unittest.main()
