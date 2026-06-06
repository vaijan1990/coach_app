# Design Document

## AI Career Coaching App

---

## Overview

The AI Career Coaching App is a cross-platform conversational coaching application built on three layers: a Flutter frontend (iOS, Android, Web), a FastAPI Python backend, and a Strands Agent powered by AWS Bedrock (Claude). Users engage in structured 1:1 coaching sessions that follow a defined arc — opening focus question, 5–6 guided exchanges, and a closing summary with 2–3 concrete action items.

### Key Design Goals

- **Stateless HTTP API**: Each request carries a session ID; the backend reconstructs conversation context from stored history on every call.
- **Strands Agent per session**: A fresh `Agent` instance is created per request, pre-loaded with the session's conversation history, ensuring Claude receives full context without maintaining long-lived in-process state.
- **Single Flutter codebase**: One Dart codebase targets iOS, Android, and Web using responsive layouts.
- **Incremental persistence**: Stage 1–2 use in-memory session storage; Stage 3 migrates to PostgreSQL with minimal API surface changes.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Flutter App                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │  ChatScreen  │  │SummaryScreen │  │   ApiService     │  │
│  │  (messages)  │  │(action items)│  │  (http client)   │  │
│  └──────────────┘  └──────────────┘  └──────────────────┘  │
└────────────────────────────┬────────────────────────────────┘
                             │ HTTP/JSON
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                   FastAPI Backend                           │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  POST /session/start                                 │   │
│  │  POST /session/{id}/chat                             │   │
│  │  GET  /session/{id}/summary                          │   │
│  └──────────────────────────────────────────────────────┘   │
│  ┌──────────────────┐  ┌──────────────────────────────┐     │
│  │  SessionStore    │  │  CoachAgent                  │     │
│  │  (in-memory /    │  │  (Strands Agent factory)     │     │
│  │   PostgreSQL)    │  └──────────────────────────────┘     │
│  └──────────────────┘                                       │
└────────────────────────────┬────────────────────────────────┘
                             │ Strands Agent SDK / AWS SDK
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                  AWS Bedrock (Claude)                       │
└─────────────────────────────────────────────────────────────┘
```

### Request Flow — Chat Turn

```
Flutter                FastAPI              Strands Agent       Bedrock
  │                       │                      │                 │
  │  POST /session/{id}/chat                     │                 │
  │  { "message": "..." } │                      │                 │
  │──────────────────────►│                      │                 │
  │                       │ load history         │                 │
  │                       │ from SessionStore    │                 │
  │                       │ create Agent(        │                 │
  │                       │   messages=history,  │                 │
  │                       │   system_prompt=...) │                 │
  │                       │──────────────────────►                 │
  │                       │                      │ invoke Claude   │
  │                       │                      │────────────────►│
  │                       │                      │◄────────────────│
  │                       │◄─────────────────────│                 │
  │                       │ append user+coach    │                 │
  │                       │ messages to store    │                 │
  │◄──────────────────────│                      │                 │
  │  { "message": "..." } │                      │                 │
```

---

## Components and Interfaces

### Backend Components

#### `backend/main.py` — FastAPI Application Entry Point

Initialises the FastAPI app, registers routers, and configures CORS for Flutter Web.

```python
app = FastAPI(title="AI Career Coaching API")
app.include_router(session_router, prefix="/session")
```

#### `backend/routers/session.py` — Session Router

Three endpoints:

| Endpoint | Method | Description |
|---|---|---|
| `/session/start` | POST | Creates session, returns session ID + opening message |
| `/session/{id}/chat` | POST | Accepts user message, returns coach reply |
| `/session/{id}/summary` | GET | Returns summary and action items |

#### `backend/agent.py` — Coach Agent Factory

Responsible for constructing a Strands `Agent` instance for a given request. The agent is **not** stored between requests; it is created fresh each time with the full conversation history injected via the `messages` parameter.

```python
from strands import Agent
from strands.models import BedrockModel

COACHING_SYSTEM_PROMPT = """..."""  # See Coach Personality section

