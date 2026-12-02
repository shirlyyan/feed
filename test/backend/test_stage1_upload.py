"""阶段 1 验收：分片上传、秒传、续传、合并校验。"""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from app.models import UploadPart, UploadSession, Video

CHUNK_SIZE = 1024  # 与 conftest 中 FEED_UPLOAD_CHUNK_SIZE 保持一致


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check(client, data: bytes, file_name: str = "sample.mp4", file_hash: str | None = None):
    return client.post(
        "/api/uploads/check",
        json={
            "file_hash": file_hash or sha256(data),
            "file_name": file_name,
            "file_size": len(data),
        },
    )


def part_slice(data: bytes, part_number: int) -> bytes:
    start = (part_number - 1) * CHUNK_SIZE
    return data[start : start + CHUNK_SIZE]


def upload_part(client, upload_id: str, data: bytes, part_number: int):
    return client.post(
        f"/api/uploads/{upload_id}/parts/{part_number}",
        files={
            "file": (
                f"part{part_number}",
                part_slice(data, part_number),
                "application/octet-stream",
            )
        },
    )


def upload_all_parts(client, upload_id: str, data: bytes, total_chunks: int) -> None:
    for part_number in range(1, total_chunks + 1):
        response = upload_part(client, upload_id, data, part_number)
        assert response.status_code == 201, response.text


def create_upload(
    client,
    data: bytes,
    file_name: str = "sample.mp4",
    file_hash: str | None = None,
):
    response = check(client, data, file_name, file_hash)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["mode"] == "new", payload
    return payload


def test_new_upload_merges_and_persists(api):
    data = bytes(range(256)) * 10  # 2560 字节 -> 3 片

    payload = create_upload(api.client, data)
    assert payload["chunk_size"] == CHUNK_SIZE
    assert payload["total_chunks"] == 3

    upload_all_parts(api.client, payload["upload_id"], data, 3)

    response = api.client.post(f"/api/uploads/{payload['upload_id']}/complete")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "uploaded"

    with api.session_factory() as db:
        video = db.get(Video, uuid.UUID(body["video_id"]))
        assert video is not None
        assert video.file_hash == sha256(data)
        assert video.original_size == len(data)
        assert video.title == "sample"
        stored = api.storage.root / video.original_path
        assert stored.read_bytes() == data

    # 合并成功后分片临时目录被清理
    assert not (api.storage.uploads_dir / payload["upload_id"]).exists()


def test_instant_upload_reuses_existing_video(api):
    data = b"instant-upload-content" * 100
    payload = create_upload(api.client, data)
    upload_all_parts(api.client, payload["upload_id"], data, payload["total_chunks"])
    first = api.client.post(f"/api/uploads/{payload['upload_id']}/complete").json()

    second = check(api.client, data)
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["mode"] == "instant"
    assert body["video_id"] == first["video_id"]

    with api.session_factory() as db:
        assert db.query(Video).count() == 1


def test_resume_returns_uploaded_parts(api):
    data = b"resume-me" * 300
    payload = create_upload(api.client, data)

    assert upload_part(api.client, payload["upload_id"], data, 1).status_code == 201

    resumed = check(api.client, data)
    assert resumed.status_code == 200, resumed.text
    body = resumed.json()
    assert body["mode"] == "resume"
    assert body["upload_id"] == payload["upload_id"]
    assert body["uploaded_parts"] == [1]

    for part_number in range(2, payload["total_chunks"] + 1):
        assert (
            upload_part(api.client, payload["upload_id"], data, part_number).status_code
            == 201
        )

    done = api.client.post(f"/api/uploads/{payload['upload_id']}/complete")
    assert done.status_code == 200, done.text


def test_hash_mismatch_rejects_upload(api):
    data = b"hash-mismatch" * 200
    payload = create_upload(api.client, data, file_hash="0" * 64)
    upload_all_parts(api.client, payload["upload_id"], data, payload["total_chunks"])

    response = api.client.post(f"/api/uploads/{payload['upload_id']}/complete")
    assert response.status_code == 400
    assert "hash mismatch" in response.json()["detail"]

    with api.session_factory() as db:
        session = db.get(UploadSession, uuid.UUID(payload["upload_id"]))
        assert session.status == "failed"
        assert db.query(Video).count() == 0

    assert not (api.storage.uploads_dir / payload["upload_id"]).exists()


def test_duplicate_part_is_idempotent(api):
    data = b"duplicate-part" * 200
    payload = create_upload(api.client, data)

    for _ in range(2):
        assert (
            upload_part(api.client, payload["upload_id"], data, 1).status_code == 201
        )

    status = api.client.get(f"/api/uploads/{payload['upload_id']}")
    assert status.status_code == 200
    assert status.json()["uploaded_parts"] == [1]

    with api.session_factory() as db:
        count = (
            db.query(UploadPart)
            .filter(UploadPart.upload_id == uuid.UUID(payload["upload_id"]))
            .count()
        )
        assert count == 1

    for part_number in range(2, payload["total_chunks"] + 1):
        assert (
            upload_part(api.client, payload["upload_id"], data, part_number).status_code
            == 201
        )
    assert (
        api.client.post(f"/api/uploads/{payload['upload_id']}/complete").status_code
        == 200
    )


def test_invalid_part_size_and_number(api):
    data = b"invalid-parts" * 200
    payload = create_upload(api.client, data)
    upload_id = payload["upload_id"]

    # 第 1 片只传 10 字节，应被拒绝且不落库
    response = api.client.post(
        f"/api/uploads/{upload_id}/parts/1",
        files={"file": ("part1", b"0123456789", "application/octet-stream")},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["expected"] == CHUNK_SIZE

    # 超出总片数
    response = upload_part(api.client, upload_id, data, payload["total_chunks"] + 1)
    assert response.status_code == 400
    assert response.json()["detail"]["message"] == "invalid part number"

    # 被拒绝的分片不影响后续正常上传
    upload_all_parts(api.client, upload_id, data, payload["total_chunks"])
    assert api.client.post(f"/api/uploads/{upload_id}/complete").status_code == 200


def test_abort_upload_frees_session(api):
    data = b"abort-upload" * 200
    payload = create_upload(api.client, data)
    upload_id = payload["upload_id"]

    assert upload_part(api.client, upload_id, data, 1).status_code == 201
    assert api.client.delete(f"/api/uploads/{upload_id}").status_code == 204

    # 会话已中止，不能再传分片
    assert upload_part(api.client, upload_id, data, 2).status_code == 409
    assert not (api.storage.uploads_dir / upload_id).exists()


def test_expired_session_starts_new_upload(api):
    data = b"expired-session" * 200
    payload = create_upload(api.client, data)

    with api.session_factory() as db:
        session = db.get(UploadSession, uuid.UUID(payload["upload_id"]))
        session.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()

    response = check(api.client, data)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "new"
    assert body["upload_id"] != payload["upload_id"]

    with api.session_factory() as db:
        old = db.get(UploadSession, uuid.UUID(payload["upload_id"]))
        assert old.status == "expired"
