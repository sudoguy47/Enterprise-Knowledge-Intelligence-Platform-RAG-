from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.v1.auth import router as auth_router
from app.api.v1.documents import collections_router, docs_router, ingestion_router
from app.api.v1.ops import (
    admin_router,
    analytics_router,
    audit_router,
    evaluations_router,
    mcp_rest_router,
    models_router,
)
from app.api.v1.search_chat import (
    chat_router,
    conversations_router,
    retrieval_router,
    search_router,
)
from app.api.v1.tenancy import orgs_router, users_router, workspaces_router
from app.core.config import get_settings
from app.core.database import check_db_health, get_db, session_scope
from app.core.exceptions import AppError
from app.core.redis_client import check_redis_health
from app.core.seed import seed_rbac_and_defaults
from app.mcp.server import invoke_mcp_tool, list_mcp_tools
from app.observability.logging import configure_logging, get_logger
from app.security.dependencies import AuthContext, get_auth_context
from app.security.middleware import SecurityAndObservabilityMiddleware
from app.vectorstores.manager import get_vector_store_manager

configure_logging()
logger = get_logger("ekip.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        with session_scope() as db:
            seed_rbac_and_defaults(db)
        logger.info("startup_complete")
    except Exception as exc:
        logger.warning("startup_seed_warning", error=str(exc))
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title=s.app_name,
        version="1.0.0",
        description="Production-grade Enterprise Knowledge Intelligence Platform (Hybrid RAG, Dual Vector DB, Cross-Encoder Reranking, Knowledge Graph, CRAG/Self-RAG/Agentic, MCP Server, Evaluation Framework).",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Correlation-ID", "X-Trace-ID"],
    )
    app.add_middleware(SecurityAndObservabilityMiddleware)

    @app.exception_handler(AppError)
    async def app_error_handler(_req: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(_req: Request, exc: ValueError):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "invalid_value", "message": str(exc)}},
        )

    # Health & Readiness probes
    @app.get("/health/live", tags=["health"])
    def health_live():
        return {"status": "alive", "service": "ekip-rag-backend"}

    @app.get("/health/ready", tags=["health"])
    def health_ready():
        db_h = check_db_health()
        redis_h = check_redis_health()
        vs_h = get_vector_store_manager().health_check()
        all_ok = (
            db_h.get("status") == "healthy"
            and db_h.get("pgvector") is True
            and redis_h.get("status") == "healthy"
            and vs_h.get("qdrant", {}).get("status") == "healthy"
        )
        return JSONResponse(
            status_code=200 if all_ok else 503,
            content={
                "status": "ready" if all_ok else "degraded",
                "database": db_h,
                "redis": redis_h,
                "vector_stores": vs_h,
            },
        )

    # MCP JSON-RPC 2.0 endpoint usable by external MCP clients
    @app.post("/mcp", tags=["mcp"])
    async def mcp_jsonrpc(
        request: Request,
        ctx: AuthContext = Depends(get_auth_context),
        db: Session = Depends(get_db),
    ):
        body: dict[str, Any] = await request.json()
        rpc_id = body.get("id")
        method = body.get("method", "")
        params = body.get("params") or {}

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "ekip-rag-mcp", "version": "1.0.0"},
                    "capabilities": {"tools": {"listChanged": False}},
                },
            }
        if method == "notifications/initialized":
            return {"jsonrpc": "2.0", "id": rpc_id, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": list_mcp_tools()}}
        if method == "tools/call":
            tool_name = str(params.get("name", ""))
            arguments = params.get("arguments") or {}
            ip = request.client.host if request.client else ""
            try:
                out = invoke_mcp_tool(db, ctx, tool_name, arguments, ip_address=ip)
                return {
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(out, default=str)}],
                        "structuredContent": out,
                        "isError": False,
                    },
                }
            except AppError as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "error": {"code": -32000 - exc.status_code, "message": exc.message},
                }
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    # Mount all 16 versioned REST API groups + MCP REST helpers
    prefix = s.api_v1_prefix
    for r in (
        auth_router,
        users_router,
        orgs_router,
        workspaces_router,
        docs_router,
        collections_router,
        ingestion_router,
        search_router,
        retrieval_router,
        chat_router,
        conversations_router,
        evaluations_router,
        analytics_router,
        models_router,
        admin_router,
        audit_router,
        mcp_rest_router,
    ):
        app.include_router(r, prefix=prefix)

    return app


app = create_app()
