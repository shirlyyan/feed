"""给现有 R2 视频/封面对象补 Cache-Control 元数据。

Cloudflare 缓存 R2 自定义域名时，除了 Cache Rule，还要求对象本身可缓存：
    Cache-Control: public, max-age=31536000, immutable

用法（仓库根目录）：
    PYTHONPATH=src/backend uv run --project src/backend \
        python src/backend/scripts/backfill_r2_cache_control.py
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Video, VideoRendition  # noqa: E402
from app.services.r2_storage import (  # noqa: E402
    R2_CACHE_CONTROL,
    R2Storage,
    get_r2_storage,
)


def main() -> None:
    r2 = get_r2_storage()
    keys: set[str] = set()

    with SessionLocal() as db:
        for video in db.scalars(select(Video)).all():
            if R2Storage.is_uri(video.original_path):
                keys.add(R2Storage.key_from_uri(video.original_path))
            if video.cover_path and R2Storage.is_uri(video.cover_path):
                keys.add(R2Storage.key_from_uri(video.cover_path))
            for rendition in db.scalars(
                select(VideoRendition).where(
                    VideoRendition.video_id == video.id
                )
            ).all():
                if rendition.file_path and R2Storage.is_uri(
                    rendition.file_path
                ):
                    keys.add(R2Storage.key_from_uri(rendition.file_path))

    print(f"objects: {len(keys)}")
    updated = failed = 0
    for key in sorted(keys):
        try:
            head = r2.client.head_object(Bucket=r2.bucket, Key=key)
            content_type = head.get("ContentType") or "application/octet-stream"
            r2.client.copy_object(
                Bucket=r2.bucket,
                Key=key,
                CopySource={"Bucket": r2.bucket, "Key": key},
                MetadataDirective="REPLACE",
                ContentType=content_type,
                CacheControl=R2_CACHE_CONTROL,
            )
            updated += 1
        except Exception as exc:
            failed += 1
            print(f"FAILED: {key}: {exc}")
    print(f"updated={updated}, failed={failed}")


if __name__ == "__main__":
    main()