def create_coach_agent(messages: list[dict]) -> Agent:
    model = BedrockModel(model_id="us.anthropic.claude-sonnet-4-5")
    return Agent(
        model=model,
        system_prompt=COACHING_SYSTEM_PROMPT,
        messages=messages,
        callback_handler=None,  # suppress stdout printing
    )
```

#### `backend/models/schemas.py` — Pydantic Schemas

All request/response bodies are validated by Pydantic v2 models. FastAPI returns 422 automatically on validation failure.

#### `backend/store.py` — Session Store

An abstraction layer with two implementations:

- **`InMemorySessionStore`** (Stage 1–2): `dict[str, SessionData]` keyed by UUID.
- **`PostgresSessionStore`** (Stage 3): SQLAlchemy async session backed by PostgreSQL.

Both implement the same `SessionStore` protocol, allowing the router to remain unchanged across stages.

---

### Flutter Components

#### `lib/services/api_service.dart` — HTTP Client

Wraps the `http` package. All methods are `async` and return typed Dart objects. Throws typed exceptions on non-2xx responses.

```dart
class ApiService {
  Future<StartSessionResponse> startSession();
  Future<ChatResponse> sendMessage(String sessionId, String message);
  Future<SummaryResponse> getSummary(String sessionId);
}
```

#### `lib/screens/chat_screen.dart` — Chat Screen

- `StatefulWidget` managing a `List<Message>` and a `TextEditingController`.
- Uses `ListView.builder` with `reverse: true` for natural chat scroll behaviour.
- Displays a loading indicator (typing bubble) while awaiting the coach response.
- Navigates to `SummaryScreen` when the API response includes a `summary_ready: true` flag.

#### `lib/screens/summary_screen.dart` — Summary Screen

- Displays action items as a numbered list.
- "Save" button writes the summary JSON to `shared_preferences` (local storage).
- "Share" button invokes `share_plus` to open the platform native share sheet.

#### `lib/models/` — Dart Data Models

Dart classes mirroring the API response schemas, with `fromJson` factory constructors.

---

## Data Models

### API Request / Response Schemas (Pydantic)

```python
# POST /session/start — response
class StartSessionResponse(BaseModel):
    session_id: str          # UUID v4
    message: str             # Coach's opening message

# POST /session/{id}/chat — request
class ChatRequest(BaseModel):
    message: str             # User's message text (non-empty)

# POST /session/{id}/chat — response
class ChatResponse(BaseModel):
    message: str             # Coach's reply text
    summary_ready: bool      # True when the coach has generated a summary
    summary: SummaryData | None = None  # Populated when summary_ready=True

# GET /session/{id}/summary — response
class SummaryResponse(BaseModel):
    session_id: str
    action_items: list[str]  # Exactly 2–3 items
    recap: str | None = None # Optional brief recap

class SummaryData(BaseModel):
    action_items: list[str]
    recap: str | None = None
```

### Internal Session Data Model

```python
from enum import Enum
from dataclasses import dataclass, field

class SessionStatus(str, Enum):
    ACTIVE = "active"
    CLOSED = "closed"

@dataclass
class SessionData:
    session_id: str
    status: SessionStatus
    messages: list[dict]     # Strands-compatible message dicts
    user_message_count: int
    summary: SummaryData | None
    created_at: datetime
```

### Strands Message Format

Strands `Agent` accepts messages in the Bedrock Converse API format:

```python
# User message
{"role": "user", "content": [{"text": "I want to get promoted."}]}

# Assistant message
{"role": "assistant", "content": [{"text": "That's a great goal! ..."}]}
```

The `SessionData.messages` list stores messages in this format so they can be passed directly to `Agent(messages=...)`.

### Flutter Dart Models

```dart
enum MessageSender { user, coach }

class Message {
  final String text;
  final MessageSender sender;
  final DateTime timestamp;
}

class ActionItem {
  final int index;
  final String text;
}

