"""
Internal session data models for the AI Career Coaching API.

These are not exposed directly via the API — they are used internally by the
SessionStore and routers to track session state and conversation history.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from backend.models.schemas import SummaryData


class SessionStatus(str, Enum):
    """Lifecycle status of a coaching session."""

    ACTIVE = "active"
    CLOSED = "closed"


@dataclass
class SessionData:
    """Internal representation of a coaching session.

    Attributes:
        session_id: UUID v4 string uniquely identifying the session.
        status: Current lifecycle status of the session.
        messages: Conversation history in Strands/Bedrock Converse format.
            Each entry is a dict with "role" and "content" keys, e.g.:
            {"role": "user", "content": [{"text": "..."}]}
        user_message_count: Number of messages sent by the user so far.
        summary: Populated once the coach generates a summary; None until then.
        created_at: UTC timestamp when the session was created.
    """

    session_id: str
    status: SessionStatus
    messages: list[dict] = field(default_factory=list)
    user_message_count: int = 0
    summary: SummaryData | None = field(default=None)
    created_at: datetime = field(default_factory=datetime.utcnow)
