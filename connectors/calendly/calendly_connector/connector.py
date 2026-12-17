"""Users and usage, in the shape CloudEagle stores."""
from datetime import datetime, timedelta, timezone

from .errors import DataCheckFailed, PermissionDenied
from .pagination import iterate


def _iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000Z")


class CalendlyConnector:
    def __init__(self, client, log, now=None):
        self.client, self.log = client, log
        self.now = now or datetime.now(timezone.utc)

    def organization(self):
        return self.client.get("/users/me")["resource"]["current_organization"]

    def fetch_users(self, organization):
        users = {}
        for row in iterate(self.client, "/organization_memberships",
                           {"organization": organization}, page_size=100):
            person = row.get("user") or {}
            if not person.get("uri") or not person.get("email"):
                self.log.write("row_skipped", level="warn", reason="no user uri or email")
                continue
            users[person["uri"]] = {"external_id": person["uri"], "email": person["email"].lower(),
                                    "name": person.get("name"), "role": row.get("role"),
                                    "joined_at": row.get("created_at")}
        if not users:
            raise DataCheckFailed("no users returned")
        self.log.write("users_done", users=len(users))
        return users

    def fetch_usage(self, organization, users, days=30):
        """Activity log first. Without Enterprise, fall back to meetings hosted."""
        since = self.now - timedelta(days=days)
        try:
            source, seen = "activity_log", self._from_activity_log(organization, since)
        except PermissionDenied:
            self.log.write("usage_fallback", level="warn", source="scheduled_events",
                           reason="activity log refused; it needs Enterprise and an admin login")
            source, seen = "scheduled_events", self._from_events(organization, since)
        unknown = set(seen) - set(users)
        if unknown:
            self.log.write("usage_unmatched", level="warn", people=len(unknown))
        usage = {uri: {"external_id": uri, "source": source, "actions": seen.get(uri, (0, None))[0],
                       "last_active": seen.get(uri, (0, None))[1]} for uri in users}
        self.log.write("usage_done", source=source,
                       active=sum(1 for u in usage.values() if u["actions"]), users=len(usage))
        return usage

    def _from_activity_log(self, organization, since):
        rows = iterate(self.client, "/activity_log_entries",
                       {"organization": organization, "min_occurred_at": _iso(since)}, page_size=1000)
        return self._tally(((r.get("actor") or {}).get("uri"), r.get("occurred_at")) for r in rows)

    def _from_events(self, organization, since):
        rows = iterate(self.client, "/scheduled_events",
                       {"organization": organization, "status": "active",
                        "min_start_time": _iso(since), "max_start_time": _iso(self.now)}, page_size=100)
        return self._tally((m.get("user"), r.get("start_time"))
                           for r in rows for m in r.get("event_memberships") or [])

    @staticmethod
    def _tally(pairs):
        seen = {}
        for uri, moment in pairs:
            if uri and moment:
                count, latest = seen.get(uri, (0, ""))
                seen[uri] = (count + 1, max(latest, moment))
        return seen


def check_counts(previous, current, limit=0.2):
    """Stop a sync that would remove a large share of users in one go."""
    if previous and (previous - current) / previous > limit:
        raise DataCheckFailed(f"users fell from {previous} to {current}")
