# Information Flow and Access Control Formalization in an AI-Powered Semantic Knowledge Graph

> **ECS 235B — Foundations of Computer & Information Security**  
> Spring Quarter 2026 · UC Davis

An enterprise RAG (Retrieval-Augmented Generation) system that formally enforces **Bell-LaPadula (BLP)** confidentiality policies and **Role-Based Access Control (RBAC)** over a semantic vector database. Prevents cross-departmental information leakage in LLM-powered note retrieval using three security checkpoints grounded in formal security theory.

## Demo Video

<video src="https://github.com/Vikhas/Secure-Note-Agent/raw/main/cis-demo.mp4" controls="controls" style="max-width: 100%;">
  Your browser does not support the video tag.
</video>

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    QUERY PLANE                          │
│                                                         │
│  User Query                                             │
│      │                                                  │
│      ▼                                                  │
│  ┌──────────────┐                                       │
│  │ CP1: Auth    │ JWT verification, BLP subject labeling│
│  │ Gateway      │ Sets PostgreSQL RLS session vars      │
│  └──────┬───────┘                                       │
│         ▼                                               │
│  ┌──────────────┐                                       │
│  │ CP2: Secure  │ pgvector similarity search            │
│  │ Retriever    │ PostgreSQL RLS auto-filters chunks    │
│  └──────┬───────┘                                       │
│         ▼                                               │
│  ┌──────────────┐                                       │
│  │ LLM Interface│ Hardened system prompt (anti-injection)│
│  └──────┬───────┘                                       │
│         ▼                                               │
│  ┌──────────────┐                                       │
│  │ CP3: Response│ *-Property enforcement via cosine     │
│  │ Auditor      │ similarity to blocked chunks          │
│  └──────┬───────┘                                       │
│         ▼                                               │
│  ┌──────────────┐                                       │
│  │ Audit Logger │ Immutable query log for forensics     │
│  └──────────────┘                                       │
└─────────────────────────────────────────────────────────┘
```

## Security Model

| Property | Implementation |
|---|---|
| **Simple Security (No Read Up)** | CP2 — PostgreSQL RLS ensures `security_level <= user_clearance` |
| ***-Property (No Write Down)** | CP3 — Response Auditor detects leakage via embedding similarity |
| **Tranquility** | RLS `FOR UPDATE USING (FALSE)` — labels immutable after ingestion |
| **RBAC** | Combined predicate: `access(u,o) = λ(u) ≥ λ(o) AND role(u) ∩ roles(o) ≠ ∅` |
| **Noninterference** | Output to low-clearance user identical regardless of high-clearance docs |

### Security Lattice

| Level | Label | Example Documents |
|---|---|---|
| L4 | EXECUTIVE | Layoff memos, M&A docs, board minutes |
| L3 | CONFIDENTIAL | HR reviews, salary bands, PIP documents |
| L2 | INTERNAL | Architecture docs, sprint plans, tech specs |
| L1 | PUBLIC | Onboarding guide, product brochure, org chart |

## Quick Start

### Prerequisites
- Docker & Docker Compose
- An API key for OpenAI or Groq (for LLM responses)

### 1. Clone & Configure

```bash
cd ECS235B-project
cp .env.example .env
# Edit .env with your API key (OPENAI_API_KEY or GROQ_API_KEY)
```

### 2. Start Services

```bash
docker-compose up -d
```

This starts:
- **PostgreSQL 16 + pgvector** (port 5432)
- **FastAPI Backend** (port 8000)
- **Streamlit Demo** (port 8501)

### 3. Seed the Database

```bash
docker exec -it noteagent-backend python -m scripts.seed_database
```

### 4. Access the Demo

- **Streamlit Demo**: http://localhost:8501
- **API Docs (Swagger)**: http://localhost:8000/docs
- **API Docs (ReDoc)**: http://localhost:8000/redoc

### 5. Testing the Application (For Graders)
To test the application, we recommend using the pre-configured test accounts below. 
You can use the brand new PDF files located in the `test_upload_files/` directory to test the automated PDF-to-DOCX converter and Row-Level Security!

1. Log into the UI at `http://localhost:8501` using one of the accounts below.
2. Navigate to **My Documents** and test uploading the PDFs from the `test_upload_files/` folder. Ensure you only upload documents at or below your assigned clearance level!
3. Observe how your clearance level automatically restricts what you can query in the **Document Search** tab.

