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

from . import agentboxd, db, service
from .config import BASE_DIR, settings
from .security import webhook_secret_ok

logger = logging.getLogger("askthegrandkid")

APP_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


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


app = FastAPI(title="Ask the Grandkid", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")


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
