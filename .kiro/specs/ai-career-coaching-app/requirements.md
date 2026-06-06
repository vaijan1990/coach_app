# Requirements Document

## Introduction

The AI Career Coaching App is a conversational, 1:1 career coaching application powered by AI. Users engage in natural coaching conversations that help them clarify goals, work through professional challenges, and walk away with concrete action items. The app is available on iOS, Android, and Web via a Flutter frontend backed by a FastAPI Python service that delegates coaching logic to a Strands Agent running on AWS Bedrock (Claude).

A session follows a structured arc: the coach opens with a focus question, guides 5–6 exchanges, then produces a summary of 2–3 actionable items the user can save or share.

## Glossary

- **App**: The AI Career Coaching application as a whole (Flutter frontend + FastAPI backend + Strands Agent).
- **User**: A person using the App to receive career coaching.
- **Session**: A single, bounded coaching conversation between a User and the Coach, identified by a unique session ID.
- **Coach**: The AI coaching agent powered by Strands and AWS Bedrock (Claude) that conducts the conversation.
- **Message**: A single turn of text sent by either the User or the Coach within a Session.
- **Action Items**: A list of 2–3 concrete, specific tasks the Coach generates at the end of a Session to guide the User's next steps.
- **Summary**: The end-of-session artifact containing the Action Items, optionally accompanied by a brief recap of the conversation themes.
- **API**: The FastAPI backend service that mediates communication between the Flutter frontend and the Coach.
- **Strands Agent**: The Python-based agent framework that manages the Coach's prompt, conversation history, and decision logic.
- **Bedrock**: AWS Bedrock, the managed AI service providing the Claude language model used by the Strands Agent.
- **Chat Screen**: The Flutter UI screen where the User reads and sends Messages during a Session.
- **Summary Screen**: The Flutter UI screen that displays the Summary and Action Items at the end of a Session.

---

## Requirements

### Requirement 1: Start a Coaching Session

**User Story:** As a User, I want to start a new coaching session, so that I can begin a focused career conversation with the Coach.

#### Acceptance Criteria

1. WHEN the User initiates a new session, THE API SHALL create a Session with a unique session ID and return it to the App.
2. WHEN a Session is created, THE Coach SHALL send an opening message asking "What do you want to focus on today?" as the first Message in the Session.
3. WHEN a Session is created, THE API SHALL initialize an empty conversation history associated with that session ID.
4. IF the session creation request fails due to a backend error, THEN THE App SHALL display an error message and provide the User an option to retry.

---

### Requirement 2: Conduct a Coaching Conversation

**User Story:** As a User, I want to exchange messages with the Coach during a session, so that I can explore my career challenges and receive guidance.

#### Acceptance Criteria

1. WHEN the User sends a Message, THE API SHALL append the Message to the Session's conversation history and forward it to the Strands Agent.
2. WHEN the Strands Agent receives a Message, THE Coach SHALL generate a contextually relevant response based on the full conversation history of the Session.
3. WHILE a Session is active, THE Coach SHALL maintain the complete conversation history so that each response reflects prior exchanges.
4. WHILE a Session is active, THE Coach SHALL alternate between asking clarifying questions and offering coaching observations based on the depth of information the User has shared.
5. WHEN the Strands Agent generates a response, THE API SHALL return the Coach's Message to the App within 10 seconds under normal operating conditions.
6. IF the Strands Agent or Bedrock returns an error, THEN THE API SHALL return an error response with a descriptive message, and THE App SHALL display a user-facing error and allow the User to resend the Message.

---

### Requirement 3: Trigger Action Item Summary

**User Story:** As a User, I want the Coach to recognize when the conversation has reached a natural conclusion and produce a summary, so that I leave the session with clear next steps.

#### Acceptance Criteria

1. WHEN the Session has accumulated 5 or more User Messages, THE Coach SHALL evaluate whether sufficient context exists to generate a meaningful Summary.
2. WHEN the Coach determines the conversation is ready to conclude, THE Coach SHALL generate a Summary containing exactly 2–3 Action Items.
3. THE Coach SHALL phrase each Action Item as a specific, actionable task (e.g., "Update your LinkedIn headline to reflect your target role by Friday") rather than a vague suggestion.
4. WHEN the Summary is generated, THE API SHALL store the Summary against the session ID and return it to the App.
5. WHEN the Summary is returned, THE App SHALL navigate the User to the Summary Screen.

