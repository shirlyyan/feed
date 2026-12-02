"""视频查询接口：详情与转码进度。"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Video, VideoRendition
from app.schemas.video import RenditionOut, VideoDetail

router = APIRouter(prefix="/api/videos", tags=["videos"])


@router.get("/{video_id}", response_model=VideoDetail)
def get_video(video_id: uuid.UUID, db: Session = Depends(get_db)) -> VideoDetail:
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="video not found")

    renditions = list(
        db.scalars(
            select(VideoRendition)
            .where(VideoRendition.video_id == video_id)
            .order_by(VideoRendition.bitrate_kbps.desc())
        ).all()
    )
    return VideoDetail(
        id=video.id,
        title=video.title,
        status=video.status,
        duration_ms=video.duration_ms,
        width=video.width,
        height=video.height,
        cover_path=video.cover_path,
        original_size=video.original_size,
        created_at=video.created_at,
        renditions=[
            RenditionOut(
                quality=r.quality,
                width=r.width,
                height=r.height,
                bitrate_kbps=r.bitrate_kbps,
                file_size=r.file_size,
                status=r.status,
                progress=r.progress,
                error=r.error,
            )
            for r in renditions
        ],
    )
