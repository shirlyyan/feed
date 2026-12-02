"""把 data/samples 下的示例视频登记为可播放视频。

用途：FFmpeg 未安装时，也能演示 Feed / HTTP Range / 前端预加载。
注意：这不是真实转码，只是把源文件复制成成品；正式演示请走上传 + Celery 转码。

用法（仓库根目录）：
    PYTHONPATH=src/backend uv run --project src/backend \
        python src/backend/scripts/seed_demo_videos.py

    # 素材替换后清理旧种子并重写
    PYTHONPATH=src/backend uv run --project src/backend \
        python src/backend/scripts/seed_demo_videos.py --reset
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401  注册所有表
from app.config import PROJECT_ROOT, settings  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Video, VideoRendition  # noqa: E402

# 素材元数据（来自 mdls 探测），全部带 AAC 音轨
SAMPLES = (
    {
        "file": "w3c-bunny-trailer.mp4",
        "title": "Big Buck Bunny Trailer",
        "duration_ms": 32_959,
        "width": 853,
        "height": 480,
    },
    {
        "file": "w3c-sintel-trailer.mp4",
        "title": "Sintel Trailer",
        "duration_ms": 52_209,
        "width": 854,
        "height": 480,
    },
    {
        "file": "mdn-flower.mp4",
        "title": "MDN Flower",
        "duration_ms": 5_011,
        "width": 960,
        "height": 540,
    },
    {
        "file": "mdn-friday.mp4",
        "title": "MDN Friday",
        "duration_ms": 6_166,
        "width": 640,
        "height": 480,
    },
    {
        "file": "w3c-movie_300.mp4",
        "title": "W3C Movie Sample",
        "duration_ms": 300_044,
        "width": 320,
        "height": 240,
    },
    {
        "file": "filesamples-ocean-960x400.mp4",
        "title": "Ocean with Audio",
        "duration_ms": 46_590,
        "width": 960,
        "height": 400,
    },
)

# 历史种子标题（含旧的无声音素材），用于 --reset 清理
SEED_TITLES = {
    "Big Buck Bunny",
    "Jellyfish",
    "MDN Flower",
    "MDN Friday",
    "Sintel",
    "Big Buck Bunny Trailer",
    "Sintel Trailer",
    "W3C Movie Sample",
    "Ocean with Audio",
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def has_audio(path: Path) -> bool:
    """macOS 用 afinfo 检查音轨；没有 afinfo 的环境不阻断。"""
    afinfo = shutil.which("afinfo")
    if afinfo is None:
        return True
    result = subprocess.run(
        [afinfo, str(path)],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def bitrate_kbps(size: int, duration_ms: int) -> int:
    seconds = max(duration_ms / 1000, 0.1)
    return max(1, round(size * 8 / seconds / 1000))


def main() -> None:
    parser = argparse.ArgumentParser(description="登记示例视频为可播放视频")
    parser.add_argument(
        "--samples",
        type=Path,
        default=PROJECT_ROOT / "data" / "samples",
        help="示例视频目录",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="先删除历史种子视频及其存储文件，再重新写入",
    )
    args = parser.parse_args()

    storage_root = Path(settings.storage_root)
    Base.metadata.create_all(bind=engine)  # 补齐缺失的表

    created = 0
    skipped = 0

    with SessionLocal() as db:
        if args.reset:
            removed = 0
            for title in SEED_TITLES:
                for video in db.scalars(
                    select(Video).where(Video.title == title)
                ).all():
                    shutil.rmtree(
                        storage_root / "originals" / str(video.id),
                        ignore_errors=True,
                    )
                    shutil.rmtree(
                        storage_root / "transcoded" / str(video.id),
                        ignore_errors=True,
                    )
                    (storage_root / "covers" / f"{video.id}.jpg").unlink(
                        missing_ok=True
                    )
                    db.delete(video)
                    removed += 1
            db.commit()
            print(f"[reset] 删除历史种子视频 {removed} 条")

        for index, sample in enumerate(SAMPLES):
            source = args.samples / sample["file"]
            if not source.is_file():
                print(f"[skip] 文件不存在: {source}")
                skipped += 1
                continue

            if not has_audio(source):
                print(f"[skip] 无音轨: {source}")
                skipped += 1
                continue

            file_hash = file_sha256(source)
            existing = db.scalar(select(Video).where(Video.file_hash == file_hash))
            if existing is not None:
                print(f"[skip] 已存在: {sample['title']} -> {existing.id}")
                skipped += 1
                continue

            video_id = uuid.uuid4()
            quality = f"{min(sample['width'], sample['height'])}p"
            original_rel = f"originals/{video_id}/original.mp4"
            rendition_rel = f"transcoded/{video_id}/{quality}.mp4"
            original_path = storage_root / original_rel
            rendition_path = storage_root / rendition_rel

            original_path.parent.mkdir(parents=True, exist_ok=True)
            rendition_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, original_path)
            shutil.copyfile(source, rendition_path)

            created_at = datetime.now(timezone.utc) - timedelta(minutes=index * 5)
            db.add(
                Video(
                    id=video_id,
                    title=sample["title"],
                    file_hash=file_hash,
                    original_path=original_rel,
                    original_size=source.stat().st_size,
                    status="ready",
                    duration_ms=sample["duration_ms"],
                    width=sample["width"],
                    height=sample["height"],
                    cover_path=None,
                    play_count=0,
                    created_at=created_at,
                )
            )
            db.flush()  # 先落 videos，满足 renditions 外键

            db.add(
                VideoRendition(
                    video_id=video_id,
                    quality=quality,
                    width=sample["width"],
                    height=sample["height"],
                    bitrate_kbps=bitrate_kbps(
                        source.stat().st_size, sample["duration_ms"]
                    ),
                    file_path=rendition_rel,
                    file_size=rendition_path.stat().st_size,
                    status="ready",
                    progress=100,
                    completed_at=created_at,
                )
            )
            db.commit()
            created += 1
            print(f"[created] {sample['title']} -> {video_id} ({quality})")

    print(f"完成：created={created}, skipped={skipped}")
    print("提示：这是 UI/Range 演示种子数据，不是真实转码产物。")


if __name__ == "__main__":
    main()
