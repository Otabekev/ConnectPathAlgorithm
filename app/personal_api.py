"""Personal-only HTTP endpoints. Import confirmation binds data to its preview."""
import hashlib
import hmac
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, StringConstraints

from app.import_csv import MAX_FILE, profile_url
from app.forks import authorize_import, publish
from app.personal import add_evidence, merge_import, remove_linkedin_import, require_person, settings
from engine.paths import edge_key

router = APIRouter(prefix="/personal/api")
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
OptionalText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None


class ProfileInput(BaseModel):
    name: Name
    company: OptionalText = None
    position: OptionalText = None
    profile_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2048)] | None = None


class EdgeInput(BaseModel):
    source: int
    target: int


class ImportInput(BaseModel):
    kind: Literal["linkedin", "custom"]
    dataset: Name
    people_csv: str = Field(max_length=MAX_FILE)
    edges_csv: str = Field(default="", max_length=MAX_FILE)
    owner_key: OptionalText = None
    owner_id: int | None = None
    shareable: bool = False


class ManualImportRemoval(BaseModel):
    dataset: Name


class Confirmation(ImportInput):
    token: str


def store(request):
    return request.state.personal


def signature(request, draft, revision):
    body = f"{request.state.account['id']}:{revision}\n{draft.model_dump_json(exclude={'token'})}"
    return hmac.new(request.app.state.import_secret, body.encode(), hashlib.sha256).hexdigest()


def preview_report(conn, draft):
    return merge_import(conn, draft.kind, draft.dataset, draft.people_csv,
                        draft.edges_csv, draft.owner_key, draft.owner_id)


@router.post("/import/preview")
def preview(request: Request, draft: ImportInput):
    with store(request).connect(preview=True) as conn:
        report = preview_report(conn, draft)
        report["token"] = signature(request, draft, settings(conn)["revision"]) if not report["errors"] else None
        return report


@router.post("/import/confirm")
def confirm(request: Request, draft: Confirmation, background_tasks: BackgroundTasks):
    with store(request).connect(write=True) as conn:
        expected = signature(request, draft, settings(conn)["revision"])
        if not hmac.compare_digest(expected.encode(), draft.token.encode()):
            raise HTTPException(409, "Preview expired or the network changed. Preview the file again.")
        report = preview_report(conn, draft)
        if report["errors"]:
            raise HTTPException(422, report["errors"])
        if draft.shareable:
            authorize_import(conn, draft, request.state.account)
    if draft.shareable:
        background_tasks.add_task(publish, request.app.state.accounts, request.state.account["id"])
    return report


@router.get("/manage")
def management(request: Request):
    with store(request).connect() as conn:
        evidence = [dict(r) for r in conn.execute("SELECT * FROM evidence ORDER BY source, target, origin")]
        owners = {}
        for row in conn.execute("SELECT * FROM evidence_contributors ORDER BY owner_id"):
            key = (row["source"], row["target"], row["origin"])
            owners.setdefault(key, []).append(row["owner_id"])
        for row in evidence:
            key = (row["source"], row["target"], row["origin"])
            if key in owners:
                row["contributor_ids"] = owners[key]
        hubs = [row[0] for row in conn.execute("SELECT hub_id FROM fork_sync WHERE hub_id IS NOT NULL")]
        return {"owner_id": settings(conn)["owner_id"], "fork_hubs": hubs,
                "profiles": [dict(r) for r in conn.execute("SELECT * FROM profiles ORDER BY id")],
                "relationships": [dict(r) for r in conn.execute("SELECT * FROM relationships ORDER BY source, target")],
                "evidence": evidence}


@router.post("/profiles", status_code=201)
def create_profile(request: Request, profile: ProfileInput):
    with store(request).connect(write=True) as conn:
        result = conn.execute("INSERT INTO profiles(name, company, position, profile_url) VALUES (?, ?, ?, ?)",
                              (profile.name, profile.company or None, profile.position or None,
                               profile_url(profile.profile_url)))
        return {"id": result.lastrowid}


