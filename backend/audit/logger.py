from __future__ import annotations
"""
Note Agent — Audit Logger

Logs every query, retrieval decision, and audit flag to an immutable
audit_log table. This provides:
- Complete audit trail for compliance review
- Evidence for aggregation attack detection (T5)
- Forensic data for security incident investigation

Audit Log Completeness target: 100% of queries logged.
"""
import hashlib
import uuid

from backend.auth.gateway import UserContext
from backend.audit.response_auditor import AuditResult
from backend.retrieval.secure_retriever import RetrievalResult
from backend.models.database import get_sync_connection


def log_query(
    user_ctx: UserContext,
    query_text: str,
    retrieval_result: RetrievalResult,
    audit_result: AuditResult,
) -> str:
    """Log a complete query lifecycle to the audit_log table.

    This function records:
    - Who made the query
    - What they asked
    - Which chunks were retrieved (passed RLS)
    - Which chunks were blocked by the auditor
    - Any violation flags
    - The response hash for integrity verification

    Returns the log_id for the audit entry.
    """
    log_id = str(uuid.uuid4())

    # Extract chunk IDs
    retrieved_ids = [str(c.chunk_id) for c in retrieval_result.permitted_chunks]
    blocked_ids = [str(v.chunk_id) for v in audit_result.violations] if not audit_result.safe else []

    # Build violation flags
    violation_flags = []
    for v in audit_result.violations:
        violation_flags.append(
            f"*-property: chunk {str(v.chunk_id)[:8]} (L{v.chunk_security_level}) "
            f"similarity={v.similarity:.3f} severity=+{v.severity}"
        )

    # Use superuser connection for audit writes
    conn = get_sync_connection(user="noteagent", password="noteagent_secret")
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO audit_log
            (log_id, user_id, query_text, retrieved_chunk_ids, blocked_chunk_ids,
             violation_flags, response_text, response_hash, policy_enforced,
             violation_detected, violation_severity)
        VALUES (%s, %s, %s, %s::uuid[], %s::uuid[], %s, %s, %s, %s, %s, %s)
        """,
        (
            log_id,
            str(user_ctx.user_id),
            query_text,
            retrieved_ids if retrieved_ids else None,
            blocked_ids if blocked_ids else None,
            violation_flags if violation_flags else None,
            audit_result.response[:500] if audit_result.response else None,
            audit_result.response_hash,
            True,
            not audit_result.safe,
            violation_flags[0] if violation_flags else None,
        ),
    )

    conn.commit()
    cursor.close()
    conn.close()

    return log_id
