"""扫描 data/samples 下的视频，经过真实 FFprobe/FFmpeg 转码后写入 Feed。

用法（仓库根目录）：
    # 先清掉旧演示视频，再扫描并转码
    PYTHONPATH=src/backend uv run --project src/backend \
        python src/backend/scripts/seed_demo_videos.py --reset

    # 不清库，只补新增文件
    PYTHONPATH=src/backend uv run --project src/backend \
        python src/backend/scripts/seed_demo_videos.py

说明：
- 支持 .mp4 / .m4v / .mov；
- 没有音轨或实际全静音的文件会跳过；
- 按 FEED_FILE_STORAGE 写入本地或 R2；
- 每个视频走真实的 TranscodeService（多档位、faststart、封面）。
"""

import argparse
import hashlib
import json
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
from app.config import FileStorageEnum, PROJECT_ROOT, settings  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Video, VideoRendition  # noqa: E402
from app.services.r2_storage import R2Storage, get_r2_storage  # noqa: E402
from app.services.storage import Storage  # noqa: E402
from app.services.transcode_service import TranscodeService  # noqa: E402

VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mov"}
MIN_AUDIO_DB = -60.0


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe(path: Path) -> dict | None:
    """读取时长、宽高与音轨；没有视频或音轨返回 None。"""
    result = subprocess.run(
        [
            settings.ffprobe_bin,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"  [skip] ffprobe 失败: {result.stderr.strip()[-200:]}")
        return None

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None

    video_stream = next(
        (s for s in data.get("streams", []) if s.get("codec_type") == "video"),
        None,
    )
    audio_stream = next(
        (s for s in data.get("streams", []) if s.get("codec_type") == "audio"),
        None,
    )
    if video_stream is None:
        print("  [skip] 没有视频流")
        return None
    if audio_stream is None:
        print("  [skip] 没有音轨")
        return None

    duration = float(data.get("format", {}).get("duration") or 0)
    return {
        "duration_ms": int(duration * 1000),
        "width": int(video_stream["width"]),
        "height": int(video_stream["height"]),
        "channels": audio_stream.get("channels"),
    }


def max_volume_db(path: Path) -> float | None:
    """解码音频并读取最大音量；用于识别“有音轨但全静音”的文件。"""
    result = subprocess.run(
        [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    for line in result.stderr.splitlines():
        if "max_volume:" in line:
            try:
                return float(line.split("max_volume:")[1].strip().split()[0])
            except (IndexError, ValueError):
                return None
    return None


def reset_videos(db, storage: Storage) -> int:
    r2 = get_r2_storage() if settings.file_storage == FileStorageEnum.R2 else None
    removed = 0
    for video in db.scalars(select(Video)).all():
        renditions = list(
            db.scalars(
                select(VideoRendition).where(
                    VideoRendition.video_id == video.id
                )
            ).all()
        )
        if R2Storage.is_uri(video.original_path):
            if r2 is None:
                r2 = get_r2_storage()
            keys = [R2Storage.key_from_uri(video.original_path)]
            keys += [
                R2Storage.key_from_uri(item.file_path)
                for item in renditions
                if item.file_path and R2Storage.is_uri(item.file_path)
            ]
            if video.cover_path and R2Storage.is_uri(video.cover_path):
                keys.append(R2Storage.key_from_uri(video.cover_path))
            for key in keys:
                try:
                    r2.delete(key)
                except Exception as exc:
                    print(f"  [warn] R2 delete failed {key}: {exc}")

        # 顺手清理可能残留的本地文件
        shutil.rmtree(
            storage.root / "originals" / str(video.id), ignore_errors=True
        )
        shutil.rmtree(
            storage.root / "transcoded" / str(video.id), ignore_errors=True
        )
        (storage.root / "covers" / f"{video.id}.jpg").unlink(missing_ok=True)
        db.delete(video)
        removed += 1
    db.commit()
    return removed


def main() -> None:
    parser = argparse.ArgumentParser(description="扫描并转码 data/samples 下的视频")
    parser.add_argument(
        "--samples",
        type=Path,
        default=PROJECT_ROOT / "data" / "samples",
        help="视频素材目录",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="先删除所有演示视频及其存储文件，再重新扫描",
    )
    args = parser.parse_args()

    storage = Storage(settings.storage_root)
    Base.metadata.create_all(bind=engine)

    files = sorted(
        path
        for path in args.samples.iterdir()
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS
    )
    print(f"发现 {len(files)} 个视频文件：{args.samples}")

    created = 0
    skipped = 0

    with SessionLocal() as db:
        if args.reset:
            removed = reset_videos(db, storage)
            print(f"[reset] 删除旧视频 {removed} 条")

        transcoder = TranscodeService(db, storage)

        for index, source in enumerate(files):
            print(f"\n=== [{index + 1}/{len(files)}] {source.name}")

            info = probe(source)
            if info is None:
                skipped += 1
                continue

            volume = max_volume_db(source)
            if volume is None or volume < MIN_AUDIO_DB:
                print(f"  [skip] 实际静音 (max_volume={volume} dB)")
                skipped += 1
                continue

            file_hash = file_sha256(source)
            existing = db.scalar(select(Video).where(Video.file_hash == file_hash))
            if existing is not None:
                print(f"  [skip] 已存在: {existing.title} -> {existing.id}")
                skipped += 1
                continue

            video_id = uuid.uuid4()
            if settings.file_storage == FileStorageEnum.R2:
                r2 = get_r2_storage()
                original_key = f"originals/{video_id}/original.mp4"
                r2.upload_file(
                    source, original_key, content_type="video/mp4"
                )
                original_path_value = r2.uri(original_key)
            else:
                original_rel = f"originals/{video_id}/original.mp4"
                original_path = storage.root / original_rel
                original_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, original_path)
                original_path_value = original_rel

            title = source.stem.replace("_副本", " 副本").strip()
            created_at = datetime.now(timezone.utc) - timedelta(minutes=index * 2)

            db.add(
                Video(
                    id=video_id,
                    title=title,
                    file_hash=file_hash,
                    original_path=original_path_value,
                    original_size=source.stat().st_size,
                    status="uploaded",
                    duration_ms=info["duration_ms"],
                    width=info["width"],
                    height=info["height"],
                    created_at=created_at,
                )
            )
            db.commit()

            print(
                f"  转码中: {info['width']}x{info['height']} "
                f"{info['duration_ms'] / 1000:.1f}s / {info['channels']}ch"
            )
            video = transcoder.run(video_id)
            rendition_count = len(video_renditions(db, video_id))
            print(f"  完成: status={video.status}, renditions={rendition_count}")
            created += 1

    print(f"\n完成：created={created}, skipped={skipped}")
    print("提示：刷新前端 Feed 即可看到新视频。")


def video_renditions(db, video_id) -> list:
    from app.models import VideoRendition

    return list(
        db.scalars(
            select(VideoRendition).where(VideoRendition.video_id == video_id)
        ).all()
    )


if __name__ == "__main__":
    main()
