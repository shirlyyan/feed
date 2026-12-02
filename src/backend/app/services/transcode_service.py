"""FFmpeg 转码：探测元数据、生成多档位 MP4、faststart、封面。

核心取舍：
- 不向上采样：只生成短边不超过源视频的档位。
- 每档先写 *.tmp.mp4，成功后再原子改名，避免半成品被读到。
- 用 `-movflags +faststart` 把 moov 移到文件头，播放器可边下边播。
"""

import json
import subprocess
import tempfile
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Video, VideoRendition
from app.services.r2_storage import R2Storage, get_r2_storage
from app.services.storage import Storage

# 档位：标签、短边目标像素、目标码率 kbps
LADDER = (
    ("1080p", 1080, 4500),
    ("720p", 720, 2500),
    ("360p", 360, 800),
)

_TAIL_LINES = 40  # 失败时保留最近 40 行 ffmpeg 输出用于排查


class VideoNotFound(Exception):
    """视频记录不存在。"""


class MediaProbeError(Exception):
    """ffprobe 失败或原文件不可读。"""


class TranscodeError(Exception):
    """ffmpeg 转码失败。"""


@dataclass
class MediaInfo:
    duration_ms: int
    width: int
    height: int


class TranscodeService:
    def __init__(
        self,
        db: Session,
        storage: Storage,
        ffmpeg_bin: str | None = None,
        ffprobe_bin: str | None = None,
    ):
        self.db = db
        self.storage = storage
        self.ffmpeg_bin = ffmpeg_bin or settings.ffmpeg_bin
        self.ffprobe_bin = ffprobe_bin or settings.ffprobe_bin
        self._r2: R2Storage | None = None

    @property
    def r2(self) -> R2Storage:
        if self._r2 is None:
            self._r2 = get_r2_storage()
        return self._r2

    # ---------- 主流程 ----------

    def run(self, video_id: uuid.UUID) -> Video:
        video = self.db.get(Video, video_id)
        if video is None:
            raise VideoNotFound(str(video_id))

        if R2Storage.is_uri(video.original_path):
            with tempfile.TemporaryDirectory(
                prefix="feed-transcode-"
            ) as tmp_dir:
                work_dir = Path(tmp_dir)
                source = work_dir / "source.mp4"
                try:
                    self.r2.download_to(
                        R2Storage.key_from_uri(video.original_path), source
                    )
                except Exception as exc:
                    video.status = "failed"
                    self.db.commit()
                    raise MediaProbeError(
                        f"R2 original download failed: {exc}"
                    ) from exc
                return self._process(video, source, work_dir, is_r2=True)

        source = self.storage.root / video.original_path
        if not source.is_file():
            video.status = "failed"
            self.db.commit()
            raise MediaProbeError(f"original file not found: {video.original_path}")

        return self._process(video, source, None, is_r2=False)

    def _process(
        self,
        video: Video,
        source: Path,
        work_dir: Path | None,
        is_r2: bool,
    ) -> Video:
        try:
            info = self.probe(source)
        except MediaProbeError:
            video.status = "failed"
            self.db.commit()
            raise

        # 元数据先回填，前端能立刻看到时长/分辨率，状态仍为 transcoding
        video.status = "transcoding"
        video.duration_ms = info.duration_ms
        video.width = info.width
        video.height = info.height
        self.db.commit()
        video_pk = video.id

        ready_paths: list[Path] = []
        for quality, target, bitrate in self._targets(info):
            rendition = self._prepare_rendition(video_pk, quality, bitrate)
            rendition_id = rendition.id
            try:
                if is_r2:
                    assert work_dir is not None
                    out_path = work_dir / f"{quality}.mp4"
                else:
                    out_path = self.storage.rendition_path(video_pk, quality)

                self._transcode(source, out_path, info, target, bitrate, rendition)

                out_info = self.probe(out_path)
                if is_r2:
                    key = f"transcoded/{video_pk}/{quality}.mp4"
                    self.r2.upload_file(
                        out_path, key, content_type="video/mp4"
                    )
                    file_path = self.r2.uri(key)
                else:
                    file_path = self.storage.relative_path(out_path)

                rendition.width = out_info.width
                rendition.height = out_info.height
                rendition.file_path = file_path
                rendition.file_size = out_path.stat().st_size
                rendition.progress = 100
                rendition.status = "ready"
                rendition.error = None
                rendition.completed_at = datetime.now(timezone.utc)
                self.db.commit()
                ready_paths.append(out_path)
            except Exception as exc:  # 单档失败不阻断其他档位
                self.db.rollback()
                failed = self.db.get(VideoRendition, rendition_id)
                failed.status = "failed"
                failed.error = str(exc)[:1000]
                self.db.commit()

        video = self.db.get(Video, video_pk)
        if ready_paths:
            video.status = "ready"
            # 用最高档成品抽封面，避免额外读取原始大文件
            try:
                if is_r2:
                    assert work_dir is not None
                    cover_path = work_dir / "cover.jpg"
                else:
                    cover_path = self.storage.cover_path(video_pk)

                cover = self._make_cover(
                    ready_paths[0], info.duration_ms, cover_path
                )
                if is_r2:
                    cover_key = f"covers/{video_pk}.jpg"
                    self.r2.upload_file(
                        cover, cover_key, content_type="image/jpeg"
                    )
                    video.cover_path = self.r2.uri(cover_key)
                else:
                    video.cover_path = self.storage.relative_path(cover)
            except Exception:
                video.cover_path = None
        else:
            video.status = "failed"
        self.db.commit()
        return video

    # ---------- ffprobe / ffmpeg ----------

    def probe(self, path: Path) -> MediaInfo:
        cmd = [
            self.ffprobe_bin,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
        except OSError as exc:
            raise MediaProbeError(f"ffprobe unavailable: {exc}") from exc

        if result.returncode != 0:
            raise MediaProbeError(result.stderr.strip()[-1000:] or "ffprobe failed")

        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise MediaProbeError("invalid ffprobe output") from exc

        stream = next(
            (s for s in data.get("streams", []) if s.get("codec_type") == "video"),
            None,
        )
        if stream is None:
            raise MediaProbeError("no video stream found")

        duration = float(
            data.get("format", {}).get("duration")
            or stream.get("duration")
            or 0
        )
        return MediaInfo(
            duration_ms=int(duration * 1000),
            width=int(stream["width"]),
            height=int(stream["height"]),
        )

    def _transcode(
        self,
        source: Path,
        dest: Path,
        info: MediaInfo,
        target: int,
        bitrate_kbps: int,
        rendition: VideoRendition,
    ) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f"{dest.stem}.tmp.mp4")

        # 短边对齐目标分辨率：横屏按高缩放，竖屏按宽缩放
        if info.width >= info.height:
            vf = f"scale=-2:{target}:flags=lanczos"
        else:
            vf = f"scale={target}:-2:flags=lanczos"

        cmd = [
            self.ffmpeg_bin,
            "-hide_banner",
            "-y",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-profile:v",
            "main",
            "-pix_fmt",
            "yuv420p",
            "-b:v",
            f"{bitrate_kbps}k",
            "-maxrate",
            f"{int(bitrate_kbps * 1.2)}k",
            "-bufsize",
            f"{bitrate_kbps * 2}k",
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-progress",
            "pipe:1",
            "-nostats",
            str(tmp),
        ]

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        tail: deque[str] = deque(maxlen=_TAIL_LINES)
        last_saved = 0
        try:
            assert process.stdout is not None
            for raw in process.stdout:
                line = raw.strip()
                tail.append(line)
                if line.startswith(("out_time_us=", "out_time_ms=")):
                    elapsed_us = _parse_int(line.split("=", 1)[1])
                    if info.duration_ms > 0 and elapsed_us is not None:
                        percent = min(
                            99, (elapsed_us // 1000) * 100 // info.duration_ms
                        )
                        # 每前进 5% 落一次库，避免高频写
                        if percent - last_saved >= 5:
                            rendition.progress = percent
                            self.db.commit()
                            last_saved = percent
            returncode = process.wait()
        except Exception:
            process.kill()
            process.wait()
            tmp.unlink(missing_ok=True)
            raise

        if returncode != 0:
            tmp.unlink(missing_ok=True)
            raise TranscodeError("\n".join(tail)[-1500:])
        tmp.replace(dest)

    def _make_cover(self, source: Path, duration_ms: int, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        # 极短视频从 0 秒抽帧
        seek = min(0.5, max(0.0, duration_ms / 2000))
        cmd = [
            self.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{seek:.3f}",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-vf",
            "scale=480:-2",
            "-q:v",
            "3",
            str(dest),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 or not dest.exists():
            raise TranscodeError(result.stderr.strip()[-1000:] or "cover failed")
        return dest

    # ---------- 内部工具 ----------

    @staticmethod
    def _targets(info: MediaInfo) -> tuple[tuple[str, int, int], ...]:
        short_side = min(info.width, info.height)
        targets = tuple(item for item in LADDER if item[1] <= short_side)
        if targets:
            return targets
        # 源视频比最低档还小：保留原短边，避免上采样
        return ((f"{short_side}p", short_side, 600),)

    def _prepare_rendition(
        self, video_id: uuid.UUID, quality: str, bitrate_kbps: int
    ) -> VideoRendition:
        rendition = self.db.scalar(
            select(VideoRendition).where(
                VideoRendition.video_id == video_id,
                VideoRendition.quality == quality,
            )
        )
        if rendition is None:
            rendition = VideoRendition(
                video_id=video_id,
                quality=quality,
                width=0,
                height=0,
                bitrate_kbps=bitrate_kbps,
                status="processing",
                progress=0,
            )
            self.db.add(rendition)
        else:
            # 重试：重置状态与产物信息
            rendition.bitrate_kbps = bitrate_kbps
            rendition.width = 0
            rendition.height = 0
            rendition.file_path = None
            rendition.file_size = None
            rendition.status = "processing"
            rendition.progress = 0
            rendition.error = None
            rendition.completed_at = None
        self.db.commit()
        self.db.refresh(rendition)
        return rendition


def _parse_int(value: str) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
