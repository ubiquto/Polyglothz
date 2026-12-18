"""API key gate.

Every route except ``/health`` and ``/ui`` requires the key in ``X-API-Key``.
The process refuses to start without a real key: shipping a guessable default is
worse than not starting at all.
"""

import hmac
import logging
from typing import Optional

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader

try:  # package import
    from .config import API_SECRET_KEY
except ImportError:  # script import from inside api/
    from config import API_SECRET_KEY  # type: ignore

logger = logging.getLogger(__name__)

HEADER_NAME = "X-API-Key"
PLACEHOLDER_KEY = "replace-me-with-a-long-random-string"

if not API_SECRET_KEY or API_SECRET_KEY == PLACEHOLDER_KEY:
    raise RuntimeError(
        "API_SECRET_KEY is missing. Copy .env.example to .env and put a long random "
        "string in it (scripts/run.ps1 loads that file for you). Refusing to start "
        "with a guessable default key."
    )

_header = APIKeyHeader(name=HEADER_NAME, auto_error=False)


async def require_key(api_key: Optional[str] = Depends(_header)) -> str:
    """Reject anonymous and wrongly-keyed requests."""
    if api_key is None:
        logger.warning("Missing API key in request")
        raise HTTPException(
            status_code=401,
            detail=f"Missing API Key. Please provide an API key in the {HEADER_NAME} header.",
        )
    if not hmac.compare_digest(api_key, API_SECRET_KEY):
        logger.warning("Invalid API key attempt rejected")
        raise HTTPException(status_code=403, detail="Invalid API Key. Access denied.")
    return api_key
