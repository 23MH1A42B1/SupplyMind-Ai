from collections.abc import Generator
import os
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


_DB_CONFIG_ERROR: str | None = None


def _build_engine():
    global _DB_CONFIG_ERROR
    settings = get_settings()
    db_url = normalize_database_url(settings.DATABASE_URL)
    connect_args: dict = {}
    kwargs: dict = {}

    if db_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    else:
        try:
            parsed = urlparse(db_url)
            host = (parsed.hostname or "").lower()
        except ValueError as exc:
            _DB_CONFIG_ERROR = f"Malformed DATABASE_URL ({exc}). Remove '[' ']' brackets and URL-encode '@' in password as '%40'."
            host = ""
        is_local = host in {"localhost", "127.0.0.1", "::1", "postgres", ""}
        if not is_local and "sslmode=" not in db_url:
            connect_args["sslmode"] = "require"
        if "connect_timeout=" not in db_url:
            connect_args["connect_timeout"] = 8
        if os.environ.get("VERCEL"):
            kwargs["poolclass"] = NullPool

    try:
        return create_engine(
            db_url,
            pool_pre_ping=True,
            connect_args=connect_args,
            **kwargs,
        )
    except Exception as exc:
        _DB_CONFIG_ERROR = f"Invalid DATABASE_URL ({exc}). Remove '[' ']' brackets and URL-encode '@' in password as '%40'."
        return None


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine) if engine is not None else None

_PGVECTOR_AVAILABLE: bool | None = None


def is_pgvector_available() -> bool:
    global _PGVECTOR_AVAILABLE
    if _PGVECTOR_AVAILABLE is not None:
        return _PGVECTOR_AVAILABLE
    if engine is None or engine.dialect.name != "postgresql":
        _PGVECTOR_AVAILABLE = False
        return False
    try:
        with engine.begin() as conn:
            row = conn.execute(
                text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
            ).first()
            if row:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                reg = conn.execute(text("SELECT to_regtype('vector')")).scalar()
                if reg is None:
                    conn.execute(text("SET search_path TO public, extensions"))
                    reg = conn.execute(text("SELECT to_regtype('vector')")).scalar()
                if reg is not None:
                    _PGVECTOR_AVAILABLE = True
                    return True
    except Exception:
        pass
    _PGVECTOR_AVAILABLE = False
    return False


def get_db() -> Generator[Session, None, None]:
    if _DB_CONFIG_ERROR or SessionLocal is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail=_DB_CONFIG_ERROR or "Database engine is not configured.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_health() -> tuple[bool, str]:
    if _DB_CONFIG_ERROR or engine is None:
        return False, _DB_CONFIG_ERROR or "Database engine not initialized."
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "connected"
    except Exception as exc:
        return False, str(exc)
