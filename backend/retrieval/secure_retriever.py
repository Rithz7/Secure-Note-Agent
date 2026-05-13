from __future__ import annotations
"""
Note Agent — Secure Retriever (Checkpoint 2)

Enforces: BLP Simple Security Property via PostgreSQL Row-Level Security.

The retriever performs a pgvector cosine similarity search, but because
RLS is active on the connection, the database automatically excludes
chunks above the user's clearance level or outside their role scope.

No application code needs to manually filter — the DB is the enforcement
point (Week 7: Assurance — RLS at DB layer = highest assurance).

This checkpoint implements the Combined Access Predicate:
    access(u, o) = TRUE iff λ(u) >= λ(o) AND role(u) ∩ permitted_roles(o) ≠ ∅
"""
from dataclasses import dataclass, field
import uuid

from backend.auth.gateway import UserContext, set_rls_context
from backend.ingestion.embeddings import embed_text
from backend.models.database import get_sync_connection


@dataclass
class RetrievedChunk:
    """A document chunk returned from the secure retriever."""
    chunk_id: str
    content: str
    security_level: int
    owner_role: str
    similarity: float
    document_name: str


@dataclass
class RetrievalResult:
    """Result of a secure retrieval operation."""
    permitted_chunks: list[RetrievedChunk] = field(default_factory=list)
    query_embedding: list[float] = field(default_factory=list)


def secure_retrieve(
    query: str,
    user_ctx: UserContext,
    top_k: int = 5,
    workspace_id: str = None,
) -> RetrievalResult:
    """Perform a BLP-secured vector similarity search.

    This is Checkpoint 2. The function:
    1. Embeds the user's query
    2. Opens a connection as app_user (RLS-enforced role)
    3. Sets session variables for RLS (clearance + roles)
    4. Performs pgvector similarity search — RLS automatically filters
    5. Returns only chunks the user is authorized to see

    Args:
        query: The user's natural language query
        user_ctx: Resolved user context from Auth Gateway (CP1)
        top_k: Number of similar chunks to retrieve
        workspace_id: Optional workspace filter

    Returns:
        RetrievalResult with permitted chunks
    """
    # Step 1: Embed the query
    query_embedding = embed_text(query)

    # Step 2: Open RLS-enforced connection
    conn = get_sync_connection()
    set_rls_context(conn, user_ctx)

    cursor = conn.cursor()

    # Step 3: Perform vector similarity search with RLS active
    # The WHERE clause on workspace_id is additional filtering;
    # RLS automatically enforces security_level and owner_role
    if workspace_id:
        cursor.execute(
            """
            SELECT chunk_id, content, security_level, owner_role, document_name,
                   1 - (embedding <=> %s::vector) AS similarity
            FROM document_chunks
            WHERE workspace_id = %s
            ORDER BY embedding <=> %s::vector
            LIMIT %s
            """,
            (str(query_embedding), workspace_id, str(query_embedding), top_k),
        )
    else:
        cursor.execute(
            """
            SELECT chunk_id, content, security_level, owner_role, document_name,
                   1 - (embedding <=> %s::vector) AS similarity
            FROM document_chunks
            ORDER BY embedding <=> %s::vector
            LIMIT %s
            """,
            (str(query_embedding), str(query_embedding), top_k),
        )

    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    # Step 4: Build result
    chunks = [
        RetrievedChunk(
            chunk_id=str(row[0]),
            content=row[1],
            security_level=row[2],
            owner_role=row[3],
            document_name=row[4],
            similarity=float(row[5]),
        )
        for row in rows
    ]

    return RetrievalResult(
        permitted_chunks=chunks,
        query_embedding=query_embedding,
    )
