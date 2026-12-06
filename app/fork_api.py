"""Authenticated fork requests and confirmed account associations."""
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from app.account_api import require_account
from app.forks import SCOPE, find_member, sync

router = APIRouter(prefix="/personal/api")


class Link(BaseModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Decision(BaseModel):
    status: Literal["approved", "declined"]
    authorized: bool = False


@router.get("/membership/{person_id}")
def membership(request: Request, person_id: int):
    account = require_account(request)
    member = find_member(request.app.state.accounts, request.state.personal, account, person_id)
    return {"registered": member is not None, "linked": bool(member and member["linked"]),
            "status": member["status"] if member else None}


@router.post("/membership/{person_id}")
def link(request: Request, person_id: int, form: Link):
    account = require_account(request)
    accounts = request.app.state.accounts
    member = find_member(accounts, request.state.personal, account, person_id)
    with accounts.connect(write=True) as conn:
        saved = conn.execute("SELECT link_code FROM accounts WHERE id=?", (member["id"],)).fetchone() if member else None
        if not saved or not secrets.compare_digest(saved["link_code"].encode(), form.code.encode()):
            raise HTTPException(422, "The confirmation code does not match this profile")
        conn.execute("INSERT OR IGNORE INTO account_links VALUES (?,?)", (account["id"], member["id"]))
    return {"linked": True}


@router.get("/forks")
def list_forks(request: Request):
    account = require_account(request)
    with request.app.state.accounts.connect() as conn:
        result = {}
        for side, other in (("incoming", "requester"), ("sent", "recipient")):
            own = "recipient" if other == "requester" else "requester"
            rows = conn.execute(
                f"SELECT f.id,CASE WHEN m.request_id IS NOT NULL THEN 'removed' WHEN r.request_id IS NOT NULL THEN 'revoked' ELSE f.status END AS status,"
                f"f.created_at,r.revoked_at,a.name,a.linkedin_url FROM fork_requests f "
                f"JOIN accounts a ON a.id=f.{other} LEFT JOIN fork_revocations r ON r.request_id=f.id "
                f"LEFT JOIN fork_removals m ON m.request_id=f.id WHERE f.{own}=? ORDER BY f.id DESC",
                (account["id"],),
            )
            result[side] = [dict(row, scope=SCOPE) for row in rows]
    return result


@router.post("/forks/profile/{person_id}", status_code=201)
def send(request: Request, person_id: int):
    account = require_account(request)
    accounts = request.app.state.accounts
    member = find_member(accounts, request.state.personal, account, person_id)
    if not member or not member["linked"]:
        raise HTTPException(403, "Confirm the connection's account before requesting a fork")
    return create_request(accounts, account["id"], member["id"])


@router.post("/forks/{request_id}/request-again", status_code=201)
def request_again(request: Request, request_id: int):
    account = require_account(request)
    accounts = request.app.state.accounts
    with accounts.connect() as conn:
        prior = conn.execute(
            "SELECT recipient FROM fork_requests f JOIN fork_removals m ON m.request_id=f.id "
            "WHERE f.id=? AND f.requester=?", (request_id, account["id"]),
        ).fetchone()
    if not prior:
        raise HTTPException(404, "Removed fork not found")
    return create_request(accounts, account["id"], prior["recipient"])


def create_request(accounts, requester, recipient):
    with accounts.connect(write=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM fork_requests f LEFT JOIN fork_revocations r ON r.request_id=f.id "
            "WHERE f.requester=? AND f.recipient=? AND f.status IN ('pending','approved') AND r.request_id IS NULL",
            (requester, recipient),
        ).fetchone()
        if exists:
            raise HTTPException(409, "A pending or approved fork already exists")
        result = conn.execute("INSERT INTO fork_requests(requester,recipient) VALUES (?,?)",
                              (requester, recipient))
        return {"id": result.lastrowid, "status": "pending"}


@router.post("/forks/{request_id}/decision")
def decide(request: Request, request_id: int, form: Decision):
    account = require_account(request)
    accounts = request.app.state.accounts
    with accounts.connect(write=True) as conn:
        item = conn.execute("SELECT * FROM fork_requests WHERE id=? AND recipient=?",
                            (request_id, account["id"])).fetchone()
        if not item:
            raise HTTPException(404, "Incoming fork request not found")
        if conn.execute("SELECT 1 FROM fork_revocations WHERE request_id=?", (request_id,)).fetchone():
            raise HTTPException(409, "This fork has been revoked")
        if item["status"] != "pending" and item["status"] != form.status:
            raise HTTPException(409, "The request has already been decided")
        if form.status == "approved" and not form.authorized:
            raise HTTPException(422, "Confirm you are authorized to share the eligible connections")
        conn.execute("UPDATE fork_requests SET status=? WHERE id=?", (form.status, request_id))
    if form.status == "approved":
        sync(accounts, item["requester"], request_id)
    return {"status": form.status}


@router.post("/forks/{request_id}/revoke")
def revoke(request: Request, request_id: int):
    return close_fork(request, request_id, removed=False)


@router.post("/contributors/{request_id}/remove")
def remove(request: Request, request_id: int):
    return close_fork(request, request_id, removed=True)


def close_fork(request, request_id, *, removed):
    account = require_account(request)
    accounts = request.app.state.accounts
    party = "requester" if removed else "recipient"
    with accounts.connect(write=True) as conn:
        item = conn.execute(f"SELECT requester,status FROM fork_requests WHERE id=? AND {party}=?",
                            (request_id, account["id"])).fetchone()
        if not item:
            raise HTTPException(404, "Fork request not found")
        if item["status"] != "approved":
            raise HTTPException(409, "Only approved forks can be closed")
        closed = conn.execute("INSERT OR IGNORE INTO fork_revocations(request_id) VALUES (?)",
                              (request_id,)).rowcount
        if removed and closed:
            conn.execute("INSERT INTO fork_removals VALUES (?)", (request_id,))
        was_removed = conn.execute("SELECT 1 FROM fork_removals WHERE request_id=?", (request_id,)).fetchone()
    sync(accounts, item["requester"])
    return {"status": "removed" if was_removed else "revoked"}


@router.get("/contributors")
def contributors(request: Request):
    items = [item for item in list_forks(request)["sent"] if item["status"] == "approved"]
    with request.state.personal.connect() as conn:
        saved = {row["request_id"]: dict(row) for row in conn.execute("SELECT * FROM fork_sync")}
    return [
        {**item, **saved.get(item["id"], {}), "sync_status": "Synced" if item["id"] in saved else "Awaiting sync"}
        for item in items
    ]


@router.post("/contributors/{request_id}/sync")
def synchronize(request: Request, request_id: int):
    sync(request.app.state.accounts, require_account(request)["id"], request_id)
    return {"ok": True}