class SessionSummary {
  final String sessionId;
  final List<ActionItem> actionItems;
  final String? recap;
}
```

---

## Coach Personality and System Prompt

The Strands Agent's behaviour is governed entirely by its `system_prompt`. The prompt encodes the coaching methodology described in Requirement 6.

```
You are a skilled, empathetic career coach. Your role is to help the user
clarify their professional goals and work through challenges in a focused,
structured conversation.

Guidelines:
- Open every session by asking: "What do you want to focus on today?"
- Use a warm, professional, and encouraging tone throughout.
- Ask exactly ONE focused question per message — never multiple questions.
- When the user describes a challenge, reflect their language back before
  offering observations or advice.
- Tailor every response to the specific context the user has shared in this
  session. Avoid generic career advice.
- After the user has sent 5 or more messages and the conversation has reached
  a natural conclusion, generate a summary. The summary MUST contain exactly
  2–3 action items phrased as specific, time-bound tasks.
- When generating the summary, respond with a JSON block in this exact format:
  {"summary": true, "action_items": ["...", "..."], "recap": "..."}
```

The backend detects the `{"summary": true, ...}` JSON block in the agent's response to set `summary_ready=True` in the `ChatResponse`.

---

## Session Lifecycle

```
                    ┌──────────┐
                    │  ACTIVE  │◄──── POST /session/start
                    └────┬─────┘
                         │ messages exchanged
                         │ user_message_count >= 5
                         │ coach decides to summarise
                         ▼
                    ┌──────────┐
                    │ SUMMARY  │◄──── summary stored, summary_ready=True
                    │ GENERATED│      returned in ChatResponse
                    └────┬─────┘
                         │ user explicitly ends session
                         │ OR app navigates to SummaryScreen
                         ▼
                    ┌──────────┐
                    │  CLOSED  │◄──── POST /session/{id}/chat returns 409
                    └──────────┘
