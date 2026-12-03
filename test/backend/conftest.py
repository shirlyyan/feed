"""测试夹具：使用独立 feed_test 库 + 临时存储目录，不碰开发数据。"""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src" / "backend"))

# 配置必须在导入 app 之前注入
TEST_DB_URL = os.environ.get(
    "FEED_TEST_DATABASE_URL",
    "postgresql+psycopg://feed:feed@localhost:5432/feed_test",
)
os.environ["FEED_DATABASE_URL"] = TEST_DB_URL
# 测试一律走本地存储，避免 src/backend/.env 切到 r2 后影响夹具
os.environ["FEED_FILE_STORAGE"] = "local"
os.environ.setdefault("FEED_UPLOAD_CHUNK_SIZE", "1024")
os.environ.setdefault("FEED_UPLOAD_SESSION_TTL_HOURS", "24")
os.environ.setdefault("FEED_ENABLE_TRANSCODE_DISPATCH", "false")

from app.db import Base, get_db  # noqa: E402
from app.deps import get_storage  # noqa: E402
from app.main import app  # noqa: E402
from app.services.storage import Storage  # noqa: E402


def _ensure_test_database() -> None:
    url = make_url(TEST_DB_URL)
    admin_engine = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": url.database},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        admin_engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def database_engine():
    _ensure_test_database()
    engine = create_engine(TEST_DB_URL, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture()
def api(database_engine, tmp_path):
    # 每个用例重建表，保证互不污染
    Base.metadata.drop_all(bind=database_engine)
    Base.metadata.create_all(bind=database_engine)

    SessionLocal = sessionmaker(
        bind=database_engine, autoflush=False, expire_on_commit=False
    )
    storage = Storage(tmp_path)

    def override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_storage] = lambda: storage

    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client,
            storage=storage,
            session_factory=SessionLocal,
        )

    app.dependency_overrides.clear()
