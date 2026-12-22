from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest

from modules.today.markdown_pm import from_markdown, validate_document
from modules.today.today_service import Conflict, NotFound, TodayService, record_ref
from object_serials import SerialRegistry


class TodayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.registry = SerialRegistry(self.root)
        self.service = TodayService(self.root, self.registry)
        self.actor = {"kind": "mcp", "host": "codex", "label": "codex"}

    def today(self, action, **args):
        return self.service.dispatch({"action": action, **args}, actor=self.actor)

    def team(self, action, **args):
        return self.service.dispatch({"action": action, **args}, actor=self.actor, team=True)

    def test_persistence_conflict_delete_and_restore(self):
        item = self.today("create_item", title="Research", contentMarkdown="# Brief\n\n- [x] Read **sources**")["item"]
        self.assertRegex(item["serial"], r"^STASR[A-Z0-9]{8}$")
        revised = self.today("update_item", id=item["id"], revision=1, patch={"title": "Plan", "status": "research"})["item"]
        with self.assertRaises(Conflict) as context:
            self.today("update_item", id=item["id"], revision=1, patch={"title": "stale"})
        self.assertEqual(context.exception.current["revision"], 2)
        self.today("add_comment", id=item["id"], text="Review complete")
        history = self.today("item_history", id=item["id"], limit=2)
        self.assertEqual([entry["action"] for entry in history["history"]], ["comment", "update"])
        self.assertIn({"field": "title", "from": "Research", "to": "Plan"}, history["history"][1]["changes"])
        self.assertEqual(self.today("item_history", id=item["id"], before=history["nextBefore"])["history"][0]["action"], "create")
        deleted = self.today("delete_item", id=item["id"], revision=revised["revision"])["item"]
        with self.assertRaises(NotFound):
            self.today("get_item", serial=item["serial"])
        self.assertIsNone(self.service.serial_item(item["id"]))
        self.service = TodayService(self.root, self.registry)
        restored = self.today("restore_item", id=item["id"], revision=deleted["revision"])["item"]
        self.assertEqual(restored["serial"], item["serial"])
        self.assertEqual(self.today("get_item", serial=item["serial"])["item"]["contentText"], "Brief\nRead sources")

    def test_dry_run_does_not_allocate_serial_or_mutate(self):
        created = self.today("create_item", title="Preview", dryRun=True)["item"]
        self.assertNotIn("serial", created)
        self.assertEqual(self.today("list_items")["total"], 0)
        with closing(self.registry.connect()) as db:
            self.assertIsNone(db.execute("SELECT serial FROM identities WHERE object_key=?",
                                         (record_ref(created["id"]).key(),)).fetchone())
        item = self.today("create_item", title="Persisted")["item"]
        self.today("update_item", id=item["id"], revision=1, patch={"title": "Preview"}, dryRun=True)
        saved = self.today("get_item", id=item["id"])
        self.assertEqual(saved["item"]["title"], "Persisted")
        self.assertEqual(len(saved["history"]), 1)

    def test_member_uniqueness_and_transfer(self):
        first = self.team("create_member", name="A", email="Person@example.com")["member"]
        second = self.team("create_member", name="B", email="another@example.com")["member"]
        with self.assertRaisesRegex(ValueError, "邮箱已存在"):
            self.team("create_member", name="Duplicate", email="person@EXAMPLE.COM")
        item = self.today("create_item", title="Assigned", assigneeId=first["id"])["item"]
        days = [date.today() + timedelta(days=delta) for delta in (1, 2)]
        event = self.today("create_event", title="Follow up", allDay=True, memberIds=[first["id"]],
                           start=days[0].isoformat(), end=days[1].isoformat())["event"]
        with self.assertRaisesRegex(ValueError, "接收"):
            self.team("deactivate_member", id=first["id"], revision=first["revision"])
        deactivated = self.team("deactivate_member", id=first["id"], revision=first["revision"], transferTo=second["id"])
        self.assertFalse(deactivated["member"]["active"])
        self.assertEqual(self.today("get_item", id=item["id"])["item"]["assigneeId"], second["id"])
        updated_event = self.today("list_events")["events"][0]
        self.assertEqual(updated_event["id"], event["id"])
        self.assertEqual(updated_event["memberIds"], [second["id"]])
        with self.assertRaisesRegex(ValueError, "关联"):
            self.team("delete_member", id=second["id"], revision=second["revision"])

    def test_report_calendar_details_member_scope_and_weekly_review(self):
        alice = self.team("create_member", name="林然", email="alice@example.test")["member"]
        bob = self.team("create_member", name="周宁", email="bob@example.test")["member"]
        daily = {"kind": "daily", "memberId": alice["id"], "date": "2026-12-23"}
        weekly = {**daily, "kind": "weekly"}
        entries = [{"text": f"事项 {index}", "status": state} for index, state in enumerate(
            ("completed", "completed", "delayed", "high_risk", "high_risk"))]
        self.assertEqual(self.today("get_report", **daily)["report"]["revision"], 0)
        preview = self.today("save_report", **daily, items=entries, revision=0, dryRun=True)
        self.assertTrue(preview["dryRun"])
        self.assertEqual(self.today("report_calendar", kind="daily", date="2026-12-23")["summaries"], [])
        saved = self.today("save_report", **daily, items=entries, revision=0)["report"]
        self.today("save_report", **{**daily, "memberId": bob["id"]}, items=[], revision=0)
        calendar = self.today("report_calendar", kind="daily", date="2026-12-23")
        self.assertEqual(calendar["dates"][0], "2026-12-21")
        summaries = {entry["memberId"]: entry for entry in calendar["summaries"]}
        self.assertEqual(summaries[alice["id"]]["counts"], {
            "completed": 2, "in_progress": 0, "delayed": 1, "high_risk": 2, "shelved": 0})
        self.assertEqual(summaries[alice["id"]]["total"], 5)
        self.assertEqual(summaries[bob["id"]]["total"], 0)
        self.assertNotIn("email", calendar["members"][0])
        self.assertNotIn("items", summaries[alice["id"]])
        with self.assertRaisesRegex(ValueError, "状态"):
            self.today("save_report", **daily, items=[{"text": "无状态"}], revision=saved["revision"])
        plan = self.today("save_report", **weekly, items=[{"text": "周计划"}], revision=0)["report"]
        self.assertEqual(plan["date"], "2026-12-21")
        self.assertIsNone(plan["items"][0]["status"])
        review = self.today("save_report", **{**weekly, "date": "2026-12-27"}, revision=plan["revision"],
                            items=[{"text": "周计划", "status": "risk", "review": "周末复盘"}])["report"]
        with self.assertRaises(Conflict) as conflict:
            self.today("save_report", **weekly, items=[], revision=plan["revision"])
        self.assertEqual(conflict.exception.current, review)
        self.service = TodayService(self.root, self.registry)
        self.assertEqual(self.today("get_report", **daily)["report"], saved)
        self.assertEqual(self.today("get_report", **weekly)["report"], review)
        self.team("deactivate_member", id=alice["id"], revision=alice["revision"])
        self.assertEqual(self.today("get_report", **weekly)["report"], review)
        self.assertFalse(next(p for p in self.today("report_calendar", kind="weekly", date="2026-12-23")["members"]
                              if p["id"] == alice["id"])["active"])
        with self.assertRaisesRegex(ValueError, "停用"):
            self.today("save_report", **weekly, items=[], revision=review["revision"])
        with self.assertRaisesRegex(ValueError, "关联"):
            self.team("delete_member", id=alice["id"], revision=alice["revision"] + 1)

    def test_daily_report_carries_latest_unfinished_snapshot_to_today(self):
        member = self.team("create_member", name="A", email="a@example.test")["member"]
        today = date.today()
        key = {"kind": "daily", "memberId": member["id"]}
        yesterday = (today - timedelta(days=1)).isoformat()
        due = (today + timedelta(days=2)).isoformat()
        self.today("save_report", **key, date=yesterday, revision=0, items=[
            {"text": "Open", "dueDate": due},
            {"text": "Done", "status": "completed"},
            {"text": "Shelved", "status": "shelved"},
        ])
        carried = self.today("get_report", **key, date=today.isoformat())["report"]
        self.assertEqual(carried["items"], [{"text": "Open", "status": "in_progress", "dueDate": due}])
        self.assertEqual(carried["revision"], 0)
        calendar = self.today("report_calendar", kind="daily", date=today.isoformat())
        summary = next(row for row in calendar["summaries"] if row["date"] == today.isoformat())
        self.assertEqual(summary["counts"]["in_progress"], 1)
        self.today("save_report", **key, date=today.isoformat(), revision=0, items=[])
        self.assertEqual(self.today("get_report", **key, date=today.isoformat())["report"]["items"], [])
        self.assertEqual(len(self.today("get_report", **key, date=yesterday)["report"]["items"]), 3)

    def test_report_schema_upgrade_preserves_existing_today_data(self):
        member = self.team("create_member", name="A", email="a@example.test")["member"]
        item = self.today("create_item", title="Existing", assigneeId=member["id"])["item"]
        with self.service.store.transaction(write=True) as db:
            db.execute("DROP TABLE reports")
        self.service = TodayService(self.root, self.registry)
        self.assertEqual(self.today("get_item", id=item["id"])["item"], item)
        self.assertEqual(self.team("get_member", id=member["id"])["member"], member)
        with self.service.store.transaction() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
        self.today("save_report", kind="weekly", memberId=member["id"], date="2027-01-01",
                   items=[{"text": "跨年周计划"}], revision=0)
        january = self.today("report_calendar", kind="weekly", date="2027-01-10")
        self.assertEqual(january["dates"][0], "2026-12-28")
        self.assertEqual(january["summaries"][0]["total"], 1)
        self.assertEqual(sum(january["summaries"][0]["counts"].values()), 0)

    def test_rank_stage_and_statistics(self):
        first, second = [self.today("create_item", title=title)["item"] for title in ("first", "second")]
        reordered = self.today("move_item", id=second["id"], revision=1, stage="backlog", beforeId=first["id"])["item"]
        ids = [item["id"] for item in self.today("list_items", stage="backlog")["items"]]
        self.assertEqual(ids, [second["id"], first["id"]])
        completed = self.today("move_item", id=second["id"], revision=reordered["revision"], status="failed")["item"]
        self.assertEqual(completed["stage"], "done")
        self.assertEqual(self.today("overview")["metrics"]["completed"], 1)
        self.today("move_item", id=second["id"], revision=completed["revision"], stage="doing")
        self.assertEqual(self.today("overview")["metrics"]["completed"], 0)

    def test_same_revision_writes_are_serialized(self):
        item = self.today("create_item", title="Concurrent")["item"]
        def write(title):
            try:
                self.today("update_item", id=item["id"], revision=1, patch={"title": title})
                return True
            except Conflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sorted(executor.map(write, ("one", "two"))), [False, True])

    def test_schedule_ranges_and_invalid_intervals(self):
        self.today("create_item", title="Spans week", startAt="2026-12-01T10:00:00", deadline="2026-12-14T10:00:00")
        self.today("create_item", title="Only deadline", deadline="2026-12-08T10:00:00")
        gantt = self.today("gantt", range="custom", **{"from": "2026-12-07", "to": "2026-12-12"})
        self.assertEqual(len(gantt["items"]), 2)
        with self.assertRaises(ValueError):
            self.today("create_event", title="Reverse", start="2026-12-09", end="2026-12-08")
        with self.assertRaises(ValueError):
            self.today("create_item", title="Reverse", startAt="2026-12-09", deadline="2026-12-08")

    def test_markdown_projection_and_schema(self):
        markdown = "# Heading\n\nAn *idea* and [a link](https://example.com).\n\n1. First\n2. Second\n\n- [ ] Todo\n  - nested\n"
        fence = chr(96) * 3
        doc, plain = validate_document(from_markdown(markdown + "\n" + fence + "python\nprint(1)\n" + fence))
        self.assertEqual([node["type"] for node in doc["content"]],
                         ["heading", "paragraph", "orderedList", "taskList", "codeBlock"])
        self.assertIn("An idea and a link.", plain)
        self.assertIn("Todo\nnested\nprint(1)", plain)
        self.assertEqual(validate_document(doc), (doc, plain))
        with self.assertRaises(ValueError):
            validate_document({"type": "doc", "content": [{"type": "image", "attrs": {"src": "javascript:test"}}]})

    def test_wiki_blocks_and_internal_links_round_trip(self):
        def block(kind, *children, **attrs):
            return {"type": kind, **({"attrs": attrs} if attrs else {}), "content": list(children)}

        def text(value, *marks):
            return {"type": "text", "text": value, "marks": list(marks)}

        linked_item = self.today("create_item", title="Related")["item"]
        href = "/STASS/today/item/" + linked_item["id"]
        details = block("details", block("detailsSummary", text("Notes")),
                        block("detailsContent", block("paragraph", text("Related", {
                            "type": "link", "attrs": {"href": href},
                        }))), open=True)
        cell = block("tableHeader", block("paragraph", text("Name")), colspan=2, colwidth=[80, 160])
        table = block("table", block("tableRow", cell))
        document = block("doc", details, table)
        item = self.today("create_item", title="Page", content=document)["item"]
        saved = self.today("get_item", id=item["id"])["item"]
        self.assertEqual(saved["contentText"], "Notes\nRelated\nName")
        self.assertEqual(saved["content"]["content"][0]["attrs"], {"open": True})
        self.assertEqual(saved["content"]["content"][0]["content"][1], details["content"][1])
        self.assertEqual(saved["content"]["content"][1]["content"][0]["content"][0]["attrs"],
                         {"colspan": 2, "rowspan": 1, "colwidth": [80, 160]})
        with self.assertRaises(ValueError):
            validate_document(block("doc", block("details", details["content"][1], details["content"][0])))
        cell["attrs"]["colwidth"] = [150]
        with self.assertRaises(ValueError):
            validate_document(document)
