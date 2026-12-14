"""Opaque, browser-scoped ownership of private jobs on the local service."""
from hashlib import sha256
import re
import secrets

from fastapi import Depends, Request, Response

COOKIE = "ecg_local_owner"


def browser_owner(request: Request, response: Response) -> str:
    token = request.cookies.get(COOKIE, "")
    if not re.fullmatch("[0-9a-f]{64}", token):
        token = secrets.token_hex(32)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https", path="/api")
    response.headers["Cache-Control"] = "private, no-store"
    return sha256(token.encode("ascii")).hexdigest()


owner_key = Depends(browser_owner)
