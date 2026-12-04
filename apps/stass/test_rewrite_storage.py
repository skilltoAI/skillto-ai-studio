"""Storage migration and write-size regression tests."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from rewrite_migration import convert
from rewrite_storage import FILENAME, RewriteStore


ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('rewrite_record_test', ROOT / 'modules/table/scripts/rewrite_system.py')
rewrites = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rewrites)


class RewriteRecordTests(unittest.TestCase):
    def test_voice_attachment_keeps_separately_stored_history_readable(self):
        import hashlib
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temp:
            database = RewriteStore(Path(temp) / FILENAME)
            entries = [{'action': 'first'}]
            database.initialize({'manuscripts': [{'id': 'draft', 'history': entries,
                                 'transcriptVersions': [{'id': 'v1', 'text': '正文'}]}]})
            # Already-saved records can have history rows but no history marker.
            light = database.read(include_history=False)['manuscripts'][0]
            database.save(light, 'attach_voice_audio')
            self.assertEqual(database.read()['manuscripts'][0]['history'], entries)
            audio = {'sourceTextHash': hashlib.sha256('正文'.encode()).hexdigest()[:12]}
            with patch.object(rewrites, 'RECORD_STORE', database):
                rewrites.attach_voice_audio('draft', 'v1', audio, include_history=False)
            self.assertEqual(database.read()['manuscripts'][0]['history'], entries)
            self.assertEqual(database.read()['manuscripts'][0]['transcriptVersions'][0]['voiceAudio'], audio)

    def test_migration_small_writes_pagination_and_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'rewrites.json'
            sample = {
                'version': 1, 'knowledgeBases': [], 'custom': {'kept': True},
                'manuscripts': [
                    {'id': 'draft', 'transcript': 'source', 'activeTranscriptVersionId': 'v1',
                     'transcriptVersions': [
                         {'id': 'v0', 'text': 'source', 'unknown': '/assets/rewrite-case/figure.png'},
                         {'id': 'v1', 'text': 'draft', 'lineAnnotations': [],
                          'voiceAudio': {'url': '/assets/rewrite-audio/old.wav'}},
                     ],
                     'history': [{'action': 'update', 'before': {'text': str(i) + 'x' * 16000}} for i in range(300)]},
                    {'id': 'legacy', 'transcript': 'original', 'other': [1, 2]},
                ],
            }
            source.write_text(json.dumps(sample), encoding='utf-8')
            convert(root, 2, root/'backup-json')
            store = RewriteStore(root / FILENAME)
            self.assertEqual(store.read(), sample)
            self.assertEqual((root/'backup-json'/source.name).read_bytes(), source.read_bytes())
            self.assertEqual(store.page('legacy', None, 20), {'entries': [], 'nextBefore': None})
            store.start()
            rewrites.RECORD_STORE = store
            self.addCleanup(setattr, rewrites, 'RECORD_STORE', None)
            conn = store.connect()
            # Keep a connection open so each write remains observable in the WAL.
            journal = root / (FILENAME + '-wal')
            try:
                conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                rewrites.dispatch({'action':'select_version', 'id':'draft', 'versionId':'v0'}, include_history=False)
                self.assertLess(journal.stat().st_size, 32_000)
                conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                rewrites.dispatch({'action':'save_version', 'id':'draft', 'versionId':'v1', 'text':'Newest'},
                                  include_history=False)
                self.assertLess(journal.stat().st_size, 200_000)
                conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                rewrites.dispatch({'action':'save_version', 'id':'draft', 'versionId':'v1', 'text':'Newest'},
                                  include_history=False)
                self.assertEqual(journal.stat().st_size, 0)
                self.assertNotIn('history', rewrites.dispatch({'action':'list'}, include_history=False)['manuscripts'][0])
                first = rewrites.history_page('draft')
                self.assertEqual(first['nextBefore'], 281)
                self.assertEqual(first['entries'][0]['before']['text'], 'draft')
                self.assertEqual(rewrites.history_page('draft', 281)['entries'][0], sample['manuscripts'][0]['history'][280])
            finally:
                conn.close()
            convert(root, 1, root/'backup-sqlite')
            rolled_back = json.loads(source.read_text(encoding='utf-8'))
            self.assertEqual(rolled_back, store.read())
            after = rolled_back['manuscripts'][0]
            self.assertEqual(after['activeTranscriptVersionId'], 'v0')
            self.assertEqual(after['transcriptVersions'][1]['text'], 'Newest')
            self.assertEqual(after['history'][:-1], sample['manuscripts'][0]['history'])
            self.assertEqual(rolled_back['manuscripts'][1], sample['manuscripts'][1])
            convert(root, 2, root/'retry')
            self.assertEqual(store.read(), rolled_back)


if __name__ == '__main__':
    unittest.main()
