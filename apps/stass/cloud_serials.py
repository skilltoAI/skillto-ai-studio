"""Bridge serial reads to the fixed Skillto.ai official MCP endpoint."""
from contextvars import ContextVar
from getpass import getpass
import hashlib
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request

from red_white_cloud import NoRedirect
from urllib.request import build_opener

READ_ENDPOINT = "https://www.skillto.ai/api/v1/ai-assets/mcp"
OPERATIONS_ENDPOINT = "https://www.skillto.ai/api/skillto-v2/admin/official-assets/mcp"
principal = ContextVar("stass_serial_principal", default=None)


def credential_path(config, client_id):
    name = hashlib.sha256(client_id.encode()).hexdigest() + ".dpapi"
    return config / "cloud-serials" / name


def credentials():
    client_id = principal.get()
    preferences = os.environ.get("STASS_PREFERENCES_DIR")
    if os.name != "nt" or not client_id or client_id == "web" or not preferences:
        return READ_ENDPOINT, {}
    path = credential_path(Path(preferences).parent / "config", client_id)
    if not path.is_file():
        return READ_ENDPOINT, {}
    import win32crypt
    _, clear = win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)
    payload = json.loads(clear)
    endpoint = OPERATIONS_ENDPOINT if payload["mode"] == "operator" else READ_ENDPOINT
    return endpoint, {"Authorization": "Bearer " + payload["token"]}


def provision(root, client_id, mode):
    from runtime_state import installation_lock
    import win32crypt
    token = getpass("Skillto.ai serial credential: ").strip()
    if not token or not token.isascii() or any(char.isspace() for char in token):
        raise ValueError("Expected a nonempty, single credential")
    config = root / "config"
    target = credential_path(config, client_id)
    encrypted = win32crypt.CryptProtectData(
        json.dumps({"mode": mode, "token": token}).encode(), "Skillto.ai serial read", None, None, None, 1)
    with installation_lock(root):
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".tmp")
        try:
            temporary.write_bytes(encrypted)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)



def resolve(serial):
    try:
        endpoint, authorization = credentials()
    except Exception:
        return {"serial": serial, "origin": "cloud", "status": "auth_required"}
    request = Request(endpoint, data=json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "studio_resolve_serial", "arguments": {"serial": serial}},
    }).encode(), headers={"Content-Type": "application/json", "Accept": "application/json", **authorization})
    unavailable = {"serial": serial, "origin": "cloud", "status": "upstream_unavailable"}
    try:
        with build_opener(NoRedirect()).open(request, timeout=5) as response:
            content = response.read(2_000_001)
            if len(content) > 2_000_000:
                return unavailable
        message = json.loads(content)
        result = message.get("result") or {}
        if result.get("isError"):
            return unavailable
        item = result.get("structuredContent")
        if item is None and result.get("content"):
            item = json.loads(result["content"][0]["text"])
        if not isinstance(item, dict) or item.get("serial") != serial:
            return unavailable
        if item.get("status") in ("not_found", "auth_required", "entitlement_required"):
            return {"serial": serial, "origin": "cloud", "status": item["status"]}
        if item.get("status") != "ok" or not isinstance(item.get("data"), dict) or not isinstance(item.get("location"), dict):
            return unavailable
        url = urlsplit(item["url"])
        if url.scheme != "https" or url.netloc != "www.skillto.ai" or not url.path.startswith("/"):
            return unavailable
        return {**item, "origin": "cloud"}
    except HTTPError as exc:
        exc.close()
        if exc.code in (401, 403):
            return {"serial": serial, "origin": "cloud", "status": "auth_required"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return unavailable



if __name__ == "__main__":
    import argparse
    from runtime_state import RuntimeState
    parser = argparse.ArgumentParser(description="Store a scoped Skillto.ai credential for one STASS MCP client")
    parser.add_argument("--root")
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--mode", choices=("user", "operator"), required=True)
    options = parser.parse_args()
    runtime = RuntimeState(options.root)
    runtime.read()
    provision(runtime.root, options.client_id, options.mode)
