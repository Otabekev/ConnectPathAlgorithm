"""Personal-only HTTP endpoints. Import confirmation binds data to its preview."""
import hashlib
import hmac
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, StringConstraints

from app.import_csv import MAX_FILE, profile_url
from app.personal import add_evidence, merge_import, require_person, settings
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
    strength: Annotated[int, Field(ge=1, le=10)]


class ImportInput(BaseModel):
    kind: Literal["linkedin", "custom"]
    dataset: Name
    people_csv: str = Field(max_length=MAX_FILE)
    edges_csv: str = Field(default="", max_length=MAX_FILE)
    owner_key: OptionalText = None
    owner_id: int | None = None


class Confirmation(ImportInput):
    token: str


def store(request):
    return request.app.state.personal


def signature(request, draft, revision):
    body = f"{revision}\n{draft.model_dump_json(exclude={'token'})}"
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
def confirm(request: Request, draft: Confirmation):
    with store(request).connect(write=True) as conn:
        expected = signature(request, draft, settings(conn)["revision"])
        if not hmac.compare_digest(expected.encode(), draft.token.encode()):
            raise HTTPException(409, "Preview expired or the network changed. Preview the file again.")
        report = preview_report(conn, draft)
        if report["errors"]:
            raise HTTPException(422, report["errors"])
        return report


@router.get("/manage")
def management(request: Request):
    with store(request).connect() as conn:
        return {"owner_id": settings(conn)["owner_id"],
                "profiles": [dict(r) for r in conn.execute("SELECT * FROM profiles ORDER BY id")],
                "relationships": [dict(r) for r in conn.execute("SELECT * FROM relationships ORDER BY source, target")],
                "evidence": [dict(r) for r in conn.execute("SELECT * FROM evidence ORDER BY source, target, origin")]}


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
        existing = add_evidence(conn, edge.source, edge.target, edge.strength, False, "manual")
        if existing is not None:
            raise HTTPException(409, "Relationship already exists. Use its strength editor.")
    return {"ok": True}


@router.put("/relationships")
def edit_relationship(request: Request, edge: EdgeInput):
    a, b = edge_key(edge.source, edge.target)
    with store(request).connect(write=True) as conn:
        result = conn.execute("UPDATE relationships SET strength = ?, estimated = 0 WHERE source = ? AND target = ?",
                              (edge.strength, a, b))
        if result.rowcount == 0:
            raise HTTPException(404, "Relationship not found")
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


@router.get("/templates/{kind}")
def template(kind: Literal["people", "connections"]):
    contents = ("person_id,name,company,position,profile_url\n1,Alex Kim,Company A,Engineer,\n"
                "2,Sam Lee,Company B,Analyst,\n" if kind == "people" else
                "source_id,target_id,relationship_strength\n1,2,5\n")
    return PlainTextResponse(contents, media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'})
