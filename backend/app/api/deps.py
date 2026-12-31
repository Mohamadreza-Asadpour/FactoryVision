"""FastAPI dependencies: DB session, JWT auth, role-based access control."""
from __future__ import annotations

from typing import Callable

import jwt as pyjwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.core.security import ROLE_ADMIN, ROLE_OPERATOR, decode_access_token, role_can
from backend.app.database.session import get_db
from backend.app.models.entities import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                            detail="missing bearer token",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_access_token(credentials.credentials)
    except pyjwt.ExpiredSignatureError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token expired") from exc
    except pyjwt.InvalidTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc

    user = db.query(User).filter_by(username=payload.get("sub")).one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown or inactive user")
    return user


def require_role(*roles: str) -> Callable:
    """Restrict an endpoint to the given roles (admin always passes)."""

    def dependency(user: User = Depends(get_current_user)) -> User:
        if ROLE_ADMIN in roles:
            return user  # admin can access everything
        if user.role == ROLE_ADMIN or user.role in roles:
            return user
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            detail=f"role '{user.role}' is not allowed here")
    return dependency


def require_capability(capability: str) -> Callable:
    def dependency(user: User = Depends(get_current_user)) -> User:
        if not role_can(user.role, capability):
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                detail=f"missing capability: {capability}")
        return user
    return dependency


def get_current_user_optional_ws(request: Request) -> str:
    """Token check for WebSocket connections (?token=... query param)."""
    token = request.query_params.get("token", "")
    if not token:
        return "anonymous"
    try:
        payload = decode_access_token(token)
        return str(payload.get("sub", "anonymous"))
    except pyjwt.InvalidTokenError:
        return "anonymous"
