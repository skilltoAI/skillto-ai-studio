"""Resolve files from current STASS page objects; requests contain object IDs only."""
import base64
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

from client_auth import HOSTS
from material_download import CHUNK


def confined(root, path):
    root = root.resolve()
    path = path.resolve()
    return path if path.is_relative_to(root) and path.is_file() else None


def page_reference(data, key, label, value):
    import legacy_assets
    if not isinstance(value, str):
        return
    from studio_media import StudioMedia, URL
    if value.startswith(URL):
        store = StudioMedia(data)
        try:
            folder, info = store.record(value[len(URL):])
        except ValueError:
            return
        if info['complete']:
            yield key, info['filename'], label, confined(store.root, folder/'content')
        return
    name = value.removeprefix('/STASS/').removeprefix('/')
    if not name.startswith(legacy_assets.FAMILIES):
        return
    try:
        rel = legacy_assets.relative(name)
        path = legacy_assets.safe_file(data/'legacy-assets', rel)
    except (ValueError, OSError):
        return
    yield key, rel.name, label, path if path.is_file() else None


def rewrite_files(rewrites, page_id, data):
    import rewrite_voice
    state = rewrites.dispatch({'action': 'list'}, include_history=False)
    manuscript = rewrites.find(state['manuscripts'], page_id, '稿件')
    for index, asset in enumerate(manuscript.get('assets', [])):
        yield from page_reference(data, f'asset:{index}', asset.get('label') or '画面素材', asset.get('url'))
    for version in manuscript.get('transcriptVersions', []):
        audio = version.get('voiceAudio') or {}
        for index, attachment in enumerate([audio, *(audio.get('segments') or [])]):
            url = attachment.get('url', '')
            prefix = '/assets/rewrite-audio/'
            if not url.startswith(prefix):
                continue
            filename = url[len(prefix):]
            vid = version['id']
            if not re.fullmatch(r'(?:rewrite|import)_' + re.escape(page_id+'_'+vid) + r'_[0-9a-f]{12}(?:_[0-9a-f]{64})?\.wav', filename):
                continue
            path = rewrite_voice.audio_path(filename)
            label = attachment.get('label') or ('首段' if audio.get('segments') else '口播')
            yield f'{vid}:{index}', filename, f'{vid} · {label}', confined(rewrite_voice.VOICE_ROOT, path)


def font_file(fields, roots):
    for field in ('exportPath', 'path'):
        value = fields.get(field)
        if not isinstance(value, str) or not value:
            continue
        for candidate in value.splitlines():
            raw = Path(candidate.strip())
            if not raw.is_absolute() or raw.suffix.lower() not in {'.ttf','.otf','.ttc'}:
                continue
            # Check the path lexically before touching it (in particular UNC paths).
            for root in roots:
                if raw.is_relative_to(root):
                    path = confined(root, raw)
                    if path:
                        with path.open('rb') as f:
                            if f.read(4) in (b'\x00\x01\x00\x00', b'OTTO', b'ttcf', b'true'):
                                return path
    return None


def table_files(tables, page_id, host, data):
    from uuid import UUID
    if str(UUID(page_id)) != page_id:
        raise ValueError('Invalid table ID')
    with tables.locked():
        catalog = tables.catalog()
        if not any(t['id'] == page_id for kb in catalog['knowledgeBases'] for p in kb['projects'] for t in p['tables']):
            raise ValueError('Table is not in this workspace')
        table = tables.load_table(page_id)
    config = data/'shared-materials'/'page-sources.json'
    grants = json.loads(config.read_bytes()) if config.is_file() else {}
    fields = {f.get('name') for f in table['fields']}
    font_table = {'name','family','exportPath'} <= fields
    roots = [Path(p) for p in grants.get(host, {}).get('fontRoots', [])] if font_table else []
    for row in table['rows']:
        rid = row['id']
        fields = row.get('fields', {})
        label = str(fields.get('name') or rid)
        if roots:
            path = font_file(fields, roots)
            yield rid+':font', path.name if path else 'font', label, path
        for key, value in fields.items():
            yield from page_reference(data, rid+':field:'+key, label+' · '+key, value)
        for i, media in enumerate(row.get('media') or []):
            if isinstance(media, dict):
                for role in ('src','poster'):
                    yield from page_reference(data, f'{rid}:media:{i}:{role}', media.get('label') or role, media.get(role))



def asset_files(store, page_id):
    import ai_asset_characters as characters
    import ai_asset_library as library
    import ai_asset_local as local
    if not re.fullmatch('[a-f0-9]{24}', page_id):
        raise ValueError('Invalid local asset ID')
    video = library.get_local_asset(page_id, store)
    if video:
        media = store.ROOT/'ai-asset-media'
        yield 'video', video.get('filename') or page_id+'.mp4', '视频', confined(media, local.video_path(store,page_id))
        yield 'cover', page_id+'.jpg', '封面', confined(media, local.cover_path(store,page_id))
        return
    for field in characters.FIELDS:
        item = characters.read_media(store, page_id, field)
        if item and re.fullmatch('[a-f0-9]{64}', item.get('sha256','')):
            path = characters.media_path(store, item)
            yield field, item['filename'], field, confined(store.ROOT/'ai-character-media',path)


@lru_cache(maxsize=512)
def digest(path, stamp):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def dispatch(args, host, tables, rewrites, data):
    if host not in HOSTS:
        raise PermissionError('Paired IDE required')
    page_id = args.get('pageId')
    if not isinstance(page_id, str) or len(page_id) > 100:
        raise ValueError('pageId is required')
    page = args.get('page')
    if page == 'rewrite':
        files = rewrite_files(rewrites, page_id, data)
    elif page == 'table':
        files = table_files(tables, page_id, host, data)
    elif page == 'asset':
        files = asset_files(tables, page_id)
    else:
        raise ValueError('Expected page rewrite, table or asset')
    read = args['action'] == 'read_page'
    result = []
    for key, name, label, path in files:
        if read and key != args.get('id'):
            continue
        info = {'id':key, 'name':name, 'label':label, 'available':bool(path)}
        if path:
            st = path.stat()
            info.update(size=st.st_size, sha256=digest(path,(st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino)))
        if not read:
            result.append(info)
            continue
        if not path:
            raise ValueError('Original file unavailable')
        offset = args.get('offset',0)
        if type(offset) != int or not 0 <= offset < info['size']:
            raise ValueError('Offset outside file')
        with path.open('rb') as stream:
            stream.seek(offset)
            return {**info,'offset':offset,'base64':base64.b64encode(stream.read(CHUNK)).decode('ascii')}
    if read:
        raise ValueError('Attachment is not on this page')
    return {'files':result}
