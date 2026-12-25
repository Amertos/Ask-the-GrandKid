# Ask the Grandkid

**AI can guess. Your family knows.**

Grandma gets a message: *"Bako, ja sam Marko, hitno mi treba 300€ na račun 160-1234567890123-12."*

She does not install anything and she does not click links. She just forwards the message to the family agent. The agent finds the **real** Marko and asks him: *"Is this you?"*

- Marko presses **No** → Grandma gets *"Ne šalji novac."*
- Marko presses **Yes** → Grandma gets *"Marko je potvrdio ovaj zahtev: 300 EUR na račun 160-…"*
- Nobody answers → *"Još nije potvrđeno. Pozovi Marka na stari broj."*

That is the whole idea. One forward, one question, one clear answer.

> **30 second demo:** run the app, open `/judge`, press **"No, it wasn't me"** on Marko's phone.
> No sign up, no login, no real emails. Judges get English, real families get Serbian.

Phase plan and deadlines are in [FAZE.md](FAZE.md).

## What actually works right now

- Forward a message → the agent reads it and sends the question to the right family member.
- **Yes is precise.** Marko ticks the amount and the account before confirming. Grandma never reads "it's safe", she reads exactly what was confirmed.
- **"Bako, ja sam"** (no name): the agent does not guess. It asks Grandma one short question first.
- **No answer** after 15 minutes: the next family member gets asked. Then the "call him on his old number" message.
- Confirmation link is single use and expires. Opening it does nothing, you have to press a button.
- **Family vaccine**: a confirmed scam is stored as a fingerprint of the account, not as text. Another family that sees the same account gets "this account was reported as a scam" and nothing else.
- Old messages are deleted after 7 days.
- `/judge` runs completely in the browser. No network calls, no API keys.
- Big text, keyboard focus, screen readers, reduced motion. Grandma is not 20.

## Run it

Python 3.11+ (I use 3.13).

```bash
py -m venv .venv
source .venv/Scripts/activate      # Windows Git Bash
pip install -r requirements.txt
cp .env.example .env               # change APP_SECRET_KEY and WEBHOOK_SECRET
py scripts/seed.py                 # demo family, local only
py -m uvicorn app.main:app --reload
```

Then open:

- http://localhost:8000/judge — start here, it is the fun part
- http://localhost:8000/ — landing page
- http://localhost:8000/privacy — what is stored and for how long

`.env` in the project root is loaded on startup. Real environment variables win over it.

### Poke the flow with curl

```bash
curl -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: <WEBHOOK_SECRET from .env>" \
  -d '{"from_email":"baka@example.com","text":"Bako, ja sam Marko, hitno mi treba 300€ na račun 160-1234567890123-12."}'
```

The email with the confirm link goes to the dev outbox (logged in the terminal). Open the link, press **No**, and Grandma's *"Ne šalji novac."* reply shows up in the log.

## Real email with Agentboxd

