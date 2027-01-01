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


def run(resources, home, first):
    python = resources / 'runtime/bin/python3'
    env = dict(os.environ, HOME=home, PYTHONDONTWRITEBYTECODE='1')
    program = resources / 'program'
    child = subprocess.Popen([python, '-E', '-s', '-B', 'server_mac.py'], cwd=program, env=env)
    try:
        for _ in range(120):
            if child.poll() is not None:
                raise RuntimeError('Studio exited during startup')
            try:
                with urllib.request.urlopen('http://127.0.0.1:8080/STASS/health', timeout=2) as r:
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
        with urllib.request.urlopen('http://127.0.0.1:8080/STASS/') as page:
            assert page.status == 200 and page.read()
        profile = Path(home) / 'Library/Application Support/Skillto.ai/Studio/config/client-mac.json'
        assert json.loads(profile.read_text())['instanceId'] == info['instanceId']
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
    assert run(resources, home, True) == run(resources, home, False)
    print('ARM64 web, MCP, restart and persistence verified')

    app = resources.parent / 'MacOS/Studio'
    result = subprocess.run([app, '--smoke-test'], env=dict(os.environ, HOME=home),
                            stdout=subprocess.PIPE, text=True, timeout=45, check=True)
    assert 'STUDIO_WINDOW_READY' in result.stdout
    print('Native workbench window startup and graceful shutdown verified')
