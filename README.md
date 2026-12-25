# Ask the Grandkid

**AI can guess. Your family knows.**

Grandma gets a message: “Hi Grandma, it's Marko, send €300.” No link, no app. She forwards it to the family agent. The agent asks the real Marko: “Is this you?” Marko presses **No** → Grandma gets “Do not send money.” Marko presses **Yes** → Grandma gets “Marko confirmed this request: €300 to account …”. Nobody answers → “Not confirmed yet. Call Marko on his old number.”

> **Try it in 30 seconds:** run the app, open `/judge`, press **“No, it wasn't me”** on Marko's phone. No registration, no login, no real emails are sent.

Plan po fazama: [FAZE.md](FAZE.md).

## Status

Day 1–2-3 skeleton + core flow. Working now:

- `POST /ingest` — inbox webhook (secret protected). Unknown senders are ignored silently.
- Core flow: forward → find claimed person → ask verified family member → DA / NE / no answer → reply to grandma.
- Precise DA: the member confirms the **amount and account**; the reply says exactly what was confirmed, never “It's safe”.
- Unclear identity (“Grandma, it's me”): agent asks grandma “Who do you think this looks like?” instead of guessing.
- One-time expiring link; `GET /confirm/:token` only shows the page; `POST` confirms.
- HMAC-SHA256 fingerprints for the family vaccine; warning to another family reveals nothing about the first family.
- Timeout escalation to the next member, then fallback “call Marko on his old number”.
- 7-day deletion job, rate limit, webhook secret, prompt-injection-safe rule parser.
- `/judge` — two-phone simulation with NE, DA (with amount + account tick), no answer and unclear-name scenario.
- Accessibility: large text, keyboard focus, contrast, screen-reader friendly, reduced motion.

Agentboxd email is wired: `POST /hooks/agentboxd` receives signed webhook events and `app/mail.py` sends through the Agentboxd API. It turns on when the `AGENTBOXD_*` values in `.env` are set; without them the local dev outbox is used. The Agentboxd inbox is `ask-the-grandkid@homingbox.net`. The real flow was tested with Gmail on 25.12: a forwarded scam message → “Is this you?” email → **No** → “Ne šalji novac.” reply. Still to do: Maritime deploy, screenshots/OCR, link check, public family registration, LLM extraction.

## Run locally

Requires Python 3.11+ (tested on 3.13).

```bash
py -m venv .venv
.venv\Scripts\activate            # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env              # change APP_SECRET_KEY and WEBHOOK_SECRET
py scripts/seed.py                # demo family (local testing only)
py -m uvicorn app.main:app --reload
```

`.env` in the project root is loaded automatically at startup; real environment variables take priority over it.

Open:

- http://localhost:8000/judge — judge mode (start here)
- http://localhost:8000/ — landing page
- http://localhost:8000/privacy — what is stored

### Try the core flow locally

With the seeded demo family (emails are verified only for local dev):

```bash
curl -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: <WEBHOOK_SECRET from .env>" \
  -d '{"from_email":"baka@example.com","text":"Bako, ja sam Marko, hitno mi treba 300€ na račun 160-1234567890123-12."}'
```

The outbound email (with the one-time confirm link) is logged and kept in memory by the dev mailer. Open the link, press **No** → grandma's “Ne šalji novac.” email is logged.

## Real email (Agentboxd)

`app/agentboxd.py` connects the app to [Agentboxd](https://agentboxd.com) (an email inbox and API for agents).

1. Create an Agentboxd account (all team members must be 16+) and an inbox. Create an API key with the **Send & read** preset (`messages:send`, `messages:read`).
2. Put these values in `.env` (never in git):

   ```ini
   AGENTBOXD_API_KEY=mr_...
   AGENTBOXD_INBOX_ID=<inbox id>
   AGENTBOXD_WEBHOOK_SECRET=<random value, at least 16 characters>
   AGENTBOXD_BASE_URL=https://api.agentboxd.com
   APP_BASE_URL=https://<your-public-domain>
   ```

3. Deploy so the app has a public HTTPS URL, then register the inbound webhook:

   ```bash
   py scripts/register_webhook.py
   ```

   This creates `https://<APP_BASE_URL>/hooks/agentboxd` for events `message.received`, `message.enriched` and `message.released`, limited to your inbox, signed with `AGENTBOXD_WEBHOOK_SECRET`. You can also add it in the Agentboxd dashboard with the same URL and secret.
4. Send a test email from the grandma address to the agent inbox. The agent checks `X-Mailroom-Signature` against the raw body, handles each message id once, ignores withheld content until it is released, skips auto-replies, bounces and SPF/DMARC failures, and runs the same flow. `/ingest` is not needed for this path.
5. Replies and the “Is this you?” email go through `POST /v1/inboxes/{AGENTBOXD_INBOX_ID}/messages/send`. If a send fails, the error is logged and recorded on the message in `OUTBOX`; the flow does not crash.

Without `AGENTBOXD_API_KEY` and `AGENTBOXD_INBOX_ID`, `app/mail.py` keeps using the local dev outbox. `/hooks/agentboxd` answers 503 until `AGENTBOXD_WEBHOOK_SECRET` is set.

Note: mail sent from another Agentboxd inbox arrives with `channel: "agent"` and is skipped on purpose; a real test must come from a normal mailbox (for example Gmail). Also, new Agentboxd workspaces screen agent mail: suspicious mail is held (`message.withheld`) and only a person releasing it in the dashboard (or a key with `messages:release`) delivers `message.released` with the content. Turn off **Agents get only screened mail** in Agentboxd Settings if every forwarded message should reach the agent right away.

## Test

```bash
py -m pytest -q
```

Covers: webhook secret, silent ignore of unknown senders, single-use POST confirm, precise DA rule, timeout escalation and fallback, unclear name question, vaccine without leaking family data, prompt injection, HMAC determinism, 7-day cleanup, rate limit, rule extraction, Agentboxd signature/timestamp checks, event dedup, withheld/auto-reply/spoof skipping, HTML fallback, outbound Agentboxd request and error handling, webhook registration payload (37 tests).

## How it works

```
Grandma's email ──▶ Agentboxd ──▶ POST /hooks/agentboxd (signed) or POST /ingest (webhook secret)
                       │
                       ├─ sender must be a registered, verified family member
                       ├─ extract claimed name / amount / account (rule parser, untrusted input)
                       ├─ vaccine fingerprint lookup (HMAC); generic warning if another family reported it
                       ├─ identity unclear → ask grandma “Who does it look like?”
                       ├─ ask the real member: “Is this you?” (one-time link, 24h)
                       │     ├─ NE → “Ne šalji novac.” + vaccine
                       │     ├─ DA → “Marko je potvrdio ovaj zahtev: <amount> to <account>.”
                       │     └─ no answer 15 min → ask next member → fallback “Pozovi Marka na stari broj …”
                       └─ background job every minute: timeouts, escalation, cleanup after 7 days
```

## Project structure

```
app/
  main.py       FastAPI routes: /, /judge, /privacy, /confirm/:token, /hooks/agentboxd, /ingest, /health
  service.py    core flow, timeouts, vaccine, cleanup, webhook dedup
  extract.py    rule-based name/amount/account/phone extraction (no LLM needed)
  security.py   HMAC fingerprints, token hashing, webhook check
  agentboxd.py  Agentboxd: signature check, event parsing, send API, webhook registration
  db.py         SQLite helpers
  schema.sql    tables: family, member, verification, verification_ask, vaccine, processed_message
  mail.py       outgoing mail: Agentboxd when configured, else dev outbox
  templates/    index, judge, confirm, message, privacy
  static/       style.css, judge.js
scripts/seed.py             demo family for local tests
scripts/register_webhook.py register the Agentboxd inbound webhook
tests/          pytest suite
```

## Configuration

See `.env.example`. Secrets stay in env only, never in git.

- `APP_ENV=prod` refuses weak/empty webhook secrets.
- `TOKEN_TTL_HOURS` (default 24), `ASK_TIMEOUT_MINUTES` (default 15), `RETENTION_DAYS` (7), `RATE_LIMIT_PER_HOUR` (10).
- `AGENTBOXD_API_KEY`, `AGENTBOXD_INBOX_ID`, `AGENTBOXD_WEBHOOK_SECRET`, `AGENTBOXD_BASE_URL` (default `https://api.agentboxd.com`), `AGENTBOXD_TIMEOUT_SECONDS` (15). With no key and inbox, email stays in the dev outbox.
- `.env` is loaded automatically; real environment variables win.
- Background jobs run every minute; disable with `RUN_JOBS=0`.

## Security and privacy notes

- Confirmation is POST-only; opening a link (email scanners) never confirms.
- Token is stored as SHA-256; old token is invalidated when the question moves to the next member.
- First answer wins; later answers get “link already used”.
- Account/phone numbers in the vaccine are only HMAC-SHA256 fingerprints; other families only see a generic warning.
- Ingest requires `X-Webhook-Secret`; unregistered/unverified senders get no processing and no reply.
- Agentboxd webhooks: HMAC-SHA256 signature checked against the raw body with a 5-minute timestamp window (`X-Mailroom-Signature`); without a valid signature the route returns 401. Mail with `spf-fail`/`dmarc-fail`, bounce reports, auto-replies, auto-forwarded copies, agent-channel mail and withheld content is skipped.
- One Agentboxd message id is handled at most once, even when `message.received`, `message.enriched` and `message.released` all arrive.
- Outbound mail errors are recorded on the message and never crash the confirmation flow.
- Message text is untrusted data: the rule parser only extracts fields and cannot execute instructions from it.
- Messages and screenshots are deleted after 7 days; contacts are used only inside the family.

## Pending integrations (next days)

- **Agentboxd**: create the inbox/key in `.env` and register the webhook on the deployed HTTPS URL (`py scripts/register_webhook.py`). The code path is ready.
- **Maritime**: deploy the agent and document logs/screenshot.
- Screenshots/OCR, link check, public registration with email verification.
- Demo video (60–90 s, English captions, no voice) and Devpost submission.
