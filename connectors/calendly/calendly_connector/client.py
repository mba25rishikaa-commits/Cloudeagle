"""The only place that talks to the network. GET only, one host, four paths."""
import time
from urllib.parse import urlsplit

import requests

from .errors import AuthExpired, RateLimited, UnsafeRequest, UpstreamError, from_status

BASE_URL = "https://api.calendly.com"
ALLOWED_PATHS = {"/users/me", "/organization_memberships",
                 "/activity_log_entries", "/scheduled_events"}
MAX_ATTEMPTS = 4
TIMEOUT = (5, 30)


class ApiClient:
    def __init__(self, auth, log, base_url=BASE_URL, session=None, sleep=time.sleep):
        self.auth, self.log, self.base_url = auth, log, base_url.rstrip("/")
        self.session = session or requests.Session()
        self.sleep = sleep
        self.calls = 0

    def get(self, path, params=None):
        self._check(path)
        refreshed = False
        attempt = 1
        while True:
            try:
                response = self.session.get(self.base_url + path, params=params or {},
                                            headers=self.auth.header(), timeout=TIMEOUT,
                                            allow_redirects=False)
                self.calls += 1
                status = response.status_code
            except requests.RequestException as problem:
                status, response = None, None
                error = UpstreamError(type(problem).__name__)
            else:
                self.log.write("request", path=path, status=status, attempt=attempt)
                if status == 200:
                    return response.json()
                error = from_status(status) if status >= 400 else UnsafeRequest(f"HTTP {status}")

            if isinstance(error, AuthExpired) and not refreshed:
                self.auth.refresh()
                refreshed = True
                self.log.write("token_refreshed")
                continue
            if not error.retryable or attempt >= MAX_ATTEMPTS:
                self.log.write("request_failed", level="error", path=path, status=status,
                               code=error.code, message=error.user_message)
                raise error
            wait = self._wait_seconds(error, response, attempt)
            self.log.write("retry_wait", level="warn", path=path, status=status, seconds=wait)
            self.sleep(wait)
            attempt += 1

    @staticmethod
    def _wait_seconds(error, response, attempt):
        if isinstance(error, RateLimited) and response is not None:
            for name in ("Retry-After", "X-RateLimit-Reset"):
                value = response.headers.get(name, "")
                if value.isdigit():
                    return min(int(value), 120)
        return 2 ** attempt

    def _check(self, path):
        parts = urlsplit(path)
        if parts.scheme or parts.netloc or parts.query or path not in ALLOWED_PATHS:
            self.log.write("blocked", level="error", path=path)
            raise UnsafeRequest(f"path not on the approved list: {path}")
