"""SNV local control and authenticated remote ingress. Neither listener is a local browser."""
import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import uuid

from starlette.requests import Request
from starlette.responses import JSONResponse

from runtime_state import installation_lock, user_sid
from workspace_targets import read, save, address, remote_profile


CONTROL = '/STASS/api/v1/snv/mounts'


def attach_listeners(stack, server, sockets, root, state, app, lan):
    """Only enable the two private endpoints together. A discovery error must not stop Studio."""
    from contextlib import ExitStack
    from runtime_control import bind_listener
    with ExitStack() as pending:
        extra = []
        try:
            for _ in range(2):
                sock = pending.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
                bind_listener(sock, '127.0.0.1', 0)
                sock.listen(server.config.backlog)
                extra.append(sock)
            mounts = Mounts(app, root, state, *(s.getsockname()[1] for s in extra), lan)
            mounts.publish()
        except (OSError, subprocess.SubprocessError, RuntimeError):
            logging.getLogger('uvicorn.error').warning('SNV discovery unavailable. Standalone Studio remains active.')
            return
        pending.callback(mounts.path.unlink, missing_ok=True)
        stack.enter_context(pending.pop_all())
        sockets.extend(extra)
        server.config.app = mounts


class Conflict(ValueError):
    pass


def private_discovery(path, record):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            if os.name == 'nt':
                # Restrict the empty file before it contains a credential, even in a custom root.
                subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/icacls.exe'), tmp,
                                '/inheritance:r', '/grant:r', '*' + user_sid() + ':F'],
                               check=True, capture_output=True, creationflags=0x08000000)
            json.dump(record, stream)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def port(value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise ValueError('Invalid port')
    return value


def field(args, key):
    value = args.get(key)
    if not isinstance(value, str) or not 1 <= len(value) <= 128 or value.strip() != value or not value.isprintable():
        raise ValueError('Invalid field')
    return value


def public_list(data):
    return dict(version=1, instanceId=data['instance'], items=[
        dict(key=k, active=data['active'] == k, instanceId=item['instanceId'], **item['snv'])
        for k, item in data['items'].items() if 'snv' in item])


def change(root, instance, ports, method, args):
    from client import execute
    with installation_lock(root / 'workspace-catalog'):
        data = read(root) or dict(instance=instance, active='', items={}, legacyPending=True,
                                  local=address('127.0.0.1', ports[0]))
        if instance != data['instance']:
            raise Conflict()
        if method == 'GET':
            return public_list(data)
        if not isinstance(args, dict):
            raise ValueError()
        identity = {'deviceId', 'port', 'instanceId'}
        allowed = identity if method == 'DELETE' else identity | {'machineName', 'localPort', 'code'}
        if args.keys() - allowed:
            raise ValueError()
        device, ident = field(args, 'deviceId'), field(args, 'instanceId')
        business = port(args.get('port'))
        items = data['items']
        key = 'snv-' + hashlib.sha256(json.dumps([device, business]).encode()).hexdigest()[:32]
        old = items.get(key)
        if ident == instance or old and old['instanceId'] != ident:
            raise Conflict()
        if str(uuid.UUID(ident)) != ident:
            raise ValueError('Invalid instance ID')
        if method == 'DELETE':
            if data['active'] == key:
                raise Conflict()
            if not old:
                return public_list(data)
            del items[key]
        else:
            machine, local = field(args, 'machineName'), port(args.get('localPort'))
            url = address('127.0.0.1', local)
            if local in ports or any(v['url'] == url or ('snv' in v and v['instanceId'] == ident)
                                     for k, v in items.items() if k != key):
                raise Conflict()
            code = old['code'] if old and 'code' not in args else field(args, 'code')
            item = dict(alias=machine, instanceId=ident, url=url, code=code,
                        snv=dict(deviceId=device, machineName=machine, port=business, localPort=local))
            try:
                asyncio.run(asyncio.wait_for(execute(remote_profile(item), 'list'), timeout=8))
            except PermissionError:
                raise
            except ValueError as exc:
                raise Conflict() from exc
            except Exception as exc:
                raise ConnectionError() from exc
            items[key] = item
        save(root, data)
        return public_list(data)


def reply(status, message):
    return JSONResponse({'error': message}, status_code=status, headers={'Cache-Control':'no-store'})


class Mounts:
    def __init__(self, app, root, state, control, ingress, lan):
        self.app, self.root = app, root
        self.ports = state['port'], control, ingress
        self.instance = state['instanceId']
        self.path = root / 'snv-mount.json'
        self.host = f'127.0.0.1:{control}'
        self.token = secrets.token_urlsafe(32)
        self.lan = f"{lan}:{state['port']}" if lan else None

    def publish(self):
        private_discovery(self.path, dict(version=1, instanceId=self.instance, machineName=socket.gethostname(),
                          port=self.ports[0], controlUrl='http://' + self.host + CONTROL,
                          token=self.token, ingressPort=self.ports[2]))

    async def control(self, request):
        if (request.headers.get('host') != self.host or request.url.path != CONTROL or
                request.url.query or 'origin' in request.headers or 'sec-fetch-site' in request.headers):
            return reply(403, 'Local controller only')
        if not secrets.compare_digest(request.headers.get('authorization', '').encode(), ('Bearer '+self.token).encode()):
            return reply(401, 'Controller authentication required')
        if request.method not in ('GET', 'POST', 'DELETE'):
            return reply(405, 'Unsupported method')
        try:
            args = {}
            if request.method != 'GET':
                if request.headers.get('content-type','').split(';')[0].strip() != 'application/json':
                    return reply(400, 'Expected JSON')
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > 4096:
                        return reply(400, 'Request too large')
                    body.extend(chunk)
                args = json.loads(body)
            result = await asyncio.to_thread(change, self.root, self.instance, self.ports, request.method, args)
            return JSONResponse(result, headers={'Cache-Control':'no-store'})
        except Conflict:
            return reply(409, 'Check workspace identity, selection and mapping')
        except PermissionError:
            return reply(403, 'Workspace authorization failed')
        except (ValueError, RecursionError):
            return reply(400, 'Invalid mount request')
        except Exception:
            return reply(502, 'Workspace unavailable')

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'lifespan':
            return await self.app(scope, receive, send)
        listener = scope['server'][1]
        if listener == self.ports[0]:
            if scope['type'] == 'http' and dict(scope['headers']).get(b'host', b'').startswith(b'snv.invalid:'):
                return await reply(403, 'Invalid host')(scope, receive, send)
            return await self.app(scope, receive, send)
        if scope['type'] != 'http':
            return await send({'type':'websocket.close', 'code':1008})
        request = Request(scope, receive)
        headers = request.headers
        if (not request.client or request.client.host != '127.0.0.1' or
                any(len(headers.getlist(h)) > 1 for h in ('host','origin','authorization')) or
                any(k == 'forwarded' or k.startswith('x-forwarded-') for k in headers)):
            return await reply(403, 'Invalid peer')(scope, receive, send)
        if listener == self.ports[1]:
            response = await self.control(request)
            return await response(scope, receive, send)
        return await self.remote(request, receive, send)

    async def remote(self, request, receive, send):
        scope, path = request.scope, request.scope['path']
        host = request.headers.get('host','')
        # Each remote browser gets its own cookie host. The TCP mapping stays on 127.0.0.1.
        browser = 'stass-' + self.instance + '.localhost'
        match = re.fullmatch(r'(127[.]0[.]0[.]1|' + re.escape(browser) + r'):([1-9][0-9]{0,4})', host)
        forbidden = reply(403, 'Remote workspace pairing required')
        if not match or int(match[2]) > 65535:
            return await forbidden(scope, receive, send)
        if path == '/STASS/health' and request.method == 'GET':
            response = JSONResponse(dict(service='STASS', instanceId=self.instance, protocol=1,
                                    snvIngress=1, workspaceSharing=int(bool(self.lan)), port=self.ports[0]))
            return await response(scope, receive, send)
        machine = path in ('/STASS/mcp', '/STASS/pair/ticket')
        if not self.lan or machine != (match[1] == '127.0.0.1') or path in (CONTROL, '/STASS/api/v1/pair-code'):
            return await forbidden(scope, receive, send)
        origin = request.headers.get('origin')
        if origin and origin != 'http://' + host and path != '/STASS/pair/bridge':
            return await forbidden(scope, receive, send)
        headers = [(k,v) for k,v in scope['headers'] if k not in (b'host', b'origin', b'authorization', b'cookie')]
        headers.append((b'host', self.lan.encode()))
        if origin:
            headers.append((b'origin', (origin if path == '/STASS/pair/bridge' else 'http://'+self.lan).encode()))
        if path == '/STASS/mcp':
            auth = request.headers.get('authorization','')
            if not re.fullmatch('Bearer ws-[0-9a-f]{64}', auth):
                return await forbidden(scope, receive, send)
            headers.append((b'authorization', auth.encode()))
        elif not machine and 'cookie' in request.headers:
            headers.append((b'cookie', request.headers['cookie'].encode('latin-1')))
        # Never inherit loopback access, including in the downstream legacy web handler.
        remote = dict(scope, headers=headers, client=('192.0.2.1', 0), snv_remote=True)
        return await self.app(remote, receive, send)
