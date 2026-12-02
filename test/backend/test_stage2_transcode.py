"""阶段 2 验收：多档位转码、faststart、元数据与进度。

依赖本机 ffmpeg/ffprobe；未安装时整组跳过。
"""

import hashlib
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import Video, VideoRendition
from app.services.transcode_service import (
    MediaInfo,
    MediaProbeError,
    TranscodeService,
)

FFMPEG_READY = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
requires_ffmpeg = pytest.mark.skipif(not FFMPEG_READY, reason="ffmpeg/ffprobe 未安装")


def make_sample_video(path: Path, size: str = "1280x720", duration: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size={size}:rate=25:duration={duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def insert_video(api, size: str = "1280x720", duration: int = 2) -> uuid.UUID:
    video_id = uuid.uuid4()
    relative = f"originals/{video_id}/original.mp4"
    destination = api.storage.root / relative
    make_sample_video(destination, size, duration)
    with api.session_factory() as db:
        db.add(
            Video(
                id=video_id,
                title="sample",
                file_hash=hashlib.sha256(video_id.bytes).hexdigest(),
                original_path=relative,
                original_size=destination.stat().st_size,
                status="uploaded",
            )
        )
        db.commit()
    return video_id


def test_quality_ladder_skips_upscale():
    # 1280x720：跳过 1080p
    assert TranscodeService._targets(MediaInfo(0, 1280, 720)) == (
        ("720p", 720, 2500),
        ("360p", 360, 800),
    )
    # 1920x1080：三档齐全
    assert TranscodeService._targets(MediaInfo(0, 1920, 1080)) == (
        ("1080p", 1080, 4500),
        ("720p", 720, 2500),
        ("360p", 360, 800),
    )
    # 竖屏 360x640：短边 360，只生成 360p
    assert TranscodeService._targets(MediaInfo(0, 360, 640)) == (
        ("360p", 360, 800),
    )
    # 比最低档还小：不放大，按源短边生成
    assert TranscodeService._targets(MediaInfo(0, 320, 240)) == (
        ("240p", 240, 600),
    )


@requires_ffmpeg
def test_transcode_builds_ladder_with_faststart(api):
    video_id = insert_video(api, size="1280x720", duration=2)

    with api.session_factory() as db:
        video = TranscodeService(db, api.storage).run(video_id)

        assert video.status == "ready"
        assert video.width == 1280 and video.height == 720
        assert video.duration_ms and 1500 <= video.duration_ms <= 2500
        assert video.cover_path is not None
        assert (api.storage.root / video.cover_path).exists()

        renditions = list(
            db.scalars(
                select(VideoRendition).where(VideoRendition.video_id == video_id)
            ).all()
        )
        by_quality = {r.quality: r for r in renditions}
        # 源视频 720p，不应生成 1080p（不上采样）
        assert set(by_quality) == {"720p", "360p"}
        assert by_quality["720p"].width == 1280
        assert by_quality["720p"].height == 720
        assert by_quality["360p"].width == 640
        assert by_quality["360p"].height == 360

        for rendition in renditions:
            assert rendition.status == "ready"
            assert rendition.progress == 100
            assert rendition.file_path is not None
            path = api.storage.root / rendition.file_path
            assert path.exists() and path.stat().st_size > 0
            # faststart：moov 必须在 mdat 之前
            head = path.read_bytes()[:131072]
            assert b"moov" in head and b"mdat" in head
            assert head.index(b"moov") < head.index(b"mdat")

    response = api.client.get(f"/api/videos/{video_id}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ready"
    assert {r["quality"] for r in body["renditions"]} == {"720p", "360p"}
    assert all(r["status"] == "ready" for r in body["renditions"])


@requires_ffmpeg
def test_portrait_video_scales_by_width(api):
    video_id = insert_video(api, size="360x640", duration=1)

    with api.session_factory() as db:
        TranscodeService(db, api.storage).run(video_id)
        rendition = db.scalar(
            select(VideoRendition).where(
                VideoRendition.video_id == video_id,
                VideoRendition.quality == "360p",
            )
        )
        assert rendition is not None
        assert rendition.status == "ready"
        # 竖屏按短边（宽度）缩放，保持 9:16
        assert (rendition.width, rendition.height) == (360, 640)


@requires_ffmpeg
def test_invalid_original_marks_video_failed(api):
    video_id = uuid.uuid4()
    relative = f"originals/{video_id}/original.mp4"
    broken = api.storage.root / relative
    broken.parent.mkdir(parents=True, exist_ok=True)
    broken.write_bytes(b"this is not a video")

    with api.session_factory() as db:
        db.add(
            Video(
                id=video_id,
                title="broken",
                file_hash=hashlib.sha256(b"broken").hexdigest(),
                original_path=relative,
                original_size=broken.stat().st_size,
                status="uploaded",
            )
        )
        db.commit()

        with pytest.raises(MediaProbeError):
            TranscodeService(db, api.storage).run(video_id)

        video = db.get(Video, video_id)
        assert video.status == "failed"
