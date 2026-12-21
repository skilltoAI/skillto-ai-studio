"""STASS semantic service; program-owned modules, shared REST/MCP dispatch."""
import inspect
from ipaddress import ip_address
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
import uuid
from client_auth import authenticate
from typing import Any

from mcp.server import MCPServer
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.routing import Route
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit
from web_session import WebSessions
from lan_network import external_domains, external_https_origin

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ['STASS_DATA_ROOT']).resolve(strict=True)
TOKEN = Path(os.environ['STASS_TOKEN_FILE']).read_text(encoding='utf-8').strip()
ALLOWED_HOSTS = set(os.environ.get('STASS_ALLOWED_HOSTS','127.0.0.1:8080,localhost:8080').split(','))
EXTERNAL_HTTPS_CONFIG = os.environ.get('STASS_EXTERNAL_HTTPS_CONFIG')
EXTERNAL_HTTPS_ORIGIN = external_https_origin(os.environ.get('STASS_EXTERNAL_HTTPS_ORIGIN', ''))
identity_file = DATA / '.stass-instance'
try:
    with identity_file.open('x', encoding='utf-8') as identity:
        identity.write(str(uuid.uuid4()))
except FileExistsError:
    pass
INSTANCE = str(uuid.UUID(identity_file.read_text(encoding='utf-8').strip()))
if len(TOKEN) < 32:
    raise ValueError('STASS token must have at least 32 characters')
os.environ['SKILLTO_TABLE_ROOT'] = str(DATA)
for name in ('table', 'motion', 'workbench'):
    sys.path.insert(0, str(HERE/'modules'/name/'scripts'))
import server as tables
import rewrite_system as rewrites
import report_system as reports
import motion_http as motions
import workbench
import ai_asset_library
from ai_asset_characters import MAX_BYTES as MAX_CHARACTER_MEDIA_BYTES
import ai_asset_media
import material_download
import page_materials
from studio_media import StudioMedia
from video_covers import COVER_PATH, VideoCoverCache, source_url
from PIL import Image
from subprocess import SubprocessError
import ai_asset_topics
from stcomp_service import StCompService
from studio_serials import StudioSerials
from modules.radar.radar import Radar
from modules.today.today_service import Conflict as TodayConflict, NotFound as TodayNotFound, TodayService
import cloud_serials
stcomp = StCompService(DATA)
rewrites.TABLE_STORE = tables
if os.environ.get('STASS_DATA_SCHEMA') == '2':
    from rewrite_storage import FILENAME, RewriteStore
    rewrites.RECORD_STORE = RewriteStore(DATA / FILENAME)
    rewrites.RECORD_STORE.start()
reports.TABLE_CATALOG = tables.report_catalog
catalog_initialized = DATA / '.stass-catalog-initialized'
if not catalog_initialized.exists():
    tables.initialize_catalog()
    catalog_initialized.touch()

RELEASE_VERSION = os.environ.get('STASS_RELEASE_VERSION', 'development')
server = MCPServer('STASS', version=RELEASE_VERSION)
TOOLS = {name: (description, callback, tables.tool_schema(name, description, hints)['inputSchema'])
         for name, (description, callback, hints) in tables.TOOLS.items() if name.startswith('table_')}


def add_dict_tool(name, description, callback):
    TOOLS[name] = (description, callback, {'type':'object', 'properties':{'arguments':{'type':'object'}}, 'required':['arguments']})


def breakdown(args):
    workspace = workbench.workspace()
    action = args.get('action', 'list')
    if action == 'list': return {'records':workspace.items()}
    if action == 'get': return workspace.get(args['id'])
    if action == 'update': return workspace.patch(args)
    if action == 'download': return workspace.submit(args)
    raise ValueError('Unsupported breakdown action')


def raw_ai_assets(args):
    return ai_asset_library.dispatch(args, tables, stcomp, lambda: motions.dispatch({'action': 'catalog'}))


serials = StudioSerials(DATA, tables, raw_ai_assets, motions.dispatch, stcomp, reports,
                        rewrites, workbench, cloud_serials.resolve)
tables.RESERVE_SERIALS = serials.reserve_table_write


def ai_assets(args):
    return serials.asset_result(args, raw_ai_assets(args))


