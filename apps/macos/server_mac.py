"""Single-user macOS host. The GUI owns the lifetime of this process."""
import os
from pathlib import Path
import plistlib
import secrets
import sys
import threading
import time

import uvicorn
from runtime_state import RuntimeState, atomic_json, installation_lock
from client_auth import issue


def main():
    os.umask(0o077)
    root = Path.home() / 'Library/Application Support/Skillto.ai/Studio'
    runtime = RuntimeState(root)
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
        program = Path(__file__).resolve().parent
        with (program.parent.parent / 'Info.plist').open('rb') as metadata:
            version = plistlib.load(metadata)['CFBundleShortVersionString']
        os.environ.update(STASS_DATA_ROOT=state['dataRoot'], STASS_TOKEN_FILE=str(token),
                          STASS_CLIENT_REGISTRY=str(config / 'clients.json'),
                          STASS_RELEASE_COMMIT=(program / 'commit.txt').read_text().strip(),
                          STASS_RELEASE_VERSION=version, STASS_DATA_SCHEMA=str(state['dataSchema']),
                          STASS_ALLOWED_HOSTS='127.0.0.1:8080,localhost:8080',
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
        server.run()


if __name__ == '__main__':
    main()
