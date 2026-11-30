import base64
import hashlib
from pathlib import Path
import tempfile
import unittest

from material_download import CHUNK, dispatch, share


class SharedMaterialTests(unittest.TestCase):
    def test_snapshot_visibility_boundaries_and_reassembly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'original.wav'
            data = b'a' * CHUNK + b'last'
            source.write_bytes(data)
            directory = root / 'shared'
            info = share(directory, 'codex', source, 'audition.wav')
            self.assertEqual(info, share(directory, 'codex', source, 'audition.wav'))
            source.write_bytes(b'changed')
            self.assertEqual(dispatch(directory, 'claude', {})['files'], [])
            self.assertEqual(dispatch(directory, 'codex', {})['files'], [info])
            read = {'action': 'read', 'id': info['id']}
            with self.assertRaises(ValueError):
                dispatch(directory, 'claude', read)
            with self.assertRaises(PermissionError):
                dispatch(directory, None, read)
            for invalid in [{'id': '../original.wav'}, {'offset': -1}, {'offset': len(data)}]:
                with self.assertRaises(ValueError):
                    dispatch(directory, 'codex', {**read, **invalid})
            restored = b''.join(base64.b64decode(dispatch(directory, 'codex', {**read, 'offset': i})['base64'])
                                for i in (0, CHUNK))
            self.assertEqual(restored, data)
            self.assertEqual(hashlib.sha256(restored).hexdigest(), info['sha256'])
