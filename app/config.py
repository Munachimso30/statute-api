"""Configuration — everything comes from the environment.

Copy ``.env.example`` to ``.env`` and fill it in for local development.
``SECRET_KEY`` has a dev-only fallback so the scaffold runs out of the box;
never use the fallback in production — set a long random value instead.
"""

from __future__ import annotations

import os
import secrets

from dotenv import load_dotenv

load_dotenv()

# SECURITY: set SECRET_KEY in the environment (or .env) for anything real.
# The fallback below is for local development ONLY.
SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-only-insecure-secret-key-change-me"
if SECRET_KEY == "dev-only-insecure-secret-key-change-me":
    print(
        "WARNING: using the dev-only SECRET_KEY placeholder. "
        "Set SECRET_KEY in .env before any real use."
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# SQLite for local dev; set DATABASE_URL to a Postgres URL for production,
# e.g. postgresql+psycopg2://user:password@localhost:5432/statute
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./statute.db")


def generate_secret_key() -> str:
    """Helper for README/setup: prints a suitable random SECRET_KEY."""
    return secrets.token_urlsafe(48)
