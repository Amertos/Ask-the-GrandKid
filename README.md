# Ask the Grandkid

**AI can guess. Your family knows.**

Grandma gets a message: “Hi Grandma, it's Marko, send €300.” No link, no app. She forwards it to the family agent. The agent asks the real Marko: “Is this you?” Marko presses **No** → Grandma gets “Do not send money.” Marko presses **Yes** → Grandma gets “Marko confirmed this request: €300 to account …”. Nobody answers → “Not confirmed yet. Call Marko on his old number.”

> **Try it in 30 seconds:** run the app, open `/judge`, press **“No, it wasn't me”** on Marko's phone. No registration, no login, no real emails are sent.

Plan po fazama: [FAZE.md](FAZE.md).

## Status

Day 1–2 skeleton + core flow. Working now:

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
