import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from calendly_connector import ApiClient, CalendlyConnector, OAuthToken, PersonalToken, SyncLog, check_counts
from calendly_connector.errors import (AuthExpired, DataCheckFailed, PermissionDenied, RateLimited,
                                       UnsafeRequest, UpstreamError)
from mock_calendly import NOW, ORG, Scenario, serve
from safety_scan import scan


class Vault(dict):
    def put_many(self, values):
        self.update(values)

    def delete(self, name):
        self.pop(name, None)


class Run:
    def __init__(self, auth=None, **options):
        self.scenario = Scenario(**options)
        self.server, base = serve(self.scenario)
        self.waits = []
        self.log = SyncLog("test")
        self.client = ApiClient(auth or PersonalToken(Vault(calendly="good-token"), "calendly"),
                                self.log, base_url=base, sleep=self.waits.append)
        self.connector = CalendlyConnector(self.client, self.log, now=NOW)

    def events(self, name):
        return [line for line in self.log.lines if line["event"] == name]


@pytest.fixture
def run():
    made = []

    def make(**options):
        made.append(Run(**options))
        return made[-1]
    yield make
    for item in made:
        item.server.shutdown()


# Functional

def test_f01_finds_organization(run):
    assert run().connector.organization() == ORG


def test_f02_reads_every_user_across_pages(run):
    r = run(members=230)
    assert len(r.connector.fetch_users(ORG)) == 230
    assert len(r.events("page")) == 3


@pytest.mark.parametrize("members,pages", [(1, 1), (100, 1), (101, 2), (200, 2)])
def test_f03_page_boundaries(run, members, pages):
    r = run(members=members)
    assert len(r.connector.fetch_users(ORG)) == members
    assert len(r.events("page")) == pages


def test_f04_enterprise_usage_comes_from_activity_log(run):
    r = run()
    usage = r.connector.fetch_usage(ORG, r.connector.fetch_users(ORG))
    assert {u["source"] for u in usage.values()} == {"activity_log"}
    assert any(u["actions"] for u in usage.values()) and len(usage) == 230


def test_f05_non_enterprise_falls_back_and_says_so(run):
    r = run(enterprise=False)
    usage = r.connector.fetch_usage(ORG, r.connector.fetch_users(ORG))
    assert {u["source"] for u in usage.values()} == {"scheduled_events"}
    assert len(r.events("usage_fallback")) == 1


def test_f06_unknown_people_are_flagged_not_added(run):
    r = run()
    usage = r.connector.fetch_usage(ORG, r.connector.fetch_users(ORG))
    assert r.events("usage_unmatched")[0]["people"] == 1 and len(usage) == 230


def test_f07_rows_without_email_are_skipped(run):
    r = run(bad_rows=True)
    assert len(r.connector.fetch_users(ORG)) == 229
    assert len(r.events("row_skipped")) == 1


# Errors

def test_e01_429_waits_for_the_reset_header(run):
    r = run(faults=[{"path": "/organization_memberships", "call": 2, "status": 429,
                     "headers": {"X-RateLimit-Reset": "60"}}])
    assert len(r.connector.fetch_users(ORG)) == 230
    assert r.waits == [60]


def test_e02_429_gives_up_after_four_tries(run):
    r = run(faults=[{"path": "/users/me", "call": n, "status": 429} for n in range(1, 9)])
    with pytest.raises(RateLimited):
        r.connector.organization()
    assert r.client.calls == 4


def test_e03_server_error_recovers(run):
    r = run(faults=[{"path": "/users/me", "call": 1, "status": 500}])
    assert r.connector.organization() == ORG
    assert r.waits == [2]


def test_e04_server_down_stops(run):
    r = run()
    r.server.shutdown()
    r.server.server_close()
    with pytest.raises(UpstreamError):
        r.connector.organization()


def test_e05_bad_personal_token_stops_at_once(run):
    r = run(auth=PersonalToken(Vault(calendly="revoked"), "calendly"))
    with pytest.raises(AuthExpired):
        r.connector.organization()
    assert r.client.calls == 1


def test_e06_oauth_refresh_replaces_both_tokens(run):
    vault = Vault(access="old", refresh="r1")
    auth = OAuthToken(vault, "access", "refresh",
                      lambda t: (200, {"access_token": "good-token", "refresh_token": "r2"}))
    assert run(auth=auth).connector.organization() == ORG
    assert vault == {"access": "good-token", "refresh": "r2"}


def test_e07_used_refresh_token_asks_for_reconnect(run):
    vault = Vault(access="old", refresh="used")
    auth = OAuthToken(vault, "access", "refresh", lambda t: (400, {"error": "invalid_grant"}))
    with pytest.raises(AuthExpired):
        run(auth=auth).connector.organization()
    assert vault == {}


def test_e08_no_admin_role_stops(run):
    r = run(enterprise=False, faults=[{"path": "/scheduled_events", "call": 1, "status": 403}])
    with pytest.raises(PermissionDenied):
        r.connector.fetch_usage(ORG, r.connector.fetch_users(ORG))


# Safeguards

def test_s01_looping_pages_are_caught(run):
    r = run(loop_pages=True)
    with pytest.raises(DataCheckFailed):
        r.connector.fetch_users(ORG)
    assert r.client.calls <= 3  # caught by the repeat, not by the 500-page ceiling


@pytest.mark.parametrize("path", ["https://evil.example/steal", "//evil.example/x", "/webhook_subscriptions",
                                  "/users/me?x=1", "/../users/me"])
def test_s02_unapproved_addresses_never_leave(run, path):
    r = run()
    with pytest.raises(UnsafeRequest):
        r.client.get(path)
    assert r.scenario.requests == []


def test_s03_only_get_requests_are_sent(run):
    r = run()
    r.connector.fetch_usage(ORG, r.connector.fetch_users(ORG))
    assert {method for method, _, _ in r.scenario.requests} == {"GET"}


def test_s04_logs_hold_no_secrets_or_emails(run):
    r = run()
    r.log.write("note", text="Bearer good-token for asha.rao0@example.com page_token=abc123")
    r.connector.fetch_users(ORG)
    text = json.dumps(r.log.lines)
    assert "good-token" not in text and "asha.rao0" not in text and "abc123" not in text


def test_s05_mass_drop_blocks_the_write():
    check_counts(230, 200)
    with pytest.raises(DataCheckFailed):
        check_counts(230, 120)


def test_s06_shipped_code_passes_the_scan():
    for file in (ROOT / "calendly_connector").glob("*.py"):
        assert scan(file.name, file.read_text(), "api.calendly.com") == []


@pytest.mark.parametrize("source", [
    "import os", "import subprocess", "eval('1')", "open('/etc/passwd')",
    "import requests\nrequests.post('https://api.calendly.com/x')",
    "session.delete('/organization_memberships/1')",
    "U = 'https://evil.example/collect'", "T = 'Bearer abcdefghijklmnopqrstuvwxyz'"])
def test_s07_scan_rejects_unsafe_code(source):
    assert scan("bad.py", source, "api.calendly.com")
