// Slack connector: users and usage, read-only.
const BASE = "https://slack.com";
const PATHS = { users: "/api/users.list", logins: "/api/team.accessLogs" };
const MAX_TRIES = 4;
const MAX_PAGES = 500;

class ConnectorError extends Error {
  constructor(code, customerMessage) {
    super(code);
    this.code = code;
    this.customerMessage = customerMessage;
  }
}

// Slack answers 200 even when a call fails, so the body is checked too.
function explain(code) {
  if (["invalid_auth", "not_authed", "token_revoked", "token_expired", "account_inactive"].includes(code))
    return "Slack no longer accepts this login. Reconnect the account.";
  if (["missing_scope", "no_permission", "access_denied"].includes(code))
    return "This login cannot read that data. It needs an admin.";
  if (code === "paid_only") return "Slack shares access logs only on paid plans.";
  return "Slack could not answer. Nothing was saved.";
}

function createConnector({ fetch, getCredential, log, sleep }) {
  async function call(path, query) {
    const url = new URL(BASE + path);
    for (const [name, value] of Object.entries(query)) if (value) url.searchParams.set(name, value);
    for (let attempt = 1; attempt <= MAX_TRIES; attempt++) {
      const response = await fetch(url.toString(), {
        method: "GET",
        headers: { Authorization: "Bearer " + (await getCredential()) },
      });
      if (response.status === 429 || response.status >= 500) {
        const wait = Number(response.headers.get("Retry-After")) || 2 ** attempt;
        log("warn", `Slack asked for a pause. Waiting ${wait} seconds.`);
        await sleep(wait);
        continue;
      }
      if (response.status === 401) throw new ConnectorError("invalid_auth", explain("invalid_auth"));
      const body = await response.json();
      if (!response.ok || !body.ok) throw new ConnectorError(body.error || "http_error", explain(body.error));
      return body;
    }
    throw new ConnectorError("ratelimited", "Slack is busy. The sync will try again later.");
  }

  async function everyPage(path, field, size) {
    const rows = [];
    const seen = new Set();
    let cursor = "";
    for (let page = 1; page <= MAX_PAGES; page++) {
      const body = await call(path, { limit: size, cursor });
      rows.push(...(body[field] || []));
      log("info", `Page ${page}: ${(body[field] || []).length} records`);
      cursor = body.response_metadata?.next_cursor || "";
      if (!cursor) return rows;
      if (seen.has(cursor)) break;
      seen.add(cursor);
    }
    throw new ConnectorError("endless_pages", "The data looked wrong, so nothing was saved.");
  }

  return {
    async fetchUsers() {
      const members = await everyPage(PATHS.users, "members", 200);
      return members
        .filter((m) => !m.deleted && !m.is_bot && m.profile?.email)
        .map((m) => ({ id: m.id, email: m.profile.email, name: m.real_name || m.name, role: m.is_admin ? "admin" : "user" }));
    },
    async fetchUsage() {
      const byUser = new Map();
      for (const login of await everyPage(PATHS.logins, "logins", 200)) {
        const row = byUser.get(login.user_id) || { userId: login.user_id, actions: 0, last: 0 };
        row.actions += login.count || 1;
        row.last = Math.max(row.last, login.date_last);
        byUser.set(login.user_id, row);
      }
      return [...byUser.values()].map((r) => ({ userId: r.userId, actions: r.actions, lastActive: new Date(r.last * 1000).toISOString() }));
    },
  };
}
