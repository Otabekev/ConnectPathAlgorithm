"""Accounts, opaque sessions, and user-specific network storage."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import secrets
import time

from fastapi import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from app.personal import PersonalStore
from engine.db import get_connection

COOKIE = "connectpath_session"
SESSION_AGE = 14 * 24 * 60 * 60
SCHEMA = (Path(__file__).resolve().parents[1] / "data" / "accounts.sql").read_text()
DUMMY_PASSWORD = generate_password_hash(secrets.token_hex(20))


def digest(token):
    return sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, legacy_path):
        self.directory = Path(legacy_path).with_suffix(".accounts")

    @contextmanager
    def connect(self, write=False):
        self.directory.mkdir(parents=True, exist_ok=True)
        conn = get_connection(self.directory / "accounts.db")
        try:
            conn.executescript(SCHEMA)
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def store(self, account_id):
        return PersonalStore(self.directory / f"user-{account_id}.db")

    def register(self, name, email, url, password):
        password_hash = generate_password_hash(password)
        with self.connect(write=True) as conn:
            if conn.execute("SELECT 1 FROM accounts WHERE email = ? OR linkedin_url = ?", (email, url)).fetchone():
                raise HTTPException(409, "That email or LinkedIn profile is already registered")
            account = conn.execute(
                "INSERT INTO accounts(id,name,email,linkedin_url,password_hash,link_code) "
                "VALUES (?,?,?,?,?,?) RETURNING id,name,email,linkedin_url,link_code",
                (secrets.randbelow(2**52) + 1, name, email, url, password_hash, secrets.token_urlsafe(18)),
            ).fetchone()
            with self.store(account["id"]).connect(write=True) as network:
                owner = network.execute("INSERT INTO profiles(name,profile_url) VALUES (?,?)",
                                        (name, url)).lastrowid
                network.execute("UPDATE settings SET owner_id = ?", (owner,))
            return dict(account)

    def login(self, email, password):
        with self.connect() as conn:
            saved = conn.execute("SELECT * FROM accounts WHERE email = ?", (email,)).fetchone()
        if not check_password_hash(saved["password_hash"] if saved else DUMMY_PASSWORD, password) or saved is None:
            raise HTTPException(401, "Email or password is incorrect")
        return saved["id"]

    def session(self, account_id):
        token = secrets.token_urlsafe(32)
        with self.connect(write=True) as conn:
            now = int(time.time())
            conn.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
            conn.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), account_id, now + SESSION_AGE))
        return token

    def authenticate(self, token):
        if not token or len(token) > 100:
            return None
        with self.connect() as conn:
            row = conn.execute(
                "SELECT a.id,a.name,a.email,a.linkedin_url,a.link_code FROM accounts a "
                "JOIN sessions s ON s.account_id = a.id WHERE s.token_hash = ? AND s.expires > ?",
                (digest(token), int(time.time())),
            ).fetchone()
            return dict(row) if row else None

    def logout(self, token):
        if token:
            with self.connect(write=True) as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash = ?", (digest(token),))
