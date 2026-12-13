"""Authentication and user management."""
from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User
from app.schemas import AdminCreateUser, AppSettingsIn, GoogleAuthIn, LoginIn, ProfileUpdate, RegisterIn, TokenOut, UserAdminUpdate, UserOut
from app.services.app_settings import get_registration_mode, set_registration_mode
from app.services.google_auth import GoogleAuthError, google_client_id, verify_credential
from app.services.logs import record_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/users", tags=["users"])


PENDING_MESSAGE = "Thanks for signing up! An administrator needs to approve your account before you can sign in."
CLOSED_MESSAGE = "Sign-up is closed. Ask an administrator to create an account for you."
WAITING_MESSAGE = "Your account is waiting for an administrator's approval."


def _signup_mode(db: Session) -> tuple[bool, str]:
    """(is_first_account, mode). The very first account is always allowed and becomes admin."""
    first = (db.scalar(select(func.count(User.id))) or 0) == 0
    return first, ("open" if first else get_registration_mode(db))


@router.post("/register", status_code=201, response_model=None)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    first, mode = _signup_mode(db)
    if mode == "closed":
        raise HTTPException(status.HTTP_403_FORBIDDEN, CLOSED_MESSAGE)
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    pending = mode == "approval"
    user = User(email=email, full_name=body.full_name, hashed_password=hash_password(body.password),
                role="admin" if first else "analyst", is_active=not pending, approval_pending=pending,
                last_login=None if pending else datetime.now(timezone.utc))
    db.add(user)
    db.commit()
    db.refresh(user)
    record_audit(db, "user.register", user_id=user.id, request=request, resource="user", resource_id=user.id,
                 details={"role": user.role, "pending_approval": pending})
    if pending:
        response.status_code = status.HTTP_202_ACCEPTED
        return {"pending": True, "message": PENDING_MESSAGE}
    return TokenOut(access_token=create_access_token(user.id, user.role, user.created_at), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if user is None or not verify_password(body.password, user.hashed_password):
        record_audit(db, "user.login_failed", user_id=user.id if user else None, request=request,
                     details={"email": body.email.lower()})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, WAITING_MESSAGE if user.approval_pending else "This account has been disabled")
    user.last_login = datetime.now(timezone.utc)
    db.commit()
    record_audit(db, "user.login", user_id=user.id, request=request)
    return TokenOut(access_token=create_access_token(user.id, user.role, user.created_at), user=UserOut.model_validate(user))


@router.get("/providers")
def providers(db: Session = Depends(get_db)):
    """Public: which sign-in methods the login page should offer. The Google client ID is not a secret."""
    _, mode = _signup_mode(db)
    return {"password": True, "google_client_id": google_client_id(), "registration": mode}


@router.post("/google", response_model=None)
def google_auth(body: GoogleAuthIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """Sign in with Google, creating the account on first use (sign up)."""
    if not google_client_id():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google sign-in is not set up on this server")
    try:
        claims = verify_credential(body.credential)
    except GoogleAuthError as exc:
        record_audit(db, "user.login_failed", user_id=None, request=request, details={"method": "google", "reason": str(exc)[:200]})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc))
    sub, email = str(claims["sub"]), str(claims["email"]).lower()

    user = db.scalar(select(User).where(User.google_sub == sub))
    created = False
    if user is None:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None:
            if user.google_sub and user.google_sub != sub:
                raise HTTPException(status.HTTP_409_CONFLICT, "This email is linked to a different Google account")
            user.google_sub = sub  # Google has verified this email, so link it to the existing account.
        else:
            first, mode = _signup_mode(db)
            if mode == "closed":
                raise HTTPException(status.HTTP_403_FORBIDDEN, CLOSED_MESSAGE)
            pending = mode == "approval"
            name = (claims.get("name") or email.split("@")[0]).strip()[:120]
            user = User(email=email, full_name=name if len(name) >= 2 else email[:120], google_sub=sub,
                        # No usable password: this account signs in with Google (an admin can set one later).
                        hashed_password=hash_password(secrets.token_urlsafe(32)),
                        role="admin" if first else "analyst", is_active=not pending, approval_pending=pending)
            db.add(user)
            if pending:
                db.commit()
                db.refresh(user)
                record_audit(db, "user.register", user_id=user.id, request=request, resource="user", resource_id=user.id,
                             details={"method": "google", "role": user.role, "pending_approval": True})
                response.status_code = status.HTTP_202_ACCEPTED
                return {"pending": True, "message": PENDING_MESSAGE}
            created = True
    if not user.is_active:
        msg = WAITING_MESSAGE if user.approval_pending else "This account has been disabled"
        db.rollback()
        raise HTTPException(status.HTTP_403_FORBIDDEN, msg)
    user.last_login = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    record_audit(db, "user.register" if created else "user.login", user_id=user.id, request=request,
                 resource="user", resource_id=user.id, details={"method": "google", "role": user.role} if created else {"method": "google"})
    return TokenOut(access_token=create_access_token(user.id, user.role, user.created_at), user=UserOut.model_validate(user))


