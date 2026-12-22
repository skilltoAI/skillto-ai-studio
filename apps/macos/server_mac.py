"""Single-user macOS host. The GUI owns the lifetime of this process."""
import os
from contextlib import ExitStack
import datetime
import json
import socket
from pathlib import Path
import secrets
import sys
import threading
import time

import uvicorn
from runtime_state import RuntimeState, atomic_json, installation_lock
from client_auth import issue


def workspace(root, state, args):
    from workspace_targets import command
    from concurrent.futures import ThreadPoolExecutor
    from workspace_targets import identify
    action = args.get('action')
    if action not in ('list', 'select', 'open', 'share', 'renew', 'stop', 'probe'):
        raise ValueError('Unsupported action')
    args.update(base=state['url'], instance=state['instanceId'], legacy={'url':''})
    if action in ('share', 'renew'):
        args['date'] = str(datetime.date.today()+datetime.timedelta(days=1))
    result = command(root / 'config', args)
    if action == 'list':
        def probe(item):
            try:
                info = identify(item['url'], item['instanceId'])
                return info.get('snvIngress') == 1 and info.get('port') == item['snv']['port'] and info.get('workspaceSharing') == 1
            except (OSError, ValueError):
                return False
        from workspace_targets import read
        saved = read(root / 'config') or {'items':{}}
        items = [item for item in result['items'] if item.get('snv') and item['key'] in saved['items']]
        with ThreadPoolExecutor(max_workers=8) as pool:
            available = pool.map(probe, [saved['items'][item['key']] for item in items])
            for item, online in zip(items, available):
                item['online'] = online
        result['items'] = items
    if action == 'open':
        item = result['login']
        if 'snv' in item:
            return dict(url=f"http://stass-{item['instanceId']}.localhost:{item['snv']['localPort']}/STASS/")
        return dict(url=state['url'])
    return result


def main():
    os.umask(0o077)
    root = Path.home() / 'Library/Application Support/Skillto.ai/Studio'
    runtime = RuntimeState(root)
    if sys.argv[1:] == ['--workspace']:
        try:
            print(json.dumps(workspace(root, runtime.read(), json.load(sys.stdin))))
        except Exception:
            print(json.dumps({'error':'操作未完成，请检查目标、服务及工作台配对。'}))
        return
    state = runtime.initialize(network_mode='local')
    config = root / 'config'
    with installation_lock(config / 'service-owner', 0):
        token = config / 'admin.token'
        if not token.exists():
            with token.open('x') as f:
                f.write(secrets.token_urlsafe(48))
        profile = config / 'client-mac.json'
        if not profile.exists():
            atomic_json(profile, issue(root, 'codex'))
        marker = Path(state['dataRoot']) / '.stass-instance'
        if marker.read_text().strip() != state['instanceId']:
            raise RuntimeError('Studio data belongs to another instance')
        os.environ.update(STASS_DATA_ROOT=state['dataRoot'], STASS_TOKEN_FILE=str(token),
                          STASS_CLIENT_REGISTRY=str(config / 'clients.json'),
                          STASS_RELEASE_COMMIT=Path(__file__).with_name('commit.txt').read_text().strip(),
                          STASS_RELEASE_VERSION='mac-arm64-test', STASS_DATA_SCHEMA=str(state['dataSchema']),
                          STASS_ALLOWED_HOSTS='127.0.0.1:8080,localhost:8080,snv.invalid:8080',
                          SKILLTO_REPORT_CONFIG=state['reportConfig'])
        server = uvicorn.Server(uvicorn.Config('service:app', host='127.0.0.1', port=8080,
                                               access_log=False, proxy_headers=False))
        parent = os.getppid()

        def monitor():
            notified = False
            while not server.should_exit:
                if os.getppid() != parent:
                    server.should_exit = True
                    return
                if server.started and not notified:
                    print('STASS_READY', flush=True)
                    notified = True
                time.sleep(.2)

        threading.Thread(target=monitor, daemon=True).start()
        from snv_mount import attach_listeners
        from service import app
        with ExitStack() as stack:
            listener = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            # Rebind after a graceful restart while prior connections finish TIME_WAIT.
            # The service-owner lock still excludes a second instance.
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(('127.0.0.1', state['port']))
            listener.listen()
            sockets = [listener]
            attach_listeners(stack, server, sockets, config, state, app, 'snv.invalid')
            server.run(sockets=sockets)


if __name__ == '__main__':
    main()
