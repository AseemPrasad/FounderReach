"""FounderReach FastAPI application factory."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.emails import router as emails_router
from backend.api.matches import router as matches_router
from backend.api.outreach import router as outreach_router
from backend.api.overview import router as overview_router
from backend.api.profiles import router as profiles_router
from backend.db import get_connection, init_db
from backend.llm.provider import GroqProvider, get_groq_config
from backend.outreach.sender import SmtpConfig, load_smtp_config_from_env


def create_app(
    *,
    db_path: str | Path | None = None,
    groq_provider: GroqProvider | None = None,
    smtp_config: SmtpConfig | None = None,
    smtp_factory=None,
) -> FastAPI:
    """Create and configure the FounderReach FastAPI app."""
    resolved_db = init_db(db_path)
    app = FastAPI(
        title="FounderReach API",
        version="0.1.0",
        description="Evidence-backed Indian startup research and safe cold-outreach backend.",
    )
    app.state.db_path = resolved_db
    app.state.groq_provider = groq_provider
    app.state.smtp_config = smtp_config
    app.state.smtp_factory = smtp_factory

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        api_key, model = get_groq_config()
        effective_groq = app.state.groq_provider.configured if app.state.groq_provider is not None else bool(api_key)
        effective_model = app.state.groq_provider.model if app.state.groq_provider is not None else model
        with get_connection(app.state.db_path) as conn:
            counts = {
                "companies": conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0],
                "founders": conn.execute("SELECT COUNT(*) FROM founders").fetchone()[0],
                "contacts": conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0],
                "user_profiles": conn.execute("SELECT COUNT(*) FROM user_profiles").fetchone()[0],
                "email_drafts": conn.execute("SELECT COUNT(*) FROM email_drafts").fetchone()[0],
                "outreach": conn.execute("SELECT COUNT(*) FROM outreach").fetchone()[0],
            }
        effective_smtp = app.state.smtp_config if app.state.smtp_config is not None else load_smtp_config_from_env()
        return {
            "status": "ok",
            "database": str(app.state.db_path),
            "counts": counts,
            "llm": {
                "groq_configured": effective_groq,
                "model": effective_model,
                "active_provider": f"groq:{effective_model}" if effective_groq else "deterministic_fallback",
                "is_llm": effective_groq,
            },
            "outreach_sending": effective_smtp.public_summary(),
        }

    app.include_router(overview_router)
    app.include_router(profiles_router)
    app.include_router(matches_router)
    app.include_router(emails_router)
    app.include_router(outreach_router)
    return app


app = create_app()
