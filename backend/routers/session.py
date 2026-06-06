"""
backend/routers/session.py — Session Router for the AI Career Coaching API.

Provides the following endpoints (mounted under /session in main.py):
  POST /start          — Create a new session and return the opening message.
  POST /{id}/chat      — Send a user message and receive the coach's reply.
  GET  /{id}/summary   — Retrieve the summary for a completed session.
  GET  /history        — Return session history for a user, newest-first.
"""

import uuid

from fastapi import APIRouter, HTTPException, Query

from backend.agent import create_coach_agent
from backend.models.schemas import (
    ChatRequest,
    ChatResponse,
    SessionHistoryItem,
    StartSessionResponse,
    SummaryResponse,
)
from backend.store import InMemorySessionStore
from backend.models.session import SessionStatus
from backend.agent import detect_summary

# Module-level store shared across all requests in this process.
store = InMemorySessionStore()

router = APIRouter()


@router.post("/start", response_model=StartSessionResponse)
def start_session() -> StartSessionResponse:
    """Create a new coaching session and return the coach's opening message.

    Generates a UUID v4 session ID, initialises an empty session in the store,
    and returns the hardcoded opening message that the system prompt instructs
    the coach to use.

    Returns:
        StartSessionResponse with the new session_id and the opening message.

    Raises:
        HTTPException(503): If session creation fails for any reason.
    """
    try:
        session_id = str(uuid.uuid4())
        store.create_session(session_id)

        opening_message = "What do you want to focus on today?"

        # Persist the coach's opening message in Strands/Bedrock Converse format.
        store.append_messages(
            session_id,
            [{"role": "assistant", "content": [{"text": opening_message}]}],
        )

        return StartSessionResponse(session_id=session_id, message=opening_message)

    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=503, detail="Coach unavailable, please retry"
        ) from exc


@router.get("/history", response_model=list[SessionHistoryItem])
async def get_session_history(
    user_id: str = Query(..., description="The user whose session history to retrieve"),
) -> list[SessionHistoryItem]:
    """Return all coaching sessions for a user, ordered by creation date descending.

    Retrieves session summaries (session_id, created_at, status, and an optional
    summary excerpt) for the given ``user_id``.  Returns an empty list when the
    user has no sessions.

    This endpoint requires a ``PostgresSessionStore`` to be active.  When the
    in-memory store is in use (Stage 1–2), it always returns an empty list
    because the in-memory store does not track ``user_id``.

    Args:
        user_id: Query parameter identifying the user (Requirement 9.3).

    Returns:
        List of ``SessionHistoryItem`` ordered newest-first (Requirement 9.2).

    Raises:
        HTTPException(500): If the database query fails.
    """
    # PostgresSessionStore exposes get_session_history; InMemorySessionStore does not.
    if not hasattr(store, "get_session_history"):
        return []

    try:
        history = await store.get_session_history(user_id)
        return [
            SessionHistoryItem(
                session_id=item["session_id"],
                created_at=item["created_at"],
                status=item["status"],
                summary_excerpt=item["summary_excerpt"],
            )
            for item in history
        ]
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail="Internal server error") from exc


@router.post("/{session_id}/chat", response_model=ChatResponse)
def chat(session_id: str, body: ChatRequest) -> ChatResponse:
    """Send a user message and receive the coach's reply.

    Loads the session's conversation history, creates a fresh Strands Agent
    pre-loaded with that history, calls the agent with the user's message,
    detects whether the response contains a summary JSON block, persists both
    messages, and returns the coach's reply.

    Args:
        session_id: UUID string identifying the active session.
        body: ChatRequest containing the user's message text.

    Returns:
        ChatResponse with the coach's reply, summary_ready flag, and optional
        SummaryData when the coach has generated a summary.

    Raises:
        HTTPException(404): If the session does not exist.
        HTTPException(409): If the session is already closed.
        HTTPException(503): If the Strands Agent or Bedrock returns an error.
    """
    # Retrieve session — raises KeyError if not found.
    try:
        session = store.get_session(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.status == SessionStatus.CLOSED:
        raise HTTPException(status_code=409, detail="Session is closed")

    try:
        # Build a fresh agent with the full conversation history.
        agent = create_coach_agent(list(session.messages))

        # Call the agent with the user's message.
        response_text = str(agent(body.message))

        # Detect whether the response contains a summary JSON block.
        is_summary, summary_data = detect_summary(response_text)

        MAX_REGENERATION_ATTEMPTS = 2

        # Validate action item count (must be 2 or 3)
        if is_summary and summary_data is not None:
            attempts = 0
            while len(summary_data.action_items) not in (2, 3) and attempts < MAX_REGENERATION_ATTEMPTS:
                attempts += 1
                # Prompt the agent to regenerate with the correct count
                regeneration_prompt = (
                    "The summary you provided does not have the correct number of action items. "
                    "Please regenerate the summary with exactly 2 or 3 specific, actionable items. "
                    "Respond with the JSON format: "
                    '{"summary": true, "action_items": ["...", "..."], "recap": "..."}'
                )
                regen_agent = create_coach_agent(list(session.messages))
                regen_response = str(regen_agent(regeneration_prompt))
                is_summary, summary_data = detect_summary(regen_response)
                if not is_summary or summary_data is None:
                    break

            # If after regeneration we still don't have a valid summary, discard it
            if summary_data is not None and len(summary_data.action_items) not in (2, 3):
                is_summary = False
                summary_data = None

        # Persist user message and coach reply in Strands message format.
        store.append_messages(
            session_id,
            [
                {"role": "user", "content": [{"text": body.message}]},
                {"role": "assistant", "content": [{"text": response_text}]},
            ],
        )

        # Increment the user message counter.
        session.user_message_count += 1

        # Persist the summary if one was generated.
        if is_summary and summary_data is not None:
            store.save_summary(session_id, summary_data)

        return ChatResponse(
            message=response_text,
            summary_ready=is_summary,
            summary=summary_data,
        )

    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=503, detail="Coach unavailable, please retry"
        ) from exc


@router.get("/{session_id}/summary", response_model=SummaryResponse)
def get_summary(session_id: str) -> SummaryResponse:
    """Return the summary for a completed coaching session.

    Args:
        session_id: UUID string identifying the session.

    Returns:
        SummaryResponse containing the session ID, action items, and optional
        recap text.

    Raises:
        HTTPException(404): If the session does not exist or has no summary yet.
    """
    try:
        session = store.get_session(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.summary is None:
        raise HTTPException(status_code=404, detail="Summary not available yet")

    return SummaryResponse(
        session_id=session_id,
        action_items=session.summary.action_items,
        recap=session.summary.recap,
    )
