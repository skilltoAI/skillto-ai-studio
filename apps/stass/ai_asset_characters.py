"""Local character references, imported as one record through MCP."""
import base64
import binascii
import hashlib
import os
import re
import tempfile
from pathlib import Path

from ai_asset_local import stable_id

LIBRARY = 'character'
DEFAULT_ID = stable_id('local-topic', '缺省', LIBRARY, '')
FIELDS = {'turnaround': 'image', 'expressions': 'image', 'voice': 'audio'}
FORMATS = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
           '.webp': 'image/webp', '.mp3': 'audio/mpeg', '.wav': 'audio/wav'}
MAX_BYTES = 16 * 1024 * 1024


def default_topic():
    return {'id': DEFAULT_ID, 'title': '缺省', 'library': LIBRARY, 'parentId': None}


def attachment(field, value):
    if not isinstance(value, dict):
        raise ValueError('素材需要文件名和 base64 内容')
    name, payload = value.get('filename'), value.get('base64')
    if not isinstance(name, str) or not 1 <= len(name) <= 255 or re.search(r'[\\/:\x00-\x1f]', name):
        raise ValueError('请提供素材文件名，不带路径')
    ext = Path(name).suffix.lower()
    mime = FORMATS.get(ext, '')
    if not mime.startswith(FIELDS[field] + '/') or not isinstance(payload, str) or len(payload) > 4*((MAX_BYTES+2)//3):
        raise ValueError('素材类型或大小不符合角色库要求')
    try:
        data = base64.b64decode(payload, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError('无效的素材 base64') from exc
    signature = {
        '.png': data.startswith(b'\x89PNG\r\n\x1a\n'),
        '.jpg': data.startswith(b'\xff\xd8\xff'),
        '.jpeg': data.startswith(b'\xff\xd8\xff'),
        '.webp': data.startswith(b'RIFF') and data[8:12] == b'WEBP',
        '.wav': data.startswith(b'RIFF') and data[8:12] == b'WAVE',
        '.mp3': data.startswith(b'ID3') or len(data) >= 2 and data[0] == 255 and data[1] & 224 == 224,
    }
    if not data or len(data) > MAX_BYTES or not signature[ext]:
        raise ValueError('素材内容和文件类型不符')
    digest = hashlib.sha256(data).hexdigest()
    if value.get('sha256', digest) != digest:
        raise ValueError('素材 SHA-256 校验失败')
    return {'filename': name, 'sha256': digest, 'mime': mime, 'size': len(data)}, data


def media_path(store, asset):
    ext = Path(asset['filename']).suffix.lower()
    return store.ROOT / 'ai-character-media' / (asset['sha256'] + ext)


def import_character(args, store, path, data):
    from ai_asset_topics import local_record, named, timestamp

    if args.get('scope', 'local') != 'local' or args.get('library', LIBRARY) != LIBRARY:
        raise ValueError('角色导入仅支持当前实例的个人角色库')
    topics = data.setdefault('localTopics', [])
    items = data.setdefault('localItems', [])
    topic_id = args.get('topicId') or DEFAULT_ID
    if topic_id != DEFAULT_ID:
        local_record(topics, topic_id, LIBRARY)
    title = named(args.get('title'), 200, '角色名')
    feature = named(args.get('featureName'), 8, '角色特征名')
    key = named(args.get('itemKey'), 100, '条目键')
    assets = args.get('media')
    if not isinstance(assets, dict) or not assets.keys() <= FIELDS.keys() or 'turnaround' not in assets:
        raise ValueError('需要角色三视图，表情图和声音参考使用各自字段')
    prepared = {field: attachment(field, value) for field, value in assets.items()}
    if sum(len(content) for _, content in prepared.values()) > MAX_BYTES:
        raise ValueError('单次角色导入素材合计不得超过 16 MiB')
    ident = stable_id('topic-item', topic_id, key)
    if ident in data.get('removedItems', []):
        raise ValueError('此条目键已删除，请使用新键')
    metadata = {field: record for field, (record, _) in prepared.items()}
    row = {'id': ident, 'library': LIBRARY, 'topicId': topic_id, 'title': title, 'featureName': feature,
           'media': metadata, 'references': [], 'playback': 'none', 'filename': '',
           'createdAt': timestamp()}
    existing = next((item for item in items if item['id'] == ident), None)
    if existing:
        if any(existing.get(k) != row[k] for k in ('title', 'featureName', 'media', 'topicId')):
            raise ValueError('同一个条目键已有不同内容')
        row = existing
    if not args.get('dryRun') and not existing:
        directory = store.ROOT / 'ai-character-media'
        directory.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as staging:
            for field, (record, content) in prepared.items():
                target = media_path(store, record)
                if not target.exists():
                    staged = Path(staging) / field
                    staged.write_bytes(content)
                    os.replace(staged, target)
        if topic_id == DEFAULT_ID and not any(topic['id'] == DEFAULT_ID for topic in topics):
            topics.append(default_topic())
        items.append(row)
        data['history'].append(store.event('import_character', None, row))
        store.write_json(path, data)
    return {'item': row, 'created': not existing and not args.get('dryRun'),
            'dryRun': bool(args.get('dryRun'))}


def update_voice(args, store, path, data):
    from ai_asset_topics import local_record, timestamp
    from studio_media import StudioMedia

    if args.get('scope', 'local') != 'local' or args.get('library') != LIBRARY:
        raise ValueError('仅支持本机个人角色库')
    row = local_record(data.get('localItems', []), args.get('itemId'), LIBRARY)
    media = row['media']
    directory, upload = StudioMedia(store.ROOT).record(args.get('mediaId'))
    if not upload['complete'] or upload['mime'] not in ('audio/wav', 'audio/mpeg'):
        raise ValueError('请使用上传完成的 WAV 或 MP3')
    voice = {k: upload[k] for k in ('filename', 'size', 'mime', 'sha256')}
    updated = {**media, 'voice': voice}
    if sum(m['size'] for m in updated.values()) > MAX_BYTES:
        raise ValueError('角色素材合计不得超过 16 MiB')
    current = media.get('voice') or {}
    if 'expectedVoiceSha256' not in args or (
            current != voice and args['expectedVoiceSha256'] != current.get('sha256')):
        raise ValueError('请核对最新的角色声音摘要')
    source = directory / 'content'
    with source.open('rb') as stream:
        content = stream.read(voice['size'] + 1)
    if len(content) != voice['size'] or hashlib.sha256(content).hexdigest() != voice['sha256']:
        raise ValueError('声音文件校验失败')
    dry = bool(args.get('dryRun'))
    changed = current != voice
    after = {**row, 'media': updated}
    if changed and not dry:
        target = media_path(store, voice)
        target.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as staging:
            staged = Path(staging) / 'voice'
            staged.write_bytes(content)
            os.replace(staged, target)
        after['updatedAt'] = timestamp()
        data['history'].append(store.event('update_character_voice', dict(row), after))
        row.update(after)
        store.write_json(path, data)
    return {'item': after, 'changed': changed, 'dryRun': dry}


def read_media(store, ident, field):
    from ai_asset_library import dispatch

    if field not in FIELDS:
        return None
    row = next((item for item in dispatch({'action': 'catalog'}, store)['items']
                if item['id'] == ident and item['library'] == LIBRARY), None)
    return row.get('media', {}).get(field) if row else None
