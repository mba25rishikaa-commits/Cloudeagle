# AI integration builder

A customer names an app or pastes its API docs. AI writes a read-only connector, a sandbox tests it, and an admin approves it before any data syncs.

- Design: [Figma](https://www.figma.com/design/f5qKq6IrBOsu4eopAEqTaf)
- Safeguards, AI model choice and test cases: [PDF](docs/safeguards-model-and-tests.pdf)
- Prototype: open `index.html` in Chrome or Edge, with no install

## Prototype

Calendly, Slack and PagerDuty are ready examples that run through all six steps: source, review, connect, test, approve and monitor. All people and records are sample data.

Building a connector for any other app needs an AI connection. Opened from a file or on GitHub Pages, the page has none and shows the three examples. Deployed on Vercel with the settings below, it builds connectors live.

## Turn on live AI (Vercel)

1. In Vercel, choose Add New, then Project, and import this repository. Leave the build settings as they are.
2. Under Environment Variables, add `DEMO_CODE` (a word you choose) and at least one AI key.
3. Deploy, then open the site and enter the same code.

| Variable | Needed? | What it does |
| --- | --- | --- |
| `DEMO_CODE` | Yes | Visitors must enter it to build, so strangers cannot spend your AI credit |
| `ANTHROPIC_API_KEY` | One key is enough | Claude Sonnet 5.5, Opus 5.5 and Haiku 5.5 |
| `GEMINI_API_KEY` | One key is enough | Google Gemini |
| `OPENAI_API_KEY` | One key is enough | OpenAI GPT |
| `GEMINI_MODEL`, `OPENAI_MODEL` | No | Use a different model from that provider |

The model menu lists only the models whose key is set. Redeploy after changing a variable. Never put a key in this repository.

`api/ai.js` is the only server code. It keeps the keys private, accepts requests only from this site, checks the access code and limits builds per visitor.

## What each connector covers

API client, login, users and usage, error handling, pagination and logging. Connectors send GET requests only, to one approved address.

| Folder | Contents |
| --- | --- |
| `connectors/calendly` | Python connector, mock API, safety scan and 36 automated checks |
| `connectors/slack` | JavaScript connector, tested in the prototype's sandbox |
| `connectors/pagerduty` | JavaScript connector, tested in the prototype's sandbox |
| `api` | Server function that holds the AI connection |
| `prototype` | Readable source of the scripts inside `index.html` |

Run the Calendly checks:

    cd connectors/calendly
    pip install -r requirements.txt
    python -m pytest -q tests
    python safety_scan.py calendly_connector --host api.calendly.com

## Limits

No connector has been run on a live account yet. Quality for other apps will vary with their docs and has not been measured.

Built by Rishika Agarwal with the help of Claude.
