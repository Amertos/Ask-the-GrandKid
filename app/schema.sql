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
        CHECK (status IN ('pending', 'yes', 'no', 'timeout', 'clarify', 'ignored')),
    token_hash TEXT,
    token_expires_at TEXT,
    used_at TEXT,
    asked_member_id INTEGER REFERENCES member(id),
    ask_order INTEGER,
    ask_expires_at TEXT,
    answer_amount TEXT,
    answer_account TEXT,
    created_at TEXT NOT NULL,
    delete_at TEXT
);

CREATE INDEX IF NOT EXISTS verification_status_idx ON verification(status, ask_expires_at);
CREATE INDEX IF NOT EXISTS verification_token_idx ON verification(token_hash);
CREATE INDEX IF NOT EXISTS verification_sender_idx ON verification(sender_member_id, created_at);

CREATE TABLE IF NOT EXISTS verification_ask (
    verification_id INTEGER NOT NULL REFERENCES verification(id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    asked_at TEXT NOT NULL,
    PRIMARY KEY (verification_id, member_id)
);

CREATE TABLE IF NOT EXISTS vaccine (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    family_id INTEGER NOT NULL REFERENCES family(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('account', 'phone', 'message')),
    hmac_value TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (kind, hmac_value, family_id)
);

CREATE INDEX IF NOT EXISTS vaccine_value_idx ON vaccine(kind, hmac_value);

CREATE TABLE IF NOT EXISTS processed_message (
    message_id TEXT PRIMARY KEY,
    processed_at TEXT NOT NULL
);
