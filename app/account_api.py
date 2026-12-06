"""Account endpoints and the authentication dependency."""
import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from app.accounts import COOKIE, SESSION_AGE
from app.import_csv import linkedin_url

router = APIRouter(prefix="/personal/api/account")
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=254)]
Password = Annotated[str, StringConstraints(min_length=12, max_length=256)]


class Login(BaseModel):
    email: Email
    password: Annotated[str, StringConstraints(max_length=256)]


class Registration(Login):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    linkedin_url: Annotated[str, StringConstraints(max_length=2048)]
    password: Password
    password_confirmation: Password


def require_account(request):
    account = getattr(request.state, "account", None)
    if account is None:
        raise HTTPException(401, "Log in to access your network")
    return account


def session_response(request, response, account_id):
    accounts = request.app.state.accounts
    accounts.logout(request.cookies.get(COOKIE))
    response.set_cookie(COOKIE, accounts.session(account_id), max_age=SESSION_AGE,
                        httponly=True, secure=request.url.scheme == "https",
                        samesite="strict", path="/personal")


@router.post("/register", status_code=201)
def register(request: Request, response: Response, form: Registration):
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", form.email):
        raise ValueError("Enter a valid email address")
    if form.password != form.password_confirmation:
        raise ValueError("Passwords must match")
    account = request.app.state.accounts.register(
        form.name, form.email.casefold(), linkedin_url(form.linkedin_url), form.password,
    )
    session_response(request, response, account["id"])
    return account


@router.post("/login")
def login(request: Request, response: Response, form: Login):
    session_response(request, response, request.app.state.accounts.login(form.email.casefold(), form.password))
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    request.app.state.accounts.logout(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/personal")
    return {"ok": True}


@router.get("")
def account(request: Request):
    return require_account(request)
