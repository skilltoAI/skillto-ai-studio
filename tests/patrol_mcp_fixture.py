"""Run in a fresh process with Studio dependencies. No network or existing instance."""
import asyncio
import json
import logging
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest.mock import patch


async def verify(root):
    import httpx2
    import client
    import service
    import stass_patrol as api

    profile = root / "client-codex.json"
    settings = dict(url="http://localhost:8080/STASS/", instanceId=service.INSTANCE,
                    tokenFile=os.environ["STASS_TOKEN_FILE"])
    profile.write_text(json.dumps(settings), encoding="utf-8")
    config = dict(profile=str(profile), target=api.target(settings), tables=["a", "b", ""])
    patrol = api.Patrol(config, root, True)
    transport = httpx2.ASGITransport(app=service.app)
    original = client.execute

    fault = "timeout"

    async def local(selected, operation, name, args):
        nonlocal fault
        if fault == "race" and name == "table_save_row":
            await original(selected, operation, name, dict(action="update", tableId=args["tableId"],
                           rowId=args["rowId"], fields={"request": "manual"}), transport=transport)
        response = await original(selected, operation, name, args, transport=transport)
        if fault == "timeout" and name == "table_save_row":
            fault = None
            raise asyncio.TimeoutError
        return response

    async with service.inner.router.lifespan_context(service.inner):
        with patch.object(client, "execute", local):
            parents = {}
            for level, key in (("knowledge_base", "knowledgeBaseId"), ("project", "projectId"), ("table", "tableId")):
                _, reply = await local(settings, "call", "table_workspace",
                                       dict(action="create", level=level, name="Test", **parents))
                item = json.loads(reply["content"][0]["text"])
                parents[key] = item["id"]
            table = config["tables"][2] = parents["tableId"]
            await patrol.call("table_define", tableId=table, fields=[dict(name=k, type="text") for k in api.FIELDS])
            identity = dict(channel="test", username="synthetic")
            event = dict(identity, at="2026-12-25T10:10:10Z", quote="test", request="sample")
            for mid, state in (("first", "recovered"), ("first", "duplicate"), ("second", "verified")):
                result = await patrol.dispatch("patrol_append", dict(event, message_id=mid))
                assert result.get("state") == state, result["status"]
            record = await patrol.contact(identity)
            assert len(record["fields"]["conversation"].splitlines()) == 2
            fault = "race"
            conflict = await patrol.dispatch("patrol_append", dict(event, message_id="third"))
            assert conflict["status"] == "CONFLICT", conflict["status"]
            assert (await patrol.contact(identity))["fields"]["request"] == "manual"
            Path(settings["tokenFile"]).write_text(secrets.token_hex(32))
            denied = await patrol.dispatch("patrol_contact", identity)
            assert denied["status"] == "DENIED", denied["status"]
            print("MCP timeout recovery, conflict, retry, update, readback and denial passed")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    repo = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(repo / "scripts"), str(repo / "apps/stass")]
    with tempfile.TemporaryDirectory() as tmp:
        token = Path(tmp) / "test.token"
        token.write_text(secrets.token_hex(32))
        os.environ.update(STASS_DATA_ROOT=tmp, STASS_TOKEN_FILE=str(token),
                          STASS_ALLOWED_HOSTS="localhost:8080", STASS_CLIENT_REGISTRY="",
                          SKILLTO_REPORT_CONFIG=str(Path(tmp) / "reports.json"))
        asyncio.run(verify(Path(tmp)))
