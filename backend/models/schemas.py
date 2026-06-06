"""
Pydantic v2 request/response schemas for the AI Career Coaching API.

All models use snake_case field naming and are validated by FastAPI automatically.
Invalid payloads result in a 422 Unprocessable Entity response.
"""

from pydantic import BaseModel, field_validator


class StartSessionResponse(BaseModel):
    """Response body for POST /session/start."""

    session_id: str  # UUID v4
    message: str  # Coach's opening message


class ChatRequest(BaseModel):
    """Request body for POST /session/{id}/chat."""

    message: str  # User's message text (non-empty)

    @field_validator("message")
    @classmethod
    def message_must_not_be_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("message must not be empty or whitespace")
        return v


class SummaryData(BaseModel):
    """Embedded summary data returned inside a ChatResponse."""

    action_items: list[str]  # Exactly 2–3 items
    recap: str | None = None  # Optional brief recap


class ChatResponse(BaseModel):
    """Response body for POST /session/{id}/chat."""

    message: str  # Coach's reply text
    summary_ready: bool  # True when the coach has generated a summary
    summary: SummaryData | None = None  # Populated when summary_ready=True


class SummaryResponse(BaseModel):
    """Response body for GET /session/{id}/summary."""

    session_id: str
    action_items: list[str]  # Exactly 2–3 items
    recap: str | None = None  # Optional brief recap


class SessionHistoryItem(BaseModel):
    """A single session entry returned by GET /session/history."""

    session_id: str  # UUID v4
    created_at: str  # ISO 8601 UTC timestamp
    status: str  # "active" or "closed"
    summary_excerpt: str | None = None  # First action item as a brief excerpt, if available
