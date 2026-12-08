"""[P4-AUTH-01] Authentication and Admin User Management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import (
    Actor,
    create_access_token,
    get_current_user,
    hash_password,
    require_role,
    verify_password,
)
from backend.database import get_db
from backend.schemas import (
    LoginRequest,
    LoginResponse,
    UserCreateRequest,
    UserOut,
    UserUpdateRequest,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
admin_router = APIRouter(prefix="/api/admin/users", tags=["admin-users"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    row = db.execute(
        text(
            """
            SELECT user_id, username, full_name, password_hash, role, is_active, created_at
            FROM users
            WHERE username = :u
            """
        ),
        {"u": payload.username.strip()},
    ).mappings().first()

    if row is None or not bool(row["is_active"]) or not verify_password(payload.password, str(row["password_hash"])):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token(str(row["username"]), str(row["role"]))
    return LoginResponse(
        access_token=token,
        user=UserOut(
            user_id=int(row["user_id"]),
            username=str(row["username"]),
            full_name=str(row["full_name"]),
            role=str(row["role"]),
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
        ),
    )


@router.get("/me", response_model=UserOut)
def get_me(actor: Actor = Depends(get_current_user)) -> UserOut:
    return UserOut(
        user_id=actor.user_id,
        username=actor.username,
        full_name=actor.full_name,
        role=actor.role,
        is_active=True,
    )


@admin_router.get("", response_model=list[UserOut])
def list_users(
    _actor: Actor = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    rows = db.execute(
        text(
            """
            SELECT user_id, username, full_name, role, is_active, created_at
            FROM users
            ORDER BY user_id ASC
            """
        )
    ).mappings().all()
    return [
        UserOut(
            user_id=int(r["user_id"]),
            username=str(r["username"]),
            full_name=str(r["full_name"]),
            role=str(r["role"]),
            is_active=bool(r["is_active"]),
            created_at=r["created_at"],
        )
        for r in rows
    ]


@admin_router.post("", status_code=201, response_model=UserOut)
def create_user(
    payload: UserCreateRequest,
    actor: Actor = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> UserOut:
    uname = payload.username.strip()
    try:
        row = db.execute(
            text(
                """
                INSERT INTO users (username, full_name, password_hash, role, is_active)
                VALUES (:u, :f, :h, :r, TRUE)
                RETURNING user_id, username, full_name, role, is_active, created_at
                """
            ),
            {
                "u": uname,
                "f": payload.full_name.strip(),
                "h": hash_password(payload.password),
                "r": payload.role,
            },
        ).mappings().one()
        record_audit(db, actor, "USER_CREATE", "USER", row["user_id"], {"username": uname, "role": payload.role})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Username '{uname}' already exists")

    return UserOut(
        user_id=int(row["user_id"]),
        username=str(row["username"]),
        full_name=str(row["full_name"]),
        role=str(row["role"]),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
    )


@admin_router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    actor: Actor = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> UserOut:
    existing = db.execute(
        text("SELECT * FROM users WHERE user_id = :uid FOR UPDATE"),
        {"uid": user_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"User {user_id} not found")

    row = db.execute(
        text(
            """
            UPDATE users SET
                full_name = :f,
                role = :r,
                is_active = :a,
                password_hash = :h
            WHERE user_id = :uid
            RETURNING user_id, username, full_name, role, is_active, created_at
            """
        ),
        {
            "f": payload.full_name.strip() if payload.full_name is not None else existing["full_name"],
            "r": payload.role if payload.role is not None else existing["role"],
            "a": payload.is_active if payload.is_active is not None else bool(existing["is_active"]),
            "h": hash_password(payload.password) if payload.password is not None else existing["password_hash"],
            "uid": user_id,
        },
    ).mappings().one()
    record_audit(
        db,
        actor,
        "USER_UPDATE",
        "USER",
        user_id,
        {"role": row["role"], "is_active": bool(row["is_active"])},
    )
    db.commit()
    return UserOut(
        user_id=int(row["user_id"]),
        username=str(row["username"]),
        full_name=str(row["full_name"]),
        role=str(row["role"]),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
    )
