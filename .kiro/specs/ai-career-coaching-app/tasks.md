# Implementation Plan: AI Career Coaching App

## Overview

Implement the AI Career Coaching App in two parallel tracks: a FastAPI Python backend with Strands Agent integration, and a Flutter frontend. The backend is built first (Stages 1–2 use in-memory storage), followed by the Flutter client, then wired together end-to-end. Stage 3 (PostgreSQL persistence) is included as the final milestone.

## Tasks

- [x] 1. Set up project structure and dependencies
  - Create `backend/` directory with `main.py`, `routers/`, `models/`, `store.py`, `agent.py`
  - Create `pyproject.toml` (or `requirements.txt`) pinning `fastapi`, `uvicorn`, `strands-agents`, `boto3`, `pydantic>=2`, `pytest`, `hypothesis`, `httpx`
  - Create `flutter_app/` via `flutter create` targeting iOS, Android, and Web
  - Add Flutter dependencies to `pubspec.yaml`: `http`, `shared_preferences`, `share_plus`
  - Set up `pytest.ini` and `backend/tests/` directory
  - _Requirements: 7.1, 8.1_

- [ ] 2. Implement Pydantic schemas and data models
  - [x] 2.1 Create `backend/models/schemas.py` with all request/response Pydantic v2 models
    - Implement `StartSessionResponse`, `ChatRequest`, `ChatResponse`, `SummaryData`, `SummaryResponse`
    - Enforce non-empty string constraint on `ChatRequest.message`
    - _Requirements: 8.1, 8.2, 8.3_

  - [ ]* 2.2 Write property test for Pydantic validation (Property 6)
    - **Property 6: Pydantic Validation Rejects Invalid Payloads**
    - Use `hypothesis` to generate invalid payloads (missing fields, wrong types, empty strings) and assert each returns 422 without mutating session state
    - **Validates: Requirements 8.2**

  - [x] 2.3 Create `backend/models/session.py` with `SessionStatus` enum and `SessionData` dataclass
    - Include `session_id`, `status`, `messages`, `user_message_count`, `summary`, `created_at` fields
    - _Requirements: 5.1, 5.3_

- [ ] 3. Implement the Session Store
  - [x] 3.1 Create `backend/store.py` with `SessionStore` protocol and `InMemorySessionStore` implementation
    - Implement `create_session`, `get_session`, `append_messages`, `close_session`, `save_summary` methods
    - Key sessions by UUID string in a `dict`
    - _Requirements: 1.1, 1.3, 5.1, 5.3_

  - [ ]* 3.2 Write property test for session ID uniqueness (Property 1)
    - **Property 1: Session ID Uniqueness**
    - Use `hypothesis` to create N sessions and assert all returned IDs are distinct valid UUID v4 strings
    - **Validates: Requirements 1.1, 5.3**

  - [ ]* 3.3 Write unit tests for `InMemorySessionStore`
    - Test create, read, append messages, close session, and save summary operations
    - Test that reading a non-existent session raises the correct error
    - _Requirements: 1.3, 5.1_

- [ ] 4. Implement the Coach Agent factory
  - [x] 4.1 Create `backend/agent.py` with `create_coach_agent` function
    - Instantiate `BedrockModel` with `model_id="us.anthropic.claude-sonnet-4-5"`
    - Construct `Agent` with `system_prompt`, `messages`, and `callback_handler=None`
    - Embed the full coaching system prompt (open with focus question, one question per message, summary JSON format)
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5_

  - [x] 4.2 Implement summary JSON detection helper in `backend/agent.py`
    - Parse agent response text for `{"summary": true, ...}` JSON block
    - Return `(is_summary, SummaryData | None)` tuple
    - _Requirements: 3.2, 3.4_

  - [ ]* 4.3 Write unit tests for summary detection helper
    - Test valid summary JSON block is parsed correctly
    - Test non-summary response returns `(False, None)`
    - Test malformed JSON in response does not raise unhandled exception
    - _Requirements: 3.2_

