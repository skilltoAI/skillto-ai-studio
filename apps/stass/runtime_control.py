"""Single-user service lifecycle; never kills an unrelated process by PID."""
import ctypes
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import threading
import urllib.request

from runtime_state import RuntimeState, atomic_json, installation_lock, user_sid
from lan_network import (external_domains, external_https_origin, listen_addresses,
                         normalize_external_domains, selected_address, update_firewall)


def event_name(state):
    return 'Local\\STASS-stop-' + user_sid() + '-' + state['instanceId']


def event_api():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    for name in ('CreateEventW', 'OpenEventW'):
        getattr(kernel, name).restype = ctypes.c_void_p
    kernel.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_bool, ctypes.c_wchar_p]
    kernel.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_wchar_p]
    kernel.SetEvent.argtypes = [ctypes.c_void_p]
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    return kernel


def health(state, timeout=2):
    # No proxy or redirects for the local service identity check.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(state['url'] + 'health', timeout=timeout) as response:
        value = json.load(response)
    if value.get('service') != 'STASS' or value.get('instanceId') != state['instanceId']:
        raise ValueError('Port belongs to another service or STASS instance')
    return value


def bind_listener(sock, address, port):
    if os.name == 'nt':
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    sock.bind((address, port))


def port_available(port, address='127.0.0.1'):
    with socket.socket() as sock:
        try:
            bind_listener(sock, address, port)
        except OSError:
            return False
    return True


def wait_for_service_exit(runtime, timeout_ms=30000):
    try:
        with installation_lock(runtime.root / 'config' / 'service-owner', timeout_ms):
            pass
    except TimeoutError as exc:
        raise TimeoutError(
            '工作台仍在停止，服务进程尚未退出。请等待在途任务结束后重试，或查看 logs/service.log。'
        ) from exc


def configure_network(root, mode, lan_address=''):
    if mode not in ('auto', 'manual', 'local') or (mode == 'manual') != bool(lan_address):
        raise ValueError('请选择自动局域网、本机网卡或仅限本机')
    addresses = listen_addresses(lan_address)
    runtime = RuntimeState(root)
    with installation_lock(runtime.root):
        state = runtime.read()
        if state.get('networkMode', 'auto') == mode and state.get('lanAddress', '') == lan_address:
            return {'action': 'unchanged'}
        if not port_available(state['port']):
            raise ValueError('请先关闭工作台服务，再切换网络访问方式')
        with installation_lock(runtime.root / 'config' / 'service-owner', 0):
            if lan_address and not port_available(state['port'], addresses[-1]):
                raise ValueError('此局域网地址或端口不可用，请重新选择本机网卡')
            state['networkMode'] = mode
            if lan_address:
                state['lanAddress'] = lan_address
            else:
                state.pop('lanAddress', None)
            state['generation'] += 1
            atomic_json(runtime.path, state)
    return {'action': 'configured'}


def configure_external_https(root, origin):
    origin = external_https_origin(origin)
    runtime = RuntimeState(root)
    with installation_lock(runtime.root):
        state = runtime.read()
        if 'externalHttpsDomains' not in state and state.get('externalHttpsOrigin', '') == origin:
            return {'action': 'unchanged', 'origin': origin}
        if not port_available(state['port']):
            raise ValueError('请先关闭工作台服务，再修改外部 HTTPS 地址')
        with installation_lock(runtime.root / 'config' / 'service-owner', 0):
            state.pop('externalHttpsDomains', None)
            if origin:
                state['externalHttpsOrigin'] = origin
            else:
                state.pop('externalHttpsOrigin', None)
            state['generation'] += 1
            atomic_json(runtime.path, state)
    return {'action': 'configured', 'origin': origin}


def manage_external_domains(root, request):
    runtime = RuntimeState(root)
    with installation_lock(runtime.root):
        state = runtime.read()
        if request.get('action') == 'save':
            if request.get('generation') != state['generation']:
                raise ValueError('配置已在其他位置更新，请重新打开域名管理')
            domains = normalize_external_domains(request.get('domains'))
            state['externalHttpsDomains'] = domains
            state.pop('externalHttpsOrigin', None)
            state['generation'] += 1
            atomic_json(runtime.path, state)
        elif request.get('action') != 'list':
            raise ValueError('未知的域名配置操作')
        return {'generation': state['generation'], 'domains': external_domains(state)}


