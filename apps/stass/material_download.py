"""Read-only snapshots of audio and fonts explicitly shared with a paired IDE."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from client_auth import HOSTS
from runtime_state import RuntimeState

CHUNK = 256 * 1024
EXTENSIONS = {'.wav', '.mp3', '.m4a', '.ttf', '.otf', '.ttc'}


def share(directory, host, source, name):
    if host not in HOSTS or Path(name).suffix.lower() not in EXTENSIONS:
        raise ValueError("Select a paired IDE and an audio or font filename")
    if re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or len(name) > 180:
        raise ValueError("Expected a filename without a path")
    parent = directory / host
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp) / 'snapshot'
        stage.mkdir()
        blob = stage / 'content'
        shutil.copyfile(source, blob)
        with blob.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        info = {'name': name, 'sha256': digest, 'size': blob.stat().st_size}
        if not info['size']:
            raise ValueError("Empty material")
        # Include the display name so content can be shared under distinct names.
        ident = hashlib.sha256((digest + '/' + name).encode()).hexdigest()
        info['id'] = ident
        (stage / 'metadata.json').write_text(json.dumps(info, ensure_ascii=False), encoding='utf8')
        dest = parent / ident
        try:
            stage.rename(dest)
        except OSError:
            if not dest.is_dir() or json.loads((dest/'metadata.json').read_bytes()) != info:
                raise
    return info


def dispatch(directory, host, args):
    if host not in HOSTS:
        raise PermissionError("A paired IDE credential is required")
    parent = directory / host
    action = args.get('action', 'list')
    if action == 'list':
        return {'files': [json.loads(p.read_bytes()) for p in sorted(parent.glob('*/metadata.json'))
                          if re.fullmatch('[0-9a-f]{64}', p.parent.name)]}
    if action == 'relay_helper':
        return {'filename': 'fetch_material.py', 'source': Path(__file__).with_name('fetch_material.py').read_text(encoding='utf8')}
    ident = args.get('id')
    if action != 'read' or not isinstance(ident, str) or not re.fullmatch('[0-9a-f]{64}', ident):
        raise ValueError("Expected list, relay_helper or read with a listed file id")
    folder = parent / ident
    if not (folder/'metadata.json').is_file():
        raise ValueError("File is not shared with this IDE")
    info = json.loads((folder/'metadata.json').read_bytes())
    offset = args.get('offset', 0)
    if type(offset) is not int or not 0 <= offset < info['size']:
        raise ValueError("Offset outside file")
    with (folder/'content').open('rb') as stream:
        stream.seek(offset)
        chunk = stream.read(CHUNK)
    return {**info, 'offset': offset, 'base64': base64.b64encode(chunk).decode('ascii')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True, help="Installed Studio root")
    parser.add_argument('--host', choices=HOSTS, required=True)
    parser.add_argument('--name', help="Filename to show the recipient")
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    registry = json.loads((args.root/'config/clients.json').read_bytes())
    if args.host not in registry:
        parser.error("Host is not paired")
    data = Path(RuntimeState(args.root).read()['dataRoot'])
    print(json.dumps(share(data/'shared-materials', args.host, args.source, args.name or args.source.name), ensure_ascii=False))
