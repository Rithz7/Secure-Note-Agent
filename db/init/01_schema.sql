-- ============================================================
-- Note Agent — Database Initialization
-- PostgreSQL 16 + pgvector
-- ============================================================

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- Table: workspaces
-- ============================================================
CREATE TABLE workspaces (
    workspace_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_name TEXT NOT NULL UNIQUE,
    department TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- Table: users
-- ============================================================
CREATE TABLE users (
    user_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    clearance_level INT NOT NULL CHECK (clearance_level BETWEEN 1 AND 4),
    department TEXT NOT NULL,
    is_admin BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- Table: roles
-- ============================================================
CREATE TABLE roles (
    role_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    role_name TEXT NOT NULL UNIQUE,
    max_clearance INT NOT NULL CHECK (max_clearance BETWEEN 1 AND 4),
    department TEXT NOT NULL,
    description TEXT
);

-- ============================================================
-- Table: user_roles (many-to-many)
-- ============================================================
CREATE TABLE user_roles (
    user_id UUID REFERENCES users(user_id) ON DELETE CASCADE,
    role_id UUID REFERENCES roles(role_id) ON DELETE CASCADE,
    granted_at TIMESTAMP DEFAULT NOW(),
    granted_by UUID REFERENCES users(user_id),
    PRIMARY KEY (user_id, role_id)
);

-- ============================================================
-- Table: workspace_roles (which roles can access which workspace)
-- ============================================================
CREATE TABLE workspace_roles (
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    role_id UUID REFERENCES roles(role_id) ON DELETE CASCADE,
    PRIMARY KEY (workspace_id, role_id)
);

-- ============================================================
-- Table: document_chunks
-- ============================================================
CREATE TABLE document_chunks (
    chunk_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    document_name TEXT NOT NULL,
    chunk_index INT NOT NULL DEFAULT 0,
    content TEXT NOT NULL,
    embedding vector(384),  -- dimension for all-MiniLM-L6-v2
    security_level INT NOT NULL CHECK (security_level BETWEEN 1 AND 4),
    owner_role TEXT NOT NULL,
    created_by UUID REFERENCES users(user_id),
    created_at TIMESTAMP DEFAULT NOW()
);

-- Create HNSW index for fast similarity search
CREATE INDEX ON document_chunks USING hnsw (embedding vector_cosine_ops);

-- ============================================================
-- Table: audit_log
-- ============================================================
CREATE TABLE audit_log (
    log_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(user_id),
    query_text TEXT,
    retrieved_chunk_ids UUID[],
    blocked_chunk_ids UUID[],
    violation_flags TEXT[],
    response_text TEXT,
    response_hash TEXT,
    policy_enforced BOOLEAN DEFAULT TRUE,
    violation_detected BOOLEAN DEFAULT FALSE,
    violation_severity TEXT,
    logged_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- Row-Level Security Policies
-- ============================================================

-- Enable RLS on document_chunks
ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY;

-- BLP Simple Security Property: user can only read chunks at or below clearance
-- AND matching role membership
CREATE POLICY blp_simple_security ON document_chunks
    FOR SELECT
    USING (
        security_level <= current_setting('app.user_clearance', true)::INT
        AND owner_role = ANY(
            string_to_array(current_setting('app.user_roles', true), ',')
        )
    );

-- Tranquility Property: security labels cannot be updated after creation
CREATE POLICY blp_tranquility ON document_chunks
    FOR UPDATE
    USING (FALSE);  -- Nobody can update security_level ever

-- Allow INSERT for document ingestion (authenticated users only)
CREATE POLICY allow_insert ON document_chunks
    FOR INSERT
    WITH CHECK (TRUE);

-- ============================================================
-- Create application role for backend connections
-- ============================================================
-- The backend connects as 'noteagent' user which is the superuser
-- For RLS we need to ensure the app user is NOT the table owner
-- since RLS doesn't apply to table owners.
-- We create a separate role for application queries.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_user') THEN
        CREATE ROLE app_user LOGIN PASSWORD 'app_user_secret';
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO app_user;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO app_user;
GRANT ALL ON audit_log TO app_user;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app_user;

-- Create a privileged role for the Response Auditor (bypasses RLS)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'auditor_role') THEN
        CREATE ROLE auditor_role LOGIN PASSWORD 'auditor_secret';
    END IF;
END
$$;

GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO auditor_role;
ALTER ROLE auditor_role BYPASSRLS;

-- ============================================================
-- Set default session variables so RLS doesn't error on missing GUCs
-- ============================================================
ALTER DATABASE noteagent SET app.user_clearance = '0';
ALTER DATABASE noteagent SET app.user_roles = '';
