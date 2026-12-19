"""Import an entitled delivery through a paired STASS MCP connection."""
import asyncio
import base64
import hashlib
import json
from pathlib import Path
import re
from uuid import UUID


async def import_delivery(profile, source, meta, execute):
    if profile.get('connectionMode') == 'direct':
        profile = json.loads(Path(profile['profile']).read_text(encoding='utf-8'))
    if not profile.get('instanceId') and profile.get('connectionMode') != 'relay':
        raise ValueError('请先完成 Studio 配对')

    async def call(action, **fields):
        name = 'stcomp_action' if meta['library'] == 'stcomp' else 'ai_assets_action'
        args = {'arguments': {'action': action, **fields}}
        if profile.get('connectionMode') == 'relay':
            from relay_rpc import request
            _, result = await asyncio.to_thread(request, profile, 'call', name, args)
        else:
            _, result = await execute(profile, 'call', name, args)
        if result.get('isError') or result.get('is_error'):
            raise ValueError('Studio 拒绝了导入操作')
        return result.get('structuredContent') or json.loads(result['content'][0]['text'])

    return await transfer(source, meta, call)


async def transfer(source, meta, call):
    uid = str(UUID(meta['asset_uuid']))
    library = meta['library']
    size = source.stat().st_size
    with source.open('rb') as stream:
        checksum = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(chunk)
        digest = checksum.hexdigest()
    if size != meta['size'] or digest != meta['sha256']:
        raise ValueError('交付文件已变更')
    video = library == 'red-white'
    upload = dict(size=size, sha256=digest)
    topic = meta.get('topic')
    if video:
        if topic:
            row = (await call('get_topic', scope='local', library=library, topicId=topic))['topic']
            if not row.get('editable') or row['library'] != library:
                raise ValueError('需要个人红白模专题')
        else:
            params = dict(library=library, title='官网已购')
            await call('create_topic', dryRun=True, **params)
            topic = (await call('create_topic', **params))['topic']['id']
        upload.update(filename=uid + '.mp4', title=meta.get('title') or uid, prompt=meta.get('prompt') or '',
                      topicId=topic, itemKey=f'shop-{uid}-{digest[:16]}')
    elif library == 'stcomp' and meta.get('reviewedSha256') == digest:
        filename = meta.get('filename') or ''
        upload['filename'] = filename if re.fullmatch(r'[a-z][a-z0-9]{7}\.zip', filename) else 's' + digest[:7] + '.zip'
    else:
        raise ValueError('资产类型或审阅摘要不符')

    await call('begin_upload', dryRun=True, **upload)
    ticket = await call('begin_upload', **upload)
    key = ticket['uploadId' if video else 'id']
    if not ticket.get('complete'):
        chunk_size = ticket['chunkBytes' if video else 'maxChunk']
        offset = ticket['offset']
        if not 0 <= offset <= size or chunk_size <= 0:
            raise ValueError('上传断点无效')
        with source.open('rb') as stream:
            stream.seek(offset)
            while offset < size:
                chunk = stream.read(min(chunk_size, size - offset))
                if not chunk:
                    raise ValueError('交付文件不完整')
                response = await call('upload_chunk', uploadId=key, offset=offset,
                                      base64=base64.b64encode(chunk).decode('ascii'))
                offset += len(chunk)
                if response['offset'] != offset:
                    raise ValueError('上传回执不匹配')
        ticket = await call('finish_upload', uploadId=key)
    if video:
        item = (await call('get_item', scope='local', library=library, topicId=topic, itemId=key))['item']
        if item['mediaDigest'] != digest or item['id'] != key:
            raise ValueError('红白模入库回读失败')
        return dict(library=library, topicId=topic, itemId=key)
    if ticket['sha256'] != digest or ticket['id'] != key:
        raise ValueError('模板包校验失败')
    # "publish" is the existing STASS local render/acceptance job, never a marketplace operation.
    params = dict(packageAssetId=key, topic=topic or 'test')
    result = await call('publish', dryRun=True, **params)
    if 'item' not in result:
        result = await call('publish', **params)
    if 'jobId' in result:
        for _ in range(240):
            job = await call('job', jobId=result['jobId'])
            if job['state'] == 'ready':
                result = job['result']
                break
            if job['state'] not in ('queued', 'running'):
                raise ValueError('模板验收未通过')
            await asyncio.sleep(1)
        else:
            return dict(library=library, jobId=result['jobId'], pending=True)
    item = result['item']
    saved = await call('get', id=item['id'])
    if saved['archived'] or saved['template'] != item['template']:
        raise ValueError('模板入库回读失败')
    summary = dict(library=library, templateId=item['id'])
    if meta.get('createProject'):
        project = await call('project_create', templateId=item['id'])
        current = await call('project_get', projectId=project['id'])
        if current['id'] != project['id'] or current['revision'] != project['revision']:
            raise ValueError('模板工程回读失败')
        summary.update(projectId=current['id'], revision=current['revision'])
    return summary
