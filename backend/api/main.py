from __future__ import annotations
"""
Note Agent — FastAPI Application Entry Point

Assembles all routers and middleware into the main application.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routers import (
    auth_router,
    admin_router,
    ingest_router,
    query_router,
    audit_router,
    workspace_router,
    security_router,
)

app = FastAPI(
    title="Note Agent",
    description=(
        "Secure RAG System with Formal Access Control. "
        "Enforces Bell-LaPadula (BLP) + Role-Based Access Control (RBAC) "
        "over a semantic vector database with three security checkpoints."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS middleware (permissive for demo; restrict in production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(ingest_router)
app.include_router(query_router)
app.include_router(audit_router)
app.include_router(workspace_router)
app.include_router(security_router)


@app.get("/", tags=["Health"])
async def root():
    """Health check endpoint."""
    return {
        "service": "Note Agent",
        "status": "operational",
        "security_model": "BLP + RBAC",
        "checkpoints": ["CP1: Auth Gateway", "CP2: Secure Retriever (RLS)", "CP3: Response Auditor (*-property)"],
    }


@app.get("/health", tags=["Health"])
async def health():
    """Detailed health check."""
    return {"status": "healthy"}
