import base64
import json
from typing import Any

from pydantic import BaseModel

from app.core.errors import AppError


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


def encode_cursor(data: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()


def decode_cursor(cursor: str | None) -> dict[str, Any] | None:
    if not cursor:
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode()))
    except (ValueError, json.JSONDecodeError) as e:
        raise AppError(422, "invalid_cursor", "Cursor is invalid") from e
    if not isinstance(data, dict):
        raise AppError(422, "invalid_cursor", "Cursor is invalid")
    return data
