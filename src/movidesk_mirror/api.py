"""Minimal JSON client over HTTPS for the GitHub and Movidesk APIs.

The Movidesk API takes its token in the query string, so no error raised
here carries the request URL: messages hold only the method and the path,
and the original exception is dropped.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

MAX_RETRIES = 3
TIMEOUT_SECONDS = 30


class ApiError(RuntimeError):
    """A failed HTTP call, described without its query string."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class Api:
    """JSON client that waits for Retry-After when it gets a 429."""

    def __init__(
        self,
        base_url,
        headers=None,
        params=None,
        opener=urllib.request.urlopen,
        sleep=time.sleep,
    ):
        if not base_url.startswith("https://"):
            raise ValueError("The API must be called over HTTPS.")
        self.base_url = base_url
        self.headers = {"Content-Type": "application/json", **(headers or {})}
        self.params = params or {}
        self.opener = opener
        self.sleep = sleep

    def request(self, method, path, params=None, body=None):
        query = urllib.parse.urlencode({**self.params, **(params or {})})
        url = f"{self.base_url}{path}" + (f"?{query}" if query else "")
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(MAX_RETRIES + 1):
            # The URL always starts with base_url, checked to be https.
            request = urllib.request.Request(  # noqa: S310
                url, data=data, headers=self.headers, method=method
            )
            try:
                with self.opener(request, timeout=TIMEOUT_SECONDS) as response:
                    text = response.read().decode()
                    return json.loads(text) if text.strip() else None
            except urllib.error.HTTPError as error:
                detail = error.read().decode(errors="replace")[:500]
                if error.code == 429 and attempt < MAX_RETRIES:
                    self.sleep(int(error.headers.get("Retry-After") or 60))
                    continue
                raise ApiError(
                    f"{method} {path}: HTTP {error.code}: {detail}",
                    status=error.code,
                ) from None
            except OSError as error:
                # Timeouts, DNS and connection failures. URLError is an
                # OSError; its reason never holds the URL.
                reason = getattr(error, "reason", None) or type(error).__name__
                raise ApiError(f"{method} {path}: {reason}") from None
        raise AssertionError("unreachable")
