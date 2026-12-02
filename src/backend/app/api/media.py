"""媒体分发：多档位 MP4 与封面，支持 HTTP Range 分段拉取。"""

import uuid
from collections.abc import Iterator
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import (
    FileResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_storage
from app.models import Video, VideoRendition
from app.services.r2_storage import R2Storage, get_r2_storage
from app.services.range import RangeNotSatisfiable, parse_range_header
from app.services.storage import Storage

router = APIRouter(prefix="/media", tags=["media"])

_CHUNK_SIZE = 64 * 1024
_CACHE_CONTROL = "public, max-age=31536000, immutable"


def _iter_file(path: Path, start: int, length: int) -> Iterator[bytes]:
    """按块读文件，避免把整个视频读进内存。"""
    with path.open("rb") as fh:
        fh.seek(start)
        remaining = length
        while remaining > 0:
            chunk = fh.read(min(_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _range_response(request: Request, path: Path, media_type: str):
    size = path.stat().st_size
    headers = {"Accept-Ranges": "bytes", "Cache-Control": _CACHE_CONTROL}
    range_header = request.headers.get("range")

    if range_header is None:
        headers["Content-Length"] = str(size)
        return StreamingResponse(
            _iter_file(path, 0, size), media_type=media_type, headers=headers
        )

    try:
        start, end = parse_range_header(range_header, size)
    except RangeNotSatisfiable:
        return Response(
            status_code=416,
            headers={**headers, "Content-Range": f"bytes */{size}"},
        )

    length = end - start + 1
    headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(length)
    return StreamingResponse(
        _iter_file(path, start, length),
        status_code=206,
        media_type=media_type,
        headers=headers,
    )


@router.get("/videos/{video_id}/{quality}.mp4")
def stream_rendition(
    video_id: uuid.UUID,
    quality: str,
    request: Request,
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
):
    rendition = db.scalar(
        select(VideoRendition).where(
            VideoRendition.video_id == video_id,
            VideoRendition.quality == quality,
            VideoRendition.status == "ready",
        )
    )
    if rendition is None or not rendition.file_path:
        raise HTTPException(status_code=404, detail="rendition not found")

    if R2Storage.is_uri(rendition.file_path):
        return RedirectResponse(
            get_r2_storage().presign_get(
                R2Storage.key_from_uri(rendition.file_path)
            ),
            status_code=307,
        )

    path = storage.root / rendition.file_path
    if not path.is_file():
        raise HTTPException(status_code=404, detail="rendition file missing")

    return _range_response(request, path, "video/mp4")


@router.get("/covers/{video_id}.jpg")
def stream_cover(
    video_id: uuid.UUID,
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
):
    video = db.get(Video, video_id)
    if video and video.cover_path and R2Storage.is_uri(video.cover_path):
        return RedirectResponse(
            get_r2_storage().presign_get(
                R2Storage.key_from_uri(video.cover_path)
            ),
            status_code=307,
        )

    path = storage.cover_path(video_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="cover not found")
    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": _CACHE_CONTROL},
    )
