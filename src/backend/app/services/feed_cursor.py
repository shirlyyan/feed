"""Feed 游标编解码。

游标里放上一页最后一条的 (created_at, id)，下一页用
`created_at < t OR (created_at = t AND id < last_id)` 继续，避免 OFFSET 越翻越慢。
"""

import base64
import json
import uuid
from datetime import datetime


class InvalidCursor(Exception):
    """游标无法解析。"""


def encode_cursor(created_at: datetime, video_id: uuid.UUID) -> str:
    payload = json.dumps(
        {"t": created_at.isoformat(), "id": str(video_id)},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        return datetime.fromisoformat(data["t"]), uuid.UUID(data["id"])
    except Exception as exc:
        raise InvalidCursor from exc
