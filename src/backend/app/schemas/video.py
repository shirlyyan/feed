"""视频详情与转码进度响应模型。"""

import uuid
from datetime import datetime

from pydantic import BaseModel


class RenditionOut(BaseModel):
    quality: str
    width: int
    height: int
    bitrate_kbps: int
    file_size: int | None = None
    status: str
    progress: int
    error: str | None = None


class VideoDetail(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    cover_path: str | None = None
    original_size: int
    play_count: int
    created_at: datetime
    renditions: list[RenditionOut]