@router.post("/logout", status_code=204)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # JWTs are stateless; the client discards the token. We record the event for auditing.
    record_audit(db, "user.logout", user_id=user.id, request=request)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdate, request: Request, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    # Users may change only their display name. Email and password are managed by an admin (PATCH /api/users/{id}).
    user.full_name = body.full_name.strip()
    db.commit()
    record_audit(db, "user.profile_update", user_id=user.id, request=request)
    return user


@users_router.get("", response_model=list[UserOut])
def list_users(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return list(db.scalars(select(User).order_by(User.id)))


@users_router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserAdminUpdate, request: Request, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    # Any admin may promote/demote/disable admins (including themselves) as long as one active admin remains.
    loses_admin = target.role == "admin" and target.is_active and (
        body.role not in (None, "admin") or body.is_active is False)
    if loses_admin and _active_admins(db) <= 1:
        raise HTTPException(400, "There must always be at least one active admin. Make another account admin first.")
    changes = body.model_dump(exclude_none=True)
    details: dict = {}
    if "email" in changes:
        new_email = changes.pop("email").lower()
        if new_email != target.email.lower():
            if db.scalar(select(User).where(func.lower(User.email) == new_email, User.id != target.id)):
                raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
            details["email"] = {"from": target.email, "to": new_email}
            target.email = new_email
            target.sessions_valid_after = datetime.now(timezone.utc)
    if "password" in changes:
        # Admin reset: no current password needed. Only the fact is logged, never the password.
        target.hashed_password = hash_password(changes.pop("password"))
        target.sessions_valid_after = datetime.now(timezone.utc)  # sign out everywhere
        details["password_reset"] = True
    if changes.get("is_active") is False and target.is_active:
        target.sessions_valid_after = datetime.now(timezone.utc)
    if changes.get("is_active") is True and target.approval_pending:
        target.approval_pending = False  # approved
        details["approved"] = True
    for k, v in changes.items():
        setattr(target, k, v)
    details.update(changes)
    db.commit()
    record_audit(db, "user.admin_update", user_id=admin.id, request=request, resource="user",
                 resource_id=target.id, details=details)
    return target


def _active_admins(db: Session) -> int:
    return db.scalar(select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))) or 0


@users_router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    if target.id == admin.id:
        raise HTTPException(400, "You cannot delete the account you are signed in with")
    if target.role == "admin" and target.is_active and _active_admins(db) <= 1:
        raise HTTPException(400, "You cannot delete the last active admin")
    email = target.email
    # Their private conversations are removed (ON DELETE CASCADE); shared knowledge, datasets and models stay,
    # with the owner link cleared (ON DELETE SET NULL).
    db.delete(target)
    db.commit()
    record_audit(db, "user.delete", user_id=admin.id, request=request, resource="user", resource_id=user_id,
                 details={"email": email})


@users_router.post("", response_model=UserOut, status_code=201)
def create_user(body: AdminCreateUser, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Admin adds an account directly (works in every sign-up mode, including 'closed')."""
    email = body.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(email=email, full_name=body.full_name.strip(), hashed_password=hash_password(body.password),
                role=body.role, is_active=True, approval_pending=False)
    db.add(user)
    db.commit()
    db.refresh(user)
    record_audit(db, "user.admin_create", user_id=admin.id, request=request, resource="user", resource_id=user.id,
                 details={"email": email, "role": body.role})
    return user


admin_router = APIRouter(prefix="/api/admin", tags=["admin"])


@admin_router.get("/settings")
def get_app_settings(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"registration_mode": get_registration_mode(db)}


@admin_router.put("/settings")
def update_app_settings(body: AppSettingsIn, request: Request, admin: User = Depends(require_admin),
                        db: Session = Depends(get_db)):
    before = get_registration_mode(db)
    set_registration_mode(db, body.registration_mode)
    record_audit(db, "settings.registration_mode", user_id=admin.id, request=request,
                 details={"from": before, "to": body.registration_mode})
    return {"registration_mode": body.registration_mode}

