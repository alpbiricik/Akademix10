import json
import base64
import http.client
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


TUS_RESUMABLE_VERSION = "1.0.0"
TUS_CHUNK_BYTES = 6 * 1024 * 1024
TUS_RETRY_DELAYS_SECONDS = (0, 1, 3, 5, 10, 20)

from app.db.database import (
    DatabaseConfigurationError,
    get_database_settings,
    validate_database_configuration,
)



class SupabaseRequestError(RuntimeError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def _public_key() -> str:
    settings = get_database_settings()
    key = settings.supabase_public_key or settings.supabase_privileged_key
    if not key:
        raise DatabaseConfigurationError("Supabase user-scoped requests require SUPABASE_PUBLISHABLE_KEY or SUPABASE_ANON_KEY.")
    return key


def _base_url() -> str:
    settings = get_database_settings()
    if not settings.supabase_url:
        raise DatabaseConfigurationError("Supabase URL is required.")
    return settings.supabase_url.rstrip("/")


def _resumable_storage_url() -> str:
    parsed = urllib.parse.urlsplit(_base_url())
    hostname = parsed.hostname or ""
    if hostname.endswith(".supabase.co") and not hostname.endswith(".storage.supabase.co"):
        project_ref = hostname.removesuffix(".supabase.co")
        hostname = f"{project_ref}.storage.supabase.co"
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{hostname}{port}/storage/v1/upload/resumable"


def _tus_metadata(values: dict[str, str]) -> str:
    return ",".join(
        f"{key} {base64.b64encode(value.encode('utf-8')).decode('ascii')}"
        for key, value in values.items()
    )


def _tus_request(method: str, url: str, headers: dict[str, str], payload: bytes | None = None, timeout: int = 120):
    request = urllib.request.Request(url, data=payload, headers=headers, method=method)
    return urllib.request.urlopen(request, timeout=timeout)



def _request(method: str, url: str, headers: dict[str, str], payload: Any | None = None) -> Any:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else None
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8")
        message = "Supabase request failed."
        if body:
            try:
                parsed = json.loads(body)
                message = parsed.get("message") or parsed.get("msg") or message
            except json.JSONDecodeError:
                message = "Supabase request failed."
        raise SupabaseRequestError(error.code, message) from error


def _request_bytes(method: str, url: str, headers: dict[str, str], payload: bytes) -> Any:
    request = urllib.request.Request(url, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else None
    except urllib.error.HTTPError as error:
        error.read()
        raise SupabaseRequestError(error.code, "Supabase storage request failed.") from error


def verify_access_token(access_token: str) -> dict[str, Any]:
    headers = {
        "apikey": _public_key(),
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }
    return _request("GET", f"{_base_url()}/auth/v1/user", headers)


class SupabaseUserClient:
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.base = f"{_base_url()}/rest/v1"
        self.headers = {
            "apikey": _public_key(),
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def select(self, table: str, query: str = "select=*") -> list[dict[str, Any]]:
        payload = _request("GET", f"{self.base}/{table}?{query}", self.headers)
        return payload if isinstance(payload, list) else []

    def insert(self, table: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        headers = {**self.headers, "Prefer": "return=representation"}
        result = _request("POST", f"{self.base}/{table}", headers, payload)
        return result if isinstance(result, list) else []

    def patch(self, table: str, query: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        headers = {**self.headers, "Prefer": "return=representation"}
        result = _request("PATCH", f"{self.base}/{table}?{query}", headers, payload)
        return result if isinstance(result, list) else []

    def delete(self, table: str, query: str) -> list[dict[str, Any]]:
        headers = {**self.headers, "Prefer": "return=representation"}
        result = _request("DELETE", f"{self.base}/{table}?{query}", headers)
        return result if isinstance(result, list) else []

    def rpc(self, function_name: str, payload: dict[str, Any]) -> Any:
        headers = {**self.headers, "Prefer": "return=representation"}
        return _request("POST", f"{self.base}/rpc/{function_name}", headers, payload)

    def upload_storage_object(self, bucket: str, object_path: str, payload: bytes, content_type: str) -> None:
        encoded_path = "/".join(urllib.parse.quote(part, safe="") for part in object_path.split("/"))
        headers = {
            "apikey": self.headers["apikey"],
            "Authorization": self.headers["Authorization"],
            "Content-Type": content_type,
            "x-upsert": "false",
        }
        _request_bytes("POST", f"{_base_url()}/storage/v1/object/{urllib.parse.quote(bucket, safe='')}/{encoded_path}", headers, payload)

    def upload_storage_file(self, bucket: str, object_path: str, file_path: Path, content_type: str) -> None:
        """Upload media with TUS so large videos survive transient disconnects."""
        upload_size = file_path.stat().st_size
        create_headers = {
            "apikey": self.headers["apikey"],
            "Authorization": self.headers["Authorization"],
            "Tus-Resumable": TUS_RESUMABLE_VERSION,
            "Upload-Length": str(upload_size),
            "Upload-Metadata": _tus_metadata({
                "bucketName": bucket,
                "objectName": object_path,
                "contentType": content_type,
                "cacheControl": "3600",
            }),
            "x-upsert": "false",
        }
        upload_url = ""
        last_error: Exception | None = None
        for delay in TUS_RETRY_DELAYS_SECONDS:
            if delay:
                time.sleep(delay)
            try:
                with _tus_request("POST", _resumable_storage_url(), create_headers) as response:
                    location = response.headers.get("Location")
                    if response.status not in {200, 201} or not location:
                        raise SupabaseRequestError(response.status, "Supabase did not create a resumable upload.")
                    upload_url = urllib.parse.urljoin(_resumable_storage_url(), location)
                    break
            except urllib.error.HTTPError as error:
                error.read()
                if error.code < 500 and error.code != 429:
                    raise SupabaseRequestError(error.code, "Supabase resumable upload could not be created.") from error
                last_error = error
            except (OSError, urllib.error.URLError, TimeoutError) as error:
                last_error = error
        if not upload_url:
            raise SupabaseRequestError(502, "Supabase resumable upload could not be created.") from last_error

        offset = 0
        common_headers = {
            "apikey": self.headers["apikey"],
            "Authorization": self.headers["Authorization"],
            "Tus-Resumable": TUS_RESUMABLE_VERSION,
        }
        with file_path.open("rb") as source:
            while offset < upload_size:
                source.seek(offset)
                chunk = source.read(min(TUS_CHUNK_BYTES, upload_size - offset))
                if not chunk:
                    raise SupabaseRequestError(502, "Media file ended before the declared upload size.")
                chunk_sent = False
                last_error = None
                for delay in TUS_RETRY_DELAYS_SECONDS:
                    if delay:
                        time.sleep(delay)
                    try:
                        patch_headers = {
                            **common_headers,
                            "Content-Type": "application/offset+octet-stream",
                            "Upload-Offset": str(offset),
                        }
                        with _tus_request("PATCH", upload_url, patch_headers, chunk) as response:
                            next_offset = response.headers.get("Upload-Offset")
                            if response.status not in {200, 204} or next_offset is None:
                                raise SupabaseRequestError(response.status, "Supabase rejected a resumable upload chunk.")
                            parsed_offset = int(next_offset)
                            if parsed_offset <= offset or parsed_offset > upload_size:
                                raise SupabaseRequestError(502, "Supabase returned an invalid resumable upload offset.")
                            offset = parsed_offset
                            chunk_sent = True
                            break
                    except urllib.error.HTTPError as error:
                        error.read()
                        if error.code < 500 and error.code not in {409, 423, 429}:
                            raise SupabaseRequestError(error.code, "Supabase rejected a resumable upload chunk.") from error
                        last_error = error
                    except (OSError, urllib.error.URLError, TimeoutError, ValueError) as error:
                        last_error = error

                    try:
                        with _tus_request("HEAD", upload_url, common_headers) as response:
                            remote_offset = int(response.headers.get("Upload-Offset", "-1"))
                            if 0 <= remote_offset <= upload_size:
                                offset = remote_offset
                                if remote_offset >= upload_size or remote_offset > source.tell() - len(chunk):
                                    chunk_sent = True
                                    break
                    except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError):
                        continue
                if not chunk_sent:
                    raise SupabaseRequestError(502, "Supabase resumable upload failed after retries.") from last_error
        return

    def upload_storage_file_standard(self, bucket: str, object_path: str, file_path: Path, content_type: str) -> None:
        """Legacy standard upload retained for small compatibility tests."""
        parsed = urllib.parse.urlsplit(_base_url())
        connection_type = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
        connection = connection_type(parsed.hostname, parsed.port, timeout=300)
        encoded_path = "/".join(urllib.parse.quote(part, safe="") for part in object_path.split("/"))
        endpoint = f"{parsed.path.rstrip('/')}/storage/v1/object/{urllib.parse.quote(bucket, safe='')}/{encoded_path}"
        try:
            connection.putrequest("POST", endpoint)
            connection.putheader("apikey", self.headers["apikey"])
            connection.putheader("Authorization", self.headers["Authorization"])
            connection.putheader("Content-Type", content_type)
            connection.putheader("Content-Length", str(file_path.stat().st_size))
            connection.putheader("x-upsert", "false")
            connection.endheaders()
            with file_path.open("rb") as source:
                while chunk := source.read(1024 * 1024):
                    connection.send(chunk)
            response = connection.getresponse()
            response.read()
            if response.status < 200 or response.status >= 300:
                raise SupabaseRequestError(response.status, "Supabase storage request failed.")
        except (OSError, http.client.HTTPException) as error:
            raise SupabaseRequestError(502, "Supabase storage request failed.") from error
        finally:
            connection.close()

    def create_storage_signed_url(self, bucket: str, object_path: str, expires_in: int = 3600) -> str:
        encoded_path = "/".join(urllib.parse.quote(part, safe="") for part in object_path.split("/"))
        result = _request(
            "POST",
            f"{_base_url()}/storage/v1/object/sign/{urllib.parse.quote(bucket, safe='')}/{encoded_path}",
            self.headers,
            {"expiresIn": expires_in},
        )
        signed = result.get("signedURL") if isinstance(result, dict) else None
        if not signed:
            raise SupabaseRequestError(502, "Supabase storage did not return a signed URL.")
        return f"{_base_url()}/storage/v1{signed}" if signed.startswith("/object/") else signed

    def delete_storage_object(self, bucket: str, object_path: str) -> None:
        encoded_path = "/".join(urllib.parse.quote(part, safe="") for part in object_path.split("/"))
        headers = {
            "apikey": self.headers["apikey"],
            "Authorization": self.headers["Authorization"],
            "Accept": "application/json",
        }
        _request(
            "DELETE",
            f"{_base_url()}/storage/v1/object/{urllib.parse.quote(bucket, safe='')}/{encoded_path}",
            headers,
        )


def query_param(value: str) -> str:
    return urllib.parse.quote(value, safe="")
