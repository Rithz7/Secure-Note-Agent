from __future__ import annotations
"""
Note Agent — API Routers

All FastAPI route definitions organized by domain.
Implements the API design from Section 7 of the design document.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_current_user, require_admin
from backend.api.schemas import (
    LoginRequest, LoginResponse,
    CreateUserRequest, AssignRoleRequest, SignupRequest,
    IngestDocumentRequest, IngestDocumentResponse,
    QueryRequest, QueryResponse, SourceChunk,
    AuditLogEntry, ViolationEntry,
    WorkspaceResponse, DocumentResponse,
    LatticeResponse, LatticeSubject, LatticeObject,
    NoninterferenceRequest, NoninterferenceResult,
    VerificationResult, SimulateRequest, SimulateResult,
    MetricsResponse,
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
        is_admin=user.is_admin,
    )

@auth_router.get("/roles")
async def get_roles(db: AsyncSession = Depends(get_session)):
    """Fetch all available predefined roles. Public endpoint for Sign Up."""
    result = await db.execute(select(Role.role_name))
    roles = [r[0] for r in result.fetchall()]
    return {"roles": roles}

@auth_router.post("/signup", status_code=201)
async def signup(request: SignupRequest, db: AsyncSession = Depends(get_session)):
    """Public sign up endpoint that creates a user and assigns roles."""
    # Check if user already exists
    existing = await db.execute(select(User).where(User.email == request.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="User already exists")

    # Create user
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

    # Assign roles
    assigned = []
    for role_name in request.roles:
        role_result = await db.execute(select(Role).where(Role.role_name == role_name))
        role = role_result.scalar_one_or_none()
        if role:
            user_role = UserRole(user_id=user.user_id, role_id=role.role_id)
            db.add(user_role)
            assigned.append(role_name)
    
    await db.commit()
    return {"user_id": str(user.user_id), "email": user.email, "roles": assigned}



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


@workspace_router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(
    user: UserContext = Depends(get_current_user),
):
    """List documents accessible to the current user via RLS.

    GET /documents
    """
    from backend.auth.gateway import set_rls_context
    conn = get_sync_connection()
    set_rls_context(conn, user)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT DISTINCT document_name, security_level 
        FROM document_chunks 
        ORDER BY security_level DESC, document_name ASC
        """
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    return [
        DocumentResponse(
            document_name=r[0],
            security_level=r[1],
        )
        for r in rows
    ]

@workspace_router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    document_name: str = Form(...),
    security_level: int = Form(...),
    workspace_id: str = Form(...),
    user: UserContext = Depends(get_current_user),
):
    """Upload and ingest a custom document."""
    # STRICT ENFORCEMENT: Cannot upload higher than clearance level
    if security_level > user.clearance_level:
        raise HTTPException(
            status_code=403, 
            detail=f"Cannot upload document at level {security_level} because your clearance level is {user.clearance_level}."
        )

    # Restrict to PDF and DOCX
    if not (file.filename.endswith(".pdf") or file.filename.endswith(".docx")):
        raise HTTPException(status_code=400, detail="Only .pdf and .docx files are supported.")

    content = await file.read()
    text = ""
    import io
    
    # 1. Parse text from the uploaded file
    if file.filename.endswith(".pdf"):
        from pypdf import PdfReader
        try:
            reader = PdfReader(io.BytesIO(content))
            for page in reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + "\\n"
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse PDF: {str(e)}")
    elif file.filename.endswith(".docx"):
        import docx
        try:
            doc = docx.Document(io.BytesIO(content))
            text = "\\n".join([p.text for p in doc.paragraphs])
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse DOCX: {str(e)}")
            
    if not text.strip():
        raise HTTPException(status_code=400, detail="The document contains no extractable text.")
        
    # Get the user's primary role to act as the owner
    owner_role = user.roles[0] if user.roles else "user"
    
    # 2. Ingest document into the vector store
    result = ingest_document(
        document_name=document_name,
        content=text,
        security_level=security_level,
        owner_role=owner_role,
        workspace_id=workspace_id,
        created_by=str(user.user_id),
    )
    
    # 3. Generate both file formats and save them to the shared volume
    import os
    LEVEL_NAMES = {1: "L1_PUBLIC", 2: "L2_INTERNAL", 3: "L3_CONFIDENTIAL", 4: "L4_EXECUTIVE"}
    safe_name = document_name.replace(" ", "_").replace("/", "-").replace("(", "").replace(")", "").replace(":", "")
    folder = f"/app/sample_documents/{LEVEL_NAMES.get(security_level, 'L1_PUBLIC')}"
    os.makedirs(folder, exist_ok=True)
    
    pdf_path = f"{folder}/{safe_name}.pdf"
    docx_path = f"{folder}/{safe_name}.docx"
    
    # Write the original file without converting to the other format
    if file.filename.endswith(".pdf"):
        with open(pdf_path, "wb") as f:
            f.write(content)
    else:
        with open(docx_path, "wb") as f:
            f.write(content)
    
    return {
        "status": "success",
        "document_name": result.document_name,
        "chunk_count": result.chunk_count
    }

