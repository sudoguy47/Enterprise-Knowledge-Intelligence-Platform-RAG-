# Security Model

## Core Security Invariants

1. **Pre-Retrieval Tenant & Document ACL Enforcement**:
   - Every query resolves an `AccessScope` (`organization_id`, `workspace_id`, `user_id`, `role`, `team_ids`, `allowed_document_ids`, `acl_hash`) **before** any retrieval call.
   - `QdrantVectorStore` injects `Filter(must=[organization_id, workspace_id, document_id MatchAny allowed_document_ids])`.
   - `PgVectorStore` enforces SQL `WHERE` joins restricting `organization_id`, `workspace_id`, `document_id IN (...)`, `is_deleted = FALSE`, and `is_current = TRUE`.
   - `bm25_search` and `retrieve_graph_context` mask strictly to `allowed_document_ids`.
   - Redis retrieval caches include `scope.acl_hash` so unauthorized users can never hit another user's cached results.

2. **Authentication & Session Safety**:
   - Passwords hashed with **Argon2id** (`argon2-cffi`).
   - Short-lived JWT access tokens + rotating refresh tokens stored hashed in PostgreSQL (`refresh_tokens`) with family-wide **reuse detection**.
   - Redis sliding-window rate limiting on login, registration, API, and MCP endpoints.

3. **Upload & Parsing Defenses**:
   - Strict extension allowlist (11 formats), magic-byte validation, PE/ELF/Mach-O executable rejection, ZIP expansion-ratio bomb guard, path traversal rejection, and `defusedxml` XXE prevention.

4. **Prompt-Injection Defense**:
   - All retrieved evidence is scanned for instruction-override, role-hijack, secret-exfiltration, tool-invocation, and delimiter-escape patterns.
   - Evidence is isolated inside `<untrusted_evidence>` XML blocks with escaped inner tags.
   - Retrieved text can never invoke MCP tools or override RBAC checks.

5. **HTTP & Observability Hygiene**:
   - Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `CSP`, `Permissions-Policy`), strict CORS, correlation/trace IDs, and log redaction for secrets/tokens/raw content.
