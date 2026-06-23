import logging
import math
import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from pydantic import BaseModel

from ..db import get_db
from ..models_db import Feedback
from ..admin_auth import require_admin
from ..rate_limit import SlidingWindowRateLimiter, client_ip

logger = logging.getLogger(__name__)
router = APIRouter()

ALLOWED_CATEGORIES = {"feature", "model", "bug", "other"}


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, str(default))))
    except (TypeError, ValueError):
        return default


# Per-IP anti-abuse throttle on the public, unauthenticated feedback form.
# Defaults (5 submissions / 5 minutes) comfortably clear legitimate use — even a
# user filing a feature request, a model suggestion and a bug back-to-back — while
# stopping a bot from flooding the feedback table. Tune with env vars.
_feedback_limiter = SlidingWindowRateLimiter(
    max_requests=_int_env("FEEDBACK_RATE_LIMIT", 5),
    window_seconds=_int_env("FEEDBACK_RATE_WINDOW", 300),
)


class FeedbackRequest(BaseModel):
    category: str = "feature"
    message: str
    email: Optional[str] = None


@router.post("/api/feedback", status_code=201)
def submit_feedback(
    body: FeedbackRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip = client_ip(request)
    allowed, retry_after = _feedback_limiter.check(ip)
    if not allowed:
        retry_secs = max(1, math.ceil(retry_after))
        logger.warning("Feedback rate limit hit for ip=%s (retry_after=%ss)", ip, retry_secs)
        raise HTTPException(
            status_code=429,
            detail="Too many submissions. Please wait a moment and try again.",
            headers={"Retry-After": str(retry_secs)},
        )

    message = (body.message or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="message is required")
    if len(message) > 4000:
        raise HTTPException(status_code=400, detail="message too long (max 4000 chars)")

    category = body.category if body.category in ALLOWED_CATEGORIES else "other"
    email = (body.email or "").strip() or None
    if email and len(email) > 320:
        raise HTTPException(status_code=400, detail="email too long")

    fb = Feedback(category=category, message=message, email=email)
    db.add(fb)
    db.commit()
    db.refresh(fb)
    logger.info("Feedback received: category=%s id=%s", category, fb.id)

    return {
        "id": fb.id,
        "status": "received",
        "created_at": fb.created_at.isoformat() + "Z",
    }


@router.get("/api/feedback")
def list_feedback(
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
):
    # Private admin data — never cache in the browser or intermediaries.
    response.headers["Cache-Control"] = "no-store"
    items = db.query(Feedback).order_by(Feedback.created_at.desc()).all()
    return {
        "total": len(items),
        "items": [
            {
                "id": f.id,
                "category": f.category,
                "message": f.message,
                "email": f.email,
                "created_at": f.created_at.isoformat() + "Z" if f.created_at else None,
            }
            for f in items
        ],
    }
