import requests
import argparse
import time
import sys
from requests.exceptions import HTTPError, ConnectionError


def unseen_part(response, offset):
    """Returns the content after offset and the new file size, also when the server ignored the Range header."""
    data = response.content
    if response.status_code == 206:
        return data, offset + len(data)
    if len(data) >= offset:
        return data[offset:], len(data)
    return data, len(data)


parser = argparse.ArgumentParser(description='Monitor changes to a log file over HTTP.')
parser.add_argument('url', type=str, help='The URL of the log file to monitor.')
parser.add_argument('--user', type=str, help='The username for Basic Auth.', default=None)
parser.add_argument('--password', type=str, help='The password for Basic Auth.', default=None)
parser.add_argument('--interval', type=int, help='Polling interval in seconds.', default=5)

args = parser.parse_args()

file_url = args.url
username = args.user
password = args.password
interval = args.interval

# stdout is block-buffered when it is a pipe or file, which would delay log lines until the buffer fills
sys.stdout.reconfigure(line_buffering=True)

last_size = 0

s = requests.Session()

# Set Basic Auth credentials if provided
if username and password:
    s.auth = (username, password)

while True:
    response = None

    try:
        response = s.head(file_url)
        if not response.ok:
            response.raise_for_status()

        content_length = int(response.headers.get('Content-Length', 0))

        if content_length < last_size:
            print('log file was truncated or rotated, reading it from the start', file=sys.stderr)
            last_size = 0

        if content_length > last_size:
            headers = {"Range": f"bytes={last_size}-"}
            response = s.get(file_url, headers=headers)
            if response.status_code == 416:
                last_size = 0  # the file shrank between HEAD and GET, so it is read again from the start
            else:
                response.raise_for_status()
                data, last_size = unseen_part(response, last_size)
                print(data.decode('utf-8', errors='replace'), end='')

    except (ConnectionError, HTTPError) as e:
        print(e, file=sys.stderr)
    finally:
        if response is not None:
            response.close()

    time.sleep(interval)  # Poll every x seconds
