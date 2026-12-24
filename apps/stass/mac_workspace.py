"""Menu-bar workspace selection. Keep only an MCP credential, never the browser code."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys

from runtime_state import RuntimeState, atomic_json
from workspace_targets import address, identify


def remote(config):
    path = config / 'mac-target.json'
    try:
        target = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    if path.stat().st_mode & 0o077 or not target.get('instanceId') or not target.get('_workspace_token'):
        raise ValueError('请重新配置局域网工作台')
    if address(target['ip'], target['port']) != target['url']:
        raise ValueError('工作台地址不匹配')
    return target


def dispatch(root, action, args):
    config = root / 'config'
    state = RuntimeState(root).read()
    path = config / 'mac-target.json'
    if action == 'local':
        path.unlink(missing_ok=True)
    elif action == 'lan':
        from client import execute
        ip, port = args['ip'].strip(), int(args['port'])
        url = address(ip, port)
        code = args['code'].strip()
        if not code or len(code) > 128 or ip == '127.0.0.1':
            raise ValueError('请填写局域网地址和工作台配对码')
        info = identify(url)
        if info.get('workspaceSharing') != 1:
            raise ValueError('目标不支持工作台授权')
        target = dict(ip=ip, port=port, url=url, instanceId=info['instanceId'],
                      _workspace_token='ws-' + hashlib.sha256(('STASS-MCP:' + code).encode()).hexdigest())
        _, tools = asyncio.run(execute(target, 'list'))
        if not any(t['name'] == 'stass_resolve' for t in tools['tools']):
            raise ValueError('目标未提供序列号解析')
        atomic_json(path, target)
    elif action not in ('open', 'check', 'connect'):
        raise ValueError('未知操作')
    target = remote(config) or state
    identify(target['url'], target['instanceId'])
    if action in ('open', 'local', 'lan'):
        return {'url': target['url']}
    from codex_link import check
    return check(root, Path(__file__).resolve().parents[1], action == 'connect')


if __name__ == '__main__':
    os.umask(0o077)
    try:
        base = Path.home() / 'Library/Application Support/Skillto.ai/Studio'
        print(json.dumps(dispatch(base, sys.argv[1], json.load(sys.stdin))))
    except Exception:
        print(json.dumps({'status': 'error', 'message': '无法验证目标，请检查地址、工作台配对码及服务状态'}))
