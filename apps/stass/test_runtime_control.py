import asyncio
import concurrent.futures
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, Mock, patch

from lan_network import automatic_address, selected_address
from runtime_control import configure_external_https, configure_network, health, listen_addresses, manage_external_domains, register_development, start, stop
from runtime_state import RuntimeState, installation_lock
from supervisor import StudioServer
import uvicorn


class ListenerShutdownTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_drains_before_stuck_listener_is_aborted_and_lifespan_runs(self):
        service = StudioServer(uvicorn.Config('service:app'))
        listener = Mock()

        async def stuck_listener():
            await asyncio.Event().wait()

        listener.wait_closed = AsyncMock(side_effect=stuck_listener)
        service.servers = [listener]
        service.lifespan = Mock(shutdown=AsyncMock())
        request_started, complete_request = asyncio.Event(), asyncio.Event()

        async def request():
            request_started.set()
            await complete_request.wait()
            service.server_state.tasks.remove(asyncio.current_task())

        task = asyncio.create_task(request())
        service.server_state.tasks.add(task)
        await request_started.wait()
        with patch('supervisor.LISTENER_CLOSE_TIMEOUT', 0.01), self.assertLogs('uvicorn.error', 'WARNING'):
            shutdown = asyncio.create_task(service.shutdown())
            await asyncio.sleep(0.15)
            listener.close.assert_called_once()
            listener.close_clients.assert_not_called()
            complete_request.set()
            await asyncio.wait_for(shutdown, 2)
        self.assertTrue(task.done())
        listener.close_clients.assert_called_once()
        listener.abort_clients.assert_called_once()
        service.lifespan.shutdown.assert_awaited_once()