---

### Requirement 4: Display and Interact with the Summary

**User Story:** As a User, I want to view, save, and share my session summary, so that I can act on my coaching outcomes after the session ends.

#### Acceptance Criteria

1. WHEN the Summary Screen is displayed, THE App SHALL show all Action Items from the Summary in a readable, ordered list.
2. WHEN the User selects the save option, THE App SHALL persist the Summary to local device storage so it is accessible without an internet connection.
3. WHEN the User selects the share option, THE App SHALL invoke the platform's native share sheet with the Summary text pre-populated.
4. THE App SHALL display the Summary Screen within 500 milliseconds of receiving the Summary from the API.

---

### Requirement 5: Session Management

**User Story:** As a User, I want my session to be properly managed so that my conversation data is consistent and I can end a session cleanly.

#### Acceptance Criteria

1. WHEN the User explicitly ends a Session, THE API SHALL mark the Session as closed and prevent further Messages from being appended to it.
2. IF a Message is sent to a closed Session, THEN THE API SHALL return a 409 Conflict error, and THE App SHALL inform the User that the Session has ended.
3. THE API SHALL assign each Session a universally unique identifier (UUID) that does not collide with any existing session ID.
4. WHILE a Session is active, THE App SHALL display a visual indicator showing the Session is in progress.

---

### Requirement 6: Coach Personality and Behavior

**User Story:** As a User, I want the Coach to feel like a skilled, empathetic career coach rather than a generic chatbot, so that the conversation is productive and engaging.

#### Acceptance Criteria

1. THE Coach SHALL open every Session with an open-ended question that invites the User to define the focus of the conversation.
2. WHILE a Session is active, THE Coach SHALL use a warm, professional, and encouraging tone in all Messages.
3. WHILE a Session is active, THE Coach SHALL ask one focused question per Message rather than multiple questions simultaneously.
4. WHEN the User describes a challenge, THE Coach SHALL reflect the User's language back before offering observations or advice.
5. THE Coach SHALL avoid providing generic career advice and SHALL tailor responses to the specific context the User has shared within the Session.

---

### Requirement 7: Cross-Platform Availability

**User Story:** As a User, I want to access the coaching app on my phone or in a browser, so that I can use it wherever is most convenient.

#### Acceptance Criteria

1. THE App SHALL run on iOS, Android, and Web browsers from a single Flutter codebase.
2. WHEN the App is launched on any supported platform, THE Chat Screen SHALL render correctly and be fully functional.
3. THE App SHALL support screen widths from 320px to 1440px without layout breakage or loss of functionality.

---

### Requirement 8: API Contract and Data Schemas

**User Story:** As a developer, I want well-defined API request and response schemas, so that the frontend and backend can be developed and tested independently.

#### Acceptance Criteria

1. THE API SHALL expose the following endpoints:
   - `POST /session/start` — creates a new Session and returns the session ID and the Coach's opening Message.
   - `POST /session/{id}/chat` — accepts a User Message and returns the Coach's response Message.
   - `GET /session/{id}/summary` — returns the Summary and Action Items for a completed Session.
2. THE API SHALL validate all incoming request bodies against Pydantic schemas and return a 422 Unprocessable Entity error for invalid payloads.
3. THE API SHALL return all responses as JSON with consistent field naming using snake_case.
4. THE API SHALL serve an OpenAPI specification at `/docs` to enable interactive testing via Swagger UI.

---

### Requirement 9: Session History Persistence (Stage 3)

**User Story:** As a User, I want my past coaching sessions to be saved, so that I can review previous conversations and track my progress over time.

#### Acceptance Criteria

1. WHERE session history persistence is enabled, THE API SHALL store each Session's Messages and Summary in a PostgreSQL database.
2. WHERE session history persistence is enabled, WHEN the User requests their session history, THE API SHALL return a list of past Sessions ordered by creation date descending.
3. WHERE session history persistence is enabled, THE API SHALL associate each Session with a User identifier so that session data is not shared across Users.
4. WHERE session history persistence is enabled, IF a database write fails, THEN THE API SHALL log the error and return a 500 Internal Server Error without exposing internal database details to the caller.
