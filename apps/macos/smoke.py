"""Run the unpacked ARM service twice against one isolated user profile."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
import urllib.request


def run(resources, home, first, port):
    python = resources / 'runtime/bin/python3'
    env = dict(os.environ, HOME=home, PYTHONDONTWRITEBYTECODE='1', STUDIO_MAC_PORT=str(port))
    program = resources / 'program'
    child = subprocess.Popen([python, '-E', '-s', '-B', 'server_mac.py'], cwd=program, env=env)
    try:
        for _ in range(120):
            if child.poll() is not None:
                raise RuntimeError('Studio exited during startup')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/STASS/health', timeout=2) as r:
                    info = json.load(r)
                break
            except OSError:
                time.sleep(.5)
        else:
            raise TimeoutError('Studio did not start')
        assert info['pid'] == child.pid and info['service'] == 'STASS'
        with (resources.parent / 'Info.plist').open('rb') as metadata:
            assert info['version'] == plistlib.load(metadata)['CFBundleShortVersionString']
        assert info['releaseCommit'] == (program / 'commit.txt').read_text().strip()
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/STASS/') as page:
            assert page.status == 200 and page.read()
        profile = Path(home) / 'Library/Application Support/Skillto.ai/Studio/config/client-mac.json'
        assert json.loads(profile.read_text())['instanceId'] == info['instanceId']
        discovery = profile.with_name('snv-mount.json')
        assert discovery.stat().st_mode & 0o077 == 0
        record = json.loads(discovery.read_text())
        assert record['instanceId'] == info['instanceId'] and record['port'] == port
        def workspace(action):
            from datetime import date, timedelta
            args = {'action': action, 'date': str(date.today() + timedelta(days=1))}
            payload = {'method': 'Workspace', 'args': [json.dumps(args)]}
            response = subprocess.run([python, '-E', '-s', '-B', 'mac_launcher.py'],
                                      input=json.dumps(payload), text=True, capture_output=True,
                                      env=env, cwd=program, check=True, timeout=30)
            result = json.loads(response.stdout)
            assert 'error' not in result
            return result['openURL'] if action == 'open' else json.loads(result['value'])
        assert not workspace('list')['items']
        assert workspace('open') == f'http://127.0.0.1:{port}/STASS/'
        if first:
            assert workspace('share')['code']
            assert workspace('stop')['disabled']
        test = """import asyncio, json, sys, platform
from client import execute
from pathlib import Path
from codex_link import expected, probe
profile = Path(sys.argv[1]).with_name('client-codex.json')
assert profile.exists()
assert asyncio.run(probe(expected(profile.parent.parent, Path.cwd().parent)))
assert platform.machine() == 'arm64'
args = {'action':'create','level':'knowledge_base','name':'Mac Test'} if sys.argv[2]=='1' else {}
_, response = asyncio.run(execute(json.load(open(sys.argv[1])), 'call', 'table_workspace', args))
assert not response.get('isError') and 'Mac Test' in str(response), response
"""
        subprocess.run([python, '-B', '-c', test, profile, str(int(first))],
                       cwd=program, env=env, check=True, timeout=45)
        return info['instanceId']
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=30)


with tempfile.TemporaryDirectory() as home:
    resources = Path(sys.argv[1]) / 'Contents/Resources'
    port = int(os.environ.get('STUDIO_MAC_PORT', '8080'))
    assert run(resources, home, True, port) == run(resources, home, False, port)
    print('ARM64 web, MCP, restart and persistence verified')

    app = resources.parent / 'MacOS/Studio'
    result = subprocess.run([app, '--smoke-test'], env=dict(os.environ, HOME=home, STUDIO_MAC_PORT=str(port)),
                            stdout=subprocess.PIPE, text=True, timeout=45, check=True)
    assert 'STUDIO_WINDOW_READY' in result.stdout
    print('Native workbench window startup and graceful shutdown verified')
