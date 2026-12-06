CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    linkedin_url TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    link_code TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS account_links (
    viewer INTEGER NOT NULL REFERENCES accounts(id),
    member INTEGER NOT NULL REFERENCES accounts(id),
    PRIMARY KEY (viewer, member),
    CHECK (viewer <> member)
);
CREATE TABLE IF NOT EXISTS fork_requests (
    id INTEGER PRIMARY KEY,
    requester INTEGER NOT NULL REFERENCES accounts(id),
    recipient INTEGER NOT NULL REFERENCES accounts(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','declined')),
    CHECK (requester <> recipient)
);
CREATE UNIQUE INDEX IF NOT EXISTS active_fork ON fork_requests(requester, recipient)
    WHERE status IN ('pending','approved');
