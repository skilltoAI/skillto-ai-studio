"""Native macOS launcher commands. Credentials stay out of the WebView."""
import json
from pathlib import Path
import sys

from runtime_state import RuntimeState, installation_lock
from workspace_targets import command, identify, request
from work_profiles import dispatch as preferences


def workspace(root, state, arguments):
    config = root / 'config'
    arguments.update(base=state['url'], instance=state['instanceId'], legacy={'url': ''})
    action = arguments['action']
    if action in ('codex-check', 'codex-connect'):
        result = command(config, arguments)
    else:
        with installation_lock(config / 'workspace-selection'):
            from mac_workspace import remote
            arguments['legacy'] = remote(config) or {'url': ''}
            result = command(config, arguments)
    if action == 'open':
        item = result['login']
        url = item['url']
        if 'snv' in item:
            url = f"http://stass-{item['instanceId']}.localhost:{item['snv']['localPort']}/STASS/"
        return {'openURL': url, 'value': '{}'}
    return {'value': json.dumps(result)}


def invoke(root, method, args):
    if method == 'WorkPreferences':
        return {'value': json.dumps(preferences(json.loads(args[0])))}
    if method == 'NetworkAddresses':
        from lan_network import mac_network_addresses
        return {'value': mac_network_addresses()}
    if method == 'SetNetwork':
        from runtime_control import configure_network
        return {'value': configure_network(root, *args)}
    if method == 'ExternalDomains':
        from runtime_control import manage_external_domains
        return {'value': json.dumps(manage_external_domains(root, json.loads(args[0])))}
    state = RuntimeState(root).read()
    if method == 'Workspace':
        return workspace(root, state, json.loads(args[0]))
    base = state['url']
    identify(base, state['instanceId'])
    if method == 'ManagePairCodes':
        admin = (root / 'config/admin.token').read_text().strip()
        return {'value': json.dumps(request(base + 'api/v1/pair-code', json.loads(args[0]), admin))}
    if method in ('OpenBrowserUsers', 'OpenLocalWorkbench'):
        return {'openURL': base + ('browser-users' if method == 'OpenBrowserUsers' else '')}
    raise ValueError('未知启动器操作')


if __name__ == '__main__':
    try:
        payload = json.load(sys.stdin)
        root = Path.home() / 'Library/Application Support/Skillto.ai/Studio'
        print(json.dumps(invoke(root, payload['method'], payload['args'])))
    except ValueError as exc:
        print(json.dumps({'error': str(exc)}))
    except (OSError, KeyError, TypeError):
        print(json.dumps({'error': '操作失败，请核对本机服务、所选工作台和配对码'}))
