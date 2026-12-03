"""验证 Alembic baseline 能在空库建出全部业务表。"""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[2] / "src" / "backend"
MIGRATION_DB_URL = os.environ.get(
    "FEED_MIGRATION_TEST_DATABASE_URL",
    "postgresql+psycopg://feed:feed@localhost:5432/feed_migration_test",
)

EXPECTED_TABLES = {
    "videos",
    "upload_sessions",
    "upload_parts",
    "video_renditions",
    "alembic_version",
}


def _recreate_database() -> None:
    url = make_url(MIGRATION_DB_URL)
    admin_engine = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)')
            )
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        admin_engine.dispose()


def test_baseline_creates_all_tables() -> None:
    _recreate_database()

    env = {
        **os.environ,
        "FEED_DATABASE_URL": MIGRATION_DB_URL,
        "FEED_FILE_STORAGE": "local",
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    engine = create_engine(MIGRATION_DB_URL)
    try:
        tables = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()

    assert EXPECTED_TABLES <= tables
