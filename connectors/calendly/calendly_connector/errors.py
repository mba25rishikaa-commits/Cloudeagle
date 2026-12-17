"""Every failure becomes one of these, with a message a non-developer can act on."""


class ConnectorError(Exception):
    code = "unknown"
    retryable = False
    user_message = "Something went wrong. Nothing was saved."

    def __init__(self, detail="", status=None):
        super().__init__(detail or self.user_message)
        self.status = status


class BadRequest(ConnectorError):
    code = "bad_request"
    user_message = "Calendly rejected the request. The connector needs to be regenerated."


class AuthExpired(ConnectorError):
    code = "auth_expired"
    user_message = "Calendly no longer accepts this login. Reconnect the account."


class PermissionDenied(ConnectorError):
    code = "permission_denied"
    user_message = "This login cannot read that data. It needs an owner or admin role."


class NotFound(ConnectorError):
    code = "not_found"
    user_message = "Calendly could not find that record."


class RateLimited(ConnectorError):
    code = "rate_limited"
    retryable = True
    user_message = "Calendly asked us to slow down. The sync will resume by itself."


class UpstreamError(ConnectorError):
    code = "upstream_error"
    retryable = True
    user_message = "Calendly is having trouble. The sync will retry."


class UnsafeRequest(ConnectorError):
    code = "unsafe_request"
    user_message = "The connector tried something it is not allowed to do, so it was stopped."


class DataCheckFailed(ConnectorError):
    code = "data_check_failed"
    user_message = "The data looked wrong, so nothing was written to CloudEagle."


def from_status(status):
    # Calendly lists status codes but does not document the error body,
    # so the body is never parsed or shown.
    table = {400: BadRequest, 401: AuthExpired, 403: PermissionDenied,
             404: NotFound, 429: RateLimited}
    kind = table.get(status, UpstreamError if status >= 500 else ConnectorError)
    return kind(f"HTTP {status}", status=status)
