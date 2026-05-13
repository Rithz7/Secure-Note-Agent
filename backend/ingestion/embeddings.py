from __future__ import annotations
"""
Note Agent — Embedding Service

Generates vector embeddings for document chunks and queries using
sentence-transformers (local) for privacy-preserving operation.

The embedding dimension (384 for all-MiniLM-L6-v2) must match the
pgvector column definition in the database schema.
"""
import numpy as np
from sentence_transformers import SentenceTransformer
from backend.config import get_settings

settings = get_settings()

# Lazy-loaded model singleton
_model = None


def get_model() -> SentenceTransformer:
    """Load the sentence-transformers model (cached singleton)."""
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _model


def embed_text(text: str) -> list[float]:
    """Generate an embedding vector for a single text string.

    Returns a list of floats with dimension matching EMBEDDING_DIMENSION.
    """
    model = get_model()
    embedding = model.encode(text, normalize_embeddings=True)
    return embedding.tolist()


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Generate embedding vectors for multiple texts (batched).

    More efficient than calling embed_text() in a loop.
    """
    model = get_model()
    embeddings = model.encode(texts, normalize_embeddings=True, batch_size=32)
    return embeddings.tolist()


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two embedding vectors.

    Used by the Response Auditor to detect information leakage.
    """
    a = np.array(vec_a)
    b = np.array(vec_b)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10))
