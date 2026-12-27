"""FastAPI app: judge mode, one-time confirm page, inbox webhook."""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import agentboxd, db, families, service
from .config import BASE_DIR, settings
from .security import webhook_secret_ok

logger = logging.getLogger("kincheck")

APP_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
templates.env.globals["base_url"] = settings.base_url
# 🥚 It's dangerous to go alone. Take this one-time link. (The Legend of Zelda)


async def _job_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(service.run_jobs)
        except Exception:  # noqa: BLE001 - keep the scheduler alive
            logger.exception("background job failed")
        await asyncio.sleep(settings.job_interval_seconds)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    task = None
    if settings.run_jobs:
        task = asyncio.create_task(_job_loop())
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="Kincheck", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return response


def _page(request: Request, name: str, context: dict | None = None,
          status_code: int = 200) -> HTMLResponse:
    ctx = {"request": request}
    if context:
        ctx.update(context)
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/")
def index(request: Request):
    return _page(request, "index.html")


@app.get("/judge")
def judge(request: Request):
    return _page(request, "judge.html")


@app.get("/privacy")
def privacy(request: Request):
    return _page(request, "privacy.html")


# ------------------------------------------------------------------ families

@app.get("/families")
def families_page(request: Request):
    return _page(request, "families.html", {
        "form": {},
        "error": None,
        "max_members": families.MAX_MEMBERS,
    })


@app.post("/families")
async def families_submit(request: Request):
    raw = (await request.body()).decode("utf-8", errors="replace")
    form = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
    ip = request.client.host if request.client else "unknown"
    if not families.rate_ok(ip):
        return _page(request, "families.html", {
            "form": form,
            "error": "Too many sign-ups from here. Try again in an hour.",
            "max_members": families.MAX_MEMBERS,
        }, status_code=429)
    try:
        data = families.parse_form(form)
    except families.FormError as exc:
        return _page(request, "families.html", {
            "form": form,
            "error": exc.message,
            "max_members": families.MAX_MEMBERS,
        }, status_code=400)

    with db.connect() as conn:
        families.create_family(conn, data)
    families.note_attempt(ip)
    return _page(request, "message.html", {
        "title": "Check your email",
        "message": "We sent one email to every address you gave. Open the link in each one. "
                   "Until an address is confirmed, that person is never asked about a message.",
    })


@app.get("/verify-member/{token}")
def verify_member_page(request: Request, token: str):
    with db.connect() as conn:
        info = families.preview_member(conn, token)
    if not info["ok"]:
        return _page(request, "message.html",
                     {"title": "Link is not valid", "message": info["message"]},
                     status_code=info["status_code"])
    return _page(request, "verify_member.html", {
        "token": token,
        "member": info["member"],
        "family": info["family"],
    })


@app.post("/verify-member/{token}")
def verify_member_submit(request: Request, token: str):
    with db.connect() as conn:
        result = families.verify_member(conn, token)
    if not result["ok"]:
        return _page(request, "message.html",
                     {"title": "Link is not valid", "message": result["message"]},
                     status_code=result["status_code"])
    return _page(request, "message.html", {
        "title": "Address confirmed",
        "message": f"Thanks, {result['member']['name']}. You will get a question only when "
                   f"someone in {result['family']['name']} forwards a suspicious message.",
    })


# ------------------------------------------------------------------ confirm

@app.get("/confirm/{token}")
def confirm_page(request: Request, token: str):
    with db.connect() as conn:
        info = service.get_confirm_info(conn, token)
    if info["state"] != "pending":
        return _page(request, "message.html",
                     {"title": "Link is not valid", "message": info["message"]},
                     status_code=info["status_code"])
    ver = info["verification"]
    return _page(request, "confirm.html", {
        "token": token,
        "ver": ver,
        "member": info["member"],
        "error": None,
        "form_amount": ver["amount"] or "",
        "form_account": ver["account"] or "",
    })


@app.post("/confirm/{token}")
async def confirm_submit(request: Request, token: str):
    raw = (await request.body()).decode("utf-8", errors="replace")
    form = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
    action = (form.get("action") or "").strip().lower()
    amount = form.get("amount", "")
    account = form.get("account", "")
    confirmed = (form.get("confirm") or "").strip().lower() in ("1", "yes", "on", "true")

    with db.connect() as conn:
        result = service.confirm(conn, token, action, amount, account, confirmed)
        info = service.get_confirm_info(conn, token)

    if result["ok"]:
        if result["status"] == "no":
            msg = "You said this was not you. Your family was notified: do not send money."
        else:
            msg = "You confirmed this request. Your family was notified."
        return _page(request, "message.html", {"title": "Answer sent", "message": msg})

    code = result["status_code"]
    if result["error"] in ("missing_amount_account", "not_confirmed", "bad_action"):
        error_text = {
            "missing_amount_account": "Enter the amount and the account number before confirming.",
            "not_confirmed": "Tick the box to confirm the amount and account.",
            "bad_action": "Choose Yes or No.",
        }[result["error"]]
        if info["state"] == "pending":
            return _page(request, "confirm.html", {
                "token": token,
                "ver": info["verification"],
                "member": info["member"],
                "error": error_text,
                "form_amount": amount,
                "form_account": account,
            }, status_code=code)
        info = {"message": "This link is no longer valid.", "status_code": code}

    return _page(request, "message.html",
                 {"title": "Link is not valid", "message": info["message"]},
                 status_code=code)


# ------------------------------------------------------------------ inbox

@app.post("/hooks/agentboxd")
async def agentboxd_webhook(request: Request):
    """Signed Agentboxd webhook: raw-body HMAC check, then handle the event."""
    raw = await request.body()
    if not settings.agentboxd_webhook_secret:
        raise HTTPException(status_code=503, detail="agentboxd webhook not configured")
    ok = agentboxd.verify_webhook(
        request.headers.get("x-mailroom-signature"),
        request.headers.get("x-mailroom-timestamp"),
        raw,
        settings.agentboxd_webhook_secret,
    )
    if not ok:
        raise HTTPException(status_code=401, detail="invalid signature")
    try:
        event = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="invalid JSON")
    with db.connect() as conn:
        result = service.handle_agentboxd_event(conn, event)
    return {"ok": True, "status": result.get("status")}


@app.post("/ingest")
async def ingest(request: Request):
    provided = request.headers.get("x-webhook-secret", "")
    if not webhook_secret_ok(provided):
        raise HTTPException(status_code=401, detail="invalid webhook secret")
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="invalid JSON")
    from_email = (data.get("from_email") or data.get("from") or data.get("sender") or "").strip()
    text = data.get("text") or data.get("body") or ""
    if not from_email or not isinstance(text, str):
        raise HTTPException(status_code=400, detail="from_email and text are required")
    with db.connect() as conn:
        result = service.handle_inbound(conn, from_email, text, data.get("subject", ""))
    return {"ok": True, "status": result.get("status")}
