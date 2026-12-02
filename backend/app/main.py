"""
MindPulse backend entrypoint.

Connects to MongoDB, creates indexes, exposes a health check, and wires the
student, AI, risk, and student-initiated referral APIs.
"""

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from ai.sentiment_model import warm_up as warm_up_sentiment_model
from app.account import reminders
from app.account.routes import router as account_router
from app.account.service import deletion_worker, email_is_ready
from app.auth.routes import router as auth_router
from app.behavior.routes import router as behavior_router
from app.chat.routes import router as chat_router
from app.consent.routes import router as consent_router
from app.core.config import settings
from app.db.mongodb import connect_to_mongo, close_mongo_connection, get_database
from app.db.indexes import create_indexes
from app.risk_engine.routes import router as risk_router
from app.sentiment.routes import router as sentiment_router
from app.referral.routes import router as referral_router
from app.dashboards.routes import router as dashboards_router

WEB_ROOT = Path(__file__).resolve().parents[2] / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await connect_to_mongo()
    await create_indexes(get_database())
    # Load the sentiment model in the background so the server starts
    # immediately (first run downloads the model, which can take minutes).
    warm_up_task = asyncio.create_task(warm_up_sentiment_model())
    cleanup_task = asyncio.create_task(deletion_worker(get_database()))
    reminder_task = asyncio.create_task(reminders.reminder_worker(get_database()))
    try:
        yield
    finally:
        for task in (warm_up_task, cleanup_task, reminder_task):
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await close_mongo_connection()


app = FastAPI(
    title=settings.app_name,
    description="AI-driven student well-being support system with ethical, "
    "explainable risk detection. Not a diagnostic tool.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8080", "http://localhost:8080"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def apply_response_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path == "/" or not request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "no-store"
    if request.url.path == "/" and WEB_ROOT.is_dir():
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; img-src 'self'; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
    return response


@app.get("/health", tags=["system"])
async def health_check():
    """Basic liveness + DB connectivity check."""
    db = get_database()
    await db.command("ping")
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
    }

@app.get("/", include_in_schema=False)
async def root():
    if (WEB_ROOT / "index.html").is_file():
        return FileResponse(WEB_ROOT / "index.html")
    return RedirectResponse(url="/docs")


@app.get("/app-info", tags=["system"])
async def app_info():
    return {
        "sentiment": settings.sentiment_backend if settings.sentiment_enabled else "disabled",
        "email_recovery": email_is_ready(),
        "requires_university_email": settings.require_university_email,
        "push_key": settings.vapid_public_key if reminders.configured() else None,
        "hosted_chat": bool(
            settings.gemini_api_key if settings.chat_provider == "gemini" else settings.openai_api_key
        ),
    }


app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(account_router, prefix="/account", tags=["account"])
app.include_router(consent_router, prefix="/consent", tags=["consent"])
app.include_router(chat_router, prefix="/chat", tags=["chat"])
app.include_router(behavior_router, prefix="/behavior", tags=["behavior"])
app.include_router(sentiment_router, prefix="/sentiment", tags=["sentiment"])
app.include_router(risk_router, prefix="/risk", tags=["risk"])
app.include_router(referral_router, prefix="/referral", tags=["referral"])
app.include_router(dashboards_router, prefix="/dashboard", tags=["dashboard"])

if WEB_ROOT.is_dir():
    @app.get("/push-worker.js", include_in_schema=False)
    async def push_worker():
        return FileResponse(WEB_ROOT / "push-worker.js", media_type="application/javascript")

    app.mount("/assets", StaticFiles(directory=WEB_ROOT), name="web-assets")
