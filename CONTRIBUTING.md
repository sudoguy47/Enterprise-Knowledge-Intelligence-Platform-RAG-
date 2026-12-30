# Contributing Guidelines

Thank you for your interest in contributing to the **Enterprise Knowledge Intelligence Platform (RAG)**.

## Branch Strategy

- `main` — stable, verified repository state
- `feature/<name>` — new functionality
- `fix/<name>` — bug fixes
- `docs/<name>` — documentation and diagram updates
- `refactor/<name>` — structural refactoring without behavioral change
- `chore/<name>` — maintenance, dependencies, and CI configuration

## Commit Conventions

Use [Conventional Commits](https://www.conventionalcommits.org/):

- `feat:` new feature
- `fix:` bug fix
- `docs:` documentation or diagram changes
- `test:` automated tests
- `chore:` tooling, CI, or dependency maintenance

## Local Development Setup

See [docs/development/local_development.md](docs/development/local_development.md) for prerequisites and startup commands.

1. Fork the repository and create a branch from `main`.
2. Start Docker dependencies: `docker compose up -d postgres redis qdrant`.
3. Install backend dependencies in `backend/.venv` and run `alembic upgrade head`.
4. Install frontend dependencies in `frontend/` via `npm install`.

## Testing & Verification Expectations

Before opening a Pull Request:

- Backend tests pass: `pytest backend/tests -v`
- Frontend type-check and build pass: `cd frontend && npm run build`
- Compose configuration validates: `docker compose config --quiet`
- No `.env` files, secrets, local uploads, or model weights are staged.
- Documentation, API references, and `PROJECT_STATUS.md` remain accurate for any changed behavior.

## Pull Request Process

1. Keep PRs focused and describe *what* changed and *why*.
2. Include exact test commands and results in the PR description.
3. Never weaken pre-retrieval tenant or document ACL checks.
4. Wait for CI checks and maintainer review before merging.
