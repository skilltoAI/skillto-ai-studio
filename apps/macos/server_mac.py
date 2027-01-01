"""Single-user macOS host. The GUI owns the lifetime of this process."""
import json
import os
from contextlib import ExitStack
from pathlib import Path
import plistlib
import secrets
import socket
import threading
import time

import uvicorn
from runtime_state import RuntimeState, atomic_json, installation_lock
from client_auth import issue
from lan_network import listen_addresses, selected_address
from runtime_control import bind_listener
from supervisor import StudioServer


def main():
    os.umask(0o077)
    root = Path.home() / 'Library/Application Support/Skillto.ai/Studio'
    runtime = RuntimeState(root)
    state = runtime.initialize(port=int(os.environ.get('STUDIO_MAC_PORT', '8080')), network_mode='local')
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
        program = Path(__file__).resolve().parent
        with (program.parent.parent / 'Info.plist').open('rb') as metadata:
            version = plistlib.load(metadata)['CFBundleShortVersionString']
        edition_file = program / 'edition.txt'
        edition = edition_file.read_text().strip() if edition_file.is_file() else 'development'
        lan = selected_address(state)
        addresses = listen_addresses(lan)
        port = state['port']
        os.environ.update(STASS_LAN_ADDRESS=lan, STASS_EXTERNAL_HTTPS_CONFIG=str(runtime.path),
                          STASS_NETWORK_WARNING='请按系统提示允许本地网络访问。' if lan else '',
                          STASS_DATA_ROOT=state['dataRoot'], STASS_TOKEN_FILE=str(token),
                          STASS_CLIENT_REGISTRY=str(config / 'clients.json'),
                          STASS_RELEASE_COMMIT=(program / 'commit.txt').read_text().strip(),
                          STASS_RELEASE_VERSION=version, STASS_RELEASE_EDITION=edition, STASS_DATA_SCHEMA=str(state['dataSchema']),
                          STASS_ALLOWED_HOSTS=','.join(f'{name}:{port}' for name in [*addresses, 'localhost', 'snv.invalid']),
                          SKILLTO_REPORT_CONFIG=state['reportConfig'])
        # LaunchServices does not load interactive shell configuration.
        os.environ['PATH'] = os.pathsep.join(filter(None, (
            os.environ.get('PATH'), '/opt/homebrew/bin', '/usr/local/bin')))
        server = StudioServer(uvicorn.Config('service:app', host='127.0.0.1', port=port,
                                               access_log=False, proxy_headers=False))
        parent = os.getppid()

        def monitor():
            notified = False
            while not server.should_exit:
                if os.getppid() != parent:
                    server.should_exit = True
                    return
                if server.started and not notified:
                    info = {'url': state['url'], 'networkMode': state.get('networkMode', 'local'),
                            'lanAddress': lan, 'lanUrl': f'http://{lan}:{port}/STASS/' if lan else ''}
                    print('STASS_STATE ' + json.dumps(info))
                    print('STASS_READY', flush=True)
                    notified = True
                time.sleep(.2)

        threading.Thread(target=monitor, daemon=True).start()
        from snv_mount import attach_listeners
        from service import app
        with ExitStack() as stack:
            sockets = []
            for address in addresses:
                listener = stack.enter_context(socket.socket())
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                bind_listener(listener, address, port)
                sockets.append(listener)
            attach_listeners(stack, server, sockets, config, state, app, lan or 'snv.invalid')
            server.run(sockets=sockets)


if __name__ == '__main__':
    main()