def with_table_serials(name, callback):
    def wrapped(args):
        return serials.table_result(name, args, callback(args))
    return wrapped


for table_tool, (description, callback, schema) in list(TOOLS.items()):
    TOOLS[table_tool] = (description, with_table_serials(table_tool, callback), schema)
TOOLS["stass_resolve"] = (
    "Resolve local STASP/STASR and skillto.ai STAPP/STAPR serials to authorized objects and URLs.",
    serials.resolve,
    {"type": "object", "properties": {"serials": {"type": "array", "items": {"type": "string"}}},
     "required": ["serials"]},
)


def with_action_serials(module, callback):
    def wrapped(args):
        return serials.action_result(module, args, callback(args))
    return wrapped


def material_action(args):
    host = cloud_serials.principal.get()
    if args.get('action') in ('page_files', 'read_page'):
        return page_materials.dispatch(args, host, tables, rewrites, DATA)
    return material_download.dispatch(DATA/'shared-materials', host, args)


today = TodayService(DATA, serials.registry, lambda ident: media_store.action("admin", {"action": "stat", "mediaId": ident}))
media_store = StudioMedia(DATA, today_target=today.require_attachment_target)


def material_video_url(media_id):
    media = media_store.action('rewrite', {'action': 'stat', 'mediaId': media_id})
    if not media['mime'].startswith('video/'):
        raise ValueError('最终完整视频必须为视频文件')
    return media['url']


rewrites.MATERIAL_VIDEO_LOOKUP = material_video_url
serials.today = today
serials.radar = Radar(DATA, serials.registry)
add_dict_tool("radar_action", "Topic radar. actions: overview, today, track(name), account(track,url,state,revision), remove, videos, ingest, iterate, publish(clusters), recompute, expand, queue, search_result, rate(track,kind=tables|expansionRows,id,revision,score=0.5..5 or null,note), run, quality(track,revision,warning,verifiedThrough), get. Writes support dryRun.", serials.radar.dispatch)


async def radar_api(request):
    from starlette.concurrency import run_in_threadpool
    try:
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 65536:
                return JSONResponse({"error":"请求过大"}, status_code=413)
        result = await run_in_threadpool(serials.radar.dispatch, json.loads(body), web=True)
        return JSONResponse(result, status_code=409 if result.get("error") else 200,
                            headers={"Cache-Control":"no-store"})
    except ValueError as exc:
        return JSONResponse({"error": str(exc)},status_code=400)



def today_mcp(args, *, team=False):
    host = cloud_serials.principal.get() or "unknown"
    return today.mcp(args, actor={"kind": "mcp", "host": host, "label": host}, team=team)


add_dict_tool("today_action", "Read Today overview, items, history, events and Gantt. Manage items, events and settings. Daily and weekly reports use report_calendar, get_report and save_report. Write actions accept dryRun and use revisions.",
              today_mcp)
add_dict_tool("team_action", "List, read, create, edit, deactivate, transfer or delete Today members. Write actions accept dryRun and use revisions.",
              lambda args: today_mcp(args, team=True))


async def today_api(request: Request):
    from starlette.concurrency import run_in_threadpool
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 1024 * 1024:
            return JSONResponse({"error": "今日请求过大"}, status_code=413)
        body.extend(chunk)
    try:
        args = json.loads(body)
        team = request.url.path.endswith("/team")
        actor = {"kind": "web", "host": "browser", "label": "网页"}
        result = await run_in_threadpool(today.dispatch, args, actor=actor, team=team)
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    except TodayConflict as exc:
        await run_in_threadpool(today.add_serials, {"current": exc.current})
        return JSONResponse({"error": "revision_conflict", "current": exc.current}, status_code=409)
    except TodayNotFound as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except (ValueError, KeyError, AttributeError) as exc:
        # JSON parse/type errors and validators must not echo submitted private fields.
        return JSONResponse({"error": str(exc) if type(exc) is ValueError else "无效的今日请求"}, status_code=400)


video_covers = VideoCoverCache(DATA / 'cache' / 'video-covers')
add_dict_tool('studio_media_action',
              'Upload original image, video or audio in chunks. For remote clients get the helper via studio_material_action relay_helper and run it with --profile CONNECTION --upload FILE. begin_upload needs filename, size, sha256; '
              'upload_chunk needs uploadId, offset, base64. Use upload_status, finish_upload and abort_upload '
              'with uploadId. stat and read take mediaId (read also takes offset). attach and attachments take section, optional objectId; attach also takes mediaId. Save the returned URL '
              'with the destination module tool.',
              lambda args: media_store.action(cloud_serials.principal.get(), args))