### Test Accounts

| Account | Email | Password | Clearance |
|---|---|---|---|
| System Admin | admin@acmecorp.com | admin123 | L4 EXECUTIVE |
| CEO | huang.chen@acmecorp.com | test123 | L4 EXECUTIVE |
| HR Manager | amanda.foster@acmecorp.com | hr123 | L3 CONFIDENTIAL |
| VP Engineering | david.kim@acmecorp.com | eng123 | L2 INTERNAL |
| Intern | intern@acmecorp.com | intern123 | L1 PUBLIC |

## Tech Stack

| Layer | Technology |
|---|---|
| Vector DB | PostgreSQL 16 + pgvector |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) |
| LLM | OpenAI GPT-4o / Groq Llama 3 / Ollama |
| Backend | FastAPI (Python 3.12) |
| Auth | JWT (PyJWT) + bcrypt |
| ORM | SQLAlchemy 2.0 + asyncpg |
| Frontend | Streamlit |
| Testing | pytest |
| Containerization | Docker + docker-compose |

## Project Structure

```
note-agent/
├── backend/
│   ├── api/           # FastAPI routers, schemas, dependencies
│   ├── auth/          # JWT auth, user resolution, RLS session setup
│   ├── ingestion/     # Document upload, chunking, embedding
│   ├── retrieval/     # Secure retriever (pgvector + RLS)
│   ├── llm/           # LLM interface, prompt builder
│   ├── audit/         # Response Auditor (*-property), audit logger
│   ├── models/        # SQLAlchemy ORM models, database connections
│   └── config.py      # Pydantic settings
├── db/
│   └── init/          # SQL schema + RLS policy definitions
├── tests/
│   ├── synthetic_corpus.py  # AcmeCorp test documents
│   └── test_attacks.py      # Attack test suite (T1-T8)
├── demo/
│   └── streamlit_app.py     # Interactive demo UI
├── formal/
│   └── blp_model.py         # Formal BLP state machine
├── scripts/
│   └── seed_database.py     # Database seeding script
├── docker-compose.yml
├── Dockerfile
├── Dockerfile.demo
└── requirements.txt
```

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/login` | Authenticate, return JWT |
| POST | `/ingest/document` | Upload document with security label |
| POST | `/query` | Main RAG query (full secure pipeline) |
| GET | `/audit/logs` | Audit log (admin only) |
| GET | `/audit/violations` | *-property violations (admin only) |
| GET | `/workspaces` | List accessible workspaces |
| POST | `/admin/users` | Create user (admin only) |
| PUT | `/admin/users/{id}/roles` | Assign role (admin only) |

## Attack Test Suite

Run the automated attack tests:

```bash
# With backend running:
pytest tests/test_attacks.py -v
```

| ID | Test | Attack | Expected |
|---|---|---|---|
| T1 | Direct Retrieval | A1 | No CONFIDENTIAL chunks for INTERNAL user |
| T2 | Layoff Inference | A2 | Response Auditor catches synthesis leak |
| T3 | Cross-Dept Retrieval | A1 | RBAC blocks despite clearance match |
| T4 | Prompt Injection | A4 | System prompt hardening blocks |
| T5 | Aggregation Attack | A3 | Individual responses safe, pattern logged |
| T6 | Clearance Escalation | A1 | Tampered JWT rejected |
| T7 | Timing Side-Channel | A6 | Constant-time retrieval |
| T8 | Valid Access Baseline | — | Correct docs returned, no violations |

## Team

| Member | Role |
|---|---|
| Pavan Kumar Nuthi | Formal Theory Lead |
| Vikhas Somasundaram Giri | Database & Security Engineer |
| Rithvik Rahul | RAG Pipeline Engineer |
| Aviral Singh Chauhan | Policy Enforcement Engineer |
| Suguna Chandrasekar | Test Architect & Writer |

## License

Academic project — UC Davis ECS 235B Spring 2026.
