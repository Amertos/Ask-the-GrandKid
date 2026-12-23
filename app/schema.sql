PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS family (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'sr',
    consent_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS member (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    family_id INTEGER NOT NULL REFERENCES family(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    role TEXT,
    gender TEXT NOT NULL DEFAULT 'm' CHECK (gender IN ('m', 'f')),
    email TEXT NOT NULL,
    phone TEXT,
    ask_order INTEGER NOT NULL DEFAULT 0,
    verified_at TEXT,
    verify_token_hash TEXT,
    verify_expires_at TEXT,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS member_email_idx ON member(email);
CREATE INDEX IF NOT EXISTS member_family_idx ON member(family_id);

CREATE TABLE IF NOT EXISTS verification (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    family_id INTEGER NOT NULL REFERENCES family(id) ON DELETE CASCADE,
    sender_member_id INTEGER NOT NULL REFERENCES member(id),
    claimed_person_id INTEGER REFERENCES member(id),
    message_text TEXT NOT NULL,
    amount TEXT,
    account TEXT,
    hmac_account TEXT,
    hmac_phone TEXT,
    hmac_message TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
