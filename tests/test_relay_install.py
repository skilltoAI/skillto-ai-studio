import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/stass"))
import relay_setup


class ModeTests(unittest.TestCase):
    def test_selection_and_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            prefs = Path(directory) / "preferences"
            with patch.dict(os.environ, STASS_PREFERENCES_DIR=str(prefs)):
                with patch("builtins.input", return_value="2") as prompt:
                    self.assertEqual(relay_setup.choice("codex", None, True), "relay")
                    self.assertEqual(relay_setup.choice("codex", "direct", True), "direct")
                    prompt.assert_called_once()
                base = [sys.executable, str(ROOT / "scripts/install.py")]
                for flags in (["--list"], ["--configure-only", "--dry-run", "--connection-mode", "relay"]):
                    subprocess.run(base + flags, check=True, stdout=subprocess.DEVNULL)
                    self.assertFalse(prefs.exists())
                subprocess.run(base + ["--configure-only"], stdin=subprocess.DEVNULL,
                               check=True, stdout=subprocess.DEVNULL)
                with patch("builtins.input", side_effect=AssertionError):
                    self.assertEqual(relay_setup.choice("codex", None, True), "direct")
