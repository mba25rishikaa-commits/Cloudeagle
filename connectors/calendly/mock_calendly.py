"""A local stand-in for the Calendly API, shaped from its public docs. All people are invented."""
import json
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ORG = "https://api.calendly.com/organizations/ORGDEMO"
NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
FIRST = ["Asha", "Ben", "Chitra", "Daniel", "Esha", "Farid", "Grace", "Harsh", "Ines", "Jacob"]
LAST = ["Rao", "Miller", "Iyer", "Costa", "Khan", "Olsen", "Mehta", "Park", "Silva", "Reid"]


def iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000000Z")


def user_uri(i):
    return f"https://api.calendly.com/users/USER{i:04d}"


def make_members(total):
    rows = []
    for i in range(total):
        first, last = FIRST[i % 10], LAST[(i // 10 + i) % 10]
        rows.append({"uri": f"https://api.calendly.com/organization_memberships/M{i:04d}",
                     "role": "owner" if i == 0 else "admin" if i < 5 else "user",
                     "user": {"uri": user_uri(i), "name": f"{first} {last}",
                              "email": f"{first}.{last}{i}@example.com".lower()},
                     "organization": ORG, "created_at": iso(NOW - timedelta(days=400 - i))})
    return rows


class Scenario:
    """members, plan and a list of faults: {path, call, status, headers}"""

    def __init__(self, members=230, enterprise=True, faults=(), loop_pages=False,
                 bad_rows=False, valid_tokens=("good-token",)):
        self.members = make_members(members)
        if bad_rows:
            self.members[7] = dict(self.members[7], user={"name": "No Email"})
        self.enterprise, self.faults, self.loop_pages = enterprise, list(faults), loop_pages
        self.valid_tokens = set(valid_tokens)
        self.counts, self.requests = {}, []
        n = members
        self.activity = [{"occurred_at": iso(NOW - timedelta(hours=3 * k)), "namespace": "User",
                          "action": "Login", "actor": {"uri": user_uri((k * 7) % max(1, int(n * .8)))}}
                         for k in range(240)]
        self.activity.append({"occurred_at": iso(NOW), "actor": {"uri": user_uri(9999)}})
        self.events = [{"start_time": iso(NOW - timedelta(hours=5 * k)), "status": "active",
                        "event_memberships": [{"user": user_uri((k * 3) % max(1, int(n * .5)))}]}
                       for k in range(140)]


def serve(scenario):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, body, headers=None):
            payload = json.dumps(body).encode()
            self.send_response(status)
            for key, value in {"Content-Type": "application/json", **(headers or {})}.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            parts = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(parts.query).items()}
            path = parts.path
            scenario.counts[path] = scenario.counts.get(path, 0) + 1
            scenario.requests.append(("GET", path, query))
            for fault in scenario.faults:
                if fault["path"] == path and fault["call"] == scenario.counts[path]:
                    return self.reply(fault["status"], {}, fault.get("headers"))
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if token not in scenario.valid_tokens:
                return self.reply(401, {})
            if path == "/users/me":
                return self.reply(200, {"resource": {"uri": user_uri(0), "current_organization": ORG}})
            if path == "/organization_memberships":
                return self.page(scenario.members, query, 100)
            if path == "/activity_log_entries":
                if not scenario.enterprise:
                    return self.reply(403, {})
                return self.page(scenario.activity, query, 1000)
            if path == "/scheduled_events":
                return self.page(scenario.events, query, 100)
            return self.reply(404, {})

        def page(self, rows, query, cap):
            count = int(query.get("count", 20))
            if not 1 <= count <= cap or query.get("organization") != ORG:
                return self.reply(400, {})
            start = int(query.get("page_token", "p0")[1:])
            more = start + count < len(rows)
            token = f"p{start + count}" if more else None
            if scenario.loop_pages and more:
                token = "p0"
            return self.reply(200, {"collection": rows[start:start + count],
                                    "pagination": {"count": count, "next_page_token": token,
                                                   # wrong on purpose: copies the docs' sample
                                                   "next_page": token and "https://api.calendly.com/activity_log?page_token=" + token}})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
