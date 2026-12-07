from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1 import (
    assistant,
    auth,
    dashboard,
    intelligence,
    inventory,
    reports_scenarios,
    shipments,
    suppliers,
    weather,
)
from app.core.config import get_settings
from app.core.database import SessionLocal, engine, is_pgvector_available
from app.core.logging import configure_logging
from app.core.rate_limit import enforce_rate_limit
from app.models import Base
from app.seed.demo_seed import seed_demo_data

settings = get_settings()
logger = configure_logging(settings.DEBUG)

_DB_INITIALIZED = False


def ensure_db_initialized() -> None:
    global _DB_INITIALIZED
    if _DB_INITIALIZED:
        return
    if engine is None or SessionLocal is None:
        return
    if engine.dialect.name == "postgresql":
        pgv = is_pgvector_available()
        logger.info("PostgreSQL pgvector extension available: %s", pgv)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db, force_reseed=False)
    finally:
        db.close()
    _DB_INITIALIZED = True
    logger.info("SupplyMind AI database schema verified and demo seed ready.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        ensure_db_initialized()
    except Exception as exc:
        logger.warning("Startup DB initialization deferred/failed: %s", exc)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="AI-Powered Supply Chain Intelligence & Decision Support Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def lazy_db_init_middleware(request: Request, call_next):
    if not _DB_INITIALIZED and not request.url.path.endswith("/system/health"):
        try:
            ensure_db_initialized()
        except Exception as exc:
            logger.warning("Lazy DB init failed: %s", exc)
    return await call_next(request)


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_: Request, exc: SQLAlchemyError):
    logger.error("Database error: %s", exc)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database connection or query failed. Verify PostgreSQL is running and DATABASE_URL in .env is configured correctly."
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception):
    logger.error("Unhandled server error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error: {type(exc).__name__}"},
    )

API_PREFIX = "/api/v1"
rate_dep = [Depends(enforce_rate_limit)]

app.include_router(auth.router, prefix=API_PREFIX, dependencies=rate_dep)
app.include_router(dashboard.router, prefix=API_PREFIX, dependencies=rate_dep)
app.include_router(inventory.router, prefix=API_PREFIX, dependencies=rate_dep)
app.include_router(suppliers.router, prefix=API_PREFIX, dependencies=rate_dep)
app.include_router(shipments.router, prefix=API_PREFIX, dependencies=rate_dep)
app.include_router(weather.router, prefix=API_PREFIX, dependencies=rate_dep)
app.include_router(intelligence.router, prefix=API_PREFIX, dependencies=rate_dep)
app.include_router(assistant.router, prefix=API_PREFIX, dependencies=rate_dep)
app.include_router(reports_scenarios.router, prefix=API_PREFIX, dependencies=rate_dep)


@app.get("/")
def root():
    return {
        "product": settings.APP_NAME,
        "tagline": "Predict. Understand. Optimize.",
        "docs_url": "/docs",
        "api_prefix": API_PREFIX,
    }
