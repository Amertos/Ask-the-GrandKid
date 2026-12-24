"""Create a demo family for local testing. Run: py scripts/seed.py [--reset]"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import db  # noqa: E402
from app.config import settings  # noqa: E402
from app.service import iso, utcnow  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="delete the local database first")
    args = parser.parse_args()

    if args.reset and settings.db_path.exists():
        settings.db_path.unlink()
    db.init_db()

    with db.connect() as conn:
        existing = conn.execute("SELECT COUNT(*) FROM family").fetchone()[0]
        if existing:
            print("Database already has data. Use --reset to recreate the demo family.")
            return
        now = iso(utcnow())
        cur = conn.execute(
            "INSERT INTO family (name, language, consent_at, created_at) VALUES (?, 'sr', ?, ?)",
            ("Porodica Jovanović (demo)", now, now),
        )
        family_id = cur.lastrowid
        members = [
            ("Milica", "baka", "f", "baka@example.com", "0601112223", 0),
            ("Marko", "unuk", "m", "marko@example.com", "0601234567", 1),
            ("Ana", "unuka", "f", "ana@example.com", "0609876543", 2),
        ]
        for name, role, gender, email, phone, order in members:
            conn.execute(
                "INSERT INTO member (family_id, name, role, gender, email, phone, ask_order, "
                "verified_at, active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)",
                (family_id, name, role, gender, email, phone, order, now),
            )
        conn.commit()
    print("Demo family created (all emails verified, for local testing only):")
    print("  Grandma (sender): baka@example.com")
    print("  Marko:            marko@example.com")
    print("  Ana:              ana@example.com")
    print(f"Database: {settings.db_path}")


if __name__ == "__main__":
    main()
