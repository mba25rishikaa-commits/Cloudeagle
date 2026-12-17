// PagerDuty connector: users and usage, read-only.
const BASE = "https://api.pagerduty.com";
const MAX_TRIES = 4;
const OFFSET_CEILING = 10000; // PagerDuty refuses offset + limit above this.

class ConnectorError extends Error {
  constructor(code, customerMessage) {
    super(code);
    this.code = code;
    this.customerMessage = customerMessage;
  }
}

const MESSAGES = {
  400: "PagerDuty rejected the request. The connector needs to be regenerated.",
  401: "PagerDuty no longer accepts this login. Reconnect the account.",
  403: "This login cannot read that data. It needs an admin, or a plan with Audit Trail.",
};

function createConnector({ fetch, getCredential, log, sleep }) {
  async function call(path, query) {
    const url = new URL(BASE + path);
    for (const [name, value] of Object.entries(query)) if (value !== "") url.searchParams.set(name, value);
    for (let attempt = 1; attempt <= MAX_TRIES; attempt++) {
      const response = await fetch(url.toString(), {
        method: "GET",
        headers: {
          Authorization: "Token token=" + (await getCredential()),
          Accept: "application/vnd.pagerduty+json;version=2",
        },
      });
      if (response.status === 429 || response.status >= 500) {
        const wait = Number(response.headers.get("ratelimit-reset")) || 2 ** attempt;
        log("warn", `PagerDuty asked for a pause. Waiting ${wait} seconds.`);
        await sleep(wait);
        continue;
      }
      if (!response.ok) throw new ConnectorError("http_" + response.status, MESSAGES[response.status] || "PagerDuty could not answer. Nothing was saved.");
      return response.json();
    }
    throw new ConnectorError("rate_limited", "PagerDuty is busy. The sync will try again later.");
  }

  return {
    async fetchUsers() {
      const users = new Map();
      for (let offset = 0, limit = 100; offset + limit <= OFFSET_CEILING; offset += limit) {
        const body = await call("/users", { limit, offset });
        const before = users.size;
        for (const u of body.users) users.set(u.id, { id: u.id, email: u.email, name: u.name, role: u.role });
        log("info", `Page ${offset / limit + 1}: ${body.users.length} records`);
        if (!body.more) return [...users.values()];
        if (users.size === before) break; // a full page with nobody new
      }
      throw new ConnectorError("endless_pages", "The data looked wrong, so nothing was saved.");
    },
    async fetchUsage(since) {
      const byUser = new Map();
      const seen = new Set();
      let cursor = "";
      do {
        const body = await call("/audit/records", { since, limit: 100, cursor });
        for (const record of body.records) {
          const actor = (record.actors || []).find((a) => a.type === "user_reference");
          if (!actor) continue;
          const row = byUser.get(actor.id) || { userId: actor.id, actions: 0, lastActive: "" };
          row.actions += 1;
          if (record.execution_time > row.lastActive) row.lastActive = record.execution_time;
          byUser.set(actor.id, row);
        }
        log("info", `Audit page: ${body.records.length} records`);
        cursor = body.next_cursor || "";
        if (cursor && seen.has(cursor)) throw new ConnectorError("endless_pages", "The data looked wrong, so nothing was saved.");
        seen.add(cursor);
      } while (cursor);
      return [...byUser.values()];
    },
  };
}
