from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol


class TrainingMediaStorageError(RuntimeError):
    pass


class TrainingMediaStorageConfigurationError(TrainingMediaStorageError):
    pass


class TrainingMediaStorage(Protocol):
    provider: str
    bucket: str

    def upload_file(self, object_path: str, file_path: Path, content_type: str) -> None: ...
    def delete_object(self, object_path: str) -> None: ...
    def create_signed_url(self, object_path: str, expires_in: int = 3600) -> str: ...


def training_media_signed_url_ttl() -> int:
    try:
        configured = int(os.getenv("R2_SIGNED_URL_TTL_SECONDS", "3600"))
    except ValueError:
        configured = 3600
    return max(60, min(configured, 3600))


class SupabaseTrainingMediaStorage:
    provider = "supabase"

    def __init__(self, client, bucket: str = "training-media"):
        if client is None:
            raise TrainingMediaStorageConfigurationError("Supabase media storage requires a user-scoped client.")
        self.client = client
        self.bucket = bucket

    def upload_file(self, object_path: str, file_path: Path, content_type: str) -> None:
        self.client.upload_storage_file(self.bucket, object_path, file_path, content_type)

    def delete_object(self, object_path: str) -> None:
        self.client.delete_storage_object(self.bucket, object_path)

    def create_signed_url(self, object_path: str, expires_in: int = 3600) -> str:
        return self.client.create_storage_signed_url(self.bucket, object_path, expires_in)


class R2TrainingMediaStorage:
    provider = "r2"

    def __init__(
        self,
        *,
        account_id: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        bucket: str | None = None,
    ):
        self.account_id = (account_id or os.getenv("R2_ACCOUNT_ID") or "").strip()
        self.access_key_id = (access_key_id or os.getenv("R2_ACCESS_KEY_ID") or "").strip()
        self.secret_access_key = (secret_access_key or os.getenv("R2_SECRET_ACCESS_KEY") or "").strip()
        self.bucket = (bucket or os.getenv("R2_BUCKET_NAME") or "akademx10-training-media").strip()
        if not all((self.account_id, self.access_key_id, self.secret_access_key, self.bucket)):
            raise TrainingMediaStorageConfigurationError("R2 media storage configuration is incomplete.")
        try:
            import boto3
            from boto3.s3.transfer import TransferConfig
            from botocore.config import Config
        except ImportError as error:
            raise TrainingMediaStorageConfigurationError("R2 media storage requires the boto3 dependency.") from error
        self._transfer_config = TransferConfig(
            multipart_threshold=8 * 1024 * 1024,
            multipart_chunksize=8 * 1024 * 1024,
            max_concurrency=4,
            use_threads=True,
        )
        self._client = boto3.client(
            "s3",
            endpoint_url=f"https://{self.account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=self.access_key_id,
            aws_secret_access_key=self.secret_access_key,
            region_name="auto",
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 8, "mode": "adaptive"},
                max_pool_connections=8,
            ),
        )

    def upload_file(self, object_path: str, file_path: Path, content_type: str) -> None:
        try:
            self._client.upload_file(
                str(file_path),
                self.bucket,
                object_path,
                ExtraArgs={"ContentType": content_type, "CacheControl": "private, max-age=3600"},
                Config=self._transfer_config,
            )
        except Exception as error:
            raise TrainingMediaStorageError("R2 media upload failed.") from error

    def delete_object(self, object_path: str) -> None:
        try:
            self._client.delete_object(Bucket=self.bucket, Key=object_path)
        except Exception as error:
            raise TrainingMediaStorageError("R2 media deletion failed.") from error

    def create_signed_url(self, object_path: str, expires_in: int = 3600) -> str:
        ttl = max(60, min(int(expires_in), 3600))
        try:
            return str(self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": object_path},
                ExpiresIn=ttl,
            ))
        except Exception as error:
            raise TrainingMediaStorageError("R2 signed media URL creation failed.") from error


def training_media_storage(
    *,
    provider: str | None = None,
    supabase_client=None,
    bucket: str | None = None,
) -> TrainingMediaStorage:
    selected = (provider or os.getenv("TRAINING_MEDIA_PROVIDER") or "supabase").strip().lower()
    if selected in {"storage", "supabase"}:
        return SupabaseTrainingMediaStorage(supabase_client, bucket or "training-media")
    if selected == "r2":
        return R2TrainingMediaStorage(bucket=bucket)
    raise TrainingMediaStorageConfigurationError("TRAINING_MEDIA_PROVIDER must be supabase or r2.")
