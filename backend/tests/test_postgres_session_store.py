"""
Unit tests for PostgresSessionStore using an in-memory SQLite database.

These tests verify that PostgresSessionStore correctly implements the
SessionStore protocol using async SQLAlchemy sessions.

Requirements: 9.1, 9.4
"""

import pytest
import pytest_asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.exc import SQLAlchemyError

from fastapi import HTTPException

from backend.db.engine import Base
from backend.db.models import SessionModel, MessageModel
from backend.models.schemas import SummaryData
from backend.models.session import SessionStatus
from backend.store import PostgresSessionStore


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def engine():
    """Create an in-memory SQLite async engine for testing."""
    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield test_engine
    await test_engine.dispose()


@pytest_asyncio.fixture
async def session_factory(engine):
    """Return an async session factory bound to the test engine."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return factory


@pytest_asyncio.fixture
async def store(session_factory):
    """Return a PostgresSessionStore using the test session factory."""
    return PostgresSessionStore(session_factory=session_factory)


# ---------------------------------------------------------------------------
# create_session tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_session_returns_session_data(store):
    """create_session inserts a row and returns a SessionData with ACTIVE status."""
    session_id = "test-session-001"
    user_id = "user-001"

    result = await store.create_session(session_id, user_id)

    assert result.session_id == session_id
    assert result.status == SessionStatus.ACTIVE
    assert result.messages == []
    assert result.user_message_count == 0
    assert result.summary is None
    assert result.created_at is not None


@pytest.mark.asyncio
async def test_create_session_persists_to_db(store, session_factory):
    """create_session actually writes a row to the database."""
    session_id = "test-session-002"
    user_id = "user-002"

    await store.create_session(session_id, user_id)

    async with session_factory() as db:
        from sqlalchemy import select
        result = await db.execute(
            select(SessionModel).where(SessionModel.session_id == session_id)
        )
        row = result.scalar_one_or_none()

    assert row is not None
    assert row.session_id == session_id
    assert row.user_id == user_id
    assert row.status == "active"
    assert row.user_message_count == 0


@pytest.mark.asyncio
async def test_create_session_db_error_raises_http_500():
    """create_session catches SQLAlchemyError and raises HTTPException(500)."""
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock(side_effect=SQLAlchemyError("DB error"))
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    def bad_factory():
        return mock_session

    store = PostgresSessionStore(session_factory=bad_factory)

    with pytest.raises(HTTPException) as exc_info:
        await store.create_session("sid", "uid")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Internal server error"


# ---------------------------------------------------------------------------
# get_session tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_session_returns_session_data(store):
    """get_session retrieves a previously created session."""
    session_id = "test-session-003"
    user_id = "user-003"

    await store.create_session(session_id, user_id)
    result = await store.get_session(session_id)

    assert result.session_id == session_id
    assert result.status == SessionStatus.ACTIVE
    assert result.messages == []


@pytest.mark.asyncio
async def test_get_session_not_found_raises_404(store):
    """get_session raises HTTPException(404) when session does not exist."""
    with pytest.raises(HTTPException) as exc_info:
        await store.get_session("nonexistent-session-id")

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Session not found"


@pytest.mark.asyncio
async def test_get_session_loads_messages(store):
    """get_session returns messages in position order."""
    session_id = "test-session-004"
    user_id = "user-004"

    await store.create_session(session_id, user_id)
    messages = [
        {"role": "assistant", "content": [{"text": "What do you want to focus on?"}]},
        {"role": "user", "content": [{"text": "I want a promotion."}]},
    ]
    await store.append_messages(session_id, messages)

    result = await store.get_session(session_id)

    assert len(result.messages) == 2
    assert result.messages[0]["role"] == "assistant"
    assert result.messages[1]["role"] == "user"


@pytest.mark.asyncio
async def test_get_session_with_summary(store):
    """get_session reconstructs SummaryData when summary columns are populated."""
    session_id = "test-session-005"
    user_id = "user-005"

    await store.create_session(session_id, user_id)
    summary = SummaryData(
        action_items=["Update LinkedIn by Friday", "Schedule a 1:1 with manager"],
        recap="Focused on promotion path.",
    )
    await store.save_summary(session_id, summary)

    result = await store.get_session(session_id)

    assert result.summary is not None
    assert result.summary.action_items == summary.action_items
    assert result.summary.recap == summary.recap


@pytest.mark.asyncio
async def test_get_session_db_error_raises_http_500():
    """get_session catches SQLAlchemyError and raises HTTPException(500)."""
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(side_effect=SQLAlchemyError("DB error"))
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    def bad_factory():
        return mock_session

    store = PostgresSessionStore(session_factory=bad_factory)

    with pytest.raises(HTTPException) as exc_info:
        await store.get_session("some-session-id")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Internal server error"


# ---------------------------------------------------------------------------
# append_messages tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_append_messages_increments_position(store):
    """append_messages assigns sequential positions starting from 0."""
    session_id = "test-session-006"
    user_id = "user-006"

    await store.create_session(session_id, user_id)
    msgs = [
        {"role": "assistant", "content": [{"text": "Hello!"}]},
        {"role": "user", "content": [{"text": "Hi there."}]},
    ]
    await store.append_messages(session_id, msgs)

    result = await store.get_session(session_id)
    assert len(result.messages) == 2
    assert result.messages[0]["content"] == [{"text": "Hello!"}]
    assert result.messages[1]["content"] == [{"text": "Hi there."}]


@pytest.mark.asyncio
async def test_append_messages_continues_from_max_position(store):
    """append_messages continues position numbering after existing messages."""
    session_id = "test-session-007"
    user_id = "user-007"

    await store.create_session(session_id, user_id)
    first_batch = [{"role": "assistant", "content": [{"text": "First"}]}]
    await store.append_messages(session_id, first_batch)

    second_batch = [{"role": "user", "content": [{"text": "Second"}]}]
    await store.append_messages(session_id, second_batch)

    result = await store.get_session(session_id)
    assert len(result.messages) == 2
    assert result.messages[0]["content"] == [{"text": "First"}]
    assert result.messages[1]["content"] == [{"text": "Second"}]


@pytest.mark.asyncio
async def test_append_messages_db_error_raises_http_500():
    """append_messages catches SQLAlchemyError and raises HTTPException(500)."""
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(side_effect=SQLAlchemyError("DB error"))
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    def bad_factory():
        return mock_session

    store = PostgresSessionStore(session_factory=bad_factory)

    with pytest.raises(HTTPException) as exc_info:
        await store.append_messages("sid", [{"role": "user", "content": [{"text": "hi"}]}])

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Internal server error"


# ---------------------------------------------------------------------------
# close_session tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_close_session_updates_status(store):
    """close_session sets status to 'closed' and increments user_message_count."""
    session_id = "test-session-008"
    user_id = "user-008"

    await store.create_session(session_id, user_id)
    await store.close_session(session_id)

    result = await store.get_session(session_id)
    assert result.status == SessionStatus.CLOSED


@pytest.mark.asyncio
async def test_close_session_increments_user_message_count(store, session_factory):
    """close_session increments user_message_count by 1."""
    session_id = "test-session-009"
    user_id = "user-009"

    await store.create_session(session_id, user_id)
    await store.close_session(session_id)

    from sqlalchemy import select
    async with session_factory() as db:
        result = await db.execute(
            select(SessionModel).where(SessionModel.session_id == session_id)
        )
        row = result.scalar_one_or_none()

    assert row is not None
    assert row.user_message_count == 1


@pytest.mark.asyncio
async def test_close_session_db_error_raises_http_500():
    """close_session catches SQLAlchemyError and raises HTTPException(500)."""
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(side_effect=SQLAlchemyError("DB error"))
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    def bad_factory():
        return mock_session

    store = PostgresSessionStore(session_factory=bad_factory)

    with pytest.raises(HTTPException) as exc_info:
        await store.close_session("some-session-id")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Internal server error"


# ---------------------------------------------------------------------------
# save_summary tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_save_summary_persists_action_items_and_recap(store):
    """save_summary stores action_items and recap on the session row."""
    session_id = "test-session-010"
    user_id = "user-010"

    await store.create_session(session_id, user_id)
    summary = SummaryData(
        action_items=["Task one", "Task two", "Task three"],
        recap="Great session!",
    )
    await store.save_summary(session_id, summary)

    result = await store.get_session(session_id)
    assert result.summary is not None
    assert result.summary.action_items == ["Task one", "Task two", "Task three"]
    assert result.summary.recap == "Great session!"


@pytest.mark.asyncio
async def test_save_summary_with_no_recap(store):
    """save_summary works when recap is None."""
    session_id = "test-session-011"
    user_id = "user-011"

    await store.create_session(session_id, user_id)
    summary = SummaryData(action_items=["Do this", "Do that"], recap=None)
    await store.save_summary(session_id, summary)

    result = await store.get_session(session_id)
    assert result.summary is not None
    assert result.summary.recap is None
    assert result.summary.action_items == ["Do this", "Do that"]


@pytest.mark.asyncio
async def test_save_summary_db_error_raises_http_500():
    """save_summary catches SQLAlchemyError and raises HTTPException(500)."""
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(side_effect=SQLAlchemyError("DB error"))
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    def bad_factory():
        return mock_session

    store = PostgresSessionStore(session_factory=bad_factory)

    with pytest.raises(HTTPException) as exc_info:
        await store.save_summary(
            "sid",
            SummaryData(action_items=["a", "b"], recap=None),
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Internal server error"
