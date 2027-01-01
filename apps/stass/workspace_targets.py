"""Per-installation workspace selection shared by launcher and direct MCP clients."""
import asyncio
import ctypes
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
from urllib.parse import urlsplit
import urllib.request


class Blob(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.c_void_p)]


def protect(data, encrypt):
    api = ctypes.windll.crypt32
    fn = api.CryptProtectData if encrypt else api.CryptUnprotectData
    buf = ctypes.create_string_buffer(data)
    src, dst = Blob(len(data), ctypes.addressof(buf)), Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))


def mac_vault(root, create=False):
    from cryptography.fernet import Fernet
    import stat
    path = root / 'workspaces.key'
    if create and not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as out:
            out.write(Fernet.generate_key())
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as key:
        info = os.fstat(key.fileno())
        if info.st_uid != os.getuid() or info.st_mode & 0o077 or not stat.S_ISREG(info.st_mode):
            raise PermissionError('工作台密钥权限无效')
        return Fernet(key.read())


def read(root):
    if sys.platform == 'darwin':
        from mac_keychain import workspace_catalog
        raw = workspace_catalog(root)
        if raw is not None:
            return json.loads(raw)
    try:
        raw = (root / 'workspaces.bin').read_bytes()
    except FileNotFoundError:
        return None
    return json.loads(mac_vault(root).decrypt(raw) if sys.platform == 'darwin' else protect(raw, False))


def save(root, data):
    if sys.platform == 'darwin':
        from mac_keychain import workspace_catalog
        workspace_catalog(root, json.dumps(data).encode())
        return
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
        raw = json.dumps(data).encode()
        f.write(protect(raw, True))
    try:
        os.replace(f.name, root / 'workspaces.bin')
    finally:
        Path(f.name).unlink(missing_ok=True)


def remote_profile(item):
    token = item.get('_workspace_token')
    if token is None:
        token = 'ws-' + hashlib.sha256(('STASS-MCP:' + item['code']).encode()).hexdigest()
    profile = {'url': item['url'], 'instanceId': item['instanceId'], '_workspace_token': token}
    if 'snv' in item:
        profile['_snv_port'] = item['snv']['port']
    return profile


def targets(path, profile, data):
    if Path(path).name not in {'client-codex.json', 'client-claude.json', 'client-openclaw.json','client-mac.json'} or profile.get('connectionMode') == 'relay':
        raise ValueError('需要受管直连配置')
    if data and profile.get('instanceId') != data['instance']:
        raise ValueError('配置与挂载列表的工作台实例不匹配')
    entries = []
    if (profile.get('instanceId') and urlsplit(profile['url']).hostname == '127.0.0.1' and
            (not data or profile['instanceId'] == data['instance'])):
        entries.append(('', dict(machineName=socket.gethostname(), port=urlsplit(profile['url']).port,
                                 instanceId=profile['instanceId'], source='local', active=not data or not data['active'])))
    if data:
        for key, item in data['items'].items():
            snv = item.get('snv', {})
            entries.append((key, dict(machineName=snv.get('machineName', item['alias']), localPort=snv.get('localPort'),
                                      port=snv.get('port', urlsplit(item['url']).port or 80),
                                      instanceId=item.get('instanceId'), source='snv' if snv else 'lan',
                                      active=data['active'] == key)))
    return entries


def explicit_profile(path, profile, data, target):
    if (not isinstance(target, dict) or target.keys() - {'machineName','port','instanceId'} or
            not isinstance(target.get('machineName'), str) or type(target.get('port')) != int):
        raise ValueError('请指定机器名及工作台业务端口')
    matches = [(key, item) for key, item in targets(path, profile, data)
               if item['machineName'].casefold() == target['machineName'].casefold() and
               target['port'] in (item['port'], item.get('localPort')) and item['instanceId'] and
               target.get('instanceId', item['instanceId']) == item['instanceId']]
    if len(matches) != 1:
        raise ValueError('找不到唯一匹配的工作台，请核对机器名、端口和实例 ID')
    key = matches[0][0]
    return remote_profile(data['items'][key]) if key else profile


