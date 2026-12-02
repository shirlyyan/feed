"""Cloudflare R2（S3 兼容）对象存储封装。

只在 FEED_FILE_STORAGE=r2 或处理历史 r2 会话时使用；
本地模式仍然走 app.services.storage.Storage。
"""

import hashlib
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import settings

R2_URI_PREFIX = "r2://"
R2_CACHE_CONTROL = "public, max-age=31536000, immutable"


class R2NotConfigured(Exception):
    """R2 参数缺失。"""


class R2OperationError(Exception):
    """R2 请求失败。"""


class R2Storage:
    def __init__(self) -> None:
        required = {
            "FEED_R2_ACCOUNT_ID": settings.r2_account_id,
            "FEED_R2_ACCESS_KEY_ID": settings.r2_access_key_id,
            "FEED_R2_SECRET_ACCESS_KEY": settings.r2_secret_access_key,
            "FEED_R2_BUCKET_NAME": settings.r2_bucket_name,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise R2NotConfigured(f"missing R2 settings: {', '.join(missing)}")

        self.bucket = settings.r2_bucket_name
        self.client = boto3.client(
            "s3",
            endpoint_url=(
                f"https://{settings.r2_account_id}.r2.cloudflarestorage.com"
            ),
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name="auto",
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=10,
                read_timeout=60,
            ),
        )

    # ---------- URI 工具 ----------

    def uri(self, key: str) -> str:
        return f"{R2_URI_PREFIX}{self.bucket}/{key}"

    @staticmethod
    def is_uri(value: str | None) -> bool:
        return bool(value and value.startswith(R2_URI_PREFIX))

    @staticmethod
    def key_from_uri(uri: str) -> str:
        return uri[len(R2_URI_PREFIX) :].split("/", 1)[1]

    # ---------- Multipart 上传 ----------

    def create_multipart(self, key: str, content_type: str = "video/mp4") -> str:
        try:
            result = self.client.create_multipart_upload(
                Bucket=self.bucket,
                Key=key,
                ContentType=content_type,
                CacheControl=R2_CACHE_CONTROL,
            )
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc
        return result["UploadId"]

    def presign_upload_part(
        self, key: str, upload_id: str, part_number: int
    ) -> str:
        return self.client.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "UploadId": upload_id,
                "PartNumber": part_number,
            },
            ExpiresIn=settings.r2_presign_expiry_seconds,
            HttpMethod="PUT",
        )

    def list_parts(self, key: str, upload_id: str) -> list[dict]:
        parts: list[dict] = []
        marker = 0
        try:
            while True:
                result = self.client.list_parts(
                    Bucket=self.bucket,
                    Key=key,
                    UploadId=upload_id,
                    PartNumberMarker=marker,
                )
                for part in result.get("Parts", []):
                    parts.append(
                        {
                            "part_number": part["PartNumber"],
                            "etag": part["ETag"],
                            "size": part["Size"],
                        }
                    )
                if not result.get("IsTruncated"):
                    break
                marker = result["NextPartNumberMarker"]
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc
        return parts

    def complete_multipart(
        self, key: str, upload_id: str, parts: list[dict]
    ) -> None:
        ordered = sorted(parts, key=lambda item: item["part_number"])
        try:
            self.client.complete_multipart_upload(
                Bucket=self.bucket,
                Key=key,
                UploadId=upload_id,
                MultipartUpload={
                    "Parts": [
                        {
                            "ETag": item["etag"],
                            "PartNumber": item["part_number"],
                        }
                        for item in ordered
                    ]
                },
            )
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc

    def abort_multipart(self, key: str, upload_id: str) -> None:
        try:
            self.client.abort_multipart_upload(
                Bucket=self.bucket, Key=key, UploadId=upload_id
            )
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc

    # ---------- 对象读写 ----------

    def head(self, key: str) -> dict:
        try:
            return self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc

    def stream_sha256(self, key: str) -> str:
        digest = hashlib.sha256()
        try:
            body = self.client.get_object(Bucket=self.bucket, Key=key)["Body"]
            while chunk := body.read(1024 * 1024):
                digest.update(chunk)
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc
        return digest.hexdigest()

    def download_to(self, key: str, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.client.download_file(self.bucket, key, str(dest))
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc

    def upload_file(
        self,
        local_path: Path,
        key: str,
        content_type: str | None = None,
    ) -> None:
        extra = {"CacheControl": R2_CACHE_CONTROL}
        if content_type:
            extra["ContentType"] = content_type
        try:
            self.client.upload_file(
                str(local_path),
                self.bucket,
                key,
                ExtraArgs=extra,
            )
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc

    def put_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        cache_control: str | None = None,
    ) -> None:
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                CacheControl=cache_control or R2_CACHE_CONTROL,
            )
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc

    def presign_get(self, key: str, expires_in: int | None = None) -> str:
        if settings.r2_public_dev_domain:
            return f"{settings.r2_public_dev_domain.rstrip('/')}/{key}"
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_in or settings.r2_presign_expiry_seconds,
        )

    def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc

    def delete_prefix(self, prefix: str) -> None:
        try:
            paginator = self.client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                keys = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
                if keys:
                    self.client.delete_objects(
                        Bucket=self.bucket,
                        Delete={"Objects": keys, "Quiet": True},
                    )
        except ClientError as exc:
            raise R2OperationError(str(exc)) from exc


_default_storage: R2Storage | None = None


def get_r2_storage() -> R2Storage:
    global _default_storage
    if _default_storage is None:
        _default_storage = R2Storage()
    return _default_storage


def reset_r2_storage() -> None:
    """测试用：清掉单例。"""
    global _default_storage
    _default_storage = None
