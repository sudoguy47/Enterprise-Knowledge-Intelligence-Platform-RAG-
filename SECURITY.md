# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| `1.0.x` (`main`) | Yes |

## Reporting a Vulnerability

If you discover a security vulnerability, **do not open a public GitHub issue**.

Instead, report it privately to the repository maintainer via GitHub Security Advisories (`Security` tab → `Report a vulnerability`) or by contacting the verified repository owner account (`sudoguy47`).

Please include:

- A clear description of the vulnerability and potential impact.
- Steps to reproduce or a minimal proof of concept.
- Affected endpoints, modules, or configurations.

## Scope & Key Security Invariants

Security reports are especially welcome for:

- Cross-tenant data leakage or unauthorized document retrieval
- Bypass of pre-retrieval ACL filters (`Qdrant`, `pgvector`, `BM25`, Knowledge Graph, Redis cache)
- Authentication, JWT, or refresh-token rotation flaws
- Prompt-injection escapes from `<untrusted_evidence>` blocks
- Malicious file upload bypasses (magic bytes, XXE, zip bombs, path traversal)
- MCP JSON-RPC authorization or rate-limit bypasses

## Development Security Note

The development environment returns `dev_reset_token` from `/api/v1/auth/password-reset/request` only when `APP_ENV=development`. Always set `APP_ENV=production`, rotate `SECRET_KEY`, use strong database credentials, and terminate TLS at a reverse proxy before exposing this service publicly.
