"""Paired STASS operations bound to the installed INT private-operations contract."""
import argparse
import asyncio
import base64
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener


ROOT = '私域运营'
TABLES = {'products': 'AI资产商品', 'courses': '课程知识库'}
PRODUCT = ('short_video_title', 'short_video_script', 'poster_url', 'promotion',
           'short_video_publish_date', 'deliverables', 'product_url', 'wake_word', 'bargaining_response')
COURSE = ('course_title', 'knowledge_base_url', 'notes')
TOOLS = {'table_workspace', 'table_define', 'table_query', 'table_save_row'}
POSTER = re.compile(r'https://www\.skillto\.ai/resources/upload/images/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.[A-Za-z0-9]+')


def require(value, message):
    if not value:
        raise ValueError(message)


def contract(skill, kind):
    spec = (skill/'SKILL.md').read_text(encoding='utf-8-sig')
    require(re.search(r'^name: skillto-int-skill-product\s*$', spec, re.M), 'INT 商品技能不匹配')
    text = (skill/'references/private-operations.md').read_text(encoding='utf-8-sig')
    require(all('`'+t+'`' in text for t in TOOLS | {'asset_upload_resource'}), 'INT 私域工具合同不完整')
    if kind == 'products':
        fields = re.findall(r'^\| ([^|]+?) \| `(\w+)` \| (text|image|date)[， ]', text, re.M)
        require(tuple(key for _, key, _ in fields) == PRODUCT, 'INT 商品字段不匹配')
        require([t for _, _, t in fields] == ['text','text','image','text','date'] + ['text']*4,
                'INT 商品字段类型不匹配')
    else:
        fields = [(label, key, 'text') for key, label in zip(COURSE, ('课程名称','知识库链接','备注'))]
        require(all('`'+key+'`' in text for key in COURSE), 'INT 课程字段不匹配')
    schema = [dict(name=key, label=label, type=t) for label, key, t in fields]
    if kind == 'products':
        schema.extend([
            dict(name='order_pitch', label='下单引导话术', type='text', defaultVisible=True),
            dict(name='limited_offer_pitch', label='限时促销话术模板', type='text', defaultVisible=True),
        ])
    return schema


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def mime(raw):
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if raw.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if raw.startswith(b'RIFF') and raw[8:12] == b'WEBP':
        return 'image/webp'
    raise ValueError('需要 PNG、JPEG 或 WebP 图片')


