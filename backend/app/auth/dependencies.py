from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.service import decode_access, unauthorized
from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models import User
from app.models.enums import UserRole

bearer = HTTPBearer(auto_error=False)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db=Depends(get_db), settings: Settings = Depends(get_settings)):
    if credentials is None:
        raise unauthorized()
    user = db.get(User, decode_access(credentials.credentials, settings))
    if user is None or not user.is_active:
        raise unauthorized()
    # Release the read transaction before an SSE response can stay open.
    db.expunge(user)
    db.rollback()
    return user


def require_admin(user: User = Depends(current_user)):
    if user.role != UserRole.ADMIN:
        raise AppError(403, "ADMIN_REQUIRED", "Administrator access is required")
    return user
