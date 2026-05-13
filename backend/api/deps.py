from __future__ import annotations
"""
Note Agent — JWT Authentication Dependency

Provides FastAPI dependency for extracting and verifying JWT tokens
from request headers. This is the entry point for Checkpoint 1 (Auth Gateway).
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from backend.auth.gateway import UserContext, verify_jwt

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> UserContext:
    """FastAPI dependency: Extract and verify JWT, return UserContext.

    This enforces Checkpoint 1 on every protected endpoint.

    Raises:
        HTTPException 401 if token is invalid, expired, or tampered.
        This is the defense against Clearance Escalation (T6).
    """
    try:
        payload = verify_jwt(credentials.credentials)
        return UserContext(
            user_id=payload["sub"],
            email=payload["email"],
            full_name=payload["full_name"],
            clearance_level=payload["clearance"],
            department=payload["department"],
            roles=payload["roles"],
            is_admin=payload.get("is_admin", False),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_admin(user: UserContext = Depends(get_current_user)) -> UserContext:
    """FastAPI dependency: Require admin role."""
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user