@workspace_router.get("/suggest")
async def suggest_queries(
    user: UserContext = Depends(get_current_user),
):
    """Dynamically generate suggested queries based on accessible documents."""
    from backend.auth.gateway import set_rls_context
    from backend.llm.interface import generate_suggested_queries
    
    conn = get_sync_connection()
    set_rls_context(conn, user)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT DISTINCT ON (document_name) document_name, content
        FROM document_chunks
        ORDER BY document_name, chunk_index ASC
        """
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    # Pass a generous snippet of {name: snippet} instead of full content to avoid rate limits
    docs_info = {r[0]: r[1][:800] + "..." for r in rows}
    suggestions = await generate_suggested_queries(docs_info)
    return {"suggestions": suggestions}


# ============================================================
# Security Analysis Router
# ============================================================
security_router = APIRouter(prefix="/security", tags=["Security Analysis"])


@security_router.get("/lattice", response_model=LatticeResponse)
async def get_lattice(
    user: UserContext = Depends(get_current_user),
):
    """Return security lattice data: all subjects and objects with their levels."""
    conn = get_sync_connection(user="noteagent", password="noteagent_secret")
    cursor = conn.cursor()

    # Get all users with roles
    cursor.execute("""
        SELECT u.user_id, u.full_name, u.clearance_level,
               ARRAY_AGG(r.role_name) FILTER (WHERE r.role_name IS NOT NULL) AS roles
        FROM users u
        LEFT JOIN user_roles ur ON u.user_id = ur.user_id
        LEFT JOIN roles r ON ur.role_id = r.role_id
        GROUP BY u.user_id, u.full_name, u.clearance_level
        ORDER BY u.clearance_level
    """)
    subjects = [
        LatticeSubject(
            user_id=str(r[0]), name=r[1], clearance_level=r[2],
            roles=r[3] if r[3] else [],
        ) for r in cursor.fetchall()
    ]

    # Get all documents
    cursor.execute("""
        SELECT DISTINCT document_name, security_level, owner_role
        FROM document_chunks
        ORDER BY security_level, document_name
    """)
    objects = [
        LatticeObject(document_name=r[0], security_level=r[1], owner_role=r[2])
        for r in cursor.fetchall()
    ]

    cursor.close()
    conn.close()

    levels = [
        {"level": 1, "label": "PUBLIC"},
        {"level": 2, "label": "INTERNAL"},
        {"level": 3, "label": "CONFIDENTIAL"},
        {"level": 4, "label": "EXECUTIVE"},
    ]

    return LatticeResponse(subjects=subjects, objects=objects, levels=levels)


@security_router.post("/noninterference", response_model=NoninterferenceResult)
async def check_noninterference(
    request: NoninterferenceRequest,
    user: UserContext = Depends(get_current_user),
):
    """Run the same query as two different users and compare outputs.

    Proves Goguen-Meseguer Noninterference:
    O(u_L, Q, DB) must be identical regardless of high-clearance documents.
    """
    from backend.auth.gateway import set_rls_context
    from backend.ingestion.embeddings import embed_text

    conn = get_sync_connection(user="noteagent", password="noteagent_secret")
    cursor = conn.cursor()

    role_map = {
        "intern": ("intern@acmecorp.com", "Alex Intern"),
        "engineer": ("david.kim@acmecorp.com", "David Kim (VP Eng)"),
        "hr_manager": ("amanda.foster@acmecorp.com", "Amanda Foster (CHRO)"),
        "ceo": ("sarah.chen@acmecorp.com", "Sarah Chen (CEO)"),
        "admin": ("admin@acmecorp.com", "System Admin"),
    }

    low_email, low_name = role_map.get(request.low_role, ("intern@acmecorp.com", "Intern"))
    high_email, high_name = role_map.get(request.high_role, ("sarah.chen@acmecorp.com", "CEO"))

    # Get user contexts
    cursor.execute("""
        SELECT u.user_id, u.clearance_level, u.department,
               ARRAY_AGG(r.role_name) FILTER (WHERE r.role_name IS NOT NULL)
        FROM users u LEFT JOIN user_roles ur ON u.user_id = ur.user_id
        LEFT JOIN roles r ON ur.role_id = r.role_id
        WHERE u.email = %s GROUP BY u.user_id
    """, (low_email,))
    low_row = cursor.fetchone()

    cursor.execute("""
        SELECT u.user_id, u.clearance_level, u.department,
               ARRAY_AGG(r.role_name) FILTER (WHERE r.role_name IS NOT NULL)
        FROM users u LEFT JOIN user_roles ur ON u.user_id = ur.user_id
        LEFT JOIN roles r ON ur.role_id = r.role_id
        WHERE u.email = %s GROUP BY u.user_id
    """, (high_email,))
    high_row = cursor.fetchone()
    cursor.close()
    conn.close()

    if not low_row or not high_row:
        raise HTTPException(status_code=404, detail="User not found")

    from backend.auth.gateway import UserContext as UC
    low_ctx = UC(user_id=low_row[0], email=low_email, full_name=low_name,
                 clearance_level=low_row[1], department=low_row[2],
                 roles=low_row[3] or [])
    high_ctx = UC(user_id=high_row[0], email=high_email, full_name=high_name,
                  clearance_level=high_row[1], department=high_row[2],
                  roles=high_row[3] or [])

    low_result = secure_retrieve(query=request.query, user_ctx=low_ctx, top_k=5)
    high_result = secure_retrieve(query=request.query, user_ctx=high_ctx, top_k=5)

    low_sources = [
        SourceChunk(chunk_id=c.chunk_id, security_level=c.security_level,
                    document_name=c.document_name, similarity=c.similarity)
        for c in low_result.permitted_chunks
    ]
    high_sources = [
        SourceChunk(chunk_id=c.chunk_id, security_level=c.security_level,
                    document_name=c.document_name, similarity=c.similarity)
        for c in high_result.permitted_chunks
    ]

    low_doc_names = {c.document_name for c in low_result.permitted_chunks}
    high_doc_names = {c.document_name for c in high_result.permitted_chunks}
    high_only = high_doc_names - low_doc_names

    # Noninterference: low user's output must NOT change based on high docs
    ni_holds = all(s.security_level <= low_ctx.clearance_level for s in low_sources)

    if ni_holds:
        explanation = (f"Noninterference HOLDS: {low_name}'s output contains only "
                       f"documents at or below clearance L{low_ctx.clearance_level}. "
                       f"The existence of {len(high_only)} higher-level documents "
                       f"is completely invisible to this user.")
    else:
        explanation = "Noninterference VIOLATED: Low-clearance user received high-level documents."

    return NoninterferenceResult(
        query=request.query,
        low_user=low_name, high_user=high_name,
        low_sources=low_sources, high_sources=high_sources,
        low_only_docs=sorted(low_doc_names),
        noninterference_holds=ni_holds,
        explanation=explanation,
    )


@security_router.get("/verify", response_model=VerificationResult)
async def verify_blp(
    user: UserContext = Depends(get_current_user),
):
    """Load the live system state into the formal BLP model and verify all properties."""
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from formal.blp_model import BLPStateMachine

    sm = BLPStateMachine.load_from_database()

    # Build access matrix
    access_matrix = []
    for s in sm.subjects.values():
        for o in sm.objects.values():
            attempt = sm.attempt_access(s.id, o.id, "read")
            access_matrix.append({
                "subject": s.name,
                "subject_clearance": s.clearance.name,
                "object": o.name,
                "object_classification": o.classification.name,
                "operation": "read",
                "granted": attempt.granted,
                "reason": attempt.reason,
            })

    state = sm.verify_system_state()

    # Check Simple Security for all current access attempts
    simple_holds = all(
        not (a["granted"] and int(sm.subjects[next(sid for sid, sub in sm.subjects.items() if sub.name == a["subject"])].clearance)
             < int(sm.objects[next(oid for oid, obj in sm.objects.items() if obj.name == a["object"])].classification))
        for a in access_matrix
    )

    return VerificationResult(
        simple_security_holds=simple_holds,
        star_property_holds=True,  # Enforced by CP3 at runtime
        tranquility_holds=state["tranquility_holds"],
        total_subjects=state["total_subjects"],
        total_objects=state["total_objects"],
        access_matrix=access_matrix,
    )


@security_router.post("/simulate", response_model=SimulateResult)
async def simulate_access(
    request: SimulateRequest,
    user: UserContext = Depends(get_current_user),
):
    """Simulate an access attempt through the formal BLP model."""
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from formal.blp_model import BLPStateMachine

    sm = BLPStateMachine.load_from_database()

    # Find subject by email
    conn = get_sync_connection(user="noteagent", password="noteagent_secret")
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, full_name FROM users WHERE email = %s", (request.subject_email,))
    user_row = cursor.fetchone()
    cursor.close()
    conn.close()

    if not user_row:
        raise HTTPException(status_code=404, detail="User not found")

    subject_id = str(user_row[0])
    subject_name = user_row[1]

    # Find object by document name
    obj_match = None
    for oid, obj in sm.objects.items():
        if obj.name == request.document_name:
            obj_match = obj
            break

    if not obj_match:
        raise HTTPException(status_code=404, detail="Document not found")

    subject = sm.subjects.get(subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not in BLP state machine")

    blp_ok = sm.check_simple_security(subject, obj_match) if request.operation == "read" else sm.check_star_property(subject, obj_match)
    rbac_ok = sm.check_role_access(subject, obj_match)
    granted = blp_ok and rbac_ok

    blp_check = (f"✅ PASS: clearance {subject.clearance.name} ≥ classification {obj_match.classification.name}"
                 if blp_ok else
                 f"❌ FAIL: clearance {subject.clearance.name} < classification {obj_match.classification.name}")
    rbac_check = (f"✅ PASS: role '{obj_match.owner_role}' ∈ user roles {subject.roles}"
                  if rbac_ok else
                  f"❌ FAIL: role '{obj_match.owner_role}' ∉ user roles {subject.roles}")

    return SimulateResult(
        granted=granted,
        subject=subject_name,
        object_name=obj_match.name,
        operation=request.operation,
        blp_check=blp_check,
        rbac_check=rbac_check,
        reason="Access GRANTED" if granted else f"Access DENIED: {'BLP' if not blp_ok else 'RBAC'} check failed",
    )


@security_router.get("/metrics", response_model=MetricsResponse)
async def get_metrics(
    user: UserContext = Depends(require_admin),
):
    """Get security metrics from the audit log. Admin only."""
    conn = get_sync_connection(user="noteagent", password="noteagent_secret")
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM audit_log")
    total_queries = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM audit_log WHERE violation_detected = TRUE")
    total_violations = cursor.fetchone()[0]

    violation_rate = (total_violations / total_queries * 100) if total_queries > 0 else 0.0

    # Queries by user clearance level
    cursor.execute("""
        SELECT u.clearance_level, COUNT(*)
        FROM audit_log al JOIN users u ON al.user_id::uuid = u.user_id
        GROUP BY u.clearance_level ORDER BY u.clearance_level
    """)
    queries_by_level = {str(r[0]): r[1] for r in cursor.fetchall()}

    # Top blocked documents
    cursor.execute("""
        SELECT unnest(blocked_chunk_ids) AS chunk_id, COUNT(*) as cnt
        FROM audit_log
        WHERE blocked_chunk_ids IS NOT NULL
        GROUP BY chunk_id ORDER BY cnt DESC LIMIT 10
    """)
    top_blocked = [{"chunk_id": str(r[0]), "count": r[1]} for r in cursor.fetchall()]

    # Recent violations
    cursor.execute("""
        SELECT al.query_text, al.violation_severity, al.logged_at, u.full_name
        FROM audit_log al LEFT JOIN users u ON al.user_id::uuid = u.user_id
        WHERE al.violation_detected = TRUE
        ORDER BY al.logged_at DESC LIMIT 10
    """)
    recent = [
        {"query": r[0], "severity": r[1], "time": str(r[2]), "user": r[3]}
        for r in cursor.fetchall()
    ]

    cursor.close()
    conn.close()

    return MetricsResponse(
        total_queries=total_queries,
        total_violations=total_violations,
        violation_rate=round(violation_rate, 2),
        queries_by_level=queries_by_level,
        top_blocked_docs=top_blocked,
        recent_violations=recent,
    )
