"""Feed 流响应模型。"""

import uuid
from datetime import datetime

from pydantic import BaseModel


class FeedRendition(BaseModel):
    quality: str
    width: int
    height: int
    bitrate_kbps: int
    url: str


class FeedItem(BaseModel):
    id: uuid.UUID
    title: str
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    cover_url: str | None = None
    play_count: int
    created_at: datetime
    renditions: list[FeedRendition]


class FeedPage(BaseModel):
    items: list[FeedItem]
    next_cursor: str | None = None


class PlayResponse(BaseModel):
    play_count: int
