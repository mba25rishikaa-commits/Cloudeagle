"""Walk every page of a list.

Calendly returns both next_page (a full URL) and next_page_token. The activity log
page documents /activity_log_entries, but its sample next_page points to /activity_log.
We keep the documented path and pass the token, so neither version can break the sync
or send the login to an address nobody approved.
"""
from .errors import DataCheckFailed

MAX_PAGES = 500


def iterate(client, path, params, page_size):
    query = dict(params, count=page_size)
    seen = set()
    for number in range(1, MAX_PAGES + 1):
        body = client.get(path, query)
        rows = body.get("collection")
        if not isinstance(rows, list):
            raise DataCheckFailed(f"{path} page {number} has no collection")
        client.log.write("page", path=path, page=number, rows=len(rows))
        yield from rows
        token = (body.get("pagination") or {}).get("next_page_token")
        if not token:
            return
        if token in seen:
            client.log.write("stopped", level="error", path=path, page=number,
                             reason="the same page came back twice")
            raise DataCheckFailed(f"{path} repeated a page token on page {number}")
        seen.add(token)
        query["page_token"] = token
    raise DataCheckFailed(f"{path} went past {MAX_PAGES} pages")
