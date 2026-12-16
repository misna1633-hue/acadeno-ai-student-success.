
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .ai.llm import llm
from .config import settings
from .db import Base, SessionLocal, engine
from .deps import set_predictor
from .migrate import (
    backfill_common_schema,
    ensure_bootstrap_admin,
    ensure_job_roles,
    migrate_legacy_registry,
    run_migrations,
)
from .ml.predictor import Predictor
from .routers import (
    admin,
    analytics,
    auth,
    data_entry,
    email,
    imports,
    integrations,
    management,
    mentor_followups,
    notifications,
    registry,
    reports,
    students,
    student_mgmt,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    run_migrations(engine)

    with SessionLocal() as db:
        migrate_legacy_registry(db, engine)
        backfill_common_schema(db)
        ensure_job_roles(db)
        ensure_bootstrap_admin(db)

    set_predictor(Predictor.load())

    logging.getLogger("startup").info(
        "Models ready (AI: %s)",
        f"{llm.provider} / {llm.model}" if llm.available
        else "rule-based mode, no LLM",
    )

    yield


app = FastAPI(
    title="Acadeno AI Student Success & Career Intelligence System",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(data_entry.router)
app.include_router(registry.router)
app.include_router(notifications.router)
app.include_router(students.router)
app.include_router(imports.router)
app.include_router(reports.router)
app.include_router(analytics.router)
app.include_router(management.router)
app.include_router(mentor_followups.router)
app.include_router(student_mgmt.router)
app.include_router(integrations.router)
app.include_router(email.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm": "enabled" if llm.available else "offline-rules",
        "ai": llm.status(),
        "database": engine.dialect.name,
    }
