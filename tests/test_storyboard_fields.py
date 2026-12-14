import json
from pathlib import Path
import runpy
import unittest


SKILL = Path(__file__).resolve().parents[1] / "skills" / "skillto-ai-studio-ip-storyboard"
CHECK = runpy.run_path(str(SKILL / "scripts" / "check_fields.py"))
SCHEMA = CHECK["SCHEMA"]
NAMES = ("shot userFeedback speech bRollSpeech video aRollAudio bRollVideo "
         "bRollAudio bRollStCompZip aRollTimecode bRollTimecode bRollVideos bRollImages").split()


class StoryboardFieldsTest(unittest.TestCase):
    def setUp(self):
        text = (SKILL / "references" / "material-storyboard.md").read_text(encoding="utf-8")
        self.create = json.loads(text.split("```json\n")[-1].split("```")[0],
                                 object_pairs_hook=CHECK["unique_object"])

    def test_example_schema_and_template(self):
        self.assertEqual([f["name"] for f in SCHEMA], NAMES)
        self.assertEqual(list(self.create["fields"]), NAMES)
        template = (SKILL / "references" / "templates.md").read_text(encoding="utf-8")
        self.assertIn("| " + " | ".join(f["label"] for f in SCHEMA) + " |", template)
        CHECK["check_write"](self.create)
        CHECK["check_write"]({"tableId": "t", "fields": SCHEMA})

    def test_bad_definitions_and_rows(self):
        for schema in (SCHEMA[:-1], SCHEMA[::-1], SCHEMA + [SCHEMA[0]]):
            with self.assertRaises(ValueError):
                CHECK["check_schema"](schema)
        for keys in (NAMES[:-1], NAMES + ["visual"], NAMES[:-1] + ["manualFeedback"]):
            with self.assertRaises(ValueError):
                CHECK["check_write"]({**self.create, "fields": dict.fromkeys(keys, "S01")})
        with self.assertRaises(ValueError):
            CHECK["unique_object"]([("shot", "S01"), ("shot", "S02")])

    def test_update_only_changed_allowed_keys(self):
        args = dict(tableId="t", action="update", rowId="r",
                    fields={"speech": "new"}, expectedFields={"speech": "old"})
        CHECK["check_write"](args)
        with self.assertRaises(ValueError):
            CHECK["check_write"]({**args, "fields": {"visual": ""}, "expectedFields": {"visual": ""}})

    def test_history_cannot_leak_to_new_or_changed_rows(self):
        row = {"id": "r", "fields": {"shot": "S01", "visual": "old"}}
        result = {"table": {"id": "t", "fields": SCHEMA}, "count": 1, "rows": [row]}
        check = CHECK["check_result"]
        self.assertEqual(check(result, result), {"visual"})
        with self.assertRaises(ValueError):
            check(result)
        for changed in ({"id": "new"}, {"fields": {"shot": "S01", "visual": "new"}}):
            with self.assertRaises(ValueError):
                check({**result, "rows": [{**row, **changed}]}, result)
        check({**result, "rows": [{"id": "new", "fields": self.create["fields"]}]})
