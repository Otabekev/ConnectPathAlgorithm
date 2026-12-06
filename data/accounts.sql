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
CREATE TABLE IF NOT EXISTS fork_revocations (
    request_id INTEGER PRIMARY KEY REFERENCES fork_requests(id),
    revoked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TRIGGER IF NOT EXISTS one_active_fork_request
BEFORE INSERT ON fork_requests
WHEN NEW.status IN ('pending','approved') AND EXISTS (
    SELECT 1 FROM fork_requests f LEFT JOIN fork_revocations r ON r.request_id=f.id
    WHERE f.requester=NEW.requester AND f.recipient=NEW.recipient
    AND f.status IN ('pending','approved') AND r.request_id IS NULL
)
BEGIN
    SELECT RAISE(ABORT, 'A pending or approved fork already exists');
END;
CREATE INDEX IF NOT EXISTS fork_request_parties ON fork_requests(requester, recipient, status);
DROP INDEX IF EXISTS active_fork;
CREATE TABLE IF NOT EXISTS fork_removals (
    request_id INTEGER PRIMARY KEY REFERENCES fork_revocations(request_id)
);
