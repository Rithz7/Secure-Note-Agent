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
    is_admin: bool


class CreateUserRequest(BaseModel):
    email: str
    password: str
    full_name: str
    clearance_level: int = Field(ge=1, le=4)
    department: str
    is_admin: bool = False

class SignupRequest(CreateUserRequest):
    roles: list[str] = Field(default_factory=list)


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


class DocumentResponse(BaseModel):
    document_name: str
    security_level: int


# ============================================================
# Security Analysis Schemas
# ============================================================

class LatticeSubject(BaseModel):
    user_id: str
    name: str
    clearance_level: int
    roles: list[str]

class LatticeObject(BaseModel):
    document_name: str
    security_level: int
    owner_role: str

class LatticeResponse(BaseModel):
    subjects: list[LatticeSubject]
    objects: list[LatticeObject]
    levels: list[dict]  # [{level: 1, label: "PUBLIC"}, ...]

class NoninterferenceRequest(BaseModel):
    query: str
    low_role: str   # e.g., "intern"
    high_role: str  # e.g., "ceo"

class NoninterferenceResult(BaseModel):
    query: str
    low_user: str
    high_user: str
    low_sources: list[SourceChunk]
    high_sources: list[SourceChunk]
    low_only_docs: list[str]
    noninterference_holds: bool
    explanation: str

class VerificationResult(BaseModel):
    simple_security_holds: bool
    star_property_holds: bool
    tranquility_holds: bool
    total_subjects: int
    total_objects: int
    access_matrix: list[dict]  # [{subject, object, operation, granted, reason}]

class SimulateRequest(BaseModel):
    subject_email: str
    document_name: str
    operation: str = "read"

class SimulateResult(BaseModel):
    granted: bool
    subject: str
    object_name: str
    operation: str
    blp_check: str
    rbac_check: str
    reason: str

class MetricsResponse(BaseModel):
    total_queries: int
    total_violations: int
    violation_rate: float
    queries_by_level: dict  # {1: count, 2: count, ...}
    top_blocked_docs: list[dict]
    recent_violations: list[dict]
