from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import PasswordResetToken, RevokedToken, User
from app.schemas import (
    AuthResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UpdateProfileRequest,
    UserResponse,
)
from app.security import (
    create_access_token,
    decode_token,
    generate_reset_token,
    get_client_ip,
    get_current_user,
    hash_password,
    log_audit,
    sha256_hex,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        preferred_language=payload.preferred_language,
    )
    db.add(user)
    db.flush()

    token, _jti, expires = create_access_token(user)
    log_audit(db, "user.register", user_id=user.id, resource_type="user", resource_id=user.id, ip_address=get_client_ip(request))
    db.commit()
    db.refresh(user)
    return AuthResponse(access_token=token, expires_at=expires, user=UserResponse.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(db, "user.login_failed", resource_type="user", details={"email": email}, ip_address=get_client_ip(request))
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token, _jti, expires = create_access_token(user)
    log_audit(db, "user.login", user_id=user.id, resource_type="user", resource_id=user.id, ip_address=get_client_ip(request))
    db.commit()
    return AuthResponse(access_token=token, expires_at=expires, user=UserResponse.model_validate(user))


@router.post("/logout")
def logout(
    request: Request,
    authorization: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if authorization and authorization.lower().startswith("bearer "):
        raw = authorization.split(" ", 1)[1].strip()
        try:
            claims = decode_token(raw)
            jti = claims.get("jti")
            exp = datetime.fromtimestamp(claims.get("exp", 0), tz=timezone.utc)
            if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
                db.add(RevokedToken(jti=jti, expires_at=exp))
        except Exception:
            pass
    log_audit(db, "user.logout", user_id=user.id, resource_type="user", resource_id=user.id, ip_address=get_client_ip(request))
    db.commit()
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)):
    return UserResponse.model_validate(user)


@router.patch("/profile", response_model=UserResponse)
def update_profile(
    payload: UpdateProfileRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language
    log_audit(db, "user.profile_updated", user_id=user.id, resource_type="user", resource_id=user.id, ip_address=get_client_ip(request))
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    log_audit(db, "user.password_changed", user_id=user.id, resource_type="user", resource_id=user.id, ip_address=get_client_ip(request))
    db.commit()
    new_token, _jti, expires = create_access_token(user)
    return {
        "message": "Password updated successfully.",
        "access_token": new_token,
        "expires_at": expires.isoformat(),
    }


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
    response = {"message": "If an account exists for this email, password recovery instructions have been issued."}

    if user:
        raw_token = generate_reset_token()
        reset = PasswordResetToken(
            user_id=user.id,
            token_hash=sha256_hex(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
        db.add(reset)
        log_audit(db, "user.password_reset_requested", user_id=user.id, resource_type="user", resource_id=user.id, ip_address=get_client_ip(request))
        db.commit()
        if settings.DEV_EXPOSE_RESET_TOKEN and settings.ENVIRONMENT != "production":
            response["dev_reset_token"] = raw_token

    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    t_hash = sha256_hex(payload.token.strip())
    record = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == t_hash).first()
    now = datetime.now(timezone.utc)
    if not record or record.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")
    exp = record.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user = db.query(User).filter(User.id == record.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    record.used_at = now
    log_audit(db, "user.password_reset_completed", user_id=user.id, resource_type="user", resource_id=user.id, ip_address=get_client_ip(request))
    db.commit()
    return {"message": "Password has been reset successfully. Please sign in."}


@router.delete("/account")
def delete_account(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user_id = user.id
    user_dir = settings.storage_path / "users" / user_id
    if user_dir.exists():
        shutil.rmtree(user_dir, ignore_errors=True)
    log_audit(db, "user.account_deleted", user_id=None, resource_type="user", resource_id=user_id, ip_address=get_client_ip(request))
    db.delete(user)
    db.commit()
    return {"message": "Account and all associated recordings, voice models, and audio files were permanently deleted."}
