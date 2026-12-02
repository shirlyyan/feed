"""上传相关请求/响应模型。"""

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class UploadCheckRequest(BaseModel):
    file_hash: str = Field(
        ...,
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-fA-F]{64}$",
        description="整个文件的 SHA-256 十六进制摘要",
    )
    file_name: str = Field(..., min_length=1, max_length=512)
    file_size: int = Field(..., gt=0)

    @field_validator("file_hash")
    @classmethod
    def normalize_hash(cls, value: str) -> str:
        return value.lower()


class UploadCheckResponse(BaseModel):
    mode: Literal["instant", "resume", "new"]
    video_id: uuid.UUID | None = None
    upload_id: uuid.UUID | None = None
    chunk_size: int | None = None
    total_chunks: int | None = None
    uploaded_parts: list[int] = Field(default_factory=list)
    storage: Literal["local", "r2"] | None = None


class PartETag(BaseModel):
    part_number: int = Field(..., ge=1)
    etag: str = Field(..., min_length=1)


class CompleteUploadRequest(BaseModel):
    # R2 直传时由客户端回传每个分片的 ETag
    parts: list[PartETag] | None = None


class PresignPartResponse(BaseModel):
    part_number: int
    url: str


class PartResponse(BaseModel):
    upload_id: uuid.UUID
    part_number: int
    size: int


class CompleteResponse(BaseModel):
    video_id: uuid.UUID
    status: str


class UploadStatusResponse(BaseModel):
    upload_id: uuid.UUID
    status: str
    chunk_size: int
    total_chunks: int
    uploaded_parts: list[int]
    storage: Literal["local", "r2"] = "local"
