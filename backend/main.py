"""
backend/main.py — FastAPI application entry point.

Initialises the FastAPI app, configures CORS for Flutter Web origins,
registers the session router, and adds a global exception handler that
returns a safe 500 response for any unhandled exception.

OpenAPI / Swagger UI is served automatically by FastAPI at /docs.
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.routers.session import router

app = FastAPI(title="AI Career Coaching API")

# ---------------------------------------------------------------------------
# CORS — allow Flutter Web dev origins and a wildcard for flexibility
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8080", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(router, prefix="/session")


# ---------------------------------------------------------------------------
# Global exception handler — catches any unhandled exception and returns a
# safe 500 response without leaking internal details to the caller.
# ---------------------------------------------------------------------------
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )
