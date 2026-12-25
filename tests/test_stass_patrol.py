import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from scripts import stass_patrol as api


TABLE = "00000000-0000-4000-a000-000000000001"


def backend(folder):
    path = Path(__file__).resolve().parents[1] / "apps/stass/modules/table/scripts/server.py"
    spec = importlib.util.spec_from_file_location("isolated_table", path)
    table = importlib.util.module_from_spec(spec)
    with patch.object(sys, "path", [str(path.parent), *sys.path]):
        spec.loader.exec_module(table)
    table.ROOT = folder
    table.TABLES = folder / "tables"
    table.CATALOG = folder / "catalog.json"
    fields = [dict(name=k, type="text") for k in api.FIELDS + ("manual",)]
    table.write_json(table.table_path(TABLE), dict(id=TABLE, title="test", fields=fields,
                                                    tags=[], rows=[], history=[]))
    return table


@unittest.skipUnless(sys.platform == "win32", "Windows byte-range locks")
class PatrolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = backend(self.folder)
        self.event = dict(channel="test", username="test01", message_id="one",
                          at="2026-12-25T01:00:00Z", quote="你好\n第二行", request="咨询")
        self.config = dict(profile="client-codex.json", target=["A", "test"], tables=["a", "b", TABLE])
        self.patrol = api.Patrol(self.config, self.folder, True)
        self.calls = []
        self.fault = None
        self.selected = dict(instanceId="A", url="test")
        for mock in (patch.object(api, "profile", return_value=self.selected),
                     patch.dict(sys.modules, client=types.SimpleNamespace(execute=self.execute))):
            mock.start()
            self.addCleanup(mock.stop)

    async def execute(self, profile, operation, name, args):
        self.calls.append(name)
        if self.fault in ("DENIED", "OFFLINE"):
            raise PermissionError if self.fault == "DENIED" else ConnectionError
        if self.fault == "race" and name == "table_save_row":
            self.db.table_save_row(dict(tableId=TABLE, action="update", rowId=args["rowId"],
                                        fields=dict(request="人工", manual="keep")))
        try:
            result = getattr(self.db, name)(args)
        except ValueError as exc:
            return {}, dict(is_error=True, content=[dict(text=str(exc))])
        if self.fault == "timeout" and name == "table_save_row":
            raise api.asyncio.TimeoutError
        return {}, dict(content=[dict(text=json.dumps(result))])

    async def append(self, **kw):
        return await self.patrol.dispatch("patrol_append", {**self.event, **kw})

    def rows(self):
        return self.db.table_query(dict(tableId=TABLE))["rows"]

    async def test_retry_after_timeout(self):
        self.fault = "timeout"
        self.assertEqual((await self.append())["state"], "recovered")
        self.assertEqual(self.calls, ["table_query", "table_save_row", "table_query"])
        self.patrol = api.Patrol(self.config, self.folder, True)
        self.assertEqual((await self.append())["state"], "duplicate")
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.calls.count("table_save_row"), 1)
        for line in (self.folder / "audit.jsonl").read_text().splitlines():
            self.assertEqual(set(json.loads(line)), {"time", "version", "tool", "result", "requestId"})

    async def test_contact_and_order(self):
        await self.append()
        later = "2026-12-25T11:00:00+08:00"
        await self.append(at=later, quote="新", request="最新", message_id="two")
        await self.append(message_id="three")
        await self.append(channel="other")
        await self.append(username="other")
        self.assertEqual(len(self.rows()), 3)
        result = await self.patrol.dispatch("patrol_contact", dict(channel="test", username="test01"))
        values = result["contact"]
        self.assertEqual(values["first_contact"], self.event["at"])
        self.assertEqual(values["last_contact"], later)
        self.assertEqual(values["request"], "最新")
        self.assertEqual(len(values["conversation"].splitlines()), 3)
        self.assertIn("你好\\n第二行", values["conversation"])

    async def test_race(self):
        await self.append()
        self.fault = "race"
        self.assertEqual((await self.append(message_id="two"))["status"], "CONFLICT")
        values = self.rows()[0]["fields"]
        self.assertEqual(values["request"], "人工")
        self.assertEqual(values["manual"], "keep")

    async def test_boundaries(self):
        for field in ("action", "tableId", "studio_target", "fields", "rowId"):
            self.assertEqual((await self.append(**{field: "delete"}))["status"], "INVALID_ARGUMENT")
        self.patrol.writable = False
        self.assertEqual((await self.append())["status"], "DENIED")
        self.assertFalse(self.calls)

    async def test_failure_stops_session(self):
        for error in ("DENIED", "OFFLINE", "INSTANCE_CHANGED"):
            self.patrol = api.Patrol(self.config, self.folder, True)
            self.fault = error
            if error == "INSTANCE_CHANGED":
                self.selected["instanceId"] = "B"
            self.calls.clear()
            for _ in range(2):
                r = await self.append()
                self.assertEqual(r["status"], error)
                self.assertTrue(r["requestId"])
            self.assertEqual(len(self.calls), int(error != "INSTANCE_CHANGED"))

    async def test_busy(self):
        with api.exclusive(self.folder / "append.lock"):
            self.assertEqual((await self.append())["status"], "BUSY")
        self.assertFalse(self.calls)
