# Log File Monitor Script

This Python script is designed to monitor changes to a log file accessible over HTTP. It periodically checks the file for any new content and prints the updates to the console. The script supports optional Basic Authentication and allows users to specify the polling interval.

## Features

- Monitors a log file for changes over HTTP.
- Supports Basic Authentication for protected resources.
- Configurable polling interval.
- Efficiently downloads only new content using HTTP Range Requests.

## Requirements

- Python 3
- `requests` library

## Installation

Before running the script, ensure you have Python 3 installed on your system. You can then install the required `requests` library using pip:

```
pip install requests
```

## Usage

To use the script, you must provide the URL of the log file as a required argument. Optional arguments include Basic Authentication credentials, a custom polling interval, and a timeout for HTTP requests.

### Basic Usage

```
python http-tail.py <url>
```

Replace `<url>` with the actual URL of the log file you wish to monitor.

### With Basic Authentication

If the log file requires Basic Authentication, provide the username and password as follows:

```
python http-tail.py <file_url> --user <username> --password <password>
```

### Custom Polling Interval

To specify a custom polling interval (in seconds), use the `--interval` option:

```
python http-tail.py <file_url> --interval <interval>
```

Replace `<interval>` with the desired number of seconds to wait between checks.

### Request Timeout

By default, each HTTP request waits at most 10 seconds for the server to respond. If the server does not answer in time, the error is printed to stderr and the script tries again at the next polling interval. To change the timeout (in seconds), use the `--timeout` option:

```
python http-tail.py <file_url> --timeout <timeout>
```

## Example

Monitor a log file with a 15-second polling interval:

```
python http-tail.py http://myhost.com/debug.log --interval 15
```

Monitor a log file with Basic Authentication and a 20-second polling interval:

```
python http-tail.py http://myhost.com/debug.log --user myusername --password mypassword --interval 20
```

## Tests

[![Tests](https://github.com/metawave/http-log-tail/actions/workflows/tests.yml/badge.svg)](https://github.com/metawave/http-log-tail/actions/workflows/tests.yml)

The tests start a local HTTP server and run the script against it. They only need the Python standard library besides `requests`:

```
python -m unittest discover -s tests -t .
```

## Contributing

Feel free to fork the repository and submit pull requests with any improvements or fixes.

## License

This script is provided "as is", without warranty of any kind. You are free to use, modify, and distribute it as you see fit.