def start(root=None):
    runtime = RuntimeState(root)
    with installation_lock(runtime.root):
        state = runtime.read()
        from release_gate import verify_selected
        release = verify_selected(runtime, state)
        if not port_available(state['port']):
            identity = health(state)
            if release and (identity.get('releaseCommit') != release['commit']
                            or identity.get('version') != release['version']
                            or (identity.get('manifestSha256') is not None and
                                identity['manifestSha256'] != state['release']['manifestSha256'])
                            or ('edition' in release and identity.get('edition') != release['edition'])
                            or identity.get('dataSchema') != release['dataSchema']
                            or identity.get('protocol') != release['protocol']):
                raise ValueError('Running service does not match the selected release')
            return dict(action='reused', **identity)
        wait_for_service_exit(runtime)
        program = state.get('program')
        lan_address = selected_address(state)
        addresses = listen_addresses(lan_address)
        if len(addresses) > 1 and not port_available(state['port'], addresses[1]):
            raise ValueError('局域网地址或端口不可用，请在「网络访问」中重新选择网卡')
        if not program:
            raise ValueError('No installed program; initialization alone is not installation')
        source = Path(program['directory']).resolve(strict=True)
        interpreter = Path(program['python']).resolve(strict=True)
        if not (source / 'service.py').is_file() or not (source / 'supervisor.py').is_file():
            raise ValueError('Program is incomplete')
        token = runtime.root / 'config' / 'admin.token'
        if not token.exists():
            # Exclusive creation avoids ever replacing a live service credential.
            with token.open('x', encoding='utf-8') as stream:
                stream.write(secrets.token_urlsafe(48))
        env = os.environ.copy()
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        env['STASS_LAN_ADDRESS'] = lan_address
        external_domains(state)
        env['STASS_EXTERNAL_HTTPS_CONFIG'] = str(runtime.path)
        env['STASS_NETWORK_WARNING'] = update_firewall(state, lan_address) if release else ''
        env['STASS_RELEASE_COMMIT'] = release['commit'] if release else ''
        env['STASS_RELEASE_VERSION'] = release['version'] if release else 'development'
        env['STASS_MANIFEST_SHA256'] = state['release']['manifestSha256'] if release else ''
        env['STASS_RELEASE_EDITION'] = release.get('edition', 'full') if release else 'development'
        env['STASS_DATA_SCHEMA'] = str(state.get('dataSchema', 1))
        env.setdefault('STASS_PREFERENCES_DIR', str(runtime.root / 'preferences'))
        if state.get('reportConfig'):
            env['SKILLTO_REPORT_CONFIG'] = state['reportConfig']
        launch_id = secrets.token_hex(24)
        env.update(STASS_CLIENT_REGISTRY=str(runtime.root / 'config' / 'clients.json'),
                   STASS_LAUNCH_ID=launch_id, STASS_DATA_ROOT=state['dataRoot'], STASS_TOKEN_FILE=str(token),
                   STASS_ALLOWED_HOSTS=','.join(f"{name}:{state['port']}" for name in [*addresses, 'localhost']))
        for key in ('SKILLTO_TABLE_API_URL', 'SKILLTO_TABLE_API_KEY_FILE'):
            env.pop(key, None)
        with (runtime.root / 'logs' / 'service.log').open('ab') as log:
            process = subprocess.Popen([str(interpreter), '-B', str(source / 'supervisor.py'),
                                        '--root', str(runtime.root)], cwd=source, env=env,
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       creationflags=0x08000000 | 0x00000200)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError('Service exited during startup; inspect logs/service.log')
            try:
                value = health(state)
                if value.get('launchId') != launch_id:
                    raise RuntimeError('A different process acquired the selected port')
                if release and (value.get('releaseCommit') != release['commit']
                                or value.get('version') != release['version']
                                or value.get('protocol') != release['protocol']
                                or ('edition' in release and value.get('edition') != release['edition'])
                                or value.get('dataSchema') != release['dataSchema']
                                or (value.get('manifestSha256') and
                                    value['manifestSha256'] != state['release']['manifestSha256'])):
                    raise RuntimeError('New service does not match the selected release')
                atomic_json(runtime.root / 'config' / 'process.json', {'launcherPid':process.pid, 'launchId':launch_id})
                threading.Thread(target=process.wait, daemon=True).start()
                return dict(action='started', **value)
            except (OSError, ValueError):
                time.sleep(.1)
        raise TimeoutError('Service startup not confirmed; inspect status before retrying')


