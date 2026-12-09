import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.services.training_media_storage import (
    R2TrainingMediaStorage,
    SupabaseTrainingMediaStorage,
    TrainingMediaStorageConfigurationError,
    TrainingMediaStorageError,
    training_media_signed_url_ttl,
    training_media_storage,
)


class TrainingMediaStorageTests(unittest.TestCase):
    def _r2(self, client: MagicMock) -> R2TrainingMediaStorage:
        with patch("boto3.client", return_value=client) as client_factory:
            storage = R2TrainingMediaStorage(
                account_id="account",
                access_key_id="access",
                secret_access_key="secret",
                bucket="private-media",
            )
        self.assertEqual("https://account.r2.cloudflarestorage.com", client_factory.call_args.kwargs["endpoint_url"])
        self.assertEqual("auto", client_factory.call_args.kwargs["region_name"])
        return storage

    def test_r2_upload_uses_private_metadata_and_multipart_transfer(self):
        client = MagicMock()
        storage = self._r2(client)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "video.mp4"
            source.write_bytes(b"media")
            storage.upload_file("import/video.mp4", source, "video/mp4")

        args, kwargs = client.upload_file.call_args
        self.assertEqual((str(source), "private-media", "import/video.mp4"), args)
        self.assertEqual("video/mp4", kwargs["ExtraArgs"]["ContentType"])
        self.assertEqual("private, max-age=3600", kwargs["ExtraArgs"]["CacheControl"])
        self.assertIsNotNone(kwargs["Config"])

    def test_r2_signed_url_is_short_lived_and_scoped_to_object(self):
        client = MagicMock()
        client.generate_presigned_url.return_value = "https://signed.test/video"
        storage = self._r2(client)

        result = storage.create_signed_url("import/video.mp4", 7200)

        self.assertEqual("https://signed.test/video", result)
        client.generate_presigned_url.assert_called_once_with(
            "get_object",
            Params={"Bucket": "private-media", "Key": "import/video.mp4"},
            ExpiresIn=3600,
        )

    def test_r2_delete_and_provider_errors_are_sanitized(self):
        client = MagicMock()
        storage = self._r2(client)
        storage.delete_object("import/video.mp4")
        client.delete_object.assert_called_once_with(Bucket="private-media", Key="import/video.mp4")

        client.upload_file.side_effect = RuntimeError("secret provider payload")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "video.mp4"
            source.write_bytes(b"media")
            with self.assertRaisesRegex(TrainingMediaStorageError, "R2 media upload failed") as raised:
                storage.upload_file("import/video.mp4", source, "video/mp4")
        self.assertNotIn("secret provider payload", str(raised.exception))

    def test_r2_configuration_requires_server_credentials(self):
        keys = ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME"]
        with patch.dict(os.environ, {key: "" for key in keys}, clear=False):
            with self.assertRaisesRegex(TrainingMediaStorageConfigurationError, "configuration is incomplete"):
                R2TrainingMediaStorage()

    def test_factory_keeps_supabase_as_backward_compatible_default(self):
        client = MagicMock()
        with patch.dict(os.environ, {"TRAINING_MEDIA_PROVIDER": "supabase"}, clear=False):
            storage = training_media_storage(supabase_client=client)
        self.assertIsInstance(storage, SupabaseTrainingMediaStorage)
        self.assertEqual("training-media", storage.bucket)

    def test_signed_url_ttl_is_bounded_and_invalid_values_are_safe(self):
        with patch.dict(os.environ, {"R2_SIGNED_URL_TTL_SECONDS": "15"}, clear=False):
            self.assertEqual(60, training_media_signed_url_ttl())
        with patch.dict(os.environ, {"R2_SIGNED_URL_TTL_SECONDS": "7200"}, clear=False):
            self.assertEqual(3600, training_media_signed_url_ttl())
        with patch.dict(os.environ, {"R2_SIGNED_URL_TTL_SECONDS": "invalid"}, clear=False):
            self.assertEqual(3600, training_media_signed_url_ttl())


if __name__ == "__main__":
    unittest.main()
