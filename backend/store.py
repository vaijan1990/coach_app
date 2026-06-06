"""
Session store abstraction and in-memory implementation for the AI Career Coaching API.

Provides a `SessionStore` Protocol that defines the interface for session persistence,
and an `InMemorySessionStore` that satisfies it using a plain Python dict.

Stage 3 adds `PostgresSessionStore` that implements the same protocol using async
SQLAlchemy sessions backed by PostgreSQL.
"""

import logging
from datetime import datetime
from typing import Callable, Protocol

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.models.schemas import SummaryData
from backend.models.session import SessionData, SessionStatus


class SessionStore(Protocol):
    """Protocol defining the interface for session persistence.

    Any concrete implementation (in-memory, PostgreSQL, etc.) must provide
    all of these methods with the exact signatures below.
    """

    def create_session(self, session_id: str) -> SessionData:
        """Create a new active session with the given session ID.

        Args:
            session_id: A UUID v4 string that uniquely identifies the session.

        Returns:
            The newly created SessionData instance.
        """
        ...

    def get_session(self, session_id: str) -> SessionData:
        """Retrieve an existing session by its ID.

        Args:
            session_id: The UUID string of the session to retrieve.

        Returns:
            The SessionData for the given session ID.

        Raises:
            KeyError: If no session with the given ID exists.
        """
        ...

    def append_messages(self, session_id: str, messages: list[dict]) -> None:
        """Append one or more messages to a session's conversation history.

        Args:
            session_id: The UUID string of the target session.
            messages: A list of Strands/Bedrock Converse-format message dicts,
                each with "role" and "content" keys.
        """
        ...

    def close_session(self, session_id: str) -> None:
        """Mark a session as closed, preventing further messages.

        Args:
            session_id: The UUID string of the session to close.
        """
        ...

    def save_summary(self, session_id: str, summary: SummaryData) -> None:
        """Persist a generated summary against a session.

        Args:
            session_id: The UUID string of the session.
            summary: The SummaryData containing action items and optional recap.
        """
        ...


class InMemorySessionStore:
    """In-memory implementation of the SessionStore protocol.

    Stores all session data in a plain Python dict keyed by UUID string.
    Suitable for Stage 1–2 development and testing; not persistent across
    process restarts.
    """

    def __init__(self) -> None:
        self._sessions: dict[str, SessionData] = {}

    def create_session(self, session_id: str) -> SessionData:
        """Create a new active session and store it in memory.

        Args:
            session_id: A UUID v4 string that uniquely identifies the session.

        Returns:
            The newly created SessionData instance with ACTIVE status,
            empty messages list, zero user_message_count, no summary,
            and a UTC creation timestamp.
        """
        session = SessionData(
            session_id=session_id,
            status=SessionStatus.ACTIVE,
            messages=[],
            user_message_count=0,
            summary=None,
            created_at=datetime.utcnow(),
        )
        self._sessions[session_id] = session
        return session

    def get_session(self, session_id: str) -> SessionData:
        """Retrieve an existing session by its ID.

        Args:
            session_id: The UUID string of the session to retrieve.

        Returns:
            The SessionData for the given session ID.

        Raises:
            KeyError: If no session with the given ID exists.
        """
        if session_id not in self._sessions:
            raise KeyError(f"Session not found: {session_id}")
        return self._sessions[session_id]

    def append_messages(self, session_id: str, messages: list[dict]) -> None:
        """Append one or more messages to a session's conversation history.

        Args:
            session_id: The UUID string of the target session.
            messages: A list of Strands/Bedrock Converse-format message dicts.
        """
        session = self.get_session(session_id)
        session.messages.extend(messages)

    def close_session(self, session_id: str) -> None:
        """Mark a session as closed.

        Args:
            session_id: The UUID string of the session to close.
        """
        session = self.get_session(session_id)
        session.status = SessionStatus.CLOSED

    def save_summary(self, session_id: str, summary: SummaryData) -> None:
        """Persist a generated summary against a session.

        Args:
            session_id: The UUID string of the session.
            summary: The SummaryData containing action items and optional recap.
        """
        session = self.get_session(session_id)
        session.summary = summary