def stop(root=None):
    runtime = RuntimeState(root)
    with installation_lock(runtime.root):
        state = runtime.read()
        if port_available(state['port']):
            wait_for_service_exit(runtime)
            return {'action': 'already-stopped'}
        identity = health(state)  # Refuse to signal if a different service owns this URL.
        kernel = event_api()
        handle = kernel.OpenEventW(2, False, event_name(state))
        if not handle:
            raise RuntimeError('This instance is not managed by the shared supervisor')
        try:
            if not kernel.SetEvent(handle):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            kernel.CloseHandle(handle)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if port_available(state['port']):
                wait_for_service_exit(runtime, max(0, int((deadline - time.monotonic()) * 1000)))
                # A Windows venv python.exe may be a launcher wrapping the actual interpreter.
                process_file = runtime.root / 'config' / 'process.json'
                if process_file.exists():
                    managed = json.loads(process_file.read_text())
                    if managed['launchId'] == identity.get('launchId'):
                        kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
                        kernel.OpenProcess.restype = ctypes.c_void_p
                        process_handle = kernel.OpenProcess(0x100000, False, managed['launcherPid'])
                        if process_handle:
                            try:
                                if kernel.WaitForSingleObject(process_handle, 30000) != 0:
                                    raise TimeoutError('Service launcher is still exiting')
                            finally:
                                kernel.CloseHandle(process_handle)
                return {'action': 'stopped'}
            time.sleep(.1)
        raise TimeoutError('Graceful shutdown pending; no process was force-killed')


def register_development(root, source, interpreter, port=8080):
    """Explicit isolated development setup, never advertised as a release install."""
    runtime = RuntimeState(root)
    source = Path(source).resolve(strict=True)
    interpreter = Path(interpreter).resolve(strict=True)
    if not (source / 'service.py').is_file():
        raise ValueError('Invalid development program directory')
    runtime.initialize(port=port, network_mode='local')
    with installation_lock(runtime.root):
        state = runtime.read()
        target = {'directory': str(source), 'python': str(interpreter), 'mode': 'development'}
        if state.get('program') and state['program'] != target:
            raise ValueError('Existing program cannot be replaced by development registration')
        state['program'] = target
        state['activeVersion'] = 'development'
        atomic_json(runtime.path, state)
    return state


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=['start', 'stop', 'network', 'external-https', 'external-domains'])
    parser.add_argument('--root')
    parser.add_argument('--mode', choices=['auto', 'manual', 'local'], default='auto')
    parser.add_argument('--lan-address', default='', help='Private IPv4 on this computer in manual mode.')
    parser.add_argument('--origin', help='External HTTPS origin, or an empty string to disable it.')
    args = parser.parse_args()
    if args.operation == 'external-domains':
        try:
            request = json.loads(sys.stdin.read(16385))
            if not isinstance(request, dict):
                raise ValueError('域名配置须为对象')
            result = manage_external_domains(args.root, request)
        except (OSError, ValueError) as exc:
            parser.exit(1, str(exc) + '\n')
    elif args.operation == 'external-https':
        if args.origin is None:
            parser.error('external-https requires --origin')
        result = configure_external_https(args.root, args.origin)
    elif args.operation == 'network':
        result = configure_network(args.root, args.mode, args.lan_address)
    else:
        result = globals()[args.operation](args.root)
    print(json.dumps(result))
