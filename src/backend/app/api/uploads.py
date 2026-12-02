"""上传相关 HTTP 路由。业务异常在这里翻译成 HTTP 状态码。"""

import uuid
from collections.abc import Callable
from typing import Any

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_storage
from app.schemas.upload import (
    CompleteResponse,
    CompleteUploadRequest,
    PartResponse,
    PresignPartResponse,
    UploadCheckRequest,
    UploadCheckResponse,
    UploadStatusResponse,
)
from app.services.r2_storage import R2NotConfigured, R2OperationError
from app.services.storage import Storage
from app.services.upload_service import (
    HashMismatch,
    IncompleteUpload,
    InvalidPart,
    PartSizeMismatch,
    PresignedUploadRequired,
    UploadNotFound,
    UploadNotActive,
    UploadService,
)

router = APIRouter(prefix="/api/uploads", tags=["uploads"])


def get_service(
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
) -> UploadService:
    return UploadService(db, storage)


def _call(fn: Callable[..., Any], *args: Any) -> Any:
    """把领域异常统一映射为 HTTP 错误。"""
    try:
        return fn(*args)
    except UploadNotFound as exc:
        raise HTTPException(status_code=404, detail="upload session not found") from exc
    except UploadNotActive as exc:
        raise HTTPException(
            status_code=409, detail="upload session is not active"
        ) from exc
    except InvalidPart as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "invalid part number",
                "part_number": exc.part_number,
                "total_chunks": exc.total_chunks,
            },
        ) from exc
    except PartSizeMismatch as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "part size mismatch",
                "expected": exc.expected,
                "actual": exc.actual,
            },
        ) from exc
    except IncompleteUpload as exc:
        raise HTTPException(
            status_code=400,
            detail={"message": "upload is incomplete", "missing_parts": exc.missing},
        ) from exc
    except HashMismatch as exc:
        raise HTTPException(
            status_code=400,
            detail="file hash mismatch, upload rejected",
        ) from exc
    except PresignedUploadRequired as exc:
        raise HTTPException(
            status_code=409,
            detail="this upload session requires a presigned upload URL",
        ) from exc
    except R2NotConfigured as exc:
        raise HTTPException(
            status_code=503,
            detail=f"R2 storage is not configured: {exc}",
        ) from exc
    except R2OperationError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"R2 storage operation failed: {exc}",
        ) from exc


@router.post("/check", response_model=UploadCheckResponse)
def check_upload(
    payload: UploadCheckRequest,
    service: UploadService = Depends(get_service),
) -> dict:
    """上传前检查：instant（秒传）/ resume（续传）/ new（新会话）。"""
    return _call(service.check, payload.file_hash, payload.file_name, payload.file_size)


@router.post(
    "/{upload_id}/parts/{part_number}",
    response_model=PartResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_part(
    upload_id: uuid.UUID,
    part_number: int,
    file: UploadFile = File(...),
    service: UploadService = Depends(get_service),
) -> PartResponse:
    data = await file.read()
    part = _call(service.save_part, upload_id, part_number, data)
    return PartResponse(
        upload_id=part.upload_id,
        part_number=part.part_number,
        size=part.size,
    )


@router.post(
    "/{upload_id}/parts/{part_number}/presign",
    response_model=PresignPartResponse,
)
def presign_part(
    upload_id: uuid.UUID,
    part_number: int,
    service: UploadService = Depends(get_service),
) -> PresignPartResponse:
    """R2 模式：返回单个分片的预签名 PUT URL。"""
    url = _call(service.presign_part, upload_id, part_number)
    return PresignPartResponse(part_number=part_number, url=url)


@router.post("/{upload_id}/complete", response_model=CompleteResponse)
def complete_upload(
    upload_id: uuid.UUID,
    payload: CompleteUploadRequest | None = Body(default=None),
    service: UploadService = Depends(get_service),
) -> CompleteResponse:
    """校验分片齐全与整体哈希，通过后落盘/完成 R2 Multipart。"""
    parts = (
        [item.model_dump() for item in payload.parts]
        if payload and payload.parts
        else None
    )
    video = _call(service.complete, upload_id, parts)
    return CompleteResponse(video_id=video.id, status=video.status)


@router.get("/{upload_id}", response_model=UploadStatusResponse)
def get_upload_status(
    upload_id: uuid.UUID,
    service: UploadService = Depends(get_service),
) -> UploadStatusResponse:
    session, uploaded_parts = _call(service.get_status, upload_id)
    return UploadStatusResponse(
        upload_id=session.id,
        status=session.status,
        chunk_size=session.chunk_size,
        total_chunks=session.total_chunks,
        uploaded_parts=uploaded_parts,
        storage="r2" if session.r2_upload_id else "local",
    )


@router.delete("/{upload_id}", status_code=status.HTTP_204_NO_CONTENT)
def abort_upload(
    upload_id: uuid.UUID,
    service: UploadService = Depends(get_service),
) -> None:
    _call(service.abort, upload_id)
