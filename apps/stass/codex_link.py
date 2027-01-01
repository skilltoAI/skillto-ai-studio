"""Verify the desktop-selected Codex bridge without changing other host entries."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from runtime_state import RuntimeState, atomic_json

NAME = 'skillto-stass'


def executable():
    binary = 'codex.exe' if os.name == 'nt' else 'codex'
    candidates = [shutil.which(binary)]
    if sys.platform == 'darwin':
        apps = (
            (Path('/Applications/Codex.app'), 'Contents/Resources/codex'),
            (Path('/Applications/ChatGPT.app'),
             'Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex'),
        )
        requirement = '=anchor apple generic and certificate leaf[subject.OU] = "2DC432GLL2"'
        for bundle, relative in apps:
            cli = bundle / relative
            if not cli.is_file() or not os.access(cli, os.X_OK):
                continue
            try:
                subprocess.run(['/usr/bin/codesign', '--verify', '--strict', '-R', requirement, str(cli)],
                               capture_output=True, check=True, timeout=5)
                subprocess.run(['/usr/sbin/spctl', '--assess', '--type', 'execute', str(bundle)],
                               capture_output=True, check=True, timeout=5)
            except (OSError, subprocess.SubprocessError):
                continue
            return str(cli)
        raise ValueError('未找到通过 macOS 安全检查的 OpenAI Codex CLI')
    elif os.name == 'nt':
        base = Path(os.environ['LOCALAPPDATA'])
        candidates.append(base / 'Programs/Codex/bin/codex.exe')
        candidates.extend(sorted((base / 'OpenAI/Codex/bin').glob('*/codex.exe'),
                                 key=lambda p: p.stat().st_mtime, reverse=True))
    for path in candidates:
        if path and Path(path).is_file() and os.access(path, os.X_OK):
            return str(Path(path).absolute())
    raise ValueError('未找到 Codex CLI，请安装后重新检查')


def cli(*args):
    try:
        return subprocess.run([executable(), 'mcp', *args], capture_output=True,
                              timeout=10, check=True, creationflags=0x08000000 if os.name == 'nt' else 0).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError('Codex MCP 命令未完成，请先重新检查注册状态') from exc


def expected(root, release, host='codex'):
    python = release / ('runtime/bin/python3' if sys.platform == 'darwin' else 'runtime/python.exe')
    script = release / 'program/mcp_bridge.py'
    if not python.is_file() or not script.is_file():
        raise ValueError('当前安装缺少 MCP 桥接程序或运行环境')
    return [str(python), '-B', str(script), '--profile', str(root / 'config' / f'client-{host}.json')]


def registration(command):
    entries = json.loads(cli('list', '--json'))
    if not isinstance(entries, list):
        raise ValueError('无法识别 Codex MCP 列表')
    found = [e for e in entries if e['name'] in (NAME, 'skillto-table', 'skillto-stass-relay')]
    if not found:
        return None
    if len(found) != 1:
        raise ValueError('存在多个 Studio MCP 入口，请核对直连与中继设置')
    entry = found[0]
    t = entry.get('transport', {})
    args = t.get('args', [])
    if ('stass_resolve' in (entry.get('disabled_tools') or [])
            or entry.get('enabled_tools') is not None and 'stass_resolve' not in entry['enabled_tools']):
        raise ValueError('Codex 工具权限未启用 stass_resolve，请核对配置')
    if (entry['name'] == 'skillto-stass-relay' or not entry.get('enabled')
            or len(args) != 4 or args[0] != '-B' or args[2] != '--profile'
            or Path(args[3]) != Path(command[-1])):
        raise ValueError('已有其他安装、禁用项或中继配置，已保留。请核对 codex mcp list')
    if Path(t.get('command', '')) != Path(command[0]) or Path(args[1]) != Path(command[2]):
        raise ValueError('Codex 指向旧程序，请核对并移除旧入口后重新连接')
    return entry['name']


def validate_profile(root, profile):
    if profile.exists():
        saved = json.loads(profile.read_text(encoding='utf-8'))
        state = RuntimeState(root).read()
        if (saved.get('connectionMode') or saved.get('instanceId') != state['instanceId']
                or saved.get('url') != state['url']
                or Path(saved.get('tokenFile', '')) != profile.with_suffix('.token')):
            raise ValueError('已有自定义客户端配置，请先核对，未覆盖')


def ensure(root, release, repair=False):
    command = expected(root, release)
    name = registration(command)
    profile = Path(command[-1])
    if not name and not repair:
        return None
    validate_profile(root, profile)
    if repair:
        from client_auth import issue
        paired = issue(root, 'codex')
        if not profile.exists():
            atomic_json(profile, paired)
        if not name:
            cli('add', NAME, '--', *command)
            if registration(command) != NAME:
                raise ValueError('未能回读 Codex MCP 注册')
    if not profile.is_file():
        return None
    return command


async def probe(command):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=command[0], args=command[1:])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            return any(t.name == 'stass_resolve' for t in (await session.list_tools()).tools)


def check(root, release, repair=False):
    try:
        command = ensure(root, release, repair)
    except ValueError as exc:
        if isinstance(exc, json.JSONDecodeError):
            return {'status': 'error', 'message': '无法读取 Codex 配置，请核对安装目录'}
        return {'status': 'error', 'message': str(exc)}
    except Exception:
        return {'status': 'error', 'message': '无法检查注册，请核对 Codex CLI 和客户端权限'}
    if not command:
        return {'status': 'missing', 'message': '当前安装尚未连接 Codex MCP'}
    try:
        available = asyncio.run(asyncio.wait_for(probe(command), 15))
    except Exception:
        return {'status': 'error', 'message': '已注册，但桥接失败，请检查所选工作台服务、实例与配对授权'}
    if not available:
        return {'status': 'error', 'message': '当前工作台未提供 stass_resolve，请检查版本与授权'}
    return {'status': 'ready', 'message': 'Codex MCP 已验证 · stass_resolve 可用' +
            ('，请新开会话' if repair else '')}
