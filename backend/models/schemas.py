from __future__ import annotations
"""
Note Agent — SQLAlchemy ORM Models

Maps the PostgreSQL schema to Python classes for type-safe database operations.
"""
import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Integer, Boolean, Text, DateTime,
    ForeignKey, ARRAY, CheckConstraint, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from backend.models.database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(Text, nullable=False, unique=True)
    password_hash = Column(Text, nullable=False)
    full_name = Column(Text, nullable=False)
    clearance_level = Column(Integer, nullable=False)
    department = Column(Text, nullable=False)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user_roles = relationship("UserRole", foreign_keys="[UserRole.user_id]", back_populates="user", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("clearance_level BETWEEN 1 AND 4", name="ck_clearance_level"),
    )


class Role(Base):
    __tablename__ = "roles"

    role_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    role_name = Column(Text, nullable=False, unique=True)
    max_clearance = Column(Integer, nullable=False)
    department = Column(Text, nullable=False)
    description = Column(Text)

    # Relationships
    user_roles = relationship("UserRole", back_populates="role")

    __table_args__ = (
        CheckConstraint("max_clearance BETWEEN 1 AND 4", name="ck_max_clearance"),
    )


class UserRole(Base):
    __tablename__ = "user_roles"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    role_id = Column(UUID(as_uuid=True), ForeignKey("roles.role_id", ondelete="CASCADE"), primary_key=True)
    granted_at = Column(DateTime, default=datetime.utcnow)
    granted_by = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=True)

    # Relationships
    user = relationship("User", back_populates="user_roles", foreign_keys=[user_id])
    role = relationship("Role", back_populates="user_roles")


class Workspace(Base):
    __tablename__ = "workspaces"

    workspace_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_name = Column(Text, nullable=False, unique=True)
    department = Column(Text, nullable=False)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class WorkspaceRole(Base):
    __tablename__ = "workspace_roles"

    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.workspace_id", ondelete="CASCADE"), primary_key=True)
    role_id = Column(UUID(as_uuid=True), ForeignKey("roles.role_id", ondelete="CASCADE"), primary_key=True)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    chunk_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.workspace_id", ondelete="CASCADE"))
    document_name = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False, default=0)
    content = Column(Text, nullable=False)
    # embedding is handled via raw SQL (pgvector type not in SQLAlchemy)
    security_level = Column(Integer, nullable=False)
    owner_role = Column(Text, nullable=False)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.user_id"))
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("security_level BETWEEN 1 AND 4", name="ck_security_level"),
    )


class AuditLog(Base):
    __tablename__ = "audit_log"

    log_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"))
    query_text = Column(Text)
    retrieved_chunk_ids = Column(ARRAY(UUID(as_uuid=True)))
    blocked_chunk_ids = Column(ARRAY(UUID(as_uuid=True)))
    violation_flags = Column(ARRAY(Text))
    response_text = Column(Text)
    response_hash = Column(Text)
    policy_enforced = Column(Boolean, default=True)
    violation_detected = Column(Boolean, default=False)
    violation_severity = Column(Text)
    logged_at = Column(DateTime, default=datetime.utcnow)
