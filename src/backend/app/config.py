"""应用配置：环境变量统一使用 FEED_ 前缀，也可通过 .env 覆盖。"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录：app/config.py -> app -> backend -> src -> repo root
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="FEED_",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://feed:feed@localhost:5432/feed"
    # 本地目录模拟对象存储的根路径
    storage_root: Path = PROJECT_ROOT / "data"
    # 分片大小：5 MB。服务端下发，客户端按此切片
    upload_chunk_size: int = 5 * 1024 * 1024
    # 未完成的上传会话保留时长
    upload_session_ttl_hours: int = 24

    # Celery：broker 使用 0 号库，结果后端使用 1 号库，和业务缓存隔离
    redis_url: str = "redis://:changethis@localhost:6379/0"
    celery_result_backend: str = "redis://:changethis@localhost:6379/1"
    # 测试中关闭投递，避免依赖 Redis
    enable_transcode_dispatch: bool = True

    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"


settings = Settings()
