"""Celery 实例：Redis 作为 broker 与结果后端。"""

from celery import Celery

from app.config import settings

celery_app = Celery(
    "feed",
    broker=settings.redis_url,
    backend=settings.celery_result_backend,
    include=["app.tasks.transcode"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    timezone="UTC",
    enable_utc=True,
    # 单个 worker 一次只取一个任务，避免并发 ffmpeg 抢满 CPU
    worker_prefetch_multiplier=1,
)
