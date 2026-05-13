from __future__ import annotations
"""
Note Agent — Database Engine & Session Management

Provides two connection pools:
  1. app_engine: Uses 'app_user' role — RLS is enforced
  2. auditor_engine: Uses 'auditor_role' — bypasses RLS (for *-property auditing)
"""
import psycopg2
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from backend.config import get_settings

settings = get_settings()


class Base(DeclarativeBase):
    pass


# Primary async engine (admin/setup — uses superuser)
engine = create_async_engine(settings.DATABASE_URL, echo=False, pool_size=10)

# Session factory
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def get_sync_connection(user: str = None, password: str = None):
    """Get a synchronous psycopg2 connection for RLS-aware queries.

    This is used instead of SQLAlchemy for queries where we need to set
    session-level variables (app.user_clearance, app.user_roles) for RLS.
    """
    s = get_settings()
    return psycopg2.connect(
        host=s.APP_DB_HOST,
        port=s.APP_DB_PORT,
        dbname=s.APP_DB_NAME,
        user=user or s.APP_DB_USER,
        password=password or s.APP_DB_PASSWORD,
    )


def get_auditor_connection():
    """Get a privileged connection that bypasses RLS (for Response Auditor)."""
    s = get_settings()
    return psycopg2.connect(
        host=s.APP_DB_HOST,
        port=s.APP_DB_PORT,
        dbname=s.APP_DB_NAME,
        user=s.AUDITOR_DB_USER,
        password=s.AUDITOR_DB_PASSWORD,
    )


async def get_session() -> AsyncSession:
    """Dependency for FastAPI routes using the admin engine."""
    async with async_session() as session:
        yield session
