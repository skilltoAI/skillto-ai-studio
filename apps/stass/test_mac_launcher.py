import json
from pathlib import Path
import unittest
from unittest.mock import patch

from mac_launcher import invoke
from workspace_targets import profile_for


class MacLauncher(unittest.TestCase):
    def test_browser_handoff_does_not_return_pairing_code(self):
        state = {'url': 'http://127.0.0.1:8080/STASS/', 'instanceId': 'local'}
        remote = {'url': 'http://192.168.0.2:8080/STASS/', 'instanceId': 'remote', 'code': 'private'}
        with patch('mac_launcher.RuntimeState.read', return_value=state), \
                patch('mac_launcher.installation_lock'), patch('mac_workspace.remote', return_value=None), \
                patch('mac_launcher.command', return_value={'login': remote}) as command:
            result = invoke(Path('/example'), 'Workspace', [json.dumps({'action': 'open'})])
        self.assertEqual(result, {'openURL': remote['url'], 'value': '{}'})
        self.assertEqual(command.call_args.args[1]['instance'], state['instanceId'])

    def test_legacy_hashed_credential_is_preserved(self):
        profile = {'url': 'http://192.168.0.2:8080/STASS/', 'instanceId': 'remote', '_workspace_token': 'ws-legacy'}
        self.assertEqual(profile_for(dict(profile, alias='old')), profile)
