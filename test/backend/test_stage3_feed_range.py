"""阶段 3 验收：Feed 游标分页、HTTP Range、播放计数。"""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from app.models import Video, VideoRendition

BASE_TIME = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
CONTENT = bytes(range(256)) * 20  # 5120 字节，便于校验分段


def create_video(
    api,
    index: int,
    status: str = "ready",
    with_rendition: bool = True,
) -> uuid.UUID:
    video_id = uuid.uuid4()
    created_at = BASE_TIME + timedelta(minutes=index)
    cover_rel = f"covers/{video_id}.jpg"
    cover = api.storage.root / cover_rel
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"\xff\xd8\xff\xe0fake-jpeg")

    with api.session_factory() as db:
        db.add(
            Video(
                id=video_id,
                title=f"video-{index}",
                file_hash=hashlib.sha256(f"{index}-{video_id}".encode()).hexdigest(),
                original_path=f"originals/{video_id}/original.mp4",
                original_size=len(CONTENT),
                status=status,
                duration_ms=2000,
                width=1280,
                height=720,
                cover_path=cover_rel,
                play_count=0,
                created_at=created_at,
            )
        )
        db.flush()  # 先落 videos，满足 renditions 的外键
        if with_rendition:
            rel = f"transcoded/{video_id}/720p.mp4"
            path = api.storage.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(CONTENT)
            db.add(
                VideoRendition(
                    video_id=video_id,
                    quality="720p",
                    width=1280,
                    height=720,
                    bitrate_kbps=2500,
                    file_path=rel,
                    file_size=len(CONTENT),
                    status="ready",
                    progress=100,
                    completed_at=created_at,
                )
            )
        db.commit()
    return video_id


def test_feed_cursor_pagination_excludes_unplayable(api):
    oldest = create_video(api, 1)
    middle = create_video(api, 2)
    newest = create_video(api, 3)
    create_video(api, 4, status="uploaded")  # 未转码，不进 Feed
    create_video(api, 5, with_rendition=False)  # ready 但没有成品，也不进 Feed

    first = api.client.get("/api/feed", params={"limit": 2})
    assert first.status_code == 200, first.text
    body = first.json()
    assert [item["id"] for item in body["items"]] == [str(newest), str(middle)]
    assert body["next_cursor"] is not None

    top = body["items"][0]
    assert top["cover_url"] == f"/media/covers/{newest}.jpg"
    assert top["renditions"][0]["url"] == f"/media/videos/{newest}/720p.mp4"

    second = api.client.get(
        "/api/feed",
        params={"limit": 2, "cursor": body["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert [item["id"] for item in second_body["items"]] == [str(oldest)]
    assert second_body["next_cursor"] is None


def test_feed_rejects_invalid_cursor(api):
    response = api.client.get("/api/feed", params={"cursor": "not-a-valid-cursor"})
    assert response.status_code == 400


def test_range_requests(api):
    video_id = create_video(api, 1)
    url = f"/media/videos/{video_id}/720p.mp4"

    full = api.client.get(url)
    assert full.status_code == 200
    assert full.content == CONTENT
    assert full.headers["accept-ranges"] == "bytes"
    assert full.headers["content-length"] == str(len(CONTENT))

    head = api.client.get(url, headers={"Range": "bytes=0-999"})
    assert head.status_code == 206
    assert head.content == CONTENT[:1000]
    assert head.headers["content-range"] == f"bytes 0-999/{len(CONTENT)}"
    assert head.headers["content-length"] == "1000"

    open_ended = api.client.get(url, headers={"Range": "bytes=4000-"})
    assert open_ended.status_code == 206
    assert open_ended.content == CONTENT[4000:]

    suffix = api.client.get(url, headers={"Range": "bytes=-500"})
    assert suffix.status_code == 206
    assert suffix.content == CONTENT[-500:]

    out_of_range = api.client.get(url, headers={"Range": "bytes=6000-7000"})
    assert out_of_range.status_code == 416
    assert out_of_range.headers["content-range"] == f"bytes */{len(CONTENT)}"

    multi = api.client.get(url, headers={"Range": "bytes=0-1,5-9"})
    assert multi.status_code == 416


def test_media_404_for_missing_quality_and_cover(api):
    video_id = create_video(api, 1)
    assert (
        api.client.get(f"/media/videos/{video_id}/360p.mp4").status_code == 404
    )
    assert (api.client.get(f"/media/covers/{uuid.uuid4()}.jpg")).status_code == 404


def test_cover_served_as_jpeg(api):
    video_id = create_video(api, 1)
    response = api.client.get(f"/media/covers/{video_id}.jpg")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/jpeg")
    assert response.content == b"\xff\xd8\xff\xe0fake-jpeg"


def test_play_count_increments_atomically(api):
    video_id = create_video(api, 1)

    first = api.client.post(f"/api/videos/{video_id}/play")
    assert first.status_code == 200
    assert first.json()["play_count"] == 1

    second = api.client.post(f"/api/videos/{video_id}/play")
    assert second.json()["play_count"] == 2

    feed = api.client.get("/api/feed")
    item = next(i for i in feed.json()["items"] if i["id"] == str(video_id))
    assert item["play_count"] == 2

    missing = api.client.post(f"/api/videos/{uuid.uuid4()}/play")
    assert missing.status_code == 404
