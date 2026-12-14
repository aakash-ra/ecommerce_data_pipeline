import secrets
from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader
from app import config
from app.utils.logger import get_logger

logger = get_logger("security")

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(request: Request, api_key: str | None = Security(api_key_header)) -> None:
    expected = config.API_KEY
    if not expected:
        logger.error("API_KEY is not set in .env, so all protected requests are refused")
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    if api_key is None or not secrets.compare_digest(api_key.encode("utf-8"), expected.encode("utf-8")):
        logger.warning("Request to %s refused: missing or wrong API key", request.url.path)
        raise HTTPException(status_code=401, detail="Invalid or missing API key")