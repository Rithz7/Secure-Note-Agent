from __future__ import annotations
"""
Note Agent — Pydantic Request/Response Schemas

Defines the API contract for all endpoints.
"""
import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ============================================================
# Auth Schemas
# ============================================================

class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    full_name: str
    clearance_level: int
    department: str
    roles: list[str]


class CreateUserRequest(BaseModel):
    email: str
    password: str
    full_name: str
    clearance_level: int = Field(ge=1, le=4)
    department: str
    is_admin: bool = False


class AssignRoleRequest(BaseModel):
    role_name: str


# ============================================================
# Ingestion Schemas
# ============================================================

class IngestDocumentRequest(BaseModel):
    document_name: str
    content: str
    security_level: int = Field(ge=1, le=4)
    owner_role: str
    workspace_id: str


class IngestDocumentResponse(BaseModel):
    document_name: str
    chunk_count: int
    security_level: int
    owner_role: str
    chunk_ids: list[str]


# ============================================================
# Query Schemas
# ============================================================

class QueryRequest(BaseModel):
    query: str
    workspace_id: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)


class SourceChunk(BaseModel):
    chunk_id: str
    security_level: int
    document_name: str
    similarity: float


class QueryResponse(BaseModel):
    response: str
    sources: list[SourceChunk]
    audit_id: str
    policy_enforced: bool = True
    violation_detected: bool = False
    violation_severity: Optional[str] = None


# ============================================================
# Audit Schemas
# ============================================================

class AuditLogEntry(BaseModel):
    log_id: str
    user_id: str
    query_text: Optional[str]
    retrieved_chunk_ids: Optional[list[str]]
    blocked_chunk_ids: Optional[list[str]]
    violation_flags: Optional[list[str]]
    response_hash: Optional[str]
    policy_enforced: bool
    violation_detected: bool
    violation_severity: Optional[str]
    logged_at: str


class ViolationEntry(BaseModel):
    log_id: str
    user_id: str
    query_text: Optional[str]
    violation_flags: list[str]
    violation_severity: Optional[str]
    logged_at: str


# ============================================================
# Workspace Schemas
# ============================================================

class WorkspaceResponse(BaseModel):
    workspace_id: str
    workspace_name: str
    department: str
    description: Optional[str]
