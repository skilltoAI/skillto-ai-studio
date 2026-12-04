import base64
import hashlib
import io
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rewrite_system as store
import rewrite_voice


class ImportedWavTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for module, name, value in ((store, 'ROOT', root), (store, 'FILE', root / 'rewrites.json'),
                                    (store, 'RECORD_STORE', None), (rewrite_voice, 'VOICE_ROOT', root / 'wav')):
            context = patch.object(module, name, value)
            context.start()
            self.addCleanup(context.stop)
        kb = store.dispatch({'action': 'create_kb', 'name': 'Test'})
        project = store.dispatch({'action': 'create_project', 'knowledgeBaseId': kb['id'], 'name': 'Test'})
        item = store.dispatch({'action': 'create', 'knowledgeBaseId': kb['id'], 'projectId': project['id'],
                               'manuscript': {'title': 'Test', 'transcript': '第一句。',
                                              'sections': {k: {'text': '', 'score': None} for k in store.SECTION_KEYS},
                                              'similar': {k: [] for k in store.PLATFORMS}}})
        store.dispatch({'action': 'create_version', 'id': item['id'], 'baseVersionId': 'v0'})
        stream = io.BytesIO()
        with wave.open(stream, 'wb') as wav:
            wav.setparams((1, 2, 24000, 0, 'NONE', ''))
            wav.writeframes(bytes(4800))
        self.data = stream.getvalue()
        self.args = {'action': 'import_voice_wav', 'id': item['id'], 'versionId': 'v1',
                     'sourceTextHash': hashlib.sha256('第一句。'.encode()).hexdigest()[:12],
                     'label': '去气口 1.15 倍', 'size': len(self.data),
                     'sha256': hashlib.sha256(self.data).hexdigest()}

    def send(self, start, end):
        return store.dispatch({**self.args, 'offset': start,
                               'base64': base64.b64encode(self.data[start:end]).decode()})

    def test_chunk_retry_playback_and_invalidation(self):
        self.assertEqual(self.send(0, 120), self.send(0, 120))
        result = self.send(120, None)
        self.assertEqual(result, self.send(120, None))
        audio = rewrite_voice.get_version(self.args['id'], 'v1')[1]['voiceAudio']
        self.assertEqual(audio['source'], 'import')
        self.assertEqual(audio['duration'], 0.1)
        self.assertEqual(rewrite_voice.audio_path(audio['url'].split('/')[-1]).read_bytes(), self.data)
        self.assertNotIn('voiceAudio', rewrite_voice.get_version(self.args['id'], 'v0')[1])
        store.dispatch({'action': 'save_version', 'id': self.args['id'], 'versionId': 'v1', 'text': '新稿。'})
        self.assertNotIn('voiceAudio', rewrite_voice.get_version(self.args['id'], 'v1')[1])
        with self.assertRaisesRegex(ValueError, '正文已修改'):
            self.send(120, None)

    def test_invalid_upload_preserves_existing_audio(self):
        old = self.send(0, None)['audio']
        self.args['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, '校验失败'):
            self.send(0, None)
        self.data = bytes(len(self.data))
        self.args['sha256'] = hashlib.sha256(self.data).hexdigest()
        with self.assertRaisesRegex(ValueError, 'WAV'):
            self.send(0, None)
        self.assertEqual(rewrite_voice.get_version(self.args['id'], 'v1')[1]['voiceAudio'], old)
