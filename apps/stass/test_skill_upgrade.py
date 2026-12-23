from pathlib import Path
import shutil
import tempfile
import unittest

from offline_install import install_skills


class SkillUpgradeTest(unittest.TestCase):
    def test_update_does_not_reinstall_or_replace_existing_dependency(self):
        repo = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            previous, target = root / 'previous', root / 'installed'
            app = 'skillto-ai-studio-video-replica'
            dependency = 'skillto-ai-studio-cli'
            shutil.copytree(repo / 'skills' / app, previous / 'skills' / app)
            (previous / 'skills' / app / 'SKILL.md').write_text('old', encoding='utf-8')
            shutil.copytree(previous / 'skills', target)
            shutil.copytree(repo / 'skills' / dependency, target / dependency)
            edited = target / dependency / 'SKILL.md'
            edited.write_text('local edit', encoding='utf-8')
            result = install_skills(repo, 'codex', target, previous)
            self.assertEqual(result['conflicts'], [dependency])
            self.assertEqual(edited.read_text(encoding='utf-8'), 'local edit')
            self.assertEqual((target / app / 'SKILL.md').read_bytes(),
                             (repo / 'skills' / app / 'SKILL.md').read_bytes())