```

---

## Error Handling

### Backend Error Responses

| Scenario | HTTP Status | Response Body |
|---|---|---|
| Invalid request body | 422 Unprocessable Entity | Pydantic validation detail |
| Session not found | 404 Not Found | `{"detail": "Session not found"}` |
| Message sent to closed session | 409 Conflict | `{"detail": "Session is closed"}` |
| Bedrock / Strands error | 503 Service Unavailable | `{"detail": "Coach unavailable, please retry"}` |
| Database write failure (Stage 3) | 500 Internal Server Error | `{"detail": "Internal server error"}` — no DB details exposed |
| Unexpected server error | 500 Internal Server Error | `{"detail": "Internal server error"}` |

### Backend Error Handling Strategy

- All Bedrock/Strands exceptions are caught in the router and re-raised as `HTTPException(503)`.
- Database errors (Stage 3) are caught, logged with `logging.error(...)`, and re-raised as `HTTPException(500)` — internal details are never forwarded to the client.
- A global FastAPI exception handler catches unhandled exceptions and returns 500.

### Flutter Error Handling Strategy

- `ApiService` throws typed exceptions: `SessionCreationException`, `ChatException`, `NetworkException`.
- `ChatScreen` catches these and shows a `SnackBar` with a retry option.
- Session creation failure shows a full-screen error with a "Try Again" button.
- A 409 response navigates the user to the `SummaryScreen` (session already closed).

---

## Testing Strategy

### Backend — Unit Tests (pytest)

- **Schema validation**: Test that Pydantic models reject invalid payloads (empty message, missing fields).
- **Session store**: Test `InMemorySessionStore` CRUD operations — create, read, append messages, close.
- **Session lifecycle**: Test that sending a message to a closed session raises the correct error.
- **Summary detection**: Test the JSON-block parser that extracts `summary_ready` from agent responses.
- **UUID uniqueness**: Test that session IDs are valid UUIDs.

### Backend — Integration Tests (pytest + mocked Bedrock)

- Mock the Strands `Agent.__call__` to return controlled responses.
- Test the full request/response cycle for `/session/start`, `/session/{id}/chat`, and `/session/{id}/summary`.
- Test error propagation: Bedrock mock raises exception → API returns 503.

### Flutter — Widget Tests

- `ChatScreen`: Verify message list grows when a message is sent; verify loading indicator appears and disappears.
- `SummaryScreen`: Verify action items render correctly; verify share and save buttons are present.
- `ApiService`: Mock HTTP responses and verify correct Dart model parsing.

### Flutter — Integration Tests (flutter_test)

- End-to-end flow with a mock HTTP server: start session → send messages → receive summary → navigate to SummaryScreen.

### Property-Based Testing

See Correctness Properties section below.

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

**Property-based testing library**: `hypothesis` (Python) for backend properties; `flutter_test` with custom generators for Flutter properties.

---

### Property 1: Session ID Uniqueness

*For any* number of session creation requests, all returned session IDs SHALL be distinct, valid UUID v4 strings with no collisions between them.

**Validates: Requirements 1.1, 5.3**

*Rationale*: Requirements 1.1 and 5.3 both address session ID uniqueness from different angles (creation and collision-freedom). They are the same underlying invariant and are consolidated here.

---

### Property 2: Conversation History Completeness

*For any* sequence of N user messages sent to an active session, when the (N+1)th message is processed, the messages list passed to the Strands Agent SHALL contain all N prior messages in the exact order they were received, with no messages dropped or reordered.

**Validates: Requirements 2.1, 2.3**

*Rationale*: History completeness (2.3) subsumes message appending (2.1) — if the history passed to the agent is always complete, then each message was necessarily appended. These are consolidated into one round-trip property.

---

### Property 3: Closed Session Rejection

*For any* session that has been marked as closed, any subsequent chat message sent to that session SHALL be rejected with a 409 Conflict HTTP response, regardless of the message content or length.

**Validates: Requirements 5.1, 5.2**

---

### Property 4: Action Item Count Invariant

*For any* summary generated by the coach from any conversation history, the `action_items` list SHALL contain exactly 2 or 3 items — never fewer than 2, never more than 3.

**Validates: Requirements 3.2**

---

### Property 5: Summary Persistence Round-Trip

*For any* session summary generated by the coach, storing it and then retrieving it via `GET /session/{id}/summary` SHALL return action items and recap text that are byte-for-byte identical to those produced at generation time.

**Validates: Requirements 3.4**

---

### Property 6: Pydantic Validation Rejects Invalid Payloads

*For any* request body sent to any API endpoint that is missing a required field, contains a field of the wrong type, or contains an empty string where a non-empty value is required, the API SHALL return a 422 Unprocessable Entity response and SHALL NOT create or modify any session state as a side effect.

**Validates: Requirements 8.2**

---

### Property 7: Flutter Summary Local Storage Round-Trip

*For any* session summary received from the API (with any combination of 2–3 action items and an optional recap), saving it to local device storage and then reading it back SHALL produce a summary object with identical session ID, action items list, and recap text.

**Validates: Requirements 4.2**

---

### Property 8: Summary Screen Renders All Action Items

*For any* session summary containing 2 or 3 action items, the `SummaryScreen` widget SHALL render a list that contains every action item text from the summary — no items omitted, no extra items added.

**Validates: Requirements 4.1**

---

### Property 9: Responsive Layout Across Screen Widths

*For any* screen width in the range [320px, 1440px], both `ChatScreen` and `SummaryScreen` SHALL render without layout overflow errors and SHALL display all primary interactive elements (message input, send button, action item list).

**Validates: Requirements 7.3**

---

### Property 10: Session History Ordering (Stage 3)

*For any* set of sessions created with distinct timestamps, the session history endpoint SHALL return them in strictly descending order by creation date, regardless of the order in which they were inserted into the database.

**Validates: Requirements 9.2**

---

### Property 11: User Session Isolation (Stage 3)

*For any* two distinct user identifiers, the sessions belonging to one user SHALL never appear in the session history returned for the other user, regardless of the order sessions were created.

**Validates: Requirements 9.3**
