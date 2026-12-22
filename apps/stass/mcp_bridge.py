"""Stdio transport adapter. No business storage imports, local fallback or server startup."""
import sys

# Some hosts invoke the interpreter without -B. Apply the policy before imports.
if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
import asyncio
import json
from pathlib import Path

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from client import execute

TARGET = 'studio_target'
LIST = 'studio_workspace_list'
TARGET_SCHEMA = dict(type='object', properties={
    'machineName': {'type':'string'}, 'port': {'type':'integer', 'minimum':1, 'maximum':65535},
    'instanceId': {'type':'string'}}, required=['machineName','port'], additionalProperties=False,
    description='仅本次操作，指定工作台机器名、业务端口及可选实例 ID。失败不切换。')


async def serve(profile_path):
    def profile():
        return json.loads(Path(profile_path).read_text(encoding='utf-8'))

    async def dispatch(operation, name=None, arguments=None):
        selected = profile()
        arguments = dict(arguments or {})
        if TARGET in arguments and not isinstance(arguments[TARGET], dict):
            raise ValueError('工作台选择参数无效')
        target = arguments.pop(TARGET, None)
        if selected.get("connectionMode") == "relay":
            if target is not None or name == LIST:
                raise ValueError('中继模式不切换工作台')
            from relay_rpc import request
            return await asyncio.to_thread(request, selected, operation, name, arguments)
        if selected.get("connectionMode") == "direct":
            profile_file = selected["profile"]
            selected = json.loads(Path(profile_file).read_text(encoding="utf-8"))
        else:
            profile_file = profile_path
        from workspace_targets import read, selected_profile, targets
        managed = Path(profile_file).name in {'client-codex.json','client-claude.json','client-openclaw.json','client-mac.json'}
        if name == LIST:
            entries = targets(profile_file, selected, read(Path(profile_file).parent))
            return {}, {'content':[{'type':'text', 'text':json.dumps({'items':[item for _,item in entries]})}]}
        identity, result = await execute(selected_profile(profile_file, selected, target), operation, name, arguments)
        if operation == 'list' and managed:
            for tool in result['tools']:
                schema = tool.get('inputSchema') or tool.get('input_schema')
                schema.setdefault('properties', {})[TARGET] = TARGET_SCHEMA
            result['tools'].append(dict(name=LIST, description='列出工作台机器名、业务端口及实例 ID，不切换目标。',
                                        inputSchema=dict(type='object', properties={}, additionalProperties=False)))
        return identity, result

    async def list_tools(ctx, params):
        _, result = await dispatch('list')
        return types.ListToolsResult.model_validate(result)

    async def call_tool(ctx, params):
        _, result = await dispatch('call', params.name, params.arguments)
        return types.CallToolResult.model_validate(result)

    server = Server('STASS client bridge', version='0.4.6',
                    on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', required=True)
    args = parser.parse_args()
    asyncio.run(serve(args.profile))
