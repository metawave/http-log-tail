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


def content_length_of(response):
    """Returns the Content-Length as int, or None if the header is missing or not a number."""
    try:
        return int(response.headers.get('Content-Length'))
    except (TypeError, ValueError):
        return None


def validators_of(response):
    headers = {}
    if 'ETag' in response.headers:
        headers['If-None-Match'] = response.headers['ETag']
    if 'Last-Modified' in response.headers:
        headers['If-Modified-Since'] = response.headers['Last-Modified']
    return headers


def print_new_content(response, offset):
    data, size = unseen_part(response, offset)
    print(data.decode('utf-8', errors='replace'), end='')
    return size


def rejects_head(response):
    """405 Method Not Allowed and 501 Not Implemented mean the server does not handle HEAD requests."""
    return response.status_code in (405, 501)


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
validators = {}  # ETag/Last-Modified of the last GET, used only when the server sends no Content-Length
missing_content_length_reported = False
head_supported = True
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
        content_length = None
        if head_supported:
            response = s.head(file_url, timeout=timeout)
            if rejects_head(response):
                head_supported = False
                print('server does not support HEAD, polling with GET instead', file=sys.stderr)
            else:
                if not response.ok:
                    response.raise_for_status()
                warned_compression = warn_if_compressed(response, warned_compression)
                content_length = content_length_of(response)

        if content_length is None:
            # without a size from HEAD, every poll fetches the file with GET and picks out the unseen part
            if head_supported and not missing_content_length_reported:
                print('server does not send Content-Length, polling with GET instead', file=sys.stderr)
                missing_content_length_reported = True

            response = s.get(file_url, headers=validators, timeout=timeout)
            if response.status_code != 304:  # 304 Not Modified: nothing changed since the last GET
                response.raise_for_status()
                warned_compression = warn_if_compressed(response, warned_compression)
                if len(response.content) < last_size:
                    print('log file was truncated or rotated, reading it from the start', file=sys.stderr)
                    last_size = 0
                last_size = print_new_content(response, last_size)
                validators = validators_of(response)

        else:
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
                    last_size = print_new_content(response, last_size)

    except (ConnectionError, HTTPError, Timeout) as e:
        print(e, file=sys.stderr)
    finally:
        if response is not None:
            response.close()

    time.sleep(interval)  # Poll every x seconds
