import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import codex_link as link
import mac_workspace as mac
import workspace_targets as targets


class DesktopLinkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.release = self.root / 'Studio Test'
        self.config = self.root / 'config'
        self.config.mkdir()
        self.profile = self.config / 'client-codex.json'
        for name in ['runtime/python.exe', 'runtime/bin/python3', 'program/mcp_bridge.py']:
            path = self.release / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.touch()
        self.entries = []
        self.state = dict(instanceId='local', url='http://127.0.0.1:8080/STASS/')
        self.paired = dict(self.state, tokenFile=str(self.profile.with_suffix('.token')))
        state = patch.object(link.RuntimeState, 'read', return_value=self.state)
        state.start()
        self.addCleanup(state.stop)

    def cli(self, op, *args):
        if op == 'list':
            return json.dumps(self.entries).encode()
        self.assertEqual(op, 'add')
        self.assertEqual(args[:2], ('skillto-stass', '--'))
        self.assertEqual(args[3], '-B')
        self.entries.append(dict(name=args[0], enabled=True, transport=dict(command=args[2], args=args[3:])))

    def test_new_registration_then_read_only_check(self):
        with patch.object(link, 'cli', self.cli), patch('client_auth.issue', return_value=self.paired) as issue, \
                patch.object(link, 'probe', AsyncMock(return_value=True)):
            self.assertEqual(link.check(self.root, self.release)['status'], 'missing')
            issue.assert_not_called()
            self.assertEqual(link.check(self.root, self.release, True)['status'], 'ready')
            self.assertEqual(link.check(self.root, self.release)['status'], 'ready')
            self.assertEqual(len(self.entries), 1)
            self.assertEqual(self.entries[0]['transport']['args'][-1], str(self.profile))
            issue.assert_called_once()

    def test_conflicts_and_old_paths_do_not_issue_or_register(self):
        cmd = link.expected(self.root, self.release)
        with patch.object(link, 'cli', self.cli), patch('client_auth.issue') as issue:
            for name, enabled, path in [('skillto-stass-relay', True, cmd[0]),
                                        (link.NAME, False, cmd[0]), (link.NAME, True, 'stale')]:
                self.entries[:] = [dict(name=name, enabled=enabled, transport=dict(command=path, args=cmd[1:]))]
                self.assertEqual(link.check(self.root, self.release, True)['status'], 'error')
                self.assertEqual(len(self.entries), 1)
            issue.assert_not_called()

    def test_custom_profile_is_not_probed_or_overwritten(self):
        cmd = link.expected(self.root, self.release)
        self.cli('add', link.NAME, '--', *cmd)
        self.profile.write_text(json.dumps(dict(self.paired, connectionMode='relay')))
        with patch.object(link, 'cli', self.cli), patch.object(link, 'probe') as probe, patch('client_auth.issue') as issue:
            for repair in (False, True):
                self.assertEqual(link.check(self.root, self.release, repair)['status'], 'error')
            probe.assert_not_called()
            issue.assert_not_called()

    def test_registration_is_not_tool_discovery(self):
        cmd = link.expected(self.root, self.release)
        self.cli('add', link.NAME, '--', *cmd)
        self.profile.write_text(json.dumps(self.paired))
        with patch.object(link, 'cli', self.cli), patch.object(link, 'probe', AsyncMock(return_value=False)):
            self.assertEqual(link.check(self.root, self.release)['status'], 'error')

    @unittest.skipIf(sys.platform == 'win32', 'POSIX file permissions')
    def test_mac_select_validate_switch_back(self):
        state = dict(instanceId='local', url='http://127.0.0.1:8080/STASS/')
        response = ({}, {'tools': [{'name':'stass_resolve'}]})
        execute = AsyncMock(return_value=response)
        with patch.object(mac.RuntimeState, 'read', return_value=state), \
                patch.object(mac, 'identify', return_value=dict(instanceId='remote', workspaceSharing=1)), \
                patch.dict(sys.modules, client=type('Client', (), {'execute': execute})), \
                patch.object(sys, 'platform', 'darwin'):
            params = dict(ip='192.168.0.2', port=8080, code='example-only')
            result = mac.dispatch(self.root, 'lan', params)
            self.assertNotIn(params['code'], (self.config/'mac-target.json').read_text())
            selected = targets.selected_profile(self.profile, state)
            self.assertEqual(result, {'url':selected['url']})
            self.assertEqual(selected['instanceId'], 'remote')
            execute.side_effect = PermissionError
            with self.assertRaises(PermissionError):
                mac.dispatch(self.root, 'lan', dict(params, ip='192.168.0.3'))
            self.assertEqual(targets.selected_profile(self.profile, state), selected)
            self.assertEqual(mac.dispatch(self.root, 'local', {}), {'url':state['url']})
            self.assertEqual(targets.selected_profile(self.profile, state), state)
