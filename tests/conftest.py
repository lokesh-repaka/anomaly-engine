from collections.abc import Generator
from datetime import UTC
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import src.models  # noqa: F401 - ensure models are registered
from src.config import Settings, get_settings
from src.database import Base, get_db
from src.main import create_app

# Use in-memory SQLite for deterministic, isolated automated tests
TEST_DATABASE_URL = "sqlite:///:memory:"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection: Any, connection_record: Any) -> None:
    try:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    except Exception:
        pass

    # Register PostgreSQL-specific functions in SQLite for testing parity
    try:
        import uuid
        from datetime import datetime

        dbapi_connection.create_function(
            "clock_timestamp", 0, lambda: datetime.now(UTC).isoformat()
        )
        dbapi_connection.create_function("gen_random_uuid", 0, lambda: str(uuid.uuid4()))
    except Exception:
        pass


TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine,
)


def get_test_settings() -> Settings:
    return Settings(
        APP_ENV="test",
        DATABASE_URL=TEST_DATABASE_URL,
        DEBUG=True,
        LOG_LEVEL="WARNING",
        LLM_PROVIDER="MOCK",
        JEV_ENABLED=False,
        JEV_ENGINE_TYPE="mock",
    )


@pytest.fixture(scope="session", autouse=True)
def init_test_db() -> Generator[None, None, None]:
    import src.database
    import src.services.explanation_service
    import src.services.job_service
    import src.services.webhook_service

    orig_session_local = src.database.SessionLocal
    src.database.SessionLocal = TestingSessionLocal
    src.services.explanation_service.SessionLocal = TestingSessionLocal
    src.services.job_service.SessionLocal = TestingSessionLocal
    src.services.webhook_service.SessionLocal = TestingSessionLocal

    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)

    src.database.SessionLocal = orig_session_local
    src.services.explanation_service.SessionLocal = orig_session_local
    src.services.job_service.SessionLocal = orig_session_local
    src.services.webhook_service.SessionLocal = orig_session_local


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    yield session

    session.close()
    if transaction.is_active:
        transaction.rollback()
    connection.close()

    # Clean up any committed records across tables for complete test isolation
    with test_engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = get_test_settings

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
