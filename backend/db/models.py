"""
backend/db/models.py — SQLAlchemy ORM models for the career coaching database.

Maps to the internal SessionData / MessageModel structures used by the
PostgresSessionStore (Stage 3). Uses SQLAlchemy 2.x declarative style with
Mapped / mapped_column type annotations.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.engine import Base


class SessionModel(Base):
    """Persisted coaching session.

    Columns
    -------
    session_id          UUID v4 string — primary key.
    user_id             Identifier of the owning user (Requirement 9.3).
    status              "active" or "closed" (mirrors SessionStatus enum).
    user_message_count  Number of user turns so far.
    summary_action_items  JSON array of action-item strings; NULL until summary
                          is generated.
    summary_recap       Optional free-text recap; NULL until summary is
                        generated.
    created_at          UTC timestamp with timezone when the session was
                        created.
    """

    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    user_message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Stored as a JSON array, e.g. ["Update LinkedIn by Friday", "..."]
    summary_action_items: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    summary_recap: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    messages: Mapped[list["MessageModel"]] = relationship(
        "MessageModel",
        back_populates="session",
        order_by="MessageModel.position",
        cascade="all, delete-orphan",
    )


class MessageModel(Base):
    """A single message in a coaching session.

    Columns
    -------
    id          Auto-incrementing integer primary key.
    session_id  Foreign key → sessions.session_id (CASCADE on delete).
    role        "user" or "assistant".
    content     JSON list in Strands/Bedrock Converse format:
                [{"text": "..."}]
    position    Zero-based ordering index within the session.
    """

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # "user" | "assistant"
    # Stores the Strands content list, e.g. [{"text": "I want to get promoted."}]
    content: Mapped[list] = mapped_column(JSON, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    session: Mapped["SessionModel"] = relationship("SessionModel", back_populates="messages")
