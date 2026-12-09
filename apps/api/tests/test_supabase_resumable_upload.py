import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from app.db import supabase_rest


class FakeResponse:
    def __init__(self, status, headers):
        self.status = status
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


class SupabaseResumableUploadTests(unittest.TestCase):
    def test_direct_storage_hostname_is_used_for_resumable_uploads(self):
        with patch.object(supabase_rest, "_base_url", return_value="https://project-ref.supabase.co"):
            self.assertEqual(
                "https://project-ref.storage.supabase.co/storage/v1/upload/resumable",
                supabase_rest._resumable_storage_url(),
            )

    def test_disconnect_after_accepted_chunk_resumes_from_remote_offset(self):
        size = supabase_rest.TUS_CHUNK_BYTES + 13
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temporary:
            media = Path(temporary) / "video.mp4"
            media.write_bytes(b"a" * size)
            client = object.__new__(supabase_rest.SupabaseUserClient)
            client.headers = {"apikey": "public-key", "Authorization": "Bearer jwt"}
            calls = []
            first_patch = True

            def request(method, url, headers, payload=None, timeout=120):
                nonlocal first_patch
                calls.append((method, headers.get("Upload-Offset"), len(payload or b"")))
                if method == "POST":
                    return FakeResponse(201, {"Location": "https://upload.test/id"})
                if method == "PATCH" and first_patch:
                    first_patch = False
                    raise urllib.error.URLError("connection reset after acceptance")
                if method == "HEAD":
                    return FakeResponse(200, {"Upload-Offset": str(supabase_rest.TUS_CHUNK_BYTES)})
                return FakeResponse(204, {"Upload-Offset": str(size)})

            with patch.object(supabase_rest, "_tus_request", side_effect=request), patch.object(
                supabase_rest, "_resumable_storage_url", return_value="https://storage.test/resumable"
            ), patch.object(supabase_rest.time, "sleep"):
                client.upload_storage_file("training-media", "import/video.mp4", media, "video/mp4")

            patch_calls = [call for call in calls if call[0] == "PATCH"]
            self.assertEqual(2, len(patch_calls))
            self.assertEqual(("PATCH", "0", supabase_rest.TUS_CHUNK_BYTES), patch_calls[0])
            self.assertEqual(("PATCH", str(supabase_rest.TUS_CHUNK_BYTES), 13), patch_calls[1])
            self.assertIn(("HEAD", None, 0), calls)


if __name__ == "__main__":
    unittest.main()