def verify_poster(url, original=None):
    require(POSTER.fullmatch(url), '仅接受官网无签名的公网海报图片地址')
    request = Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; Skillto-AI-Studio/1.0)', 'Accept': 'image/*'})
    with build_opener(NoRedirect()).open(request, timeout=20) as response:
        raw = response.read(16*1024*1024+1)
        require(response.status == 200 and len(raw) <= 16*1024*1024 and
                response.headers.get_content_type() == mime(raw), '公网海报校验失败')
    require(original is None or raw == original, '公网海报与上传内容不一致')
    return hashlib.sha256(raw).hexdigest()


def upload(cli, path):
    # Only the free public resource tool is allowed. Never bind or publish a product.
    def run(*args):
        p = subprocess.run(['node', str(cli), '--env', 'production', '--json', '--no-open',
                            '--catalog-only', *args], capture_output=True, timeout=120)
        require(p.returncode == 0, '上传或发现失败，先回读素材库，勿重发')
        return json.loads(p.stdout)
    tools = run('tools:list')['tools']
    tool = next((t for t in tools if t['name'] == 'asset_upload_resource'), None)
    require(tool and (tool.get('annotations') or {}).get('billingHint') in (None, 'free')
            and not (tool.get('_meta') or {}).get('skillto.ai/quoteRequired'), '上传工具不可用或需要报价')
    require(0 < path.stat().st_size <= 4*1024*1024, '大图请使用 INT 分块上传并复用回执')
    raw = path.read_bytes()
    payload = dict(filename=path.name, mime_type=mime(raw), expected_type='image',
                   content_base64=base64.b64encode(raw).decode())
    schema = tool['inputSchema']
    require(set(schema.get('required', [])) <= payload.keys() <= schema['properties'].keys(), '上传参数不匹配')
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp)/'upload.json'
        f.write_text(json.dumps(payload), encoding='utf-8')
        response = run('tools:call', tool['name'], '--args-file', str(f))
    require(not response.get('isError'), '上传状态未确认，先回读，勿重发')
    data = response.get('structuredContent') or json.loads(response['content'][0]['text'])
    url = data['url']
    if url.startswith('/upload/images/'):
        url = 'https://www.skillto.ai/resources' + url
    elif url.startswith('/resources/upload/images/'):
        url = 'https://www.skillto.ai' + url
    return dict(poster_url=url, sha256=verify_poster(url, raw), asset_uuid=data.get('asset_uuid'))


def normalize(values, allowed):
    require(isinstance(values, dict) and values and values.keys() <= allowed, '字段为空或超出当前表定义')
    values = values.copy()
    if 'deliverables' in values:
        items = values['deliverables']
        require(isinstance(items, list) and all(isinstance(s, str) and '\n' not in s and '\r' not in s
                                               for s in items), '交付物需传单行字符串列表')
        values['deliverables'] = '\n'.join(s.strip() for s in items if s.strip())
    require(all(isinstance(v, str) for v in values.values()), '字段值必须为文本')
    day = values.get('short_video_publish_date')
    if day:
        require(date.fromisoformat(day).isoformat() == day, '发布日期应为 YYYY-MM-DD')
    if values.get('product_url'):
        require(re.fullmatch(r'https://www\.skillto\.ai/s/[a-zA-Z0-9_-]+', values['product_url']), '商品链接无效')
    if values.get('knowledge_base_url'):
        require(re.fullmatch(r'https://[^/@\s?#]+(?:/[^\s]*)?', values['knowledge_base_url']), '知识库链接无效')
    if values.get('poster_url'):
        verify_poster(values['poster_url'])
    return values


def record(row):
    fields = row['fields'].copy()
    if 'deliverables' in fields:
        fields['deliverables'] = (fields['deliverables'] or '').splitlines()
    return dict(id=row['id'], serial=row.get('serial'), fields=fields)


async def operate(call, req, schema):
    action, kind = req['action'], req['table']
    title = req.get('name') or TABLES[kind]
    init = action == 'init'
    catalog = await call('table_workspace', action='list')
    items, parent = catalog['knowledgeBases'], {}
    for level, name, children, key in [('knowledge_base', ROOT, 'projects', 'knowledgeBaseId'),
                                       ('project', ROOT, 'tables', 'projectId'), ('table', title, None, None)]:
        matches = [item for item in items if item['name'] == name]
        require(len(matches) <= 1, '同名对象不唯一，停止操作')
        require(matches or init, '缺少目标库、项目或表，请先核对工作台')
        item = matches[0] if matches else await call('table_workspace', action='create', level=level, name=name, **parent)
        if key:
            parent[key], items = item['id'], item[children]
    tid = item['id']
    if action not in ('init', 'list', 'get', 'schema'):
        require(req.get('tableId') == tid, '写入须指定匹配的 tableId')
    fields = await call('table_define', tableId=tid)
    signature = lambda cols: [(f['name'], f['type']) for f in cols]
    wanted = signature(schema)
    compatible = [wanted[:n] for n in range(7, len(wanted) + 1)] if kind == 'products' else [wanted]
    if init and (not fields or signature(fields) in compatible) and len(fields) < len(schema):
        await call('table_define', tableId=tid, fields=fields+schema[len(fields):])
        fields = await call('table_define', tableId=tid)
    require(signature(fields) in compatible and (not init or signature(fields) == wanted), '表结构不匹配，未覆盖')
    info = dict(tableId=tid, name=title, fields=fields)
    if action in ('init', 'schema'):
        return info
    if action in ('rename', 'drop'):
        change = dict(action='rename', name=req.get('newName')) if action == 'rename' else dict(
            action='delete', cascade=req.get('cascade') is True)
        if action == 'rename':
            require(isinstance(change['name'], str) and change['name'].strip() and
                    not any(t['name'] == change['name'].strip() for t in items), '表名为空或已存在')
        await call('table_workspace', level='table', id=tid, **parent, **change)
        after = await call('table_workspace', action='list')
        found = [t['name'] for b in after['knowledgeBases'] for p in b['projects'] for t in p['tables'] if t['id']==tid]
        require(found == ([] if action=='drop' else [change['name'].strip()]), '表变更未确认')
        return dict(tableId=tid, names=found)
    async def rows():
        result = await call('table_query', tableId=tid)
        require(result['table']['id']==tid and result['count']==len(result['rows']), '回读不完整')
        return {r['id']:r for r in result['rows']}
    before = await rows()
    if action == 'list':
        return dict(tableId=tid, rows=[record(r) for r in before.values()])
    rid = req.get('rowId')
    require(action == 'create' or rid in before, '找不到指定行')
    if action == 'get':
        return record(before[rid])
    require(action in ('create','update','delete'), '不支持的操作')
    change = {}
    if action != 'delete':
        change['fields'] = normalize(req['fields'], {f['name'] for f in fields})
    if action != 'create':
        row = before[rid]
        change.update(rowId=rid, expectedMedia=row.get('media', []))
        if action == 'update':
            change['expectedFields'] = {key:row['fields'].get(key) for key in change['fields']}
    result = await call('table_save_row', action=action, tableId=tid, **change)
    after = await rows()
    if action == 'delete':
        require(result['deleted']==rid and rid not in after, '删除未确认')
        return {'deleted':rid}
    rid = result['id']
    require(rid in after and all(after[rid]['fields'].get(k)==v for k,v in change['fields'].items()), '写入未确认')
    return record(after[rid])


async def main(args):
    req = json.loads(args.request.read_text(encoding='utf-8-sig'))
    schema = contract(args.int_skill, req['table'])
    if req['action'] == 'upload-poster':
        require(req['table']=='products' and args.publish_image and args.cli, '需要明确授权公开图片和指定官网 CLI')
        return upload(args.cli, Path(req['file']))
    if req['action'] not in ('list','get','schema'):
        require(args.write, '写操作需要 --write')
    require(args.client and args.client.name=='client.py' and args.client.is_file() and args.profile, '需要配对的 STASS 客户端')
    sys.path.insert(0, str(args.client.resolve().parent))
    from client import connection
    from workspace_targets import selected_profile
    profile = selected_profile(args.profile.resolve(), json.loads(args.profile.read_text(encoding='utf-8')))
    async with connection(profile) as (_, session):
        require(TOOLS <= {t.name for t in (await session.list_tools()).tools}, '配对实例缺少表格工具')
        async def call(tool, **params):
            result = await session.call_tool(tool, params)
            flags = result.model_dump(mode='json', by_alias=True)
            require(not flags.get('isError', flags.get('is_error')), '工具执行失败，请先回读状态，不自动重试写入')
            content = [json.loads(c.text) for c in result.content]
            if tool == 'table_define':
                return content[0] if len(content)==1 and isinstance(content[0],list) else content
            return content[0]
        return await operate(call, req, schema)


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('request','int-skill','client','profile','cli'):
        parser.add_argument('--'+name, type=Path, required=name in ('request','int-skill'))
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--publish-image', action='store_true')
    try:
        print(json.dumps(asyncio.run(main(parser.parse_args())), ensure_ascii=False))
    except Exception as error:
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        sys.exit(str(error) if type(error) is ValueError else '调用未完成，请核对依赖和目标并先回读状态，勿重复写入。')