class PostgresSessionStore:
    """PostgreSQL-backed implementation of the SessionStore protocol.

    Uses an async SQLAlchemy session factory for all database operations.
    All methods are coroutines and must be awaited.

    Database errors are caught, logged via ``logging.error``, and re-raised
    as ``HTTPException(500)`` so that internal details are never forwarded to
    the caller (Requirement 9.4).

    Args:
        session_factory: An async callable that returns an ``AsyncSession``
            context manager.  Defaults to ``AsyncSessionLocal`` from
            ``backend.db.engine``.
    """

    def __init__(self, session_factory: Callable[[], AsyncSession] | None = None) -> None:
        if session_factory is None:
            from backend.db.engine import AsyncSessionLocal  # local import to avoid circular deps
            session_factory = AsyncSessionLocal
        self._session_factory = session_factory

    async def create_session(self, session_id: str, user_id: str) -> SessionData:
        """Insert a new ``SessionModel`` row and return the corresponding ``SessionData``.

        Args:
            session_id: A UUID v4 string that uniquely identifies the session.
            user_id: Identifier of the owning user (Requirement 9.3).

        Returns:
            The newly created ``SessionData`` instance with ACTIVE status.

        Raises:
            HTTPException(500): On any database error.
        """
        from backend.db.models import SessionModel  # local import to avoid circular deps

        try:
            async with self._session_factory() as db:
                now = datetime.utcnow()
                row = SessionModel(
                    session_id=session_id,
                    user_id=user_id,
                    status=SessionStatus.ACTIVE.value,
                    user_message_count=0,
                    summary_action_items=None,
                    summary_recap=None,
                    created_at=now,
                )
                db.add(row)
                await db.commit()
                return SessionData(
                    session_id=session_id,
                    status=SessionStatus.ACTIVE,
                    messages=[],
                    user_message_count=0,
                    summary=None,
                    created_at=now,
                )
        except SQLAlchemyError as exc:
            logging.error("create_session failed for session_id=%s: %s", session_id, exc)
            raise HTTPException(status_code=500, detail="Internal server error") from exc

    async def get_session(self, session_id: str) -> SessionData:
        """Query ``SessionModel`` with eager-loaded messages and return ``SessionData``.

        Args:
            session_id: The UUID string of the session to retrieve.

        Returns:
            The ``SessionData`` for the given session ID.

        Raises:
            HTTPException(404): If no session with the given ID exists.
            HTTPException(500): On any database error.
        """
        from backend.db.models import MessageModel, SessionModel  # local import

        try:
            async with self._session_factory() as db:
                stmt = (
                    select(SessionModel)
                    .where(SessionModel.session_id == session_id)
                    .options(selectinload(SessionModel.messages))
                )
                result = await db.execute(stmt)
                row = result.scalar_one_or_none()

                if row is None:
                    raise HTTPException(status_code=404, detail="Session not found")

                # Reconstruct Strands/Bedrock Converse-format message dicts.
                messages = [
                    {"role": msg.role, "content": msg.content}
                    for msg in sorted(row.messages, key=lambda m: m.position)
                ]

                summary: SummaryData | None = None
                if row.summary_action_items is not None:
                    summary = SummaryData(
                        action_items=row.summary_action_items,
                        recap=row.summary_recap,
                    )

                return SessionData(
                    session_id=row.session_id,
                    status=SessionStatus(row.status),
                    messages=messages,
                    user_message_count=row.user_message_count,
                    summary=summary,
                    created_at=row.created_at,
                )
        except HTTPException:
            raise
        except SQLAlchemyError as exc:
            logging.error("get_session failed for session_id=%s: %s", session_id, exc)
            raise HTTPException(status_code=500, detail="Internal server error") from exc

    async def append_messages(self, session_id: str, new_messages: list[dict]) -> None:
        """Append new ``MessageModel`` rows, incrementing position from the current max.

        Args:
            session_id: The UUID string of the target session.
            new_messages: A list of Strands/Bedrock Converse-format message dicts,
                each with ``"role"`` and ``"content"`` keys.

        Raises:
            HTTPException(500): On any database error.
        """
        from backend.db.models import MessageModel  # local import

        try:
            async with self._session_factory() as db:
                # Determine the current maximum position for this session.
                max_pos_result = await db.execute(
                    select(func.max(MessageModel.position)).where(
                        MessageModel.session_id == session_id
                    )
                )
                current_max = max_pos_result.scalar_one_or_none()
                next_position = 0 if current_max is None else current_max + 1

                for i, msg in enumerate(new_messages):
                    db.add(
                        MessageModel(
                            session_id=session_id,
                            role=msg["role"],
                            content=msg["content"],
                            position=next_position + i,
                        )
                    )
                await db.commit()
        except SQLAlchemyError as exc:
            logging.error("append_messages failed for session_id=%s: %s", session_id, exc)
            raise HTTPException(status_code=500, detail="Internal server error") from exc

    async def close_session(self, session_id: str) -> None:
        """Update ``status`` to ``"closed"`` and increment ``user_message_count``.

        Args:
            session_id: The UUID string of the session to close.

        Raises:
            HTTPException(500): On any database error.
        """
        from backend.db.models import SessionModel  # local import

        try:
            async with self._session_factory() as db:
                stmt = select(SessionModel).where(SessionModel.session_id == session_id)
                result = await db.execute(stmt)
                row = result.scalar_one_or_none()

                if row is not None:
                    row.status = SessionStatus.CLOSED.value
                    row.user_message_count += 1
                    await db.commit()
        except SQLAlchemyError as exc:
            logging.error("close_session failed for session_id=%s: %s", session_id, exc)
            raise HTTPException(status_code=500, detail="Internal server error") from exc

    async def save_summary(self, session_id: str, summary: SummaryData) -> None:
        """Store ``summary_action_items`` and ``summary_recap`` on the session row.

        Args:
            session_id: The UUID string of the session.
            summary: The ``SummaryData`` containing action items and optional recap.

        Raises:
            HTTPException(500): On any database error.
        """
        from backend.db.models import SessionModel  # local import

        try:
            async with self._session_factory() as db:
                stmt = select(SessionModel).where(SessionModel.session_id == session_id)
                result = await db.execute(stmt)
                row = result.scalar_one_or_none()

                if row is not None:
                    row.summary_action_items = summary.action_items
                    row.summary_recap = summary.recap
                    await db.commit()
        except SQLAlchemyError as exc:
            logging.error("save_summary failed for session_id=%s: %s", session_id, exc)
            raise HTTPException(status_code=500, detail="Internal server error") from exc

    async def get_session_history(self, user_id: str) -> list[dict]:
        """Return all sessions for a user ordered by ``created_at`` descending.

        Each entry is a dict with keys: ``session_id``, ``created_at`` (ISO 8601
        UTC string), ``status``, and ``summary_excerpt`` (first action item or
        ``None`` if no summary exists yet).

        Args:
            user_id: Identifier of the user whose sessions to retrieve.

        Returns:
            A list of session summary dicts ordered newest-first.  Returns an
            empty list when the user has no sessions (Requirement 9.2, 9.3).

        Raises:
            HTTPException(500): On any database error.
        """
        from backend.db.models import SessionModel  # local import

        try:
            async with self._session_factory() as db:
                stmt = (
                    select(SessionModel)
                    .where(SessionModel.user_id == user_id)
                    .order_by(SessionModel.created_at.desc())
                )
                result = await db.execute(stmt)
                rows = result.scalars().all()

                history = []
                for row in rows:
                    excerpt: str | None = None
                    if row.summary_action_items:
                        excerpt = row.summary_action_items[0]
                    history.append(
                        {
                            "session_id": row.session_id,
                            "created_at": row.created_at.isoformat(),
                            "status": row.status,
                            "summary_excerpt": excerpt,
                        }
                    )
                return history
        except SQLAlchemyError as exc:
            logging.error("get_session_history failed for user_id=%s: %s", user_id, exc)
            raise HTTPException(status_code=500, detail="Internal server error") from exc
