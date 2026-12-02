"""Celery 转码任务：在上传合并完成后异步执行。"""

import uuid

from app.celery_app import celery_app
from app.config import settings
from app.db import SessionLocal
from app.services.storage import Storage
from app.services.transcode_service import TranscodeService


@celery_app.task(name="transcode_video", bind=True)
def transcode_video(self, video_id: str) -> dict:
    """任务内自建数据库会话，不与 Web 请求共享。"""
    db = SessionLocal()
    try:
        video = TranscodeService(db, Storage(settings.storage_root)).run(
            uuid.UUID(video_id)
        )
        return {"video_id": str(video.id), "status": video.status}
    finally:
        db.close()
