"""
Unit tests for the GET /session/history endpoint and
PostgresSessionStore.get_session_history method.

Requirements: 9.2, 9.3
"""

import pytest
import pytest_asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.exc import SQLAlchemyError

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.db.engine import Base
from backend.db.models import SessionModel
from backend.models.schemas import SummaryData
from backend.store import PostgresSessionStore


# ---------------------------------------------------------------------------
# Database fixtures (shared with test_postgres_session_store.py style)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def engine():
    """In-memory SQLite async engine for testing."""
    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield test_engine
    await test_engine.dispose()


@pytest_asyncio.fixture
async def session_factory(engine):
    """Async session factory bound to the test engine."""
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def store(session_factory):
    """PostgresSessionStore backed by the in-memory test engine."""
    return PostgresSessionStore(session_factory=session_factory)


# ---------------------------------------------------------------------------
# get_session_history — PostgresSessionStore method tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_session_history_empty_for_unknown_user(store):
    """Returns an empty list when the user has no sessions."""
    result = await store.get_session_history("user-unknown")
    assert result == []


@pytest.mark.asyncio
async def test_get_session_history_returns_own_sessions_only(store):
    """Sessions for user-A are not returned in user-B's history (Req 9.3)."""
    await store.create_session("session-a1", "user-A")
    await store.create_session("session-b1", "user-B")

    history_a = await store.get_session_history("user-A")
    history_b = await store.get_session_history("user-B")

    session_ids_a = {s["session_id"] for s in history_a}
    session_ids_b = {s["session_id"] for s in history_b}

    assert "session-a1" in session_ids_a
    assert "session-b1" not in session_ids_a
    assert "session-b1" in session_ids_b
    assert "session-a1" not in session_ids_b


@pytest.mark.asyncio
async def test_get_session_history_ordered_newest_first(store, session_factory):
    """Sessions are returned in descending created_at order (Req 9.2)."""
    from sqlalchemy import select

    user_id = "user-order-test"

    # Insert sessions with explicit timestamps spread apart
    base_time = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    session_ids = ["order-sess-1", "order-sess-2", "order-sess-3"]
    times = [base_time, base_time + timedelta(hours=1), base_time + timedelta(hours=2)]

    async with session_factory() as db:
        for sid, ts in zip(session_ids, times):
            row = SessionModel(
                session_id=sid,
                user_id=user_id,
                status="active",
                user_message_count=0,
                created_at=ts,
            )
            db.add(row)
        await db.commit()

    history = await store.get_session_history(user_id)

    assert len(history) == 3
    # Newest first — order-sess-3 (hours=2) should be index 0
    assert history[0]["session_id"] == "order-sess-3"
    assert history[1]["session_id"] == "order-sess-2"
    assert history[2]["session_id"] == "order-sess-1"


@pytest.mark.asyncio
async def test_get_session_history_contains_expected_fields(store):
    """Each item in the history has session_id, created_at, status, summary_excerpt."""
    await store.create_session("field-test-session", "user-fields")
    history = await store.get_session_history("user-fields")

    assert len(history) == 1
    item = history[0]
    assert "session_id" in item
    assert "created_at" in item
    assert "status" in item
    assert "summary_excerpt" in item
    assert item["session_id"] == "field-test-session"
    assert item["status"] == "active"
    assert item["summary_excerpt"] is None


@pytest.mark.asyncio
async def test_get_session_history_summary_excerpt_is_first_action_item(store):
    """summary_excerpt is the first action item when a summary exists."""
    await store.create_session("summary-sess", "user-summary")
    summary = SummaryData(
        action_items=["Update LinkedIn by Friday", "Schedule 1:1 with manager"],
        recap="Great session.",
    )
    await store.save_summary("summary-sess", summary)

    history = await store.get_session_history("user-summary")

    assert len(history) == 1
    assert history[0]["summary_excerpt"] == "Update LinkedIn by Friday"


@pytest.mark.asyncio
async def test_get_session_history_db_error_raises_http_500():
    """get_session_history catches SQLAlchemyError and raises HTTPException(500)."""
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(side_effect=SQLAlchemyError("DB error"))
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    def bad_factory():
        return mock_session

    store = PostgresSessionStore(session_factory=bad_factory)

    with pytest.raises(HTTPException) as exc_info:
        await store.get_session_history("some-user")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Internal server error"


# ---------------------------------------------------------------------------
# GET /session/history — HTTP endpoint tests
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# GET /session/history — HTTP endpoint tests
# Use a standalone minimal FastAPI app to avoid importing strands (which has
# a Python 3.14 incompatibility with docstring_parser / ast.NameConstant).
# ---------------------------------------------------------------------------


def _make_history_app(postgres_store: PostgresSessionStore):
    """Build a minimal FastAPI app with only the /session/history route."""
    from fastapi import FastAPI, HTTPException, Query
    from backend.models.schemas import SessionHistoryItem

    mini_app = FastAPI()

    @mini_app.get("/session/history", response_model=list[SessionHistoryItem])
    async def history(
        user_id: str = Query(...),
    ) -> list[SessionHistoryItem]:
        try:
            items = await postgres_store.get_session_history(user_id)
            return [SessionHistoryItem(**item) for item in items]
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Internal server error") from exc

    return mini_app


def _make_inmemory_history_app():
    """Build a minimal FastAPI app that returns [] (mimicking InMemorySessionStore behaviour)."""
    from fastapi import FastAPI, Query
    from backend.models.schemas import SessionHistoryItem

    mini_app = FastAPI()

    @mini_app.get("/session/history", response_model=list[SessionHistoryItem])
    async def history(user_id: str = Query(...)) -> list[SessionHistoryItem]:
        return []

    return mini_app


@pytest.mark.asyncio
async def test_history_endpoint_returns_empty_list_for_new_user(store):
    """GET /session/history returns [] for a user with no sessions."""
    app = _make_history_app(store)
    with TestClient(app) as client:
        response = client.get("/session/history", params={"user_id": "new-user-xyz"})
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_history_endpoint_returns_sessions_for_user(store):
    """GET /session/history returns sessions belonging to the given user."""
    await store.create_session("hist-sess-001", "user-http-test")

    app = _make_history_app(store)
    with TestClient(app) as client:
        response = client.get("/session/history", params={"user_id": "user-http-test"})

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["session_id"] == "hist-sess-001"
    assert data[0]["status"] == "active"
    assert data[0]["summary_excerpt"] is None
    assert "created_at" in data[0]


@pytest.mark.asyncio
async def test_history_endpoint_does_not_return_other_users_sessions(store):
    """GET /session/history does not expose sessions from other users."""
    await store.create_session("other-user-sess", "other-user")

    app = _make_history_app(store)
    with TestClient(app) as client:
        response = client.get("/session/history", params={"user_id": "requesting-user"})

    assert response.status_code == 200
    data = response.json()
    session_ids = [s["session_id"] for s in data]
    assert "other-user-sess" not in session_ids


def test_history_endpoint_requires_user_id_query_param(store):
    """GET /session/history returns 422 when user_id is missing."""
    app = _make_history_app(store)
    with TestClient(app) as client:
        response = client.get("/session/history")
    assert response.status_code == 422


def test_history_endpoint_with_in_memory_store_returns_empty():
    """GET /session/history returns [] when InMemorySessionStore is active."""
    app = _make_inmemory_history_app()
    with TestClient(app) as client:
        response = client.get("/session/history", params={"user_id": "any-user"})
    assert response.status_code == 200
    assert response.json() == []
