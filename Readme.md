# 🎯 AI Career Coaching App

A conversational 1:1 career coaching app powered by AI. Users have natural coaching conversations that help them clarify goals, work through professional challenges, and walk away with concrete action items — available on iOS, Android, and Web.

---

## Architecture

```
Flutter App (iOS · Android · Web)
         │
         │  HTTP/JSON
         ▼
FastAPI Backend (Python)
         │
         │  Strands Agent SDK
         ▼
Strands Agent (Python)
         │
         │  AWS SDK
         ▼
AWS Bedrock (Claude)
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Flutter (Dart) |
| Backend | FastAPI (Python) |
| Agent Logic | Strands Agent (Python) |
| AI Model | AWS Bedrock — Claude |
| Database (Stage 3) | PostgreSQL |

---

## Project Structure

```
coaching-app/
├── frontend/                  # Flutter app
│   └── lib/
│       ├── main.dart
│       ├── screens/
│       │   ├── chat_screen.dart      # Active coaching conversation
│       │   └── summary_screen.dart   # Action items at end of session
│       └── services/
│           └── api_service.dart      # HTTP client for FastAPI
│
├── backend/                   # Python backend
│   ├── main.py                # FastAPI app entry point
│   ├── agent.py               # Strands coach agent definition
│   ├── routers/
│   │   └── session.py         # Session endpoints
│   └── models/
│       └── schemas.py         # Pydantic request/response models
│
└── README.md
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/session/start` | Start a new coaching session |
| `POST` | `/session/{id}/chat` | Send a message, receive coach reply |
| `GET` | `/session/{id}/summary` | Retrieve action items for a completed session |

Full interactive docs available at `/docs` (Swagger UI) when the backend is running.

---

## User Flow

1. User opens the app
2. Taps **Start Session** — coach asks *"What do you want to focus on today?"*
3. User and coach exchange 5–6 messages
4. Coach generates a summary with **2–3 concrete action items**
5. User saves or shares the summary

---

## Development Stages

### Stage 1 — Backend
- Set up FastAPI project with `uv`
- Build Strands agent with coaching system prompt
- Implement session endpoints (`/session/start`, `/session/{id}/chat`, `/session/{id}/summary`)
- Test interactively with Swagger UI at `/docs`

### Stage 2 — Frontend
- Set up Flutter project
- Build Chat Screen with message bubbles
- Connect to FastAPI via `http` package
- Build Summary Screen to display action items

### Stage 3 — Polish
- Add session history persistence (PostgreSQL)
- Add loading states and error handling throughout the UI
- Deploy backend to AWS (natural fit alongside Bedrock)
- Deploy Flutter Web or publish to iOS/Android app stores

---

## Getting Started

### Backend

```bash
# Install uv if not already installed
curl -Ls https://astral.sh/uv/install.sh | sh

# Create and activate virtual environment
uv venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dependencies
uv pip install fastapi uvicorn strands-agents boto3

# Run the development server
uvicorn backend.main:app --reload
```

### Frontend

```bash
# Ensure Flutter is installed: https://flutter.dev/docs/get-started/install
flutter pub get
flutter run
```

---

## Environment Variables

| Variable | Description |
|---|---|
| `AWS_REGION` | AWS region for Bedrock (e.g. `us-east-1`) |
| `AWS_ACCESS_KEY_ID` | AWS credentials |
| `AWS_SECRET_ACCESS_KEY` | AWS credentials |
| `DATABASE_URL` | PostgreSQL connection string (Stage 3) |
