"""本地目录模拟对象存储。

路径约定（全部位于 storage_root 下）：
    uploads/{upload_id}/{part_number}.part   临时分片
    uploads/{upload_id}/merged.tmp           合并中的临时文件
    originals/{video_id}/original.mp4        校验通过后的原始视频
"""

import hashlib
import shutil
import uuid
from pathlib import Path

_COPY_BUFFER = 1024 * 1024  # 合并时每次读写 1 MB，避免大文件占满内存


class Storage:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.uploads_dir = self.root / "uploads"
        self.originals_dir = self.root / "originals"
        self.transcoded_dir = self.root / "transcoded"
        self.covers_dir = self.root / "covers"

    # ---------- 分片 ----------

    def upload_dir(self, upload_id: uuid.UUID) -> Path:
        return self.uploads_dir / str(upload_id)

    def part_path(self, upload_id: uuid.UUID, part_number: int) -> Path:
        return self.upload_dir(upload_id) / f"{part_number:06d}.part"

    def save_part(self, upload_id: uuid.UUID, part_number: int, data: bytes) -> Path:
        """先写临时文件再原子改名，避免半截分片被当成完整分片。"""
        path = self.part_path(upload_id, part_number)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        return path

    def merged_tmp_path(self, upload_id: uuid.UUID) -> Path:
        return self.upload_dir(upload_id) / "merged.tmp"

    def merge_parts(self, upload_id: uuid.UUID, total_chunks: int) -> str:
        """按片号顺序拼装，边拼边算 SHA-256，返回十六进制摘要。"""
        tmp = self.merged_tmp_path(upload_id)
        digest = hashlib.sha256()
        with tmp.open("wb") as out:
            for part_number in range(1, total_chunks + 1):
                part = self.part_path(upload_id, part_number)
                if not part.exists():
                    raise FileNotFoundError(f"missing part {part_number}")
                with part.open("rb") as src:
                    while chunk := src.read(_COPY_BUFFER):
                        digest.update(chunk)
                        out.write(chunk)
        return digest.hexdigest()

    def promote_original(self, upload_id: uuid.UUID, video_id: uuid.UUID) -> Path:
        """校验通过后，把 merged.tmp 原子移动到最终位置。"""
        final = self.originals_dir / str(video_id) / "original.mp4"
        final.parent.mkdir(parents=True, exist_ok=True)
        self.merged_tmp_path(upload_id).replace(final)
        return final

    def cleanup_upload(self, upload_id: uuid.UUID) -> None:
        """删除会话目录（分片 + 临时合并文件）。失败不影响主流程。"""
        shutil.rmtree(self.upload_dir(upload_id), ignore_errors=True)

    def delete_original(self, video_id: uuid.UUID) -> None:
        shutil.rmtree(self.originals_dir / str(video_id), ignore_errors=True)

    # ---------- 转码产物 ----------

    def rendition_path(self, video_id: uuid.UUID, quality: str) -> Path:
        return self.transcoded_dir / str(video_id) / f"{quality}.mp4"

    def cover_path(self, video_id: uuid.UUID) -> Path:
        return self.covers_dir / f"{video_id}.jpg"

    # ---------- 路径转换 ----------

    def relative_path(self, path: Path) -> str:
        """数据库里存相对路径，迁移存储根目录时不用改数据。"""
        return path.resolve().relative_to(self.root).as_posix()