class LifecycleTests(unittest.TestCase):
    def test_closed_port_with_live_owner_is_not_reported_stopped_or_restarted(self):
        with tempfile.TemporaryDirectory() as root, socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            register_development(root, Path(__file__).parent, sys.executable, reservation.getsockname()[1])
            reservation.close()
            acquired, release = threading.Event(), threading.Event()

            def own_service():
                with installation_lock(Path(root) / 'config' / 'service-owner'):
                    acquired.set()
                    release.wait()

            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                owner = pool.submit(own_service)
                try:
                    self.assertTrue(acquired.wait(5))
                    with patch('runtime_control.installation_lock', side_effect=lambda path, *_: installation_lock(path, 0)):
                        for operation in (stop, start):
                            with self.assertRaisesRegex(TimeoutError, '服务进程尚未退出'):
                                operation(root)
                finally:
                    release.set()
                owner.result()
            self.assertEqual(stop(root)['action'], 'already-stopped')

    def test_new_and_existing_workstations_default_to_automatic_lan(self):
        with patch('lan_network.windows_network_command', return_value='169.254.0.1\n192.168.3.55\n10.0.0.2'):
            self.assertEqual(automatic_address(), '192.168.3.55')
            self.assertEqual(selected_address({}), '192.168.3.55')
            self.assertEqual(selected_address({'networkMode':'auto'}), '192.168.3.55')
        with patch('lan_network.windows_network_command', return_value=''):
            self.assertEqual(selected_address({}), '')
        with patch('lan_network.windows_network_command') as detect:
            self.assertEqual(selected_address({'networkMode':'local'}), '')
            self.assertEqual(selected_address({'networkMode':'manual','lanAddress':'10.0.0.3'}), '10.0.0.3')
            detect.assert_not_called()

    def test_lan_address_is_optional_private_and_persisted_while_stopped(self):
        self.assertEqual(listen_addresses(None), ['127.0.0.1'])
        for invalid in ('0.0.0.0', '127.0.0.1', '8.8.8.8', '169.254.1.1', '224.0.0.1', '::1', 'localhost'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                listen_addresses(invalid)
        address = '192.168.3.55'
        with tempfile.TemporaryDirectory() as root:
            runtime = RuntimeState(root)
            initial = runtime.initialize()
            self.assertEqual(initial['networkMode'], 'auto')
            with patch('runtime_control.port_available', return_value=True):
                configure_network(root, 'manual', address)
                configured = runtime.read()
                self.assertEqual(listen_addresses(configured['lanAddress']), ['127.0.0.1', address])
                self.assertEqual(configured['url'], initial['url'])
                self.assertEqual(configured['generation'], initial['generation'] + 1)
                self.assertEqual(configure_network(root, 'manual', address)['action'], 'unchanged')
            with patch('runtime_control.port_available', return_value=False), self.assertRaises(ValueError):
                configure_network(root, 'local')
            with patch('runtime_control.port_available', side_effect=[True, False]), self.assertRaises(ValueError):
                configure_network(root, 'manual', '192.168.3.99')
            self.assertEqual(runtime.read(), configured)
            with patch('runtime_control.port_available', return_value=True):
                configure_network(root, 'local')
            self.assertEqual(selected_address(runtime.initialize()), '')

    def test_external_https_origin_is_explicit_and_persisted_while_stopped(self):
        with tempfile.TemporaryDirectory() as root:
            runtime = RuntimeState(root)
            initial = runtime.initialize()
            self.assertNotIn('externalHttpsOrigin', initial)
            for invalid in ('http://studio.example.test', 'https://*.example.test',
                            'https://localhost', 'https://127.0.0.1', 'https://studio.example.test/STASS/',
                            'https://someone@studio.example.test', 'https://studio.example.test:0',
                            'https://studio.example.test?', 'https://studio.example.test:65536'):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    configure_external_https(root, invalid)
            with patch('runtime_control.port_available', return_value=False), self.assertRaises(ValueError):
                configure_external_https(root, 'https://studio.example.test:8443')
            self.assertEqual(runtime.read(), initial)
            with patch('runtime_control.port_available', return_value=True):
                configure_external_https(root, 'https://studio.example.test:443/')
                self.assertEqual(runtime.read()['externalHttpsOrigin'], 'https://studio.example.test')
                self.assertEqual(runtime.read()['generation'], initial['generation'] + 1)
                self.assertEqual(configure_external_https(root, 'https://studio.example.test')['action'], 'unchanged')
                configure_external_https(root, '')
                self.assertNotIn('externalHttpsOrigin', runtime.read())

    def test_external_domain_list_migrates_alias_and_saves_with_generation(self):
        with tempfile.TemporaryDirectory() as root:
            runtime = RuntimeState(root)
            initial = runtime.initialize()
            with patch('runtime_control.port_available', return_value=True):
                configure_external_https(root, 'https://studio.tail1234.ts.net:8080')
            first = manage_external_domains(root, {'action': 'list'})
            self.assertEqual(first['domains'], [{'origin': 'https://studio.tail1234.ts.net:8080', 'alias': 'studio'}])
            entries = first['domains'] + [{'origin': 'https://other.example.test:443', 'alias': 'ALT'}]
            saved = manage_external_domains(root, {'action': 'save', 'generation': first['generation'], 'domains': entries})
            self.assertEqual(saved['domains'][1], {'origin': 'https://other.example.test', 'alias': 'alt'})
            self.assertEqual(runtime.read()['dataRoot'], initial['dataRoot'])
            self.assertNotIn('externalHttpsOrigin', runtime.read())
            with self.assertRaisesRegex(ValueError, '更新'):
                manage_external_domains(root, {'action': 'save', 'generation': first['generation'], 'domains': []})
            with self.assertRaisesRegex(ValueError, '重复'):
                manage_external_domains(root, {'action': 'save', 'generation': saved['generation'], 'domains': entries + [
                    {'origin': 'https://third.example.test', 'alias': 'Studio'}]})
            renamed = manage_external_domains(root, {'action': 'save', 'generation': saved['generation'], 'domains': [
                {'origin': 'https://other.example.test', 'alias': 'new-name'}]})
            self.assertEqual(renamed['domains'], [{'origin': 'https://other.example.test', 'alias': 'new-name'}])
            self.assertEqual(manage_external_domains(root, {'action': 'save', 'generation': renamed['generation'],
                                                            'domains': []})['domains'], [])

    def test_three_processes_reuse_service_and_data_survives_restart(self):
        with tempfile.TemporaryDirectory(prefix='STASS 服务 空格 ') as temporary:
            with socket.socket() as reservation:
                reservation.bind(('127.0.0.1', 0))
                port = reservation.getsockname()[1]
            root = Path(temporary)
            source = Path(__file__).parent
            state = register_development(root, source, sys.executable, port)
            def launch(_):
                return json.loads(subprocess.check_output([sys.executable,
                    str(source / 'runtime_control.py'), 'start', '--root', str(root)]))
            try:
                with concurrent.futures.ThreadPoolExecutor(3) as pool:
                    results = list(pool.map(launch, range(3)))
                self.assertEqual(len({r['pid'] for r in results}), 1)
                self.assertEqual(sum(r['action'] == 'started' for r in results), 1)
                self.assertEqual(health(state)['instanceId'], state['instanceId'])
                import urllib.request
                token = (root / 'config/admin.token').read_text()
                request = urllib.request.Request(state['url'] + 'api/v1/tools/table_workspace',
                    data=json.dumps({'action':'create','level':'knowledge_base','name':'Shared lifecycle'}).encode(),
                    headers={'Content-Type':'application/json','Authorization':'Bearer '+token})
                with urllib.request.urlopen(request) as response:
                    ident = json.load(response)['result']['id']
                self.assertEqual(stop(root)['action'], 'stopped')
                start(root)
                request.data = b'{}'
                with urllib.request.urlopen(request) as response:
                    self.assertEqual(json.load(response)['result']['knowledgeBases'][0]['id'], ident)
            finally:
                stop(root)

    def test_unrelated_port_is_not_reused_or_stopped(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading
        class Other(BaseHTTPRequestHandler):
            def do_GET(self):
                body = b'{"service":"unrelated"}'
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *args): pass
        server = ThreadingHTTPServer(('127.0.0.1',0),Other)
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            with tempfile.TemporaryDirectory() as root:
                register_development(root, Path(__file__).parent, sys.executable, server.server_port)
                for operation in (start, stop):
                    with self.assertRaisesRegex(ValueError, 'another service'):
                        operation(root)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()


if __name__ == '__main__': unittest.main()
