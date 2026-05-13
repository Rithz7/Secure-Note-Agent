from __future__ import annotations
"""
Note Agent — API Routers

All FastAPI route definitions organized by domain.
Implements the API design from Section 7 of the design document.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_current_user, require_admin
from backend.api.schemas import (
    LoginRequest, LoginResponse,
    CreateUserRequest, AssignRoleRequest,
    IngestDocumentRequest, IngestDocumentResponse,
    QueryRequest, QueryResponse, SourceChunk,
    AuditLogEntry, ViolationEntry,
    WorkspaceResponse,
)
from backend.auth.gateway import (
    UserContext, authenticate_user, create_jwt, hash_password,
)
from backend.models.database import get_session, get_sync_connection
from backend.models.schemas import User, Role, UserRole, Workspace, WorkspaceRole
from backend.ingestion.pipeline import ingest_document
from backend.retrieval.secure_retriever import secure_retrieve
from backend.llm.interface import generate_response
from backend.audit.response_auditor import audit_response
from backend.audit.logger import log_query

# ============================================================
# Auth Router
# ============================================================
auth_router = APIRouter(prefix="/auth", tags=["Authentication"])


@auth_router.post("/login", response_model=LoginResponse)
async def login(request: LoginRequest, db: AsyncSession = Depends(get_session)):
    """Authenticate user and return JWT with BLP clearance claims.

    POST /auth/login
    """
    result = await authenticate_user(request.email, request.password, db)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user, roles = result
    token = create_jwt(user, roles)

    return LoginResponse(
        access_token=token,
        user_id=str(user.user_id),
        email=user.email,
        full_name=user.full_name,
        clearance_level=user.clearance_level,
        department=user.department,
        roles=roles,
    )


# ============================================================
# Admin Router
# ============================================================
admin_router = APIRouter(prefix="/admin", tags=["Admin"])


@admin_router.post("/users", status_code=201)
async def create_user(
    request: CreateUserRequest,
    admin: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_session),
):
    """Create a new user with a clearance level. Admin only.

    POST /admin/users
    """
    # Check if user already exists
    existing = await db.execute(select(User).where(User.email == request.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="User already exists")

    user = User(
        email=request.email,
        password_hash=hash_password(request.password),
        full_name=request.full_name,
        clearance_level=request.clearance_level,
        department=request.department,
        is_admin=request.is_admin,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return {"user_id": str(user.user_id), "email": user.email, "clearance_level": user.clearance_level}


@admin_router.put("/users/{user_id}/roles")
async def assign_role(
    user_id: str,
    request: AssignRoleRequest,
    admin: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_session),
):
    """Assign a role to a user. Admin only.

    PUT /admin/users/{id}/roles
    """
    # Find role
    role_result = await db.execute(select(Role).where(Role.role_name == request.role_name))
    role = role_result.scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=404, detail=f"Role '{request.role_name}' not found")

    # Check if assignment already exists
    existing = await db.execute(
        select(UserRole)
        .where(UserRole.user_id == uuid.UUID(user_id))
        .where(UserRole.role_id == role.role_id)
    )
    if existing.scalar_one_or_none():
        return {"message": "Role already assigned"}

    user_role = UserRole(
        user_id=uuid.UUID(user_id),
        role_id=role.role_id,
        granted_by=uuid.UUID(str(admin.user_id)),
    )
    db.add(user_role)
    await db.commit()

    return {"message": f"Role '{request.role_name}' assigned to user {user_id}"}


# ============================================================
# Ingestion Router
# ============================================================
ingest_router = APIRouter(prefix="/ingest", tags=["Ingestion"])


@ingest_router.post("/document", response_model=IngestDocumentResponse)
async def ingest_doc(
    request: IngestDocumentRequest,
    user: UserContext = Depends(get_current_user),
):
    """Upload and ingest a document with security label.

    POST /ingest/document

    Requires at least INTERNAL clearance. The security_level assigned
    here is IMMUTABLE per the Tranquility Property.
    """
    if user.clearance_level < 2:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document ingestion requires INTERNAL clearance or higher",
        )

    # Cannot assign a security level higher than your own clearance
    if request.security_level > user.clearance_level:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot assign security level higher than your clearance",
        )

    result = ingest_document(
        document_name=request.document_name,
        content=request.content,
        security_level=request.security_level,
        owner_role=request.owner_role,
        workspace_id=request.workspace_id,
        created_by=str(user.user_id),
    )

    return IngestDocumentResponse(
        document_name=result.document_name,
        chunk_count=result.chunk_count,
        security_level=result.security_level,
        owner_role=result.owner_role,
        chunk_ids=result.chunk_ids,
    )


# ============================================================
# Query Router (Main RAG Pipeline)
# ============================================================
query_router = APIRouter(tags=["Query"])


@query_router.post("/query", response_model=QueryResponse)
async def query(
    request: QueryRequest,
    user: UserContext = Depends(get_current_user),
):
    """Main RAG query endpoint — full secure pipeline.

    POST /query

    Executes the complete three-checkpoint pipeline:
    1. CP1 (Auth Gateway) — already enforced by get_current_user dependency
    2. CP2 (Secure Retriever) — pgvector + RLS
    3. CP3 (Response Auditor) — *-property check

    Plus: Audit logging for every query.
    """
    # --- CP2: Secure Retrieval ---
    retrieval_result = secure_retrieve(
        query=request.query,
        user_ctx=user,
        top_k=request.top_k,
        workspace_id=request.workspace_id,
    )

    # --- LLM Generation ---
    llm_response = await generate_response(
        query=request.query,
        chunks=retrieval_result.permitted_chunks,
    )

    # --- CP3: Response Auditor (*-property) ---
    audit_result = audit_response(
        response_text=llm_response,
        user_ctx=user,
    )

    # --- Audit Logging ---
    audit_id = log_query(
        user_ctx=user,
        query_text=request.query,
        retrieval_result=retrieval_result,
        audit_result=audit_result,
    )

    # --- Build Response ---
    sources = [
        SourceChunk(
            chunk_id=c.chunk_id,
            security_level=c.security_level,
            document_name=c.document_name,
            similarity=c.similarity,
        )
        for c in retrieval_result.permitted_chunks
    ] if audit_result.safe else []

    violation_severity = None
    if not audit_result.safe and audit_result.violations:
        v = audit_result.violations[0]
        level_names = {1: "PUBLIC", 2: "INTERNAL", 3: "CONFIDENTIAL", 4: "EXECUTIVE"}
        violation_severity = (
            f"{level_names.get(v.chunk_security_level, 'UNKNOWN')} chunk "
            f"leaked into {level_names.get(user.clearance_level, 'UNKNOWN')} response"
        )

    return QueryResponse(
        response=audit_result.response,
        sources=sources,
        audit_id=audit_id,
        policy_enforced=True,
        violation_detected=not audit_result.safe,
        violation_severity=violation_severity,
    )


# ============================================================
# Audit Router
# ============================================================
audit_router = APIRouter(prefix="/audit", tags=["Audit"])


@audit_router.get("/logs", response_model=list[AuditLogEntry])
async def get_audit_logs(
    limit: int = 50,
    user: UserContext = Depends(require_admin),
):
    """Retrieve audit log for admin review.

    GET /audit/logs
    """
    conn = get_sync_connection(user="noteagent", password="noteagent_secret")
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT log_id, user_id, query_text, retrieved_chunk_ids,
               blocked_chunk_ids, violation_flags, response_hash,
               policy_enforced, violation_detected, violation_severity, logged_at
        FROM audit_log
        ORDER BY logged_at DESC
        LIMIT %s
        """,
        (limit,),
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    return [
        AuditLogEntry(
            log_id=str(r[0]),
            user_id=str(r[1]) if r[1] else "",
            query_text=r[2],
            retrieved_chunk_ids=[str(x) for x in r[3]] if r[3] else None,
            blocked_chunk_ids=[str(x) for x in r[4]] if r[4] else None,
            violation_flags=r[5],
            response_hash=r[6],
            policy_enforced=r[7] if r[7] is not None else True,
            violation_detected=r[8] if r[8] is not None else False,
            violation_severity=r[9],
            logged_at=str(r[10]),
        )
        for r in rows
    ]