- [ ] 5. Implement the Session Router and FastAPI app
  - [x] 5.1 Create `backend/routers/session.py` with `POST /session/start` endpoint
    - Generate UUID v4 session ID, create session in store, invoke `create_coach_agent([])` to get opening message
    - Return `StartSessionResponse` with session ID and opening message
    - _Requirements: 1.1, 1.2, 1.3_

  - [x] 5.2 Implement `POST /session/{id}/chat` endpoint
    - Load session history from store; reject with 409 if session is closed
    - Create agent with full history, call agent with user message
    - Detect summary JSON in response; if present, store summary and set `summary_ready=True`
    - Append user and coach messages to store in Strands message format
    - Return `ChatResponse`
    - _Requirements: 2.1, 2.2, 2.3, 3.1, 3.2, 3.4, 5.1, 5.2_

  - [x] 5.3 Implement `GET /session/{id}/summary` endpoint
    - Return `SummaryResponse` for the given session ID; 404 if not found
    - _Requirements: 3.4, 8.1_

  - [x] 5.4 Create `backend/main.py`, register the session router, configure CORS, and add global exception handler
    - Enable CORS for Flutter Web origin
    - Register a catch-all handler returning 500 with `{"detail": "Internal server error"}`
    - Mount OpenAPI at `/docs`
    - _Requirements: 8.1, 8.4_

  - [ ]* 5.5 Write property test for conversation history completeness (Property 2)
    - **Property 2: Conversation History Completeness**
    - Use `hypothesis` to generate sequences of N messages; after each send, assert the messages list passed to the agent contains all prior messages in order
    - **Validates: Requirements 2.1, 2.3**

  - [ ]* 5.6 Write property test for closed session rejection (Property 3)
    - **Property 3: Closed Session Rejection**
    - Use `hypothesis` to generate arbitrary message content; close a session then assert every subsequent chat request returns 409
    - **Validates: Requirements 5.1, 5.2**

  - [ ]* 5.7 Write integration tests for all three endpoints (mocked Bedrock)
    - Mock `Agent.__call__` to return controlled responses
    - Test full request/response cycle for start, chat, and summary endpoints
    - Test Bedrock mock raising exception → API returns 503
    - _Requirements: 1.2, 2.5, 2.6, 3.4_

- [x] 6. Checkpoint — Backend core complete
  - Ensure all backend tests pass, ask the user if questions arise.

- [ ] 7. Implement Dart data models and ApiService
  - [x] 7.1 Create `lib/models/` Dart classes mirroring API schemas
    - Implement `Message` (with `MessageSender` enum), `ActionItem`, `SessionSummary` with `fromJson` constructors
    - _Requirements: 8.3_

  - [x] 7.2 Create `lib/services/api_service.dart`
    - Implement `startSession()`, `sendMessage(sessionId, message)`, `getSummary(sessionId)` as async methods returning typed Dart objects
    - Throw `SessionCreationException`, `ChatException`, `NetworkException` on non-2xx responses
    - Handle 409 response in `sendMessage` by throwing a typed `SessionClosedException`
    - _Requirements: 1.4, 2.6, 5.2_

  - [ ]* 7.3 Write widget/unit tests for `ApiService`
    - Mock HTTP responses and verify correct Dart model parsing for all three endpoints
    - Verify typed exceptions are thrown on error responses
    - _Requirements: 1.4, 2.6_

- [ ] 8. Implement ChatScreen
  - [x] 8.1 Create `lib/screens/chat_screen.dart` as a `StatefulWidget`
    - Manage `List<Message>` state and `TextEditingController`
    - Use `ListView.builder` with `reverse: true` for chat scroll
    - Show typing bubble loading indicator while awaiting coach response
    - Display session-in-progress visual indicator (Requirement 5.4)
    - On `SessionClosedException` (409), navigate to `SummaryScreen`
    - On other errors, show `SnackBar` with retry option
    - _Requirements: 2.4, 2.6, 4.4, 5.2, 5.4_

  - [ ]* 8.2 Write widget tests for `ChatScreen`
    - Verify message list grows when a message is sent
    - Verify loading indicator appears while awaiting response and disappears on receipt
    - Verify `SnackBar` appears on chat error
    - _Requirements: 2.5, 2.6_

- [ ] 9. Implement SummaryScreen
  - [x] 9.1 Create `lib/screens/summary_screen.dart`
    - Display action items as a numbered ordered list
    - Implement "Save" button: write summary JSON to `shared_preferences`
    - Implement "Share" button: invoke `share_plus` native share sheet with summary text
    - Navigate to this screen within 500ms of receiving summary (triggered by `summary_ready: true`)
    - _Requirements: 4.1, 4.2, 4.3, 4.4_

  - [ ]* 9.2 Write property test for summary screen rendering (Property 8)
    - **Property 8: Summary Screen Renders All Action Items**
    - Use `flutter_test` with custom generators to produce summaries with 2 or 3 action items; assert the widget renders exactly those items with no omissions or additions
    - **Validates: Requirements 4.1**

  - [ ]* 9.3 Write property test for local storage round-trip (Property 7)
    - **Property 7: Flutter Summary Local Storage Round-Trip**
    - Generate arbitrary summaries (2–3 action items, optional recap); save to `shared_preferences` and read back; assert session ID, action items, and recap are identical
    - **Validates: Requirements 4.2**

  - [ ]* 9.4 Write widget tests for `SummaryScreen`
    - Verify action items render correctly from a given `SessionSummary`
    - Verify save and share buttons are present and tappable
    - _Requirements: 4.1, 4.2, 4.3_

