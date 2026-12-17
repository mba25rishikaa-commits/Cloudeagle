# AI integration builder

A customer names an app or pastes its API docs. AI writes a read-only connector, a sandbox tests it, and an admin approves it before any data syncs.

- Design: [Figma](https://www.figma.com/design/f5qKq6IrBOsu4eopAEqTaf)
- Safeguards, AI model choice and test cases: [PDF](docs/safeguards-model-and-tests.pdf)
- Prototype: open `index.html` in Chrome or Edge, with no install

## Prototype

Calendly, Slack and PagerDuty are ready examples that run through all six steps: source, review, connect, test, approve and monitor. All people and records are sample data.

Building a connector for any other app uses Claude, so it works only where the page runs on claude.ai. There you can choose Claude Sonnet 5.5, Opus 5.5 or Haiku 5.5.

## What each connector covers

API client, login, users and usage, error handling, pagination and logging. Connectors send GET requests only, to one approved address.

| Folder | Contents |
| --- | --- |
| `connectors/calendly` | Python connector, mock API, safety scan and 36 automated checks |
| `connectors/slack` | JavaScript connector, tested in the prototype's sandbox |
| `connectors/pagerduty` | JavaScript connector, tested in the prototype's sandbox |
| `prototype` | Readable source of the scripts inside `index.html` |

Run the Calendly checks:

    cd connectors/calendly
    pip install -r requirements.txt
    python -m pytest -q tests
    python safety_scan.py calendly_connector --host api.calendly.com

## Limits

No connector has been run on a live account yet. Quality for other apps will vary with their docs and has not been measured.

Built by Rishika Agarwal with the help of Claude.
