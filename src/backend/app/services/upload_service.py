"""分片上传核心逻辑：秒传判定、分片落盘、合并校验、写入视频表。"""

import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import UploadPart, UploadSession, Video
from app.services.storage import Storage

logger = logging.getLogger(__name__)


class UploadNotFound(Exception):
    """会话不存在。"""


class UploadNotActive(Exception):
    """会话已结束、正在合并或已失效。"""


class InvalidPart(Exception):
    def __init__(self, part_number: int, total_chunks: int):
        self.part_number = part_number
        self.total_chunks = total_chunks
        super().__init__(f"part {part_number} out of range 1..{total_chunks}")


class PartSizeMismatch(Exception):
    def __init__(self, expected: int, actual: int):
        self.expected = expected
        self.actual = actual
        super().__init__(f"expected {expected} bytes, got {actual}")


class IncompleteUpload(Exception):
    def __init__(self, missing: list[int]):
        self.missing = missing
        super().__init__(f"missing parts: {missing}")


class HashMismatch(Exception):
    """合并后的摘要与客户端声明不一致。"""


class UploadService:
    def __init__(
        self,
        db: Session,
        storage: Storage,
        chunk_size: int | None = None,
    ):
        self.db = db
        self.storage = storage
        self.chunk_size = chunk_size or settings.upload_chunk_size

    # ---------- 上传前检查 ----------

    def check(self, file_hash: str, file_name: str, file_size: int) -> dict:
        """秒传 > 续传 > 新会话，三种结果只走一个接口。"""
        file_hash = file_hash.lower()

        # 1) 秒传：库里已有完整视频，直接复用
        existing = self.db.scalar(select(Video).where(Video.file_hash == file_hash))
        if existing is not None:
            return {"mode": "instant", "video_id": existing.id}

        # 2) 续传：同 hash + 同大小 + 仍活跃的会话
        now = datetime.now(timezone.utc)
        session = self.db.scalar(
            select(UploadSession)
            .where(
                UploadSession.file_hash == file_hash,
                UploadSession.file_size == file_size,
                UploadSession.status == "active",
            )
            .order_by(UploadSession.created_at.desc())
            .limit(1)
        )
        if session is not None and self._is_expired(session, now):
            session.status = "expired"
            self.db.commit()
            session = None

        if session is not None:
            return {
                "mode": "resume",
                "upload_id": session.id,
                "chunk_size": session.chunk_size,
                "total_chunks": session.total_chunks,
                "uploaded_parts": self._uploaded_parts(session.id),
            }

        # 3) 新会话：total_chunks 向上取整
        total_chunks = math.ceil(file_size / self.chunk_size)
        session = UploadSession(
            file_hash=file_hash,
            file_name=file_name,
            file_size=file_size,
            chunk_size=self.chunk_size,
            total_chunks=total_chunks,
            status="active",
            expires_at=now + timedelta(hours=settings.upload_session_ttl_hours),
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return {
            "mode": "new",
            "upload_id": session.id,
            "chunk_size": session.chunk_size,
            "total_chunks": session.total_chunks,
        }

    # ---------- 分片落盘 ----------

    def save_part(
        self, upload_id: uuid.UUID, part_number: int, data: bytes
    ) -> UploadPart:
        session = self.db.get(UploadSession, upload_id)
        if session is None:
            raise UploadNotFound
        if session.status != "active":
            raise UploadNotActive
        if not 1 <= part_number <= session.total_chunks:
            raise InvalidPart(part_number, session.total_chunks)

        # 每片应有的大小：最后一片可能不足 chunk_size
        expected_size = min(
            session.chunk_size,
            session.file_size - session.chunk_size * (part_number - 1),
        )
        if len(data) != expected_size:
            raise PartSizeMismatch(expected_size, len(data))

        path = self.storage.save_part(upload_id, part_number, data)
        part = self.db.scalar(
            select(UploadPart).where(
                UploadPart.upload_id == upload_id,
                UploadPart.part_number == part_number,
            )
        )
        if part is None:
            part = UploadPart(
                upload_id=upload_id,
                part_number=part_number,
                size=len(data),
                storage_path=self.storage.relative_path(path),
            )
            self.db.add(part)
        else:
            # 重复上传同一片：覆盖，保持幂等
            part.size = len(data)
            part.storage_path = self.storage.relative_path(path)

        try:
            self.db.commit()
        except IntegrityError:
            # 并发写同一片时兜底：另一个请求已插入，改为更新
            self.db.rollback()
            part = self.db.scalar(
                select(UploadPart).where(
                    UploadPart.upload_id == upload_id,
                    UploadPart.part_number == part_number,
                )
            )
            part.size = len(data)
            part.storage_path = self.storage.relative_path(path)
            self.db.commit()

        self.db.refresh(part)
        return part

    # ---------- 合并 ----------

    def complete(self, upload_id: uuid.UUID) -> Video:
        session = self.db.scalar(
            select(UploadSession)
            .where(UploadSession.id == upload_id)
            .with_for_update()
        )
        if session is None:
            raise UploadNotFound

        # 合并接口幂等：已完成的会话直接返回既有视频
        if session.status == "completed" and session.video_id is not None:
            return self.db.get(Video, session.video_id)
        if session.status != "active":
            raise UploadNotActive

        uploaded = set(self._uploaded_parts(upload_id))
        expected = set(range(1, session.total_chunks + 1))
        missing = sorted(expected - uploaded)
        if missing:
            raise IncompleteUpload(missing)

        total_size = self.db.scalar(
            select(func.coalesce(func.sum(UploadPart.size), 0)).where(
                UploadPart.upload_id == upload_id
            )
        )
        if total_size != session.file_size:
            raise PartSizeMismatch(session.file_size, total_size)

        # 先锁状态，防止两个合并请求同时进入
        session.status = "merging"
        self.db.commit()

        try:
            actual_hash = self.storage.merge_parts(upload_id, session.total_chunks)
        except Exception:
            session.status = "failed"
            self.db.commit()
            self.storage.cleanup_upload(upload_id)
            raise

        if actual_hash != session.file_hash:
            session.status = "failed"
            self.db.commit()
            self.storage.cleanup_upload(upload_id)
            raise HashMismatch

        video_id = uuid.uuid4()
        final_path = self.storage.promote_original(upload_id, video_id)
        video = Video(
            id=video_id,
            title=Path(session.file_name).stem or "untitled",
            file_hash=session.file_hash,
            original_path=self.storage.relative_path(final_path),
            original_size=session.file_size,
            status="uploaded",
        )
        self.db.add(video)
        should_dispatch = True

        try:
            self.db.flush()  # 先插 videos，再更新外键
            session.status = "completed"
            session.video_id = video_id
            self.db.commit()
        except IntegrityError:
            # 并发下同 hash 的视频已被别的会话写入：复用旧视频
            self.db.rollback()
            self.storage.delete_original(video_id)
            session = self.db.scalar(
                select(UploadSession)
                .where(UploadSession.id == upload_id)
                .with_for_update()
            )
            existing = self.db.scalar(
                select(Video).where(Video.file_hash == session.file_hash)
            )
            session.status = "completed"
            session.video_id = existing.id
            self.db.commit()
            video = existing
            should_dispatch = False  # 旧视频已经投递过转码

        self.storage.cleanup_upload(upload_id)
        if should_dispatch:
            self._enqueue_transcode(video.id)
        return video

    # ---------- 查询/放弃 ----------

    def get_status(self, upload_id: uuid.UUID) -> tuple[UploadSession, list[int]]:
        session = self.db.get(UploadSession, upload_id)
        if session is None:
            raise UploadNotFound
        return session, self._uploaded_parts(upload_id)

    def abort(self, upload_id: uuid.UUID) -> None:
        session = self.db.scalar(
            select(UploadSession)
            .where(UploadSession.id == upload_id)
            .with_for_update()
        )
        if session is None:
            raise UploadNotFound
        if session.status == "completed":
            raise UploadNotActive
        session.status = "aborted"
        self.db.commit()
        self.storage.cleanup_upload(upload_id)

    # ---------- 内部工具 ----------

    @staticmethod
    def _enqueue_transcode(video_id: uuid.UUID) -> None:
        """投递失败不影响上传结果，视频停留在 uploaded 状态，可后续重试。"""
        if not settings.enable_transcode_dispatch:
            return
        try:
            from app.tasks.transcode import transcode_video

            transcode_video.delay(str(video_id))
        except Exception:
            logger.exception("failed to enqueue transcode task for %s", video_id)

    def _uploaded_parts(self, upload_id: uuid.UUID) -> list[int]:
        return list(
            self.db.scalars(
                select(UploadPart.part_number)
                .where(UploadPart.upload_id == upload_id)
                .order_by(UploadPart.part_number)
            ).all()
        )

    @staticmethod
    def _is_expired(session: UploadSession, now: datetime) -> bool:
        expires_at = session.expires_at
        if expires_at.tzinfo is None:  # 兼容未带时区的驱动返回值
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return expires_at < now
