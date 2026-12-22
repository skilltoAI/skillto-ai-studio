"""Start a temporary, loopback-only Studio for SNV integration. No installed runtime is touched."""
from contextlib import ExitStack
import datetime
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import time

import uvicorn

from client_auth import issue
from runtime_control import bind_listener
from runtime_state import RuntimeState
from snv_mount import Mounts, private_discovery


def serve(root, business_port=0):
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    config = root / 'config'
    with ExitStack() as stack:
        sockets = []
        for _ in range(3):
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            bind_listener(sock, '127.0.0.1', business_port if not sockets else 0)
            sock.listen()
            sockets.append(sock)
        port, control, ingress = [s.getsockname()[1] for s in sockets]
        state = RuntimeState(root).initialize(port=port, network_mode='local')
        issue(root, 'codex')
        # A synthetic origin for share-code binding. No LAN listener.
        lan = '192.168.254.254'
        token = config / 'admin.token'
        token.write_text(secrets.token_urlsafe(48), encoding='utf-8')
        os.environ.update(STASS_DATA_ROOT=state['dataRoot'], STASS_TOKEN_FILE=str(token),
                          STASS_CLIENT_REGISTRY=str(config / 'clients.json'), STASS_LAN_ADDRESS='',
                          STASS_PREFERENCES_DIR=str(root / 'preferences'), SKILLTO_REPORT_CONFIG=state['reportConfig'],
                          STASS_ALLOWED_HOSTS=f'127.0.0.1:{port},{lan}:{port}')
        from service import app, web_sessions
        mounts = Mounts(app, config, state, control, ingress, lan)
        server = uvicorn.Server(uvicorn.Config(mounts, proxy_headers=False, access_log=False))
        share = web_sessions.share(f'http://{lan}:{port}', datetime.date.today().isoformat())
        secret = config / 'sandbox-share.json'
        private_discovery(secret, share)
        stack.callback(secret.unlink, missing_ok=True)
        mounts.publish()
        stack.callback(mounts.path.unlink, missing_ok=True)

        def monitor():
            end = time.monotonic() + 5400
            while not server.should_exit and time.monotonic() < end and not (root / 'stop').exists():
                time.sleep(.25)
            server.should_exit = True

        threading.Thread(target=monitor, daemon=True).start()
        server.run(sockets=sockets)


if __name__ == '__main__':
    if sys.platform == 'darwin':
        os.umask(0o077)
    serve(Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 0)