def selected_profile(path, profile, target=None):
    path = Path(path)
    if path.name not in {'client-codex.json', 'client-claude.json', 'client-openclaw.json','client-mac.json'} or profile.get('connectionMode') == 'relay':
        if target is not None:
            raise ValueError('指定工作台需要受管直连配置')
        return profile
    data = read(path.parent)
    if target is not None:
        return explicit_profile(path, profile, data, target)
    if data is None:
        if sys.platform == 'darwin' and path.name in {'client-codex.json', 'client-mac.json'}:
            from mac_workspace import remote
            return remote(path.parent) or profile
        return profile
    if data['active']:
        if profile.get('instanceId') != data['instance']:
            raise ValueError('配置与挂载列表的工作台实例不匹配')
        return remote_profile(data['items'][data['active']])
    if profile.get('instanceId') == data['instance']:
        # Never forward a host credential to a former LAN address after DHCP changes.
        base = profile['url']
        if urlsplit(base).hostname == '127.0.0.1':
            lan = identify(base, data['instance']).get('lanAddress')
            return dict(profile, url=address(lan, urlsplit(base).port) if lan else base)
    return profile


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, payload=None, admin=None):
    req = urllib.request.Request(url)
    if admin:
        req.add_header('Authorization', 'Bearer ' + admin)
        req.add_header('Content-Type', 'application/json')
        req.data = json.dumps(payload).encode()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    with opener.open(req, timeout=3) as res:
        return json.loads(res.read(65536))


def identify(url, ident=None):
    h = request(url + 'health')
    if h.get('service') != 'STASS' or h.get('protocol') != 1 or not h.get('instanceId'):
        raise ValueError('目标不是兼容的 STASS 工作台')
    if ident and h['instanceId'] != ident:
        raise ValueError('工作台身份已变更，请重新添加')
    return h


