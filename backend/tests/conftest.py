"""
Test configuration for backend tests.

Sets DATABASE_URL to an in-memory SQLite URL before any backend modules
are imported, so that engine.py uses aiosqlite instead of asyncpg.
"""
import os

# Must be set before any backend.db imports to avoid asyncpg being loaded.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
