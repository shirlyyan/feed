"""数据库连接与声明式基类。"""

from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：每个请求一个数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema() -> None:
    """补齐演示项目新增的列；生产环境应改用 Alembic。"""
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE upload_sessions "
                "ADD COLUMN IF NOT EXISTS r2_upload_id TEXT"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE upload_sessions "
                "ADD COLUMN IF NOT EXISTS r2_key TEXT"
            )
        )
