"""Download a shared Studio file on the remote IDE machine via its existing relay."""
import argparse
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import tempfile


def relay_tool(profile, tool):
    if profile.get('connectionMode') != 'relay':
        raise ValueError('Select the remote IDE connection profile in relay mode')
    token = Path(profile['hostTokenFile']).read_text().strip()
    def call(arguments):
        conn = http.client.HTTPConnection('127.0.0.1', profile['uiPort'], timeout=155)
        try:
            body = {'op': 'call', 'name': tool, 'arguments': {'arguments': arguments}}
            conn.request('POST', '/rpc', json.dumps(body), {'Authorization': 'Bearer ' + token})
            response = conn.getresponse()
            reply = json.loads(response.read())
            if response.status != 200:
                raise ValueError(reply.get('error', 'Relay request failed'))
            result = reply['result']
            if result.get('isError') or result.get('is_error'):
                raise ValueError(result['content'][0]['text'])
            return reply['instance'], json.loads(result['content'][0]['text'])
        finally:
            conn.close()

    return call


def fetch(profile, ident, output, page=None, page_id=None, media=False):
    call = relay_tool(profile, 'studio_media_action' if media else 'studio_material_action')
    if bool(page) != bool(page_id):
        raise ValueError('--page and --page-id must be provided together')
    scope = {'page': page, 'pageId': page_id} if page else {}
    if media:
        instance, info = call({'action':'stat','mediaId':ident})
    else:
        instance, catalog = call({**scope, 'action': 'page_files' if page else 'list'})
        info = next((item for item in catalog['files'] if item['id'] == ident), None)
    if not info or not info.get('available', True):
        raise ValueError('ID absent from this IDE’s shared files')
    if output.exists():
        raise FileExistsError(output)
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / 'content'
        with stage.open('xb') as stream:
            while stream.tell() < info['size']:
                offset = stream.tell()
                current, chunk = call({**scope, 'action': 'read_page' if page else 'read',
                                       'mediaId' if media else 'id': ident, 'offset': offset})
                if current != instance or chunk['offset'] != offset or any(chunk[k] != info[k] for k in ('mediaId' if media else 'id', 'size', 'sha256')):
                    raise ValueError('Instance or file changed')
                data = base64.b64decode(chunk['base64'], validate=True)
                if not data or offset + len(data) > info['size']:
                    raise ValueError('Invalid chunk length')
                stream.write(data)
                digest.update(data)
        if digest.hexdigest() != info['sha256']:
            raise ValueError('File SHA-256 mismatch')
        # Windows rename is atomic and refuses an existing destination.
        if os.name == "nt":
            stage.rename(output)
        else:
            os.link(stage, output)
    return {'file': str(output), 'size': info['size'], 'sha256': info['sha256']}


def upload(call, source):
    with source.open('rb') as stream:
        size = os.fstat(stream.fileno()).st_size
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        instance, state = call({'action':'begin_upload','filename':source.name,'size':size,'sha256':digest})
        if state['complete']:
            return state
        key = state['uploadId']
        offset = state['offset']
        stream.seek(offset)
        while offset < size:
            block = stream.read(min(state['chunkBytes'],size-offset))
            if not block:
                raise ValueError('Local file changed during upload')
            current, reply = call({'action':'upload_chunk','uploadId':key,'offset':offset,
                                   'base64':base64.b64encode(block).decode('ascii')})
            if current != instance or reply['offset'] != offset + len(block):
                raise ValueError('Upload destination or offset changed')
            offset = reply['offset']
        current, result = call({'action':'finish_upload','uploadId':key})
        if current != instance or result['sha256'] != digest:
            raise ValueError('Upload destination or digest changed')
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True, type=Path, help='B: connection-codex.json or connection-claude.json')
    parser.add_argument('--id')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--upload', type=Path)
    parser.add_argument('--page', choices=['rewrite','table','asset'])
    parser.add_argument('--page-id')
    parser.add_argument('--media', action='store_true', help='Read a unified media resource ID')
    args = parser.parse_args()
    profile = json.loads(args.profile.read_bytes())
    if args.upload:
        result = upload(relay_tool(profile, 'studio_media_action'), args.upload)
    elif args.id and args.out:
        result = fetch(profile, args.id, args.out, args.page, args.page_id, args.media)
    else:
        parser.error('Provide --upload FILE or --id ID --out FILE')
    print(json.dumps(result, ensure_ascii=False))
