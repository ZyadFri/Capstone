from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.database import get_db
from app.db.models import User

bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized(detail: str = "Invalid or expired session") -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    payload = decode_token(credentials.credentials) if credentials else None
    subject = payload.get("sub") if payload else None
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal() or len(subject) > 10:
        raise unauthorized()
    user_id = int(subject)
    if not 0 < user_id <= 2147483647:
        raise unauthorized()
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise unauthorized()
    return user
