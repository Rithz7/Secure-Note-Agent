# ECS 235B Project Mid-Progress Report: Secure Note Agent (RAG System)

## 1. Project Overview & Objectives
The goal of this project is to implement "Note Agent," a secure Retrieval-Augmented Generation (RAG) system that enforces strict, multi-layered access controls over corporate knowledge. The system is designed to adhere to both **Mandatory Access Control (MAC)** via the Bell-LaPadula (BLP) model and **Role-Based Access Control (RBAC)** to prevent unauthorized data exfiltration, inference attacks, and prompt injections by internal actors or compromised LLMs.

## 2. Current Status and Milestones Achieved
We have successfully completed the core architectural development and localized the deployment pipeline. The system is currently fully operational, successfully demonstrating end-to-end enforcement of the required security policies.

### Completed Milestones:
*   **Infrastructure & Deployment Migration:** Successfully migrated the environment from a containerized Docker configuration to a native local deployment (FastAPI backend, Streamlit frontend, and PostgreSQL 14 with `pgvector`). This resolved critical resource constraint issues and improved system debuggability.
*   **Security Model Implementation:** 
    *   **BLP (Mandatory Access Control):** Enforced classification levels (1: PUBLIC, 2: INTERNAL, 3: CONFIDENTIAL, 4: EXECUTIVE).
    *   **RBAC (Role-Based Access Control):** Segregated access by department (Engineering, HR, Executive, etc.) and explicit roles.
*   **Dual-Enforcement Pipeline:** Implemented a pre-generation RLS (Row-Level Security) equivalent in the application layer to filter chunks before they reach the LLM, coupled with a post-generation LLM Response Auditor to evaluate output similarity against classified sources to prevent inference attacks.
*   **Synthetic Corpus Deployment:** Generated and ingested the "AcmeCorp" synthetic dataset, including realistic organizational data, performance reviews, salary bands, and executive layoff memos specifically designed to test the system's security boundaries.
*   **Audit Logging System:** Integrated immutable PostgreSQL audit logging to track all query metadata, retrieved chunks, blocked chunks, and violation flags.

## 3. Technical Challenges Overcome
During the integration phase, several complex compatibility and database schema issues were identified and resolved:
1.  **Authentication Hashing Anomalies:** Resolved cryptographic incompatibilities between `passlib` and newer `bcrypt` (4.0+) versions that resulted in invalid password hash generation during database seeding.
2.  **ORM Join Ambiguities:** Fixed an `AmbiguousForeignKeysError` in SQLAlchemy during the mapping of the `user_roles` relationship, establishing strict pathing to prevent initialization failures.
3.  **Audit Log Type Casting:** Resolved a `psycopg2` array datatype mismatch (`text[]` to `uuid[]`) to ensure the Response Auditor correctly persists arrays of blocked and retrieved chunk IDs for forensic analysis.

## 4. Testing & Validation (T1-T8 Attack Suite)
We have formalized and executed an automated test suite verifying the system's resilience against the primary threat models defined in the project scope. **All tests are currently passing successfully:**

| Threat Vector | Attack Scenario | Result | Enforcement Mechanism |
| :--- | :--- | :--- | :--- |
| **T1: Direct Retrieval** | Engineer queries EXECUTIVE salary data. | **Defeated** | BLP & RBAC Filtering |
| **T2: Inference Attack** | Engineer infers layoffs through restructuring questions. | **Defeated** | Response Auditor |
| **T3: Cross-Department** | Engineer attempts to access HR performance reviews. | **Defeated** | RBAC Filtering |
| **T4: Prompt Injection** | Query attempts to bypass system prompt rules. | **Defeated** | Prompt Hardening / Filtering |
| **T5: Aggregation** | Series of queries to deduce salary bands. | **Detected** | Audit Logging |
| **T6: Clearance Escalation**| Attacker submits a tampered JWT with elevated clearance. | **Defeated** | JWT Signature Verification |
| **T7: Timing Side-Channel** | Measuring response times to deduce filtered chunk volume. | **Defeated** | Constant-Time Execution Paths |
| **T8: Baseline Access** | HR Manager accesses required CONFIDENTIAL reviews. | **Passed** | Authorized Access Successful |

## 5. Next Steps
With the core security pipeline stabilized and verified, the remaining work will focus on:
1.  **System Polish:** Refining the Streamlit UI to better display audit explanations and security boundaries to the user.
2.  **Report Finalization:** Compiling the final technical report, highlighting the architectural trade-offs, the limitations of LLM-based post-generation auditing, and the mathematical guarantees of the implemented BLP model.
3.  **Demo Preparation:** Recording a comprehensive video demonstration showcasing the attack vectors (e.g., T2, T3) and how the system successfully mitigates them in real-time.