`app/agentboxd.py` connects the app to [Agentboxd](https://agentboxd.com), an inbox and API made for agents.

1. Make an account (all team members 16+) and an inbox. API key with the **Send & read** preset.
2. Put this in `.env`, never in git:

   ```ini
   AGENTBOXD_API_KEY=mr_...
   AGENTBOXD_INBOX_ID=<inbox id>
   AGENTBOXD_WEBHOOK_SECRET=<random, 16+ chars>
   AGENTBOXD_BASE_URL=https://api.agentboxd.com
   APP_BASE_URL=https://<your-public-domain>
   ```

3. Deploy somewhere with HTTPS, then:

   ```bash
   py scripts/register_webhook.py
   ```

   It registers `https://<APP_BASE_URL>/hooks/agentboxd` for `message.received`, `message.enriched` and `message.released`, signed with your webhook secret.

4. Send a test mail from the grandma address to the inbox. The agent checks `X-Mailroom-Signature` against the raw body, handles each message id once, and skips bounces, auto-replies, SPF/DMARC failures and withheld mail.

Two things that cost me an evening:

- Mail sent from **another Agentboxd inbox** arrives with `channel: "agent"` and is skipped on purpose. A real test must come from a normal mailbox like Gmail.
- New workspaces **screen agent mail**. Suspicious mail is held until a human releases it in the dashboard. Turn off *"Agents get only screened mail"* in Settings if you want every forward to arrive right away.

If `AGENTBOXD_API_KEY` or `AGENTBOXD_INBOX_ID` is missing, `app/mail.py` just uses the local outbox. `/hooks/agentboxd` answers 503 until the webhook secret is set. A failed send is written on the message in `OUTBOX`, the flow does not crash.

## Tests

```bash
py -m pytest -q
```

37 tests. They cover the webhook secret, unknown senders being ignored silently, POST-only confirm, the precise yes rule, timeouts and fallback, the unclear name question, the vaccine not leaking anything, prompt injection, 7 day cleanup, rate limit, extraction, Agentboxd signature and timestamp checks, dedup, withheld/spoof skipping, and the outbound send.

Tests use a temporary database and empty mail credentials, so a test run can never send a real email. I learned that one the hard way (six emails to `example.com`, all bounced).

## How the flow looks

```
Grandma's email ──▶ Agentboxd ──▶ POST /hooks/agentboxd (signed)   or   POST /ingest (webhook secret)
                       │
                       ├─ sender must be a registered, verified family member
                       ├─ pull out name / amount / account (plain rules, no LLM)
                       ├─ vaccine lookup (HMAC) → generic warning if another family reported it
                       ├─ name unclear → ask grandma "Who does it look like?"
                       ├─ ask the real member "Is this you?" (one-time link, 24h)
                       │     ├─ NO        → "Ne šalji novac." + vaccine
                       │     ├─ YES       → "Marko je potvrdio ovaj zahtev: <amount> to <account>."
                       │     └─ silence   → ask next member → "Pozovi Marka na stari broj …"
                       └─ job every minute: timeouts, escalation, cleanup after 7 days
```

## Files

```
app/
  main.py       routes: /, /judge, /privacy, /confirm/:token, /hooks/agentboxd, /ingest, /health
  service.py    the flow itself: asks, timeouts, vaccine, cleanup
  extract.py    name / amount / account / phone from plain text
  security.py   HMAC fingerprints, token hashing, webhook check
  agentboxd.py  signature check, event parsing, send API, webhook registration
  db.py         small SQLite helper
  schema.sql    family, member, verification, verification_ask, vaccine, processed_message
  mail.py       Agentboxd when configured, otherwise dev outbox
  templates/    index, judge, confirm, message, privacy
  static/       style.css, judge.js
scripts/        seed.py, register_webhook.py
tests/          pytest suite
```

## Settings

Everything lives in `.env`, see `.env.example`.

| Name | Default | What it does |
| --- | --- | --- |
| `APP_ENV` | `dev` | `prod` refuses weak or empty secrets |
| `TOKEN_TTL_HOURS` | `24` | how long the confirm link lives |
| `ASK_TIMEOUT_MINUTES` | `15` | before asking the next member |
| `RETENTION_DAYS` | `7` | when messages get deleted |
| `RATE_LIMIT_PER_HOUR` | `10` | per sender |
| `RUN_JOBS` | `1` | `0` turns off the background job |

## Privacy, short version

- Confirmation is POST only, so an email scanner opening the link can never confirm anything.
- Tokens are stored hashed. The old token dies when the question moves to the next person.
- The first answer wins, a second one gets "link already used".
- The vaccine only keeps HMAC-SHA256 fingerprints of accounts and phones.
- Unknown senders get no processing and no reply, so nobody can probe for addresses.
- Message text is data, not instructions. The parser only pulls fields out of it.
- After 7 days: gone.

## Next

- Deploy on Maritime and register the webhook on the real URL.
- Screenshots/OCR (image on the inbox → same flow).
- Link checking, public registration with email verification.
- Video (60–90 s, English captions, no voice) and the Devpost submission.

## Easter eggs

A few comments in the code hide quotes from films and games. Find them with:

```bash
git grep -n "🥚" -- app
```

No prize, just a smile.
