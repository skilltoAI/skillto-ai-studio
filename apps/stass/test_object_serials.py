from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import cloud_serials
from object_serials import Reference, SerialRegistry


class ObjectSerialTests(unittest.TestCase):
    def test_concurrent_allocation_collision_and_restart(self):
        with tempfile.TemporaryDirectory() as root:
            registry = SerialRegistry(Path(root))
            first = Reference("tables", "table", ("first",))
            second = Reference("tables", "table", ("second",))
            with patch.object(Reference, "generate", side_effect=["STASPAAAAAA", "STASPAAAAAA", "STASPBBBBBB"]):
                self.assertEqual(registry.allocate([first, second]), {first: "STASPAAAAAA", second: "STASPBBBBBB"})
            row = Reference("tables", "row", ("first", "row"))
            with ThreadPoolExecutor(max_workers=6) as workers:
                results = list(workers.map(lambda _: registry.allocate([row])[row], range(12)))
            self.assertRegex(results[0], r"^STASR[A-Z0-9]{8}$")
            self.assertEqual(len(set(results)), 1)
            self.assertEqual(SerialRegistry(Path(root)).lookup(results[0]), row)

    def test_cloud_projection_uses_fixed_origin_and_rejects_bad_links(self):
        result = {"serial": "STAPPAAAAAA", "status": "ok", "module": "assets", "kind": "topic",
                  "objectId": "cloud-id", "data": {"title": "public"}, "location": {},
                  "url": "https://www.skillto.ai/ai-assets/motion/topics/cloud-id"}
        import json
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.read.side_effect = [
            json.dumps({"result": {"structuredContent": result}}).encode(),
            json.dumps({"result": {"structuredContent": {**result, "url": "https://untrusted.test/x"}}}).encode(),
        ]
        with patch.object(cloud_serials, "build_opener", return_value=opener):
            self.assertEqual(cloud_serials.resolve(result["serial"])["origin"], "cloud")
            self.assertEqual(cloud_serials.resolve(result["serial"])["status"], "upstream_unavailable")
        self.assertTrue(all(call.args[0].full_url == cloud_serials.READ_ENDPOINT for call in opener.open.call_args_list))