- [ ] 10. Implement responsive layout
  - [x] 10.1 Apply responsive constraints to `ChatScreen` and `SummaryScreen`
    - Use `LayoutBuilder` or `MediaQuery` to adapt layouts for widths 320px–1440px
    - Ensure message input, send button, and action item list are always visible and functional
    - _Requirements: 7.2, 7.3_

  - [ ]* 10.2 Write property test for responsive layout (Property 9)
    - **Property 9: Responsive Layout Across Screen Widths**
    - Use `flutter_test` with custom generators for screen widths in [320, 1440]; assert both screens render without overflow errors and all primary interactive elements are present
    - **Validates: Requirements 7.3**

- [x] 11. Checkpoint — Flutter UI complete
  - Ensure all Flutter widget tests pass, ask the user if questions arise.

- [ ] 12. Implement action item count validation and summary persistence
  - [x] 12.1 Add server-side guard in `backend/routers/session.py` to enforce 2–3 action items
    - After parsing the summary JSON block, validate `len(action_items) in (2, 3)`; if not, prompt the agent to regenerate
    - _Requirements: 3.2, 3.3_

  - [ ]* 12.2 Write property test for action item count invariant (Property 4)
    - **Property 4: Action Item Count Invariant**
    - Use `hypothesis` to generate varied conversation histories; assert every generated summary has exactly 2 or 3 action items
    - **Validates: Requirements 3.2**

  - [ ]* 12.3 Write property test for summary persistence round-trip (Property 5)
    - **Property 5: Summary Persistence Round-Trip**
    - Use `hypothesis` to generate arbitrary `SummaryData` values; store then retrieve via `GET /session/{id}/summary`; assert byte-for-byte equality of action items and recap
    - **Validates: Requirements 3.4**

- [ ] 13. Wire frontend and backend together
  - [x] 13.1 Configure `ApiService` base URL to point to the running FastAPI backend
    - Use a compile-time constant or environment variable for the base URL
    - _Requirements: 8.1_

  - [x] 13.2 Connect `ChatScreen` to `ApiService.startSession()` on screen init
    - Display the coach's opening message as the first chat bubble
    - _Requirements: 1.2_

  - [x] 13.3 Connect `ChatScreen` send action to `ApiService.sendMessage()` and handle `summary_ready: true`
    - On `summary_ready: true`, navigate to `SummaryScreen` passing the `SessionSummary`
    - _Requirements: 2.1, 3.5, 4.4_

  - [ ]* 13.4 Write Flutter integration tests for the end-to-end flow
    - Use a mock HTTP server: start session → send messages → receive summary → navigate to `SummaryScreen`
    - _Requirements: 1.2, 2.1, 3.5, 4.4_

- [ ] 14. Implement PostgreSQL Session Store (Stage 3)
  - [x] 14.1 Add `asyncpg`, `sqlalchemy[asyncio]`, and `alembic` to backend dependencies
    - Create `backend/db/` with SQLAlchemy async engine setup and `alembic.ini`
    - _Requirements: 9.1_

  - [x] 14.2 Create `backend/db/models.py` with SQLAlchemy ORM models for sessions and messages
    - Include `user_id` foreign key on sessions table for user isolation
    - _Requirements: 9.1, 9.3_

  - [x] 14.3 Implement `PostgresSessionStore` in `backend/store.py` satisfying the `SessionStore` protocol
    - Implement all methods using async SQLAlchemy sessions
    - Catch database exceptions, log with `logging.error`, and re-raise as `HTTPException(500)`
    - _Requirements: 9.1, 9.4_

  - [x] 14.4 Add `GET /session/history` endpoint returning sessions ordered by `created_at` descending, filtered by `user_id`
    - _Requirements: 9.2, 9.3_

  - [ ]* 14.5 Write property test for session history ordering (Property 10)
    - **Property 10: Session History Ordering**
    - Use `hypothesis` to insert sessions with distinct timestamps in arbitrary order; assert the history endpoint returns them in strictly descending creation-date order
    - **Validates: Requirements 9.2**

  - [ ]* 14.6 Write property test for user session isolation (Property 11)
    - **Property 11: User Session Isolation**
    - Use `hypothesis` to generate two distinct user IDs and interleaved session creation; assert each user's history contains only their own sessions
    - **Validates: Requirements 9.3**

  - [ ]* 14.7 Write unit tests for `PostgresSessionStore`
    - Test CRUD operations against a test database (or in-memory SQLite via SQLAlchemy)
    - Test that database write failure returns 500 without exposing internal details
    - _Requirements: 9.1, 9.4_

- [ ] 15. Final checkpoint — Ensure all tests pass
  - Ensure all backend and Flutter tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Each task references specific requirements for traceability
- Checkpoints at tasks 6, 11, and 15 ensure incremental validation
- Property tests use `hypothesis` (Python backend) and `flutter_test` with custom generators (Flutter)
- Unit tests and property tests are complementary — both should be run together
- Stage 3 (tasks 14.x) can be deferred until Stages 1–2 are fully validated