def table_video_cover(request: Request):
    try:
        source = source_url(request.query_params.get('source'))
    except ValueError:
        return Response(status_code=400)
    try:
        content = video_covers.get(source)
    except (OSError, ValueError, SubprocessError, Image.DecompressionBombError):
        return Response(status_code=404, headers={'Cache-Control': 'no-store'})
    return Response(content, media_type='image/jpeg',
                    headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, max-age=86400'})


async def studio_media_api(request: Request):
    from starlette.concurrency import run_in_threadpool
    try:
        if request.method == 'POST':
            content = bytearray()
            async for block in request.stream():
                if len(content) + len(block) > 750000:
                    return JSONResponse({'error': 'Media request too large'}, status_code=413)
                content.extend(block)
            args = json.loads(content)
            if not isinstance(args, dict):
                raise ValueError('Expected a JSON object')
            return JSONResponse(await run_in_threadpool(media_store.action, request.state.stass_client, args))
        ident = request.path_params['ident']
        info = await run_in_threadpool(media_store.action, request.state.stass_client,
                                       {'action': 'stat', 'mediaId': ident})
        return FileResponse(media_store.entry(ident)/'content', media_type=info['mime'],
                            filename=info['filename'] if request.query_params.get('download') == '1' else None,
                            headers={'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-store'})
    except PermissionError as exc:
        return JSONResponse({'error':str(exc)},status_code=403)
    except (ValueError, FileNotFoundError) as exc:
        return JSONResponse({'error':str(exc)},status_code=400 if request.method=='POST' else 404)


add_dict_tool('studio_material_action',
              'Download current page attachments: page_files takes page (rewrite/table/asset) and pageId '
              '(manuscript/table/local asset ID); returns file IDs, labels, availability and SHA-256. '
              'For these IDs pass --page and --page-id to the helper. read_page also takes id and offset. '
              'list/read still access individually shared snapshots. '
              'On a remote IDE, call relay_helper for the static Python downloader, save its source as fetch_material.py, '
              'and run it with --profile <this IDE connection JSON> --id <id> --out <new local file>. '
              'Use the helper to keep binary chunks out of the chat.',
              material_action)
add_dict_tool('rewrite_action', 'Read or edit manuscripts, analyses and storyboard versions. '
              'For 分镜&素材表 pass arguments {action:get_material_storyboard,id:manuscriptId} → '
              '{versions:[{id,label,tableId,sourceTranscriptVersionId}],activeVersionId,revision}. '
              'Writes require id and expectedRevision: prepare_material_storyboard adopts legacy tables, '
              'create_material_storyboard_version takes baseVersionId to clone or blank:true with '
              'sourceTranscriptVersionId, knowledgeBaseId and projectId; select_material_storyboard_version, '
              'rename_material_storyboard_version (+label), delete_material_storyboard_version (+confirm:true, '
              'detach only) take versionId. Use table_define/table_query/table_save_row/table_review on tableId. '
              'Set the final video with set_material_storyboard_video (id, versionId, expectedRevision, mediaId from studio_media_action; empty mediaId clears the link). '
              'Import version-bound PCM WAV with import_voice_wav (id, versionId, sourceTextHash, sha256, size, offset, base64, optional label; chunks up to 512 KiB).',
              with_action_serials("rewrites", rewrites.dispatch))
add_dict_tool('motion_action', 'Operate Motion catalog, tags, indexes and authorized production tasks.',
              with_action_serials("assets", motions.dispatch))
add_dict_tool('ai_assets_action', 'Read AI asset libraries (catalog, list_topics, get_topic, list_items, get_item) with scope all/local/official/server. Manage personal records (create_topic, update_topic, delete_topic, create_item, update_item, delete_item, rate_item), upload MP4s, set_cover, import_character (title, featureName, itemKey, optional topicId, media with turnaround/expressions/voice file bytes), update_character_voice (library character, itemId, committed WAV/MP3 mediaId, expectedVoiceSha256, dryRun) or ingest verified Feishu references.', ai_assets)
add_dict_tool('stcomp_action', 'Manage accepted StComp packages, semantic search, media uploads, project revisions and render jobs.', with_action_serials('stcomp', stcomp.call))
add_dict_tool('report_action', 'Operate report registry and Metabase content.', with_action_serials('reports', reports.dispatch))
add_dict_tool('breakdown_action', 'List, inspect or edit breakdowns; download requires explicit authorization.', with_action_serials('breakdowns', breakdown))


def register(name, description, callback, schema):
    def invoke(**kwargs):
        if name.endswith('_action'):
            return callback(kwargs['arguments'])
        return callback({key:value for key,value in kwargs.items() if value is not None})
    required = schema.get('required', [])
    parameters=[]
    for key, definition in schema['properties'].items():
        kind=definition.get('type')
        annotation={'object':dict, 'array':list, 'boolean':bool, 'number':float, 'integer':int, 'string':str}.get(kind,Any) if isinstance(kind,str) else Any
        parameters.append(inspect.Parameter(key,inspect.Parameter.KEYWORD_ONLY,annotation=annotation,
                                           default=inspect.Parameter.empty if key in required else None))
    invoke.__signature__=inspect.Signature(parameters)
    server.tool(name=name,description=description)(invoke)


for name, (description, callback, schema) in TOOLS.items():
    register(name, description, callback, schema)


if __name__ == "__main__" and sys.argv[1:] == ["--backfill-serials"]:
    print(json.dumps(serials.backfill(), ensure_ascii=False))
    raise SystemExit

SERVICE_STARTED = time.monotonic()


async def health(request):
    return JSONResponse({'service':'STASS','instanceId':INSTANCE,'pid':os.getpid(),'uptimeSeconds':int(time.monotonic()-SERVICE_STARTED),'launchId':os.environ.get('STASS_LAUNCH_ID'),'releaseCommit':os.environ.get('STASS_RELEASE_COMMIT'),'version':RELEASE_VERSION,'manifestSha256':os.environ.get('STASS_MANIFEST_SHA256'),'capabilities':list(TOOLS),
                         'edition':os.environ.get('STASS_RELEASE_EDITION', 'development'),
                         'workspaceSharing':1, 'lanBrowserLogin':1, 'lanAddress':os.environ.get('STASS_LAN_ADDRESS', ''),'networkWarning':os.environ.get('STASS_NETWORK_WARNING', ''),
                         'protocol':1,'dataSchema':int(os.environ.get('STASS_DATA_SCHEMA','1')),
                         'status':'development; UI and cutover pending'})


async def api(request: Request):
    name=request.path_params['tool']
    if name not in TOOLS:
        return JSONResponse({'error':'Unknown operation'},status_code=404)
    try:
        args=await request.json()
        if not isinstance(args,dict): raise ValueError('Expected object')
        from starlette.concurrency import run_in_threadpool
        result=await run_in_threadpool(TOOLS[name][1], args.get('arguments',{}) if name.endswith('_action') else args)
        return JSONResponse({'result':result})
    except (ValueError,KeyError,TypeError) as exc:
        return JSONResponse({'error':str(exc)},status_code=400)


from mcp.server.transport_security import TransportSecuritySettings
web_sessions = WebSessions(DATA / 'web-pairing.sqlite3')

def local_web(scope, host):
    peer = scope.get('client')
    return bool(peer and peer[0] in ('127.0.0.1','::1')
                and urlsplit('http://' + host).hostname in ('127.0.0.1','localhost','::1'))

def with_page_query(path, scope):
    query = scope.get('query_string', b'').decode('latin-1')
    return path + ('?' + query if query else '')


def paired_destination(request):
    target = request.query_params.get("returnTo", "")
    if target in ('/STASS/radar/', '/STASS/today/gantt') or re.fullmatch(r"/STASS/today/item/[0-9a-f-]{36}", target):
        query = [(key, value) for key, value in request.query_params.multi_items() if key != "returnTo"]
        return target + ("?" + urlencode(query) if query else "")
    return with_page_query('/STASS/', request.scope)


async def pair(request):
    if request.method == 'GET':
        if local_web(request.scope, request.headers['host']):
            return RedirectResponse(paired_destination(request),status_code=303)
        instruction = ('请向工作台管理员获取为当前局域网地址生成的有效配对码。' if request.url.scheme == 'http'
                       else '请向工作台管理员获取为当前地址生成的一次性配对码。')
        return HTMLResponse(f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Skillto.ai 个人工作台配对</title><h1>连接个人工作台</h1><p>{instruction}</p><form method="post"><label>配对码 <input name="code" autocomplete="off" required></label><button>连接</button></form></html>', headers={'Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; form-action 'self'; frame-ancestors 'none'"})
    if request.headers.get('origin') != str(request.base_url).rstrip('/'):
        return JSONResponse({'error':'Same-origin pairing required'},status_code=403)
    raw = await request.body()
    if len(raw)>1024: return JSONResponse({'error':'Pairing request too large'},status_code=413)
    try:
        token, max_age = await run_in_threadpool(
            web_sessions.exchange, parse_qs(raw.decode()).get('code', [''])[0],
            request.client.host if request.client else 'unknown', str(request.base_url).rstrip('/'),
        )
    except ValueError as exc:
        return JSONResponse({'error':str(exc)},status_code=400)
    response = RedirectResponse(paired_destination(request), status_code=303, headers={'Cache-Control': 'no-store'})
    response.set_cookie('stass_session', token, httponly=True, samesite='strict',
                        secure=request.url.scheme == 'https', path='/STASS/', max_age=max_age)
    return response

LOGIN_TICKET = '/STASS/pair/ticket'
LOGIN_BRIDGE = '/STASS/pair/bridge'
LOGIN_FINISH = '/STASS/pair/finish'
LOGIN_PATHS = {LOGIN_TICKET, LOGIN_BRIDGE, LOGIN_FINISH}


def launcher_origin(value):
    match = re.fullmatch(r'http://127[.]0[.]0[.]1:([1-9][0-9]{0,4})', value)
    return bool(match and int(match[1]) <= 65535)


async def launcher_login(request):
    origin = str(request.base_url).rstrip('/')
    sender = request.headers.get('origin', '')
    path = request.url.path
    headers = {'Cache-Control': 'no-store', 'Referrer-Policy': 'same-origin'}
    if request.url.scheme != 'http' or origin not in pairing_origins() or request.url.query:
        return JSONResponse({'error': '仅支持已配置的局域网地址'}, status_code=403, headers=headers)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 1024:
            return Response(status_code=413, headers=headers)
        body.extend(chunk)
    try:
        if path == LOGIN_TICKET:
            if sender or request.headers.get('x-stass-launcher') != '1':
                return Response(status_code=403, headers=headers)
            args = json.loads(body)
            if not isinstance(args, dict) or args.get('instanceId') != INSTANCE:
                raise ValueError('目标工作台身份已变化，请重新核对来源')
            bridge, code = args.get('bridge'), args.get('code')
            if not isinstance(bridge, str) or not launcher_origin(bridge) or not isinstance(code, str):
                raise ValueError('配对请求的本机地址或配对码无效')
            token = await run_in_threadpool(web_sessions.issue_ticket, code, request.client.host, origin, bridge)
            return JSONResponse({'ticket': token}, headers=headers)

        if request.headers.get('content-type', '').split(';')[0] != 'application/x-www-form-urlencoded':
            return Response(status_code=415, headers=headers)
        ticket = parse_qs(body.decode()).get('ticket', [''])[0]
        if path == LOGIN_BRIDGE:
            if not launcher_origin(sender):
                return Response(status_code=403, headers=headers)
            confirmation = await run_in_threadpool(web_sessions.use_ticket, ticket, sender, origin)
            nonce = secrets.token_urlsafe(16)
            headers['Content-Security-Policy'] = (f"default-src 'none'; script-src 'nonce-{nonce}'; "
                                                  "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            return HTMLResponse(
                '<!doctype html><meta charset="utf-8"><title>正在登录工作台</title>'
                f'<form method="post" action="{LOGIN_FINISH}"><input type="hidden" name="ticket" value="{confirmation}">'
                '<button>进入工作台</button></form>'
                f'<script nonce="{nonce}">document.forms[0].submit()</script>', headers=headers)
        if sender != origin:
            return Response(status_code=403, headers=headers)
        token, age = await run_in_threadpool(web_sessions.use_ticket, ticket, sender, origin,
                                             browser_token=request.cookies.get('stass_session', ''))
        response = RedirectResponse('/STASS/', status_code=303, headers=headers)
        response.set_cookie('stass_session', token, httponly=True, samesite='strict', path='/STASS/', max_age=age)
        return response
    except ValueError as exc:
        if path == LOGIN_TICKET:
            return JSONResponse({'error': str(exc) if not isinstance(exc, (UnicodeError, json.JSONDecodeError))
                                 else '登录请求格式错误'}, status_code=400, headers=headers)
        return HTMLResponse('<meta charset="utf-8"><p>登录票据已失效，请从启动器重新打开局域网工作台。</p>',
                            status_code=403, headers=headers)


def external_origins():
    try:
        domains = (external_domains(json.loads(Path(EXTERNAL_HTTPS_CONFIG).read_text(encoding='utf-8')))
                   if EXTERNAL_HTTPS_CONFIG else [{'origin': EXTERNAL_HTTPS_ORIGIN}])
        return {entry['origin'] for entry in domains if entry['origin']}
    except (OSError, ValueError):
        return set()


def pairing_origins():
    return sorted(external_origins() | {'http://' + host for host in ALLOWED_HOSTS
                  if urlsplit('http://' + host).hostname not in ('127.0.0.1', 'localhost', '::1')})


async def pair_code(request):
    if request.state.stass_client != 'admin' or not local_web(request.scope, request.headers['host']):
        return JSONResponse({'error': 'Local administrator required'}, status_code=403)
    headers = {'Cache-Control': 'no-store'}
    origins = pairing_origins()
    try:
        if request.method == 'GET':
            if len(origins) != 1:
                raise ValueError('请明确选择要配对的访问地址')
            result = await run_in_threadpool(web_sessions.issue, origins[0])
        else:
            raw = await request.body()
            if len(raw) > 4096:
                raise ValueError('配对管理请求过大')
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError('无效的配对管理请求')
            action = payload.get('action')
            if action == 'list':
                result = {'origins': origins, 'codes': await run_in_threadpool(web_sessions.list_codes)}
            elif action == 'share':
                origin = payload.get('origin')
                if origin not in origins or not origin.startswith('http://'):
                    raise ValueError('请先启用局域网服务')
                result = await run_in_threadpool(web_sessions.share, origin, payload.get('date'),
                                                 payload.get('id'), payload.get('renew') is True)
            elif action == 'issue':
                origin = payload.get('origin')
                if origin not in origins:
                    raise ValueError('该访问地址未配置或属于本机回环地址')
                result = await run_in_threadpool(
                    web_sessions.issue, origin, payload.get('expiresIn', 300),
                    username=payload.get('username'), duration=payload.get('duration'),
                )
            elif action == 'update':
                ident = payload.get('id')
                if not isinstance(ident, str):
                    raise ValueError('无效的配对码标识')
                result = await run_in_threadpool(
                    web_sessions.update, ident, payload.get('active'), payload.get('expiresIn'),
                    duration=payload.get('duration'),
                )
            else:
                raise ValueError('未知的配对管理操作')
        return JSONResponse(result, headers=headers)
    except ValueError as exc:
        return JSONResponse({'error': str(exc)}, status_code=400, headers=headers)


async def stcomp_api(request):
    from starlette.concurrency import run_in_threadpool
    chunks, length = [], 0
    async for chunk in request.stream():
        length += len(chunk)
        if length > 2 * 1024 * 1024:
            return JSONResponse({'error': 'StComp request too large'}, status_code=413)
        chunks.append(chunk)
    try:
        arguments = json.loads(b''.join(chunks))
        if arguments.get('action') in ('publish', 'project_accept_derivative'):
            raise ValueError('通过 STASS MCP 发布已审阅的 StComp 模板')
        return JSONResponse(await run_in_threadpool(with_action_serials('stcomp', stcomp.call), arguments))
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        return JSONResponse({'error': str(exc)}, status_code=400)


async def stcomp_media(request):
    try:
        path, mime = stcomp.file(request.path_params['kind'], request.path_params['resource'])
    except (ValueError, KeyError, OSError):
        return JSONResponse({'error':'StComp 资源不存在'}, status_code=404)
    return FileResponse(path, media_type=mime,
                        filename=path.name if mime == 'application/zip' else None,
                        headers={'X-Content-Type-Options':'nosniff'})


async def asset_topics_api(request):
    from starlette.concurrency import run_in_threadpool
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 256 * 1024:
            return JSONResponse({'error': 'Topic 请求过大'}, status_code=413)
        body.extend(chunk)
    try:
        args = json.loads(body)
        if not isinstance(args, dict) or args.get('action') not in ai_asset_topics.READS | ai_asset_topics.MUTATIONS:
            raise ValueError('无效的 Topic 操作')
        return JSONResponse(await run_in_threadpool(ai_assets, args))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        return JSONResponse({'error': str(exc)}, status_code=400)


from web_ui import create_endpoint
web_endpoint=create_endpoint(tables,rewrites,reports,motions,workbench,DATA,serials)
inner=server.streamable_http_app(streamable_http_path='/STASS/mcp',json_response=True,stateless_http=True,
    max_request_body_size=4 * ((MAX_CHARACTER_MEDIA_BYTES + 2) // 3) + 64 * 1024,
    transport_security=TransportSecuritySettings(allowed_hosts=list(ALLOWED_HOSTS),allowed_origins=['http://'+host for host in ALLOWED_HOSTS]+['https://'+host for host in ALLOWED_HOSTS]))
inner.router.routes.extend([Route('/STASS/health',health),Route('/STASS/api/v1/tools/{tool}',api,methods=['POST'])])
inner.router.routes.append(Route('/STASS/api/v1/radar/action', radar_api, methods=['POST']))
inner.router.routes.extend([Route('/STASS/api/v1/today/action', today_api, methods=['POST']),
                            Route('/STASS/api/v1/today/team', today_api, methods=['POST'])])
inner.router.routes.append(Route('/STASS/api/v1/ai-assets/media/{ident}', ai_asset_media.endpoint(tables), methods=['GET']))
inner.router.routes.append(Route('/STASS/api/v1/ai-assets/topics', asset_topics_api, methods=['POST']))
inner.router.routes.extend([Route('/STASS/api/v1/stcomp', stcomp_api, methods=['POST']),
                            Route('/STASS/stcomp-media/{kind}/{resource:path}', stcomp_media, methods=['GET','HEAD'])])
inner.router.routes.extend([Route('/STASS/api/v1/media',studio_media_api,methods=['POST']),
                            Route('/STASS/api/v1/media/{ident}',studio_media_api,methods=['GET','HEAD'])])
inner.router.routes.append(Route(COVER_PATH, table_video_cover, methods=['GET']))
inner.router.routes.extend(Route(path, launcher_login, methods=['POST']) for path in sorted(LOGIN_PATHS))
inner.router.routes.extend([Route('/STASS/pair',pair,methods=['GET','POST']),Route('/STASS/api/v1/pair-code',pair_code,methods=['GET','POST']),Route('/STASS/{path:path}',web_endpoint,methods=['GET','POST'])])
from contextlib import asynccontextmanager
original_lifespan=inner.router.lifespan_context
@asynccontextmanager
async def web_lifespan(application):
    async with original_lifespan(application):
        try: yield
        finally:
            from starlette.concurrency import run_in_threadpool
            await run_in_threadpool(web_endpoint.close)
inner.router.lifespan_context=web_lifespan


def external_proxy_url(host):
    return next((url for url in map(urlsplit, external_origins()) if url.netloc == host), None)


class Guard:
    def __init__(self, application):self.application=application
    async def __call__(self, scope, receive, send):
        if scope['type']=='http':
            headers=dict(scope['headers']);path=scope['path']
            host=headers.get(b'host',b'').decode()
            external = external_proxy_url(host) if host not in ALLOWED_HOSTS else None
            if external:
                peer = scope.get('client')
                if (not peer or peer[0] not in ('127.0.0.1', '::1') or
                        headers.get(b'x-forwarded-proto') != b'https' or
                        headers.get(b'x-forwarded-host') != headers[b'host'] or
                        b'tailscale-funnel-request' in headers):
                    return await JSONResponse({'error': 'Trusted HTTPS proxy required'}, status_code=403)(scope, receive, send)
                try:
                    forwarded = ip_address(headers.get(b'x-forwarded-for', b'').decode('ascii'))
                except ValueError:
                    return await JSONResponse({'error': 'Invalid proxy client address'}, status_code=403)(scope, receive, send)
                address = getattr(forwarded, 'ipv4_mapped', None) or forwarded
                if address.is_loopback or address.is_unspecified:
                    return await JSONResponse({'error': 'Invalid proxy client address'}, status_code=403)(scope, receive, send)
                scope = {**scope, 'scheme': 'https', 'client': (str(address), 0),
                         'server': (external.hostname, external.port or 443)}
            elif host not in ALLOWED_HOSTS:
                return await JSONResponse({'error':'Invalid host'},status_code=403)(scope,receive,send)
            web_path = (path.startswith('/STASS/') and path != '/STASS/mcp'
                        and path != '/STASS/api/v1/pair-code' and not path.startswith('/STASS/api/v1/tools/'))
            if external and not web_path:
                return await JSONResponse({'error': 'External HTTPS is for browser access'}, status_code=403)(scope, receive, send)
            origin=headers.get(b'origin',b'').decode()
            bridge_post = path == LOGIN_BRIDGE and not external and scope['method'] == 'POST' and launcher_origin(origin)
            if origin and origin != scope.get('scheme','http')+'://'+host and not bridge_post:
                return await JSONResponse({'error':'Invalid origin'},status_code=403)(scope,receive,send)
            if path not in LOGIN_PATHS and path not in ('/STASS/health','/STASS/pair'):
                authorization = '' if external else headers.get(b'authorization',b'').decode()
                is_admin = secrets.compare_digest(authorization,'Bearer '+TOKEN)
                client_id = 'admin' if is_admin else authenticate(os.environ.get('STASS_CLIENT_REGISTRY'), authorization[7:] if authorization.startswith('Bearer ') else '')
                if not client_id and path == '/STASS/mcp' and authorization.startswith('Bearer ws-'):
                    target_origin = 'http://' + host
                    if local_web(scope, host):
                        target_origin = next((o for o in pairing_origins() if o.startswith('http://')), '')
                    client_id = await run_in_threadpool(web_sessions.workspace_client, authorization[7:],
                                                        target_origin)
                cookies=SimpleCookie()
                try: cookies.load(headers.get(b'cookie',b'').decode())
                except Exception: pass
                if not client_id and 'stass_session' in cookies:
                    session_origin = scope.get('scheme', 'http') + '://' + host
                    if await run_in_threadpool(web_sessions.valid, cookies['stass_session'].value, session_origin):
                        client_id = 'web'
                if not external and not client_id and web_path and local_web(scope,host):
                    client_id='web'
                if client_id=='web' and (not web_path or headers.get(b'sec-fetch-site') in (b'cross-site',b'same-site')):
                    return await JSONResponse({'error':'Browser access requires a same-origin workbench request'},status_code=403)(scope,receive,send)
                if client_id=='web' and scope['method'] not in ('GET','HEAD','OPTIONS') and origin!=scope.get('scheme','http')+'://'+host:
                    return await JSONResponse({'error':'Same-origin request required'},status_code=403)(scope,receive,send)
                if not client_id:
                    if path=='/STASS/': return await RedirectResponse(with_page_query('/STASS/pair', scope))(scope,receive,send)
                    if scope["method"] == "GET" and (path in ("/STASS/radar/", "/STASS/today/gantt") or
                            re.fullmatch(r"/STASS/today/item/[0-9a-f-]{36}", path)):
                        query = [(key, value) for key, value in parse_qsl(scope["query_string"].decode("latin-1"))
                                 if key != "returnTo"]
                        query.append(("returnTo", path))
                        return await RedirectResponse("/STASS/pair?" + urlencode(query))(scope,receive,send)
                    return await JSONResponse({'error':'Authentication required'},status_code=401)(scope,receive,send)
                if client_id not in ('admin','web') and path != '/STASS/mcp':
                    return await JSONResponse({'error':'Host credentials only permit MCP access'},status_code=403)(scope,receive,send)
                scope.setdefault('state', {})['stass_client'] = client_id
        identity = scope.get('state', {}).get('stass_client')
        token = cloud_serials.principal.set(identity)
        try:
            return await self.application(scope,receive,send)
        finally:
            cloud_serials.principal.reset(token)


app=Guard(inner)
