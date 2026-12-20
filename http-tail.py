import requests
import argparse
import time
import sys
from requests.exceptions import HTTPError, ConnectionError, Timeout


def unseen_part(response, offset):
    """Returns the content after offset and the new file size, also when the server ignored the Range header."""
    data = response.content
    if response.status_code == 206:
        return data, offset + len(data)
    if len(data) >= offset:
        return data[offset:], len(data)
    return data, len(data)


def positive_seconds(value):
    seconds = float(value)
    if seconds <= 0:
        raise argparse.ArgumentTypeError(f'{value} is not a positive number of seconds')
    return seconds


def compressed_encoding(response):
    header = response.headers.get('Content-Encoding', '').strip()
    encodings = [part.strip().lower() for part in header.split(',') if part.strip()]
    if any(part != 'identity' for part in encodings):
        return header
    return None


def warn_if_compressed(response, already_warned):
    if already_warned:
        return True
    encoding = compressed_encoding(response)
    if encoding is None:
        return False
    print(
        f'warning: server returned compressed response (Content-Encoding: {encoding}); '
        'byte offsets and rotation detection may be unreliable',
        file=sys.stderr,
    )
    return True


parser = argparse.ArgumentParser(description='Monitor changes to a log file over HTTP.')
parser.add_argument('url', type=str, help='The URL of the log file to monitor.')
parser.add_argument('--user', type=str, help='The username for Basic Auth.', default=None)
parser.add_argument('--password', type=str, help='The password for Basic Auth.', default=None)
parser.add_argument('--interval', type=int, help='Polling interval in seconds.', default=5)
parser.add_argument('--timeout', type=positive_seconds, help='Timeout for HTTP requests in seconds.', default=10.0)

args = parser.parse_args()

file_url = args.url
username = args.user
password = args.password
interval = args.interval
timeout = args.timeout

# stdout is block-buffered when it is a pipe or file, which would delay log lines until the buffer fills
sys.stdout.reconfigure(line_buffering=True)

last_size = 0
warned_compression = False

s = requests.Session()
# Request uncompressed responses so Content-Length and Range offsets match response.content
s.headers['Accept-Encoding'] = 'identity'

# Set Basic Auth credentials if provided
if username and password:
    s.auth = (username, password)

while True:
    response = None

    try:
        response = s.head(file_url, timeout=timeout)
        if not response.ok:
            response.raise_for_status()
        warned_compression = warn_if_compressed(response, warned_compression)

        content_length = int(response.headers.get('Content-Length', 0))

        if content_length < last_size:
            print('log file was truncated or rotated, reading it from the start', file=sys.stderr)
            last_size = 0

        if content_length > last_size:
            headers = {"Range": f"bytes={last_size}-"}
            response = s.get(file_url, headers=headers, timeout=timeout)
            if response.status_code == 416:
                last_size = 0  # the file shrank between HEAD and GET, so it is read again from the start
            else:
                response.raise_for_status()
                warned_compression = warn_if_compressed(response, warned_compression)
                data, last_size = unseen_part(response, last_size)
                print(data.decode('utf-8', errors='replace'), end='')

    except (ConnectionError, HTTPError, Timeout) as e:
        print(e, file=sys.stderr)
    finally:
        if response is not None:
            response.close()

    time.sleep(interval)  # Poll every x seconds
