"""Authentication and role-based access control (enforced server-side).

* Passwords: PBKDF2-HMAC-SHA256 with per-user salt (stdlib only).
* Tokens: compact HMAC-SHA256 signed tokens with expiry (JWT-like, stdlib only).
* Scope: a manager is bound to one department; every analytics query is filtered by
  ``Scope`` on the backend, so hiding UI elements is never the only protection.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User

_PBKDF2_ROUNDS = 240_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2${_PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_token(user: User) -> str:
    payload = {"sub": user.id, "role": user.role, "exp": int(time.time()) + settings.token_ttl_minutes * 60}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(settings.secret_key.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def decode_token(token: str) -> dict:
    try:
        body, sig = token.split(".")
    except ValueError as exc:
        raise ValueError("malformed token") from exc
    expected = _b64(hmac.new(settings.secret_key.encode(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise ValueError("bad signature")
    payload = json.loads(_unb64(body))
    if payload.get("exp", 0) < time.time():
        raise ValueError("expired")
    return payload


_bearer = HTTPBearer(auto_error=False)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = decode_token(creds.credentials)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from None
    user = db.get(User, payload["sub"])
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {', '.join(roles)}")
        return user

    return checker


@dataclass(frozen=True)
class Scope:
    """Data visibility for the current user. ``department_id=None`` means organization-wide."""

    role: str
    department_id: int | None

    @property
    def org_wide(self) -> bool:
        return self.department_id is None


def user_scope(user: User = Depends(current_user)) -> Scope:
    if user.role == "manager":
        if user.department_id is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Manager account has no department assigned")
        return Scope(role=user.role, department_id=user.department_id)
    return Scope(role=user.role, department_id=None)


def resolve_department_filter(scope: Scope, requested: int | None) -> int | None:
    """Combine a requested department filter with the user's scope; managers cannot escape theirs."""
    if scope.org_wide:
        return requested
    if requested is not None and requested != scope.department_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Managers can only view their own department")
    return scope.department_id
