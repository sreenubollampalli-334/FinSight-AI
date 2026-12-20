from datetime import datetime, timedelta, timezone
from hashlib import sha256
from hmac import compare_digest, new as hmac_new
from secrets import token_urlsafe
import re
from uuid import uuid4

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import AppError
from app.database.base import utc_now
from app.models import RefreshToken, User
from app.models.enums import UserRole

passwords = PasswordHash.recommended()
dummy_hash = passwords.hash(token_urlsafe(32))


def secret(settings):
    key = settings.jwt_secret.get_secret_value()
    size = {"HS256": 32, "HS384": 48, "HS512": 64}[settings.jwt_algorithm]
    if len(key.encode()) < size or len(set(key)) < 12:
        raise AppError(503, "AUTH_CONFIGURATION", "Configure a strong JWT secret")
    return key


def unauthorized():
    return AppError(401, "INVALID_CREDENTIALS", "Invalid or expired credentials")


def access_token(user, settings):
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": user.id, "iss": settings.jwt_issuer, "aud": settings.jwt_audience,
                       "iat": now, "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
                       "jti": str(uuid4()), "type": "access"}, secret(settings), algorithm=settings.jwt_algorithm)


def decode_access(token, settings):
    key = secret(settings)
    try:
        claims = jwt.decode(token, key, algorithms=[settings.jwt_algorithm], issuer=settings.jwt_issuer,
                            audience=settings.jwt_audience,
                            options={"require": ["sub", "iss", "aud", "iat", "exp", "jti", "type"]})
        if claims["type"] != "access":
            raise ValueError
        return claims["sub"]
    except (jwt.PyJWTError, ValueError):
        raise unauthorized() from None


def register(db, email, full_name, password, role=UserRole.USER):
    user = User(email=email.strip().casefold(), full_name=full_name.strip(),
                password_hash=passwords.hash(password), role=role, is_active=True)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "EMAIL_EXISTS", "An account with that email already exists") from None
    return user


def authenticate(db, email, password):
    user = db.scalar(select(User).where(User.email == email.strip().casefold()))
    try:
        valid = passwords.verify(password, user.password_hash if user and user.is_active else dummy_hash)
    except Exception:
        valid = False
    if not user or not user.is_active or not valid:
        raise unauthorized()
    return user


def digest(raw):
    return sha256(raw.encode()).hexdigest()


def csrf_token(raw, settings):
    return hmac_new(secret(settings).encode(), b"csrf:" + raw.encode(), sha256).hexdigest()


def check_csrf(raw, cookie, header, settings):
    if not (raw and cookie and header and re.fullmatch(r"[a-f0-9]{64}", cookie)
            and re.fullmatch(r"[a-f0-9]{64}", header) and compare_digest(cookie, header)
            and compare_digest(cookie, csrf_token(raw, settings))):
        raise AppError(403, "CSRF_INVALID", "A valid CSRF token is required")


def issue_refresh(db, user, settings, family_id=None):
    raw = token_urlsafe(48)
    identifier = str(uuid4())
    row = RefreshToken(id=identifier, family_id=family_id or identifier, user_id=user.id,
                       token_hash=digest(raw), expires_at=utc_now() + timedelta(days=settings.refresh_token_expire_days))
    db.add(row)
    return raw, row


def lock_refresh(db, raw):
    family = db.scalar(select(RefreshToken.family_id).where(RefreshToken.token_hash == digest(raw)))
    if family is None:
        raise unauthorized()
    db.scalar(select(RefreshToken).where(RefreshToken.id == family).with_for_update())
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest(raw))
                    .with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise unauthorized()
    return row


def revoke_family(db, family):
    db.execute(update(RefreshToken).where(RefreshToken.family_id == family, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=utc_now()))


def rotate_refresh(db, raw, settings):
    row = lock_refresh(db, raw)
    if row.replaced_by_id:
        revoke_family(db, row.family_id)
        db.commit()
        raise unauthorized()
    user = db.get(User, row.user_id)
    if row.revoked_at or row.expires_at <= utc_now() or not user or not user.is_active:
        raise unauthorized()
    new_raw, replacement = issue_refresh(db, user, settings, row.family_id)
    row.revoked_at = utc_now()
    row.replaced_by_id = replacement.id
    db.commit()
    return user, new_raw
