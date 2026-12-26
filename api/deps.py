import os
import secrets

from fastapi import Header, HTTPException

from db.session import SessionLocal


def get_session():
    with SessionLocal() as session:
        yield session


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = os.environ.get("API_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="API_TOKEN is not configured on the server")
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")
