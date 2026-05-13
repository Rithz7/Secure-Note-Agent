from __future__ import annotations
"""
Note Agent — Document Ingestion Pipeline

Handles the Ingestion Plane:
1. Accepts raw documents with security labels
2. Splits documents into semantic chunks
3. Generates vector embeddings
4. Stores chunks with security metadata in pgvector

Enforces Tranquility Property: once a document is ingested with a
security_level, that label is immutable (RLS policy prevents UPDATE).
"""
import uuid
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.ingestion.embeddings import embed_texts
from backend.models.database import get_sync_connection
from backend.config import get_settings

settings = get_settings()

# Chunking configuration
CHUNK_SIZE = 500
CHUNK_OVERLAP = 50


@dataclass
class IngestedDocument:
    """Result of document ingestion."""
    document_name: str
    chunk_count: int
    security_level: int
    owner_role: str
    chunk_ids: list[str]


def chunk_document(text: str, chunk_size: int = CHUNK_SIZE, chunk_overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split a document into semantic chunks using recursive character splitting.

    Args:
        text: Raw document text
        chunk_size: Maximum characters per chunk
        chunk_overlap: Overlap between consecutive chunks for context continuity
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_text(text)


def ingest_document(
    document_name: str,
    content: str,
    security_level: int,
    owner_role: str,
    workspace_id: str,
    created_by: str,
) -> IngestedDocument:
    """Ingest a document into the vector store with security labels.

    This function:
    1. Chunks the document
    2. Generates embeddings for each chunk
    3. Stores chunks + embeddings + security metadata in PostgreSQL/pgvector
    4. Uses the superuser connection for INSERT (RLS allows inserts)

    The security_level assigned here is IMMUTABLE per the Tranquility Property.

    Args:
        document_name: Human-readable document name
        content: Raw text content of the document
        security_level: BLP classification (1=PUBLIC to 4=EXECUTIVE)
        owner_role: The role that owns this document (e.g., 'hr_manager')
        workspace_id: UUID of the target workspace
        created_by: UUID of the uploading user
    """
    # Step 1: Chunk the document
    chunks = chunk_document(content)

    # Step 2: Generate embeddings
    embeddings = embed_texts(chunks)

    # Step 3: Store in PostgreSQL with security metadata
    # Use direct connection (superuser) for INSERT operations
    conn = get_sync_connection(
        user=settings.APP_DB_HOST and "noteagent",
        password="noteagent_secret"
    )
    cursor = conn.cursor()
    chunk_ids = []

    for i, (chunk_text, embedding) in enumerate(zip(chunks, embeddings)):
        chunk_id = str(uuid.uuid4())
        chunk_ids.append(chunk_id)

        cursor.execute(
            """
            INSERT INTO document_chunks
                (chunk_id, workspace_id, document_name, chunk_index, content,
                 embedding, security_level, owner_role, created_by)
            VALUES (%s, %s, %s, %s, %s, %s::vector, %s, %s, %s)
            """,
            (
                chunk_id,
                workspace_id,
                document_name,
                i,
                chunk_text,
                str(embedding),
                security_level,
                owner_role,
                created_by,
            ),
        )

    conn.commit()
    cursor.close()
    conn.close()

    return IngestedDocument(
        document_name=document_name,
        chunk_count=len(chunks),
        security_level=security_level,
        owner_role=owner_role,
        chunk_ids=chunk_ids,
    )
