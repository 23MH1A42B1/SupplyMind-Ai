import os
from pathlib import Path
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Point test environment to isolated temp SQLite + artifact dirs before app import
_TMP_DIR = Path(tempfile.mkdtemp(prefix="supplymind_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DIR / 'test.db'}"
os.environ["ML_ARTIFACTS_DIR"] = str(_TMP_DIR / "ml_artifacts")
os.environ["UPLOAD_STORAGE_DIR"] = str(_TMP_DIR / "uploads")
os.environ["APP_ENV"] = "development"

from app.core.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed.demo_seed import seed_demo_data  # noqa: E402

engine = create_engine(
    os.environ["DATABASE_URL"],
    connect_args={"check_same_thread": False},
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        seed_demo_data(db, force_reseed=False)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client():
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