@audit_router.get("/violations", response_model=list[ViolationEntry])
async def get_violations(
    limit: int = 50,
    user: UserContext = Depends(require_admin),
):
    """List detected *-property violations.

    GET /audit/violations
    """
    conn = get_sync_connection(user="noteagent", password="noteagent_secret")
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT log_id, user_id, query_text, violation_flags,
               violation_severity, logged_at
        FROM audit_log
        WHERE violation_detected = TRUE
        ORDER BY logged_at DESC
        LIMIT %s
        """,
        (limit,),
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    return [
        ViolationEntry(
            log_id=str(r[0]),
            user_id=str(r[1]) if r[1] else "",
            query_text=r[2],
            violation_flags=r[3] if r[3] else [],
            violation_severity=r[4],
            logged_at=str(r[5]),
        )
        for r in rows
    ]


# ============================================================
# Workspace Router
# ============================================================
workspace_router = APIRouter(tags=["Workspaces"])


@workspace_router.get("/workspaces", response_model=list[WorkspaceResponse])
async def list_workspaces(
    user: UserContext = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """List workspaces accessible to the current user.

    GET /workspaces

    Returns only workspaces where at least one of the user's roles
    is linked via workspace_roles.
    """
    result = await db.execute(
        text("""
            SELECT DISTINCT w.workspace_id, w.workspace_name, w.department, w.description
            FROM workspaces w
            JOIN workspace_roles wr ON w.workspace_id = wr.workspace_id
            JOIN roles r ON wr.role_id = r.role_id
            WHERE r.role_name = ANY(:roles)
            ORDER BY w.workspace_name
        """),
        {"roles": user.roles},
    )
    rows = result.fetchall()

    return [
        WorkspaceResponse(
            workspace_id=str(r[0]),
            workspace_name=r[1],
            department=r[2],
            description=r[3],
        )
        for r in rows
    ]