@router.put("/profiles/{person_id}")
def update_profile(request: Request, person_id: int, profile: ProfileInput):
    with store(request).connect(write=True) as conn:
        require_person(conn, person_id)
        conn.execute("DELETE FROM fork_only_profiles WHERE person_id=?", (person_id,))
        conn.execute("DELETE FROM linkedin_import_only_profiles WHERE person_id=?", (person_id,))
        conn.execute("UPDATE profiles SET name = ?, company = ?, position = ?, profile_url = ? WHERE id = ?",
                     (profile.name, profile.company or None, profile.position or None,
                      profile_url(profile.profile_url), person_id))
    return {"id": person_id}


@router.delete("/profiles/{person_id}")
def delete_profile(request: Request, person_id: int):
    with store(request).connect(write=True) as conn:
        require_person(conn, person_id)
        conn.execute("DELETE FROM profiles WHERE id = ?", (person_id,))
    return {"ok": True}


@router.put("/owner/{person_id}")
def select_owner(request: Request, person_id: int):
    with store(request).connect(write=True) as conn:
        require_person(conn, person_id)
        conn.execute("UPDATE settings SET owner_id = ?", (person_id,))
    return {"ok": True}


@router.post("/relationships", status_code=201)
def create_relationship(request: Request, edge: EdgeInput):
    if edge.source == edge.target:
        raise ValueError("A relationship requires two different people")
    with store(request).connect(write=True) as conn:
        require_person(conn, edge.source)
        require_person(conn, edge.target)
        existing = add_evidence(conn, edge.source, edge.target, "manual")
        if existing is not None:
            raise HTTPException(409, "Relationship already exists.")
    return {"ok": True}


@router.delete("/relationships/{source}/{target}")
def delete_relationship(request: Request, source: int, target: int):
    with store(request).connect(write=True) as conn:
        conn.execute("DELETE FROM relationships WHERE source = ? AND target = ?", edge_key(source, target))
    return {"ok": True}


@router.delete("/network")
def clear(request: Request, confirm: Literal["clear"]):
    with store(request).connect(write=True) as conn:
        conn.execute("DELETE FROM profiles")
    return {"ok": True}


@router.get("/manual-contributors")
def manual_contributors(request: Request):
    with store(request).connect() as conn:
        rows = conn.execute(
            "SELECT p.id AS hub_id,p.name,SUBSTR(c.origin,10) AS dataset,COUNT(*) AS connection_count "
            "FROM evidence_contributors c JOIN profiles p ON p.id=c.owner_id "
            "WHERE c.origin LIKE 'linkedin:%' AND p.profile_url IS NOT ? "
            "GROUP BY p.id,c.origin ORDER BY p.name,c.origin",
            (request.state.account["linkedin_url"],),
        )
        return [dict(row) for row in rows]


@router.post("/manual-contributors/{owner_id}/remove")
def remove_manual_contributor(request: Request, owner_id: int, form: ManualImportRemoval):
    with store(request).connect(write=True) as conn:
        owner = conn.execute("SELECT profile_url FROM profiles WHERE id=?", (owner_id,)).fetchone()
        if owner is None or owner["profile_url"] == request.state.account["linkedin_url"]:
            raise HTTPException(404, "Manual contributor import not found")
        if not remove_linkedin_import(conn, owner_id, form.dataset):
            raise HTTPException(404, "Manual contributor import not found")
    return {"ok": True}


@router.get("/revision")
def revision(request: Request):
    with store(request).connect() as conn:
        return {"revision": settings(conn)["revision"]}


@router.get("/templates/{kind}")
def template(kind: Literal["people", "connections"]):
    contents = ("person_id,name,company,position,profile_url\n1,Alex Kim,Company A,Engineer,\n"
                "2,Sam Lee,Company B,Analyst,\n" if kind == "people" else
                "source_id,target_id\n1,2\n")
    return PlainTextResponse(contents, media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'})