def address(ip, port):
    addr = ipaddress.IPv4Address(ip)
    if ip != '127.0.0.1' and not any(addr in ipaddress.ip_network(net) for net in
                                      ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
        raise ValueError('请输入局域网 IPv4 或 127.0.0.1')
    if not 1 <= int(port) <= 65535:
        raise ValueError('端口无效')
    return f'http://{addr}:{int(port)}/STASS/'


def command(root, args):
    from runtime_state import installation_lock
    with installation_lock(root / 'workspace-catalog'):
        return locked_command(root, args)


def locked_command(root, args):
    base, instance, action = args['base'], args['instance'], args['action']
    if action in ('codex-check', 'codex-connect'):
        from codex_link import check
        from runtime_state import RuntimeState
        if RuntimeState(root.parent).read()['instanceId'] != instance:
            raise ValueError('安装实例已更换，请检查连接')
        return check(root.parent, Path(__file__).resolve().parents[1], action == 'codex-connect')
    data = read(root)
    if data is None:
        data = dict(active='', items={}, instance=instance, local=base, legacyPending=True)
    legacy = args.get('legacy')
    imported_legacy = data.pop('legacyPending', False) and bool(legacy and legacy.get('url'))
    if imported_legacy:
        data['items']['legacy'] = dict(legacy, alias='原工作台')
        if legacy.get('_workspace_token'):
            data['active'] = 'legacy'
    if data['instance'] != instance:
        raise ValueError('安装实例已更换，请检查连接')
    items = data['items']
    key = args.get('key', data['active'])
    if key and key not in items:
        raise ValueError('工作台已变更，请重新选择')
    if key and 'snv' in items[key] and action in ('delete', 'add'):
        raise ValueError('请在 SNV 中管理该挂载')
    if action == 'probe':
        item = items[key]
        try:
            health = identify(item['url'], item['instanceId'])
            if 'snv' in item and (health.get('snvIngress') != 1 or health.get('port') != item['snv']['port']):
                return {'status': 'offline'}
            return {'status': 'online' if health.get('workspaceSharing') == 1 else 'legacy'}
        except (OSError, ValueError):
            return {'status': 'offline'}
    if action in ('list', 'share', 'renew', 'stop', 'date') or not key:
        try:
            lan = identify(base, instance).get('lanAddress')
            data['local'] = address(lan, urlsplit(base).port) if lan else base
        except OSError:
            if action != 'list' and action != 'delete':
                raise ValueError('本机服务未启动')
    local = data['local']
    origin = local.split('/STASS/')[0]

    def admin(**payload):
        return request(base + 'api/v1/pair-code', payload, (root / 'admin.token').read_text().strip())

    if action in ('share', 'renew', 'stop', 'date'):
        if local == base and sys.platform == 'darwin':
            origin = 'http://snv.invalid:' + str(urlsplit(base).port)
        elif local == base:
            raise ValueError('未检测到局域网地址，请检查本机网络')
        share = data.get('share', {})
        if action == 'stop':
            admin(action='update', id=share['id'], active=False)
            share = {'disabled': True}
        elif action != 'share' or not share or (not share.get('disabled') and
                (share['expiresAt'] <= time.time() or share['origin'] != origin)):
            result = admin(action='share', origin=origin, date=args['date'],
                           id=share.get('id'), renew=action == 'renew')
            share = dict(share, **result, origin=origin, disabled=False)
        data['share'] = share
        save(root, data)
        return dict(share, url=local)
    if action == 'delete':
        if not key or key == data['active']:
            raise ValueError('请先切换到其他工作台')
        del items[key]
    elif action in ('select', 'open', 'add'):
        if action == 'add':
            alias, code = args['alias'].strip(), args['code'].strip()
            target = address(args['ip'], args['port'])
            if sys.platform == 'darwin' and target == base:
                raise ValueError('请选择本机工作台入口')
            old = items.get(key, {})
            if old.get('url') == target:
                code = code or old.get('code', '')
            if not alias or not code or len(code) > 128:
                raise ValueError('请填写别名和工作台配对码')
            key = key or os.urandom(12).hex()
            items[key] = dict(alias=alias, url=target, code=code,
                              instanceId=old.get('instanceId') if old.get('url') == target else None)
        item = items[key] if key else dict(url=local, instanceId=instance, code='')
        health = identify(item['url'], item['instanceId'])
        item['instanceId'] = health['instanceId']
        if key and health.get('workspaceSharing') != 1:
            raise ValueError('目标服务不支持网页和 AI 联合授权')
        if action == 'open':
            if key:
                from client import execute
                profile = remote_profile(item)
                asyncio.run(execute(profile, 'list'))
            if not key and local != base:
                login = data.get('login', {})
                if login.get('origin') != origin or login.get('expiresAt', 0) <= time.time()+30:
                    login = admin(action='issue', origin=origin, username='本机自动登录',
                                  duration={'amount': 1, 'unit': 'day'})
                    data['login'] = login
                    save(root, data)
                item['code'] = login['code']
            return {'login': item}
        from client import execute
        if not key:
            client = next((root / ('client-' + name + '.json') for name in ('codex', 'claude', 'openclaw', 'mac')
                           if (root / ('client-' + name + '.json')).is_file()), None)
            if not client:
                raise ValueError('未找到本机 MCP 配对配置')
            profile = json.loads(client.read_text())
            if profile.get('instanceId') != instance:
                raise ValueError('本机 MCP 实例不匹配')
        else:
            profile = remote_profile(item)
        profile.update(url=item['url'], instanceId=item['instanceId'])
        asyncio.run(execute(profile, 'list'))
        if key:
            data['items'] = {key: items[key], **items}
            items = data['items']
        data['active'] = key
    elif action != 'list':
        raise ValueError('未知工作台操作')
    if action != 'list' or imported_legacy or sys.platform != 'darwin':
        save(root, data)
    return dict(active=data['active'], local=local, machineName=socket.gethostname(), base=base,
                items=[dict(key=k, alias=v['alias'], url=v['url'], snv=v.get('snv')) for k, v in items.items()])


if __name__ == '__main__':
    try:
        print(json.dumps(command(Path(sys.argv[1]), json.load(sys.stdin))))
    except (json.JSONDecodeError, ipaddress.AddressValueError):
        print(json.dumps({'error': '地址或工作台响应无效'}))
    except ValueError as exc:
        print(json.dumps({'error': str(exc)}))
    except Exception:
        print(json.dumps({'error': '连接失败，请检查地址、配对码和服务授权'}))
