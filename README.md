# Kincheck

**AI can guess. Your family knows.**

*Kin* is family. *Check* is the one question we ask them. That is the whole product.

Grandma gets a mail: *"Grandma, it's Marko, I need €300 fast, don't tell mom."* She doesn't click anything. She just forwards it to the agent.

The agent finds the real Marko and asks him one question: **is this you?**

- **No** → Grandma gets *"don't send money."*
- **Yes** → *"Marko confirmed: €300 to account 160-…"* He has to tick the amount and the account first, no blind yes.
- **Nobody answers** → *"Not confirmed. Call Marko on his old number."*

One forward, one question, one clear answer. No app, no link for grandma to click.

Why would she forward a strange message at all? Because her family asked her to. That is the
whole onboarding: save one address, and use it when a message feels off.

![Judge mode](docs/judge.png)

## Try it

Run it, open `/judge`, press **"No, it wasn't me"** on Marko's phone. It all happens in the browser, no login and no real mails. Page is in English for judges, real mails go out in Serbian so grandma can read them.

<img src="docs/judge-phone.png" alt="Judge mode on a phone" width="320">

## For families

Open `/families` to add a family: grandma's address, then one row per person who can be asked.
Every address gets an email with a link, and nobody is asked anything before they confirm it.
Opening the link only shows a page. The button confirms it, so a mail scanner cannot.

<img src="docs/families.png" alt="Family sign-up form" width="430">
<img src="docs/verify.png" alt="Confirm your address" width="250">

## How it works

![System design](docs/design.svg)

Grandma forwards one mail. Agentboxd turns it into a signed webhook. The agent reads who it claims to be,
checks the vaccine, and asks that real person through a one-time link. Their answer goes back to grandma.

What Marko sees when the agent asks him:

<img src="docs/confirm.png" alt="Confirm page" width="340">

## Run it

Python 3.11+ (I use 3.13).

```bash
py -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
py scripts/seed.py
py -m uvicorn app.main:app --reload
```

Then `/judge`, `/` and `/privacy` on `localhost:8000`.

## Tests

```bash
py -m pytest -q
```

44 of them. They use a temp database and empty mail keys, so a test run can't send real mail. I found that out the hard way.

## Real mail

It uses Agentboxd. Put the keys in `.env`, deploy somewhere with https, then `py scripts/register_webhook.py`. Without keys it just logs mail locally, which is fine for the demo.

Two things that ate my evening: mail from another Agentboxd inbox gets skipped on purpose, and new workspaces hold suspicious mail until a human releases it.

## Deploy

There is a `Dockerfile` at the root. It listens on `$PORT` and keeps the database in `/data`. On Maritime:

```bash
maritime create kincheck --repo https://github.com/Amertos/Ask-the-GrandKid --public
```

Then set the env values from `.env.example` in the dashboard, with `APP_ENV=prod`, strong secrets, `APP_DB_PATH=/data/app.db`, `APP_BASE_URL` set to the public URL and `SEED_DEMO=1` if you want the demo family. Any other host that runs a Dockerfile works the same way.

## Stuff worth knowing

- Confirm link is POST only and single use, so scanners can't confirm anything.
- The vaccine keeps HMAC fingerprints, not account numbers.
- Messages are deleted after 7 days.
- Nothing to install for grandma. One mail address, that's it.

## Eggs

A few comments hide quotes from films and games.

```bash
git grep -n "🥚" -- app
```

No prize. Just a smile.
