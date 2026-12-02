"""Feed 流：只返回可播放视频，使用游标分页。"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Video, VideoRendition
from app.schemas.feed import FeedItem, FeedPage, FeedRendition
from app.services.feed_cursor import InvalidCursor, decode_cursor, encode_cursor
from app.services.r2_storage import R2Storage, get_r2_storage


def _media_url(file_path: str, local_url: str) -> str:
    """R2 对象返回预签名 URL，本地路径返回 /media 相对地址。"""
    if R2Storage.is_uri(file_path):
        return get_r2_storage().presign_get(R2Storage.key_from_uri(file_path))
    return local_url

router = APIRouter(prefix="/api/feed", tags=["feed"])


@router.get("", response_model=FeedPage)
def get_feed(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> FeedPage:
    ready_rendition = exists().where(
        VideoRendition.video_id == Video.id,
        VideoRendition.status == "ready",
    )
    stmt = (
        select(Video)
        .where(Video.status == "ready", ready_rendition)
        .order_by(Video.created_at.desc(), Video.id.desc())
        .limit(limit + 1)  # 多取一条判断是否还有下一页
    )

    if cursor:
        try:
            last_created_at, last_id = decode_cursor(cursor)
        except InvalidCursor as exc:
            raise HTTPException(status_code=400, detail="invalid cursor") from exc
        stmt = stmt.where(
            or_(
                Video.created_at < last_created_at,
                and_(
                    Video.created_at == last_created_at,
                    Video.id < last_id,
                ),
            )
        )

    rows = list(db.scalars(stmt).all())
    has_more = len(rows) > limit
    page = rows[:limit]

    items: list[FeedItem] = []
    for video in page:
        renditions = list(
            db.scalars(
                select(VideoRendition)
                .where(
                    VideoRendition.video_id == video.id,
                    VideoRendition.status == "ready",
                )
                .order_by(VideoRendition.bitrate_kbps.desc())
            ).all()
        )
        items.append(
            FeedItem(
                id=video.id,
                title=video.title,
                duration_ms=video.duration_ms,
                width=video.width,
                height=video.height,
                cover_url=(
                    _media_url(
                        video.cover_path,
                        f"/media/covers/{video.id}.jpg",
                    )
                    if video.cover_path
                    else None
                ),
                play_count=video.play_count,
                created_at=video.created_at,
                renditions=[
                    FeedRendition(
                        quality=r.quality,
                        width=r.width,
                        height=r.height,
                        bitrate_kbps=r.bitrate_kbps,
                        url=_media_url(
                            r.file_path or "",
                            f"/media/videos/{video.id}/{r.quality}.mp4",
                        ),
                    )
                    for r in renditions
                ],
            )
        )

    next_cursor = (
        encode_cursor(page[-1].created_at, page[-1].id)
        if has_more and page
        else None
    )
    return FeedPage(items=items, next_cursor=next_cursor)
