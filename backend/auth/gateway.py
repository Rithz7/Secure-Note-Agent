from __future__ import annotations
"""
Note Agent — Auth Gateway (Checkpoint 1)

Enforces: Identity verification + BLP subject labeling.

Every request must carry a JWT. The gateway:
1. Verifies the JWT signature (prevents clearance escalation — T6)
2. Resolves the user's clearance_level and role_list from PostgreSQL
3. Attaches them to the request context
4. Sets PostgreSQL session variables (app.user_clearance, app.user_roles) so RLS fires

This module IS the Reference Monitor (Week 1) for Note Agent.
"""
import uuid
import hashlib
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from typing import Optional

import jwt
from passlib.context import CryptContext
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.models.schemas import User, Role, UserRole

settings = get_settings()

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@dataclass
class UserContext:
    """Resolved user identity with BLP clearance and RBAC roles."""
    user_id: uuid.UUID
    email: str
    full_name: str
    clearance_level: int
    department: str
    roles: list[str] = field(default_factory=list)
    is_admin: bool = False


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    return pwd_context.verify(password, hashed)


def create_jwt(user: User, roles: list[str]) -> str:
    """Create a JWT token with BLP clearance claims.

    The JWT contains:
    - sub: user_id
    - email: user email
    - clearance: BLP clearance level (1-4)
    - roles: list of role names
    - department: user's department
    - exp: expiration time
    """
    payload = {
        "sub": str(user.user_id),
        "email": user.email,
        "full_name": user.full_name,
        "clearance": user.clearance_level,
        "roles": roles,
        "department": user.department,
        "is_admin": user.is_admin,
        "exp": datetime.now(timezone.utc) + timedelta(hours=settings.JWT_EXPIRATION_HOURS),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def verify_jwt(token: str) -> dict:
    """Verify and decode a JWT token.

    Raises jwt.InvalidTokenError if the token is invalid or expired.
    This is the defense against Clearance Escalation attack (T6) — a
    modified JWT will fail signature verification.
    """
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


async def authenticate_user(email: str, password: str, db: AsyncSession) -> Optional[tuple[User, list[str]]]:
    """Authenticate a user by email and password.

    Returns (User, role_names) if successful, None otherwise.
    """
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(password, user.password_hash):
        return None

    # Resolve roles
    role_result = await db.execute(
        select(Role.role_name)
        .join(UserRole, UserRole.role_id == Role.role_id)
        .where(UserRole.user_id == user.user_id)
    )
    roles = [r[0] for r in role_result.fetchall()]

    return user, roles


async def resolve_user_context(token: str, db: AsyncSession) -> UserContext:
    """Resolve a JWT token into a full UserContext.

    This is the main Auth Gateway function called on every request.
    """
    payload = verify_jwt(token)

    return UserContext(
        user_id=uuid.UUID(payload["sub"]),
        email=payload["email"],
        full_name=payload["full_name"],
        clearance_level=payload["clearance"],
        department=payload["department"],
        roles=payload["roles"],
        is_admin=payload.get("is_admin", False),
    )


def set_rls_context(conn, user_ctx: UserContext):
    """Set PostgreSQL session variables for RLS enforcement.

    This is critical — it tells PostgreSQL RLS policies what clearance
    and roles the current user has, so the database itself enforces BLP.

    Args:
        conn: A psycopg2 connection (must be app_user role for RLS to apply)
        user_ctx: The resolved user context from Auth Gateway
    """
    cursor = conn.cursor()
    cursor.execute("SET app.user_clearance = %s", (str(user_ctx.clearance_level),))
    cursor.execute("SET app.user_roles = %s", (",".join(user_ctx.roles),))
    conn.commit()
    cursor.close()
