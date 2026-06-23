"""Shared admin authentication gate (single-token, safe-by-default)."""
import os
import secrets
from typing import Optional

from fastapi import Header, HTTPException


def require_admin(x_admin_token: Optional[str] = Header(None)):
    """Gate admin-only endpoints behind the FEEDBACK_ADMIN_TOKEN secret.

    Safe-by-default: if no token is configured, access is denied entirely.
    Passed as the X-Admin-Token header (not a query param) so the secret never
    lands in uvicorn access logs.
    """
    expected = os.environ.get("FEEDBACK_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin access is not configured")
    if not x_admin_token or not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=401, detail="Invalid admin token")


def verify_admin_token(x_admin_token: Optional[str]) -> bool:
    """Non-raising variant of require_admin.

    Returns True only when a token is configured AND the supplied value matches.
    Used for endpoints that are public by default but unlock extra (cost-bearing)
    behavior for admins — e.g. force-regenerating AI insights.
    """
    expected = os.environ.get("FEEDBACK_ADMIN_TOKEN")
    if not expected or not x_admin_token:
        return False
    return secrets.compare_digest(x_admin_token, expected)
