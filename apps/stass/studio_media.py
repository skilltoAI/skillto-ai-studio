"""Instance-owned original media and resumable uploads."""
import base64
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import os
import re
import secrets
import time

from runtime_state import atomic_json, installation_lock

CHUNK = 512 * 1024
MAX_BYTES = 512 * 1024 * 1024
TTL = 86400
URL = '/STASS/api/v1/media/'
FORMATS = {
    '.jpg': ('image/jpeg', lambda b: b.startswith(b'\xff\xd8\xff')),
    '.jpeg': ('image/jpeg', lambda b: b.startswith(b'\xff\xd8\xff')),
    '.png': ('image/png', lambda b: b.startswith(b'\x89PNG\r\n\x1a\n')),
    '.webp': ('image/webp', lambda b: b[:4] == b'RIFF' and b[8:12] == b'WEBP'),
    '.mp4': ('video/mp4', lambda b: b[4:8] == b'ftyp'),
    '.webm': ('video/webm', lambda b: b.startswith(b'\x1a\x45\xdf\xa3') and b'webm' in b),
    '.wav': ('audio/wav', lambda b: b[:4] == b'RIFF' and b[8:12] == b'WAVE'),
    '.mp3': ('audio/mpeg', lambda b: b.startswith(b'ID3') or len(b) >= 2 and b[0] == 255 and b[1] & 224 == 224),
    '.m4a': ('audio/mp4', lambda b: b[4:8] == b'ftyp'),
}


class StudioMedia:
    def __init__(self, data):
        self.root = data / 'studio-media'

    @contextmanager
    def locked(self):
        if os.name == 'nt':
            with installation_lock(self.root):
                yield
            return
        import fcntl
        with (self.root / '.upload.lock').open('a+b') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def entry(self, key):
        if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{32}', key):
            raise ValueError('Invalid media ID')
        return self.root / key

    def record(self, key):
        directory = self.entry(key)
        try:
            info = json.loads((directory/'info.json').read_bytes())
        except FileNotFoundError:
            raise ValueError('Media not found') from None
        return directory, info

    def action(self, host, args):
        if not host:
            raise PermissionError('Authentication required')
        action = args.get('action')
        self.root.mkdir(exist_ok=True)
        if action in ('attach', 'attachments'):
            return self.attachments(args)
        with self.locked():
            if action == 'begin_upload':
                return self.begin(host, args)
            directory, info = self.record(args.get('uploadId') or args.get('mediaId'))
            if action in ('stat', 'read'):
                if not info['complete']:
                    raise ValueError('Media not committed')
                if action == 'stat':
                    return self.status(directory, info)
                with (directory/'content').open('rb') as f:
                    f.seek(self.offset(args, info['size'] - 1))
                    return {**self.status(directory, info), 'offset': f.tell(),
                            'base64': base64.b64encode(f.read(CHUNK)).decode('ascii')}
            if host != info['owner']:
                raise PermissionError('Upload belongs to another identity')
            if action == 'abort_upload':
                if not info['complete']:
                    self.remove(directory)
                return {'aborted': not info['complete']}
            if info['complete'] and action in ('finish_upload', 'upload_status'):
                return self.status(directory, info)
            file = directory/'content'
            if action == 'upload_chunk':
                self.append(file, info, args)
            elif action == 'finish_upload':
                self.finish(file, info)
                info['complete'] = True
                atomic_json(directory/'info.json', info)
            elif action != 'upload_status':
                raise ValueError('Unknown media action')
            return self.status(directory, info)

    def attachments(self, args):
        section = args.get('section')
        target = args.get('objectId') or ''
        sections = {'tables','rewrites','motions','reports','breakdowns','docs','documents','schedule','tools','browser-users','stcomp'}
        if section not in sections or not isinstance(target, str) or not re.fullmatch(r'[A-Za-z0-9_-]{0,100}', target):
            raise ValueError('Unknown attachment destination')
        key = section + ':' + target
        path = self.root/'attachments.json'
        with self.locked():
            state = json.loads(path.read_bytes()) if path.exists() else {}
            entries = state.get(key, [])
            if args.get('action') == 'attach':
                directory, info = self.record(args.get('mediaId'))
                if not info['complete']:
                    raise ValueError('Media not committed')
                if directory.name not in entries:
                    state[key] = [*entries, directory.name]
                    atomic_json(path, state)
                    entries = state[key]
            files = []
            for ident in entries:
                directory, info = self.record(ident)
                files.append(self.status(directory, info))
            return {'files': files}

    def begin(self, host, args):
        name, size, digest = args.get('filename'), args.get('size'), args.get('sha256')
        ext = Path(name).suffix.lower() if isinstance(name, str) else ''
        if ext not in FORMATS or len(name) > 180 or re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
            raise ValueError('Invalid media filename or unsupported extension')
        if type(size) is not int or not 0 < size <= MAX_BYTES:
            raise ValueError('File size must be between 1 byte and 512 MiB')
        if not (digest is None and host == 'web') and (not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest)):
            raise ValueError('Expected SHA-256 in lowercase hexadecimal')
        for candidate in self.root.glob('*/info.json'):
            saved = json.loads(candidate.read_bytes())
            file = candidate.parent/'content'
            if not saved['complete'] and time.time() - file.stat().st_mtime > TTL:
                self.remove(candidate.parent)
            elif digest is not None and (saved['owner'], saved['filename'], saved['size'], saved['sha256']) == (host, name, size, digest):
                return self.status(candidate.parent, saved)
        directory = self.entry(secrets.token_hex(16))
        directory.mkdir()
        (directory/'content').touch()
        info = {'owner':host, 'filename':name, 'size':size, 'sha256':digest,
                'mime':FORMATS[ext][0], 'complete':False}
        atomic_json(directory/'info.json', info)
        return self.status(directory, info)

    @staticmethod
    def status(directory, info):
        result = {key:info[key] for key in ('filename','size','sha256','mime','complete')}
        result.update(uploadId=directory.name, offset=(directory/'content').stat().st_size, chunkBytes=CHUNK)
        if info['complete']:
            result.update(mediaId=directory.name, url=URL+directory.name)
        return result

    @staticmethod
    def remove(directory):
        (directory/'info.json').unlink()
        (directory/'content').unlink()
        directory.rmdir()

    @staticmethod
    def offset(args, maximum):
        offset = args.get('offset')
        if type(offset) is not int or not 0 <= offset <= maximum:
            raise ValueError('Invalid offset')
        return offset

    def append(self, file, info, args):
        encoded = args.get('base64')
        if not isinstance(encoded, str) or len(encoded) > 4*((CHUNK+2)//3):
            raise ValueError('Chunk too large')
        chunk = base64.b64decode(encoded, validate=True)
        with file.open('r+b') as handle:
            current = handle.seek(0, 2)
            offset = self.offset(args, current)
            if not chunk or len(chunk) > CHUNK or offset + len(chunk) > info['size']:
                raise ValueError('Invalid chunk size')
            if offset < current:
                handle.seek(offset)
                if offset + len(chunk) > current or handle.read(len(chunk)) != chunk:
                    raise ValueError('Chunk differs from saved data')
            else:
                handle.write(chunk)

    @staticmethod
    def finish(file, info):
        if file.stat().st_size != info['size']:
            raise ValueError('Upload incomplete')
        with file.open('rb') as stream:
            check = FORMATS[Path(info['filename']).suffix.lower()][1]
            if not check(stream.read(4096)):
                raise ValueError('Media format does not match filename')
            stream.seek(0)
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if info['sha256'] is not None and digest != info['sha256']:
                raise ValueError('SHA-256 mismatch')
            info['sha256'] = digest
