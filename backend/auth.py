"""[P4-AUTH-01] Zero-dependency PBKDF2 password hashing, HS256 JWT, and RBAC."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import secrets
import time
from typing import Callable

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine import config as ae_config
from backend.database import get_db

security = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Actor:
    user_id: int | None
    username: str
    full_name: str
    role: str


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        200_000,
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, expected = stored.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt),
            200_000,
        ).hex()
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode((s + pad).encode("ascii"))


def create_access_token(username: str, role: str) -> str:
    header = _b64u_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    now = int(time.time())
    payload = _b64u_encode(
        json.dumps(
            {
                "sub": username,
                "role": role,
                "iat": now,
                "exp": now + ae_config.JWT_EXPIRE_MINUTES * 60,
            },
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(ae_config.JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64u_encode(sig)}"


def decode_access_token(token: str) -> dict:
    try:
        header_b64, payload_b64, sig_b64 = token.split(".", 2)
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(
            ae_config.JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(_b64u_decode(sig_b64), expected_sig):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64u_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc


def ensure_default_users(db: Session) -> None:
    """Seed default demo users (admin, buyer, viewer) idempotently."""
    defaults = [
        ("admin", "System Administrator", "admin123", "ADMIN"),
        ("buyer", "Replenishment Buyer", "buyer123", "BUYER"),
        ("viewer", "Read-Only Analyst", "viewer123", "VIEWER"),
    ]
    for uname, fname, pwd, role in defaults:
        db.execute(
            text(
                """
                INSERT INTO users (username, full_name, password_hash, role, is_active)
                VALUES (:u, :f, :h, :r, TRUE)
                ON CONFLICT (username) DO NOTHING
                """
            ),
            {"u": uname, "f": fname, "h": hash_password(pwd), "r": role},
        )
    db.commit()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
) -> Actor:
    if not ae_config.ENABLE_AUTH:
        return Actor(user_id=None, username="system", full_name="System", role="ADMIN")

    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Authentication required")

    claims = decode_access_token(credentials.credentials)
    username = str(claims.get("sub") or "")
    row = db.execute(
        text(
            """
            SELECT user_id, username, full_name, role, is_active
            FROM users
            WHERE username = :u
            """
        ),
        {"u": username},
    ).mappings().first()

    if row is None or not bool(row["is_active"]):
        raise HTTPException(status_code=401, detail="User not found or inactive")

    return Actor(
        user_id=int(row["user_id"]),
        username=str(row["username"]),
        full_name=str(row["full_name"]),
        role=str(row["role"]),
    )


def require_role(*allowed_roles: str) -> Callable[[Actor], Actor]:
    def _dep(actor: Actor = Depends(get_current_user)) -> Actor:
        if actor.role not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"Requires role: {', '.join(allowed_roles)}")
        return actor

    return _dep
