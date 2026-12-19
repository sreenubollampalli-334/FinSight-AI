from collections import OrderedDict, deque
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from app.auth.dependencies import current_user
from app.auth.service import (access_token, authenticate, check_csrf, csrf_token, issue_refresh,
                              lock_refresh, register, revoke_family, rotate_refresh, secret, unauthorized)
from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.session import get_db

router = APIRouter(prefix="/api/auth", tags=["authentication"])
attempts = OrderedDict()
lock = Lock()


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(max_length=1024)


class Registration(Login):
    full_name: str = Field(min_length=1, max_length=255)

    @field_validator("password")
    @classmethod
    def password_length(cls, value):
        if len(value.get_secret_value()) < 12:
            raise ValueError("Password must contain at least 12 characters")
        return value

    @field_validator("full_name")
    @classmethod
    def name(cls, value):
        if not value.strip():
            raise ValueError("Name is required")
        return value.strip()


def profile(user):
    return {key: getattr(user, key) for key in ("id", "email", "full_name", "role", "is_active", "created_at", "updated_at")}


def validate_origin(request, settings):
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins and origin != str(request.base_url).rstrip("/"):
        raise AppError(403, "ORIGIN_FORBIDDEN", "Request origin is not allowed")


def restrict(request, settings):
    validate_origin(request, settings)
    key = request.client.host if request.client else "unknown"
    now = monotonic()
    with lock:
        while attempts and (len(attempts) >= 10000 or now - next(iter(attempts.values()))[-1] > 60):
            attempts.popitem(last=False)
        timestamps = attempts.setdefault(key, deque())
        attempts.move_to_end(key)
        while timestamps and now - timestamps[0] > 60:
            timestamps.popleft()
        if len(timestamps) >= settings.auth_rate_limit:
            raise AppError(429, "AUTH_RATE_LIMIT", "Too many authentication requests")
        timestamps.append(now)


def cookie_options(settings):
    secure = settings.cookie_secure or settings.app_env.lower() != "development"
    if settings.cookie_samesite == "none" and not secure:
        raise AppError(503, "AUTH_CONFIGURATION", "SameSite=None requires secure cookies")
    return {"secure": secure, "samesite": settings.cookie_samesite}


def session_response(response, user, raw, settings):
    options = cookie_options(settings)
    response.headers["Cache-Control"] = "no-store"
    age = settings.refresh_token_expire_days * 86400
    csrf = csrf_token(raw, settings)
    response.set_cookie("finsight_refresh", raw, httponly=True, path="/api/auth", max_age=age, **options)
    response.set_cookie("finsight_csrf", csrf, httponly=False, path="/", max_age=age, **options)
    return {"access_token": access_token(user, settings), "token_type": "bearer",
            "expires_in": settings.access_token_expire_minutes * 60, "user": profile(user), "csrf_token": csrf}


@router.post("/register", status_code=201)
def register_user(body: Registration, request: Request, db=Depends(get_db), settings: Settings = Depends(get_settings)):
    restrict(request, settings)
    return profile(register(db, body.email, body.full_name, body.password.get_secret_value()))


@router.post("/login")
def login(body: Login, request: Request, response: Response, db=Depends(get_db),
          settings: Settings = Depends(get_settings)):
    restrict(request, settings)
    secret(settings)
    cookie_options(settings)
    user = authenticate(db, body.email, body.password.get_secret_value())
    raw, _ = issue_refresh(db, user, settings)
    db.commit()
    return session_response(response, user, raw, settings)


def refresh_cookie(request, settings):
    validate_origin(request, settings)
    raw = request.cookies.get("finsight_refresh")
    if not raw:
        raise unauthorized()
    check_csrf(raw, request.cookies.get("finsight_csrf"), request.headers.get("X-CSRF-Token"), settings)
    return raw


@router.post("/refresh")
def refresh(request: Request, response: Response, db=Depends(get_db), settings: Settings = Depends(get_settings)):
    restrict(request, settings)
    cookie_options(settings)
    user, raw = rotate_refresh(db, refresh_cookie(request, settings), settings)
    return session_response(response, user, raw, settings)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db=Depends(get_db), settings: Settings = Depends(get_settings)):
    raw = refresh_cookie(request, settings)
    row = lock_refresh(db, raw)
    revoke_family(db, row.family_id)
    db.commit()
    response.delete_cookie("finsight_refresh", path="/api/auth", httponly=True, **cookie_options(settings))
    response.delete_cookie("finsight_csrf", path="/", **cookie_options(settings))


@router.get("/me")
def me(user=Depends(current_user)):
    return profile(user)
