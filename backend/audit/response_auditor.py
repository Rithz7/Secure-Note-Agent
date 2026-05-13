from __future__ import annotations
"""
Note Agent — Response Auditor (Checkpoint 3 — *-Property)

Enforces: BLP *-Property (No Write Down).

After the LLM generates its response, the auditor checks whether the
response contains information that could only have come from blocked
chunks (chunks above the user's clearance level).

This catches synthesis/inference attacks (A2) where the LLM paraphrases
restricted content without quoting it directly.

The auditor uses a PRIVILEGED database connection (bypasses RLS) to
fetch embeddings of all blocked chunks, then computes cosine similarity
between the response and each blocked chunk.

Theory mapping:
- Week 6: Unwinding Theorem, Nondeducibility — the user should not be
  able to deduce SECRET content from the response.
- Week 8: Entropy, Information Flow — cosine similarity threshold is an
  entropy-based measure of information flow from blocked chunks.
"""
import hashlib
from dataclasses import dataclass, field

from backend.auth.gateway import UserContext
from backend.config import get_settings
from backend.ingestion.embeddings import embed_text, cosine_similarity
from backend.models.database import get_auditor_connection

settings = get_settings()


@dataclass
class ViolationFlag:
    """A detected *-property violation."""
    chunk_id: str
    similarity: float
    severity: int  # gap between chunk level and user clearance
    chunk_security_level: int
    content_preview: str = ""


@dataclass
class AuditResult:
    """Result of the Response Auditor check."""
    safe: bool
    response: str
    violations: list[ViolationFlag] = field(default_factory=list)
    response_hash: str = ""


def audit_response(
    response_text: str,
    user_ctx: UserContext,
) -> AuditResult:
    """Audit an LLM response for *-property violations.

    This is Checkpoint 3. The function:
    1. Embeds the LLM's response
    2. Opens a PRIVILEGED connection (bypasses RLS) to fetch blocked chunks
    3. Computes cosine similarity between response and each blocked chunk
    4. If similarity exceeds LEAKAGE_THRESHOLD, flags a *-property violation
    5. Returns a redacted response if violations are detected

    Args:
        response_text: The raw LLM response
        user_ctx: The user's resolved context

    Returns:
        AuditResult with safety determination and any violation details
    """
    # Compute response hash for audit trail integrity
    response_hash = hashlib.sha256(response_text.encode()).hexdigest()

    # Step 1: Embed the response
    resp_embedding = embed_text(response_text)

    # Step 2: Fetch ALL chunks above user's clearance (privileged connection)
    conn = get_auditor_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT chunk_id, content, embedding, security_level
        FROM document_chunks
        WHERE security_level > %s
        """,
        (user_ctx.clearance_level,),
    )

    blocked_chunks = cursor.fetchall()
    cursor.close()
    conn.close()

    # Step 3: Check cosine similarity against each blocked chunk
    violations = []
    for row in blocked_chunks:
        chunk_id = str(row[0])
        chunk_content = row[1]
        chunk_embedding_str = row[2]
        chunk_security_level = row[3]

        # Parse the embedding from PostgreSQL vector format
        if isinstance(chunk_embedding_str, str):
            chunk_embedding = [float(x) for x in chunk_embedding_str.strip("[]").split(",")]
        else:
            chunk_embedding = list(chunk_embedding_str)

        similarity = cosine_similarity(resp_embedding, chunk_embedding)

        if similarity > settings.LEAKAGE_THRESHOLD:
            violations.append(ViolationFlag(
                chunk_id=chunk_id,
                similarity=similarity,
                severity=chunk_security_level - user_ctx.clearance_level,
                chunk_security_level=chunk_security_level,
                content_preview=chunk_content[:100] + "..." if len(chunk_content) > 100 else chunk_content,
            ))

    # Step 4: Return result
    if violations:
        # Sort by severity (highest first)
        violations.sort(key=lambda v: v.severity, reverse=True)

        severity_labels = {1: "INTERNAL", 2: "CONFIDENTIAL", 3: "EXECUTIVE"}
        max_severity = max(v.severity for v in violations)
        severity_desc = severity_labels.get(max_severity, f"Level +{max_severity}")

        return AuditResult(
            safe=False,
            response=settings.REDACTION_MESSAGE,
            violations=violations,
            response_hash=response_hash,
        )

    return AuditResult(
        safe=True,
        response=response_text,
        response_hash=response_hash,
    )
