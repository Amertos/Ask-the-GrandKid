"""Register the Agentboxd inbound webhook for this agent.

Usage (after deploy, with Agentboxd values filled in .env):
    py scripts/register_webhook.py
    py scripts/register_webhook.py https://your-domain.example/hooks/agentboxd

Events: message.received, message.enriched, message.released.
The webhook is limited to AGENTBOXD_INBOX_ID and signed with
AGENTBOXD_WEBHOOK_SECRET, so the app can verify every delivery.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import agentboxd  # noqa: E402
from app.config import settings  # noqa: E402


def main() -> int:
    if not settings.agentboxd_api_key or not settings.agentboxd_inbox_id:
        print("Set AGENTBOXD_API_KEY and AGENTBOXD_INBOX_ID in .env first.")
        return 1
    secret = settings.agentboxd_webhook_secret
    if len(secret) < 16:
        print("Set AGENTBOXD_WEBHOOK_SECRET in .env first (at least 16 characters).")
        return 1
    url = sys.argv[1] if len(sys.argv) > 1 else f"{settings.base_url}/hooks/agentboxd"
    if not url.startswith("https://"):
        print(f"Agentboxd needs a public HTTPS URL. Got: {url}")
        print("Deploy first, or pass the public URL as an argument.")
        return 1
    try:
        result = agentboxd.register_webhook(url, secret=secret)
    except Exception as exc:  # noqa: BLE001
        print(f"Registration failed: {exc}")
        return 1
    print("Webhook registered:")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\nURL: {url}")
    print("Events: message.received, message.enriched, message.released")
    print(f"Inbox: {settings.agentboxd_inbox_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
