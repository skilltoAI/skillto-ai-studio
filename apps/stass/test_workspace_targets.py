import datetime
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest

from client_auth import issue
from runtime_control import register_development, start, stop, configure_network
from workspace_targets import command, selected_profile
from web_session import WebSessions


class SharePermissions(unittest.TestCase):
    def test_web_only_rotation_and_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = WebSessions(Path(tmp) / 'share.db')
            origin = 'http://192.168.1.2:8080'
            web = sessions.issue(origin, username='web', duration={'amount': 1, 'unit': 'day'})
            day = datetime.date.today() + datetime.timedelta(days=1)
            share = sessions.share(origin, str(day))

            def token(entry):
                return 'ws-' + sessions.key('STASS-MCP:' + entry['code'])

            self.assertIsNone(sessions.workspace_client(token(web), origin))
            self.assertTrue(sessions.workspace_client(token(share), origin))
            self.assertIsNone(sessions.workspace_client(token(share), origin + '1'))
            cutoff = datetime.datetime.fromtimestamp(share['expiresAt'])
            self.assertEqual(cutoff.date(), day + datetime.timedelta(days=1))
            self.assertEqual(cutoff.time(), datetime.time())
            replacement = sessions.share(origin, str(day), share['id'], True)
            self.assertIsNone(sessions.workspace_client(token(share), origin))
            self.assertTrue(sessions.workspace_client(token(replacement), origin))
            with self.assertRaises(ValueError):
                sessions.share(origin, '2000-01-01')



@unittest.skipUnless(os.name == 'nt', 'Uses Windows DPAPI')
class WorkspaceSwitch(unittest.TestCase):
    def test_switch(self):
        from client import execute
        from codex_link import probe
        import asyncio
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp) / x for x in ('first', 'second')]
            args = []
            profiles = []
            for root in roots:
                with socket.socket() as sock:
                    sock.bind(('127.0.0.1', 0))
                    port = sock.getsockname()[1]
                state = register_development(root, Path(__file__).parent, sys.executable, port)
                profiles.append(issue(root, 'codex'))
                args.append(dict(base=state['url'], instance=state['instanceId'], legacy={'url': ''}))
            configure_network(roots[1], 'auto')

            def call(n, action, **kw):
                return command(roots[n] / 'config', dict(args[n], action=action, **kw))

            def active():
                return selected_profile(roots[0] / 'config/client-codex.json', profiles[0])

            try:
                for root in roots:
                    start(root)
                call(0, 'list')
                if call(1, 'list')['local'] == args[1]['base']:
                    self.skipTest('LAN unavailable')
                day = datetime.date.today() + datetime.timedelta(days=1)
                share = call(1, 'share', date=str(day))
                port = args[1]['base'].split(':')[-1].split('/')[0]
                add = dict(ip='127.0.0.1', port=port, alias='Second', key='')
                with self.assertRaises(Exception):
                    call(0, 'add', **add, code='invalid')
                self.assertEqual(active()['instanceId'], args[0]['instance'])
                result = call(0, 'add', **add, code=share['code'])
                self.assertNotIn(share['code'], str(result))
                self.assertEqual(active()['instanceId'], args[1]['instance'])
                bridge = [sys.executable, '-B', str(Path(__file__).with_name('mcp_bridge.py')),
                          '--profile', str(roots[0] / 'config/client-codex.json')]
                self.assertTrue(asyncio.run(probe(bridge)))
                self.assertEqual(call(0, 'open')['login']['url'], args[1]['base'])
                self.assertEqual(call(0, 'probe', key=result['active'])['status'], 'online')
                updated = call(1, 'date', date=str(day + datetime.timedelta(days=1)))
                self.assertGreater(updated['expiresAt'], share['expiresAt'])
                self.assertEqual(updated['code'], share['code'])
                call(1, 'stop')
                with self.assertRaises(Exception):
                    asyncio.run(execute(active(), 'list'))
                self.assertEqual(active()['instanceId'], args[1]['instance'])
                call(0, 'select', key='')
                self.assertEqual(active()['instanceId'], args[0]['instance'])
            finally:
                for root in roots:
                    stop(root)
