"""把数据库里仍指向本地磁盘的视频迁移到 Cloudflare R2。

用法（仓库根目录）：
    PYTHONPATH=src/backend uv run --project src/backend \
        python src/backend/scripts/migrate_local_to_r2.py

    # 迁移成功后删除本地副本（谨慎使用）
    ... --delete-local

说明：
- 只处理 original_path 不是 r2:// 的视频；
- 原始视频、所有 ready 档位、封面都会上传；
- 更新 DB 路径为 r2://bucket/key；
- 默认保留本地文件，可作为回退。
"""

import argparse
import shutil
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Video, VideoRendition  # noqa: E402
from app.services.r2_storage import R2Storage, get_r2_storage  # noqa: E402
from app.services.storage import Storage  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="迁移本地视频到 R2")
    parser.add_argument(
        "--delete-local",
        action="store_true",
        help="迁移成功后删除本地原始文件/成品/封面",
    )
    args = parser.parse_args()

    storage = Storage(settings.storage_root)
    r2 = get_r2_storage()
    migrated = skipped = missing = 0

    with SessionLocal() as db:
        videos = list(
            db.scalars(select(Video).order_by(Video.created_at)).all()
        )
        for video in videos:
            if R2Storage.is_uri(video.original_path):
                print(f"[skip] already R2: {video.title}")
                skipped += 1
                continue

            local_original = storage.root / video.original_path
            if not local_original.is_file():
                print(f"[missing] original: {video.title} {video.original_path}")
                missing += 1
                continue

            original_key = f"originals/{video.id}/original.mp4"
            r2.upload_file(local_original, original_key, content_type="video/mp4")
            video.original_path = r2.uri(original_key)

            renditions = list(
                db.scalars(
                    select(VideoRendition).where(
                        VideoRendition.video_id == video.id
                    )
                ).all()
            )
            for rendition in renditions:
                if not rendition.file_path or R2Storage.is_uri(
                    rendition.file_path
                ):
                    continue
                local_rendition = storage.root / rendition.file_path
                if not local_rendition.is_file():
                    print(
                        f"[missing] rendition: {video.title} "
                        f"{rendition.quality} {rendition.file_path}"
                    )
                    missing += 1
                    continue
                key = f"transcoded/{video.id}/{rendition.quality}.mp4"
                r2.upload_file(
                    local_rendition, key, content_type="video/mp4"
                )
                rendition.file_path = r2.uri(key)

            if video.cover_path and not R2Storage.is_uri(video.cover_path):
                local_cover = storage.root / video.cover_path
                if local_cover.is_file():
                    cover_key = f"covers/{video.id}.jpg"
                    r2.upload_file(
                        local_cover, cover_key, content_type="image/jpeg"
                    )
                    video.cover_path = r2.uri(cover_key)
                else:
                    print(f"[missing] cover: {video.title} {video.cover_path}")

            db.commit()
            migrated += 1
            print(f"[migrated] {video.title} -> r2://{r2.bucket}/{original_key}")

            if args.delete_local:
                shutil.rmtree(
                    storage.root / "originals" / str(video.id),
                    ignore_errors=True,
                )
                shutil.rmtree(
                    storage.root / "transcoded" / str(video.id),
                    ignore_errors=True,
                )
                (storage.root / "covers" / f"{video.id}.jpg").unlink(
                    missing_ok=True
                )

    print(
        f"\n完成：migrated={migrated}, skipped={skipped}, missing={missing}"
    )
    if not args.delete_local:
        print("本地文件已保留；需要清理可加 --delete-local 再跑一次。")


if __name__ == "__main__":
    main()
