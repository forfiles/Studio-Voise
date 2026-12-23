from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuditLog, RevokedToken, User

VOICE_CONSENT_STATEMENT = (
    "I confirm that this voice recording is my own voice or that I have obtained explicit "
    "documented permission from the speaker to clone it. I agree not to use synthesized speech "
    "for impersonation, fraud, deception, harassment, or any unlawful purpose."
)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def create_access_token(user: User) -> tuple[str, str, datetime]:
    jti = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user.id,
        "email": user.email,
        "tv": user.token_version,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expires


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")


def _extract_token(
    authorization: Optional[str] = Header(default=None),
    token_query: Optional[str] = Query(default=None, alias="token"),
) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    if token_query:
        return token_query.strip()
    return None


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    token_query: Optional[str] = Query(default=None, alias="token"),
    db: Session = Depends(get_db),
) -> User:
    raw = _extract_token(authorization=authorization, token_query=token_query)
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    payload = decode_token(raw)
    user_id = payload.get("sub")
    jti = payload.get("jti")
    tv = payload.get("tv")

    if not user_id or not jti:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token claims.")

    if db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has been revoked.")

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user or user.token_version != tv:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account unavailable or session invalidated.")
    return user


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "")[:64]


def log_audit(
    db: Session,
    action: str,
    user_id: Optional[str] = None,
    resource_type: str = "",
    resource_id: str = "",
    details: Optional[dict] = None,
    ip_address: str = "",
):
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip_address=ip_address[:64],
    )
    db.add(entry)


def _get_fernet() -> Optional[Fernet]:
    key = settings.STORAGE_ENCRYPTION_KEY.strip()
    if not key:
        return None
    try:
        return Fernet(key.encode("utf-8"))
    except Exception:
        return None


def encryption_enabled() -> bool:
    return _get_fernet() is not None


def write_private_file(path: Path, data: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    fernet = _get_fernet()
    if fernet:
        path.write_bytes(fernet.encrypt(data))
        return True
    path.write_bytes(data)
    return False


def read_private_file(path: Path, is_encrypted: bool = False) -> bytes:
    raw = path.read_bytes()
    if is_encrypted:
        fernet = _get_fernet()
        if not fernet:
            raise RuntimeError("Encrypted file cannot be read because STORAGE_ENCRYPTION_KEY is missing.")
        try:
            return fernet.decrypt(raw)
        except InvalidToken as exc:
            raise RuntimeError("Failed to decrypt stored file: invalid key or corrupted data.") from exc
    return raw


def ensure_user_dir(user_id: str, *parts: str) -> Path:
    root = settings.storage_path.resolve()
    target = (root / "users" / user_id).joinpath(*parts).resolve()
    if not str(target).startswith(str(root)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid storage path.")
    target.mkdir(parents=True, exist_ok=True)
    return target


def safe_resolve_storage_file(rel_or_abs_path: Optional[str], user_id: str) -> Optional[Path]:
    if not rel_or_abs_path:
        return None
    root = (settings.storage_path / "users" / user_id).resolve()
    p = Path(rel_or_abs_path)
    if not p.is_absolute():
        p = (settings.storage_path / p).resolve()
    else:
        p = p.resolve()
    if not str(p).startswith(str(root)):
        return None
    return p


def safe_delete_file(path_str: Optional[str], user_id: str) -> None:
    p = safe_resolve_storage_file(path_str, user_id)
    if p and p.exists() and p.is_file():
        try:
            os.remove(p)
        except OSError:
            pass


def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)
