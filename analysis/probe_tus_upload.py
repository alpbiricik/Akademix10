import json
import os
import sys
import urllib.request
from pathlib import Path


ROOT = Path(__file__).parents[1]
API_ROOT = ROOT / "apps" / "api"
sys.path.insert(0, str(API_ROOT))
os.chdir(API_ROOT)

from app.core import config as _config  # noqa: E402,F401
from app.db.database import get_database_settings  # noqa: E402
from app.db.supabase_rest import SupabaseRequestError, SupabaseUserClient  # noqa: E402


def authenticate() -> str:
    settings = get_database_settings()
    body = json.dumps({
        "email": "platform@akademx10.local",
        "password": os.environ["LEARNER_PLATFORM_COMPANY_PASSWORD"],
    }).encode()
    request = urllib.request.Request(
        f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password",
        data=body,
        headers={"apikey": settings.supabase_public_key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)["access_token"]


path = ROOT / "analysis" / "tus-probe.bin"
object_path = "connection-probes/tus-probe.bin"
path.write_bytes(b"0" * (7 * 1024 * 1024))
client = SupabaseUserClient(authenticate())
try:
    try:
        client.delete_storage_object("training-media", object_path)
    except SupabaseRequestError:
        pass
    client.upload_storage_file("training-media", object_path, path, "application/octet-stream")
    print("TUS probe uploaded successfully.")
    client.delete_storage_object("training-media", object_path)
except SupabaseRequestError as error:
    print(json.dumps({"status": error.status_code, "message": str(error)}))
    raise
finally:
    path.unlink(missing_ok=True)
