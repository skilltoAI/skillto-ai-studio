"""Run two independent temporary services and a real stdio host. Never touch installed profiles."""
import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.parse import urlsplit

import httpx2
from workspace_targets import command, selected_profile

HERE = Path(__file__).resolve().parent


@contextmanager
def sandbox(root):
    p = subprocess.Popen([sys.executable, '-B', str(HERE/'snv_sandbox.py'), str(root)],
                         stdout=subprocess.DEVNULL)
    try:
        path = root/'config/snv-mount.json'
        deadline = time.monotonic()+30
        while not path.exists():
            if p.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError('Sandbox failed')
            time.sleep(.1)
        info = json.loads(path.read_text())
        while True:
            try:
                with httpx2.Client(trust_env=False) as http:
                    http.get(info['controlUrl']).raise_for_status()
            except httpx2.HTTPStatusError as exc:
                if exc.response.status_code == 401:
                    break
                raise
            except httpx2.ConnectError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(.1)
        yield info
    finally:
        if root.exists():
            (root/'stop').touch()
        p.wait(timeout=30)


@unittest.skipUnless(os.name == 'nt' or sys.platform == 'darwin', 'Requires a supported Studio host')
class MountTests(unittest.TestCase):
    def test_pair_mount_isolate_and_unmount(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/'a', Path(tmp)/'b'
            with sandbox(a) as local, sandbox(b) as remote, httpx2.Client(trust_env=False, timeout=15) as http:
                url = local['controlUrl']
                auth = {'Authorization':'Bearer ' + local['token']}
                self.assertEqual(http.get(url, headers={**auth,'Origin':'http://localhost'}).status_code, 403)
                self.assertEqual(http.get(url, headers={**auth,'Host':'localhost'}).status_code, 403)
                self.assertEqual(http.get(url, headers=auth).json()['items'], [])
                share = json.loads((b/'config/sandbox-share.json').read_text())
                ingress = f"http://127.0.0.1:{remote['ingressPort']}/STASS/"
                origin = 'http://stass-' + remote['instanceId'] + '.localhost:' + str(remote['ingressPort'])
                web = {'Host':urlsplit(origin).netloc}
                self.assertEqual(http.get(ingress+'health').json()['snvIngress'], 1)
                self.assertEqual(http.get(ingress+'api/v1/catalog').status_code, 403)
                self.assertIn(http.get(ingress+'api/v1/catalog', headers=web).status_code, (401,403))
                self.assertEqual(http.get(ingress+'api/v1/pair-code', headers=web).status_code, 403)
                bridge = 'http://127.0.0.1:43210'
                native = http.post(ingress+'pair/ticket', headers={'X-STASS-Launcher':'1'},
                                   json=dict(instanceId=remote['instanceId'], bridge=bridge, code=share['code']))
                self.assertEqual(native.status_code, 200)
                form = http.post(ingress+'pair/bridge', headers={**web, 'Origin':bridge},
                                 data={'ticket':native.json()['ticket']})
                self.assertEqual(form.status_code, 200)
                token = re.search(r'name="ticket" value="([^"]+)"', form.text)[1]
                def finish():
                    return http.post(ingress+'pair/finish', headers={**web,'Origin':origin}, data={'ticket':token})
                automatic = finish()
                self.assertEqual(automatic.status_code, 303)
                self.assertIn('stass_session', automatic.cookies)
                self.assertEqual(finish().status_code, 403)
                login = http.post(ingress+'pair', headers={**web, 'Origin':origin}, data={'code':share['code']})
                self.assertEqual(login.status_code,303)
                session = {**web, 'Cookie':'stass_session='+login.cookies['stass_session']}
                self.assertEqual(http.get(ingress+'api/v1/catalog', headers=session).status_code,200)
                self.assertEqual(http.get(ingress+'api/v1/document-links', headers=session).status_code,403)
                self.assertEqual(http.post(ingress+'api/v1/today/action',
                                 headers={**session,'Origin':'http://wrong.invalid'},json={}).status_code,403)
                self.assertEqual(http.post(ingress+'mcp', headers={'Authorization':'Bearer ' +
                                 (b/'config/admin.token').read_text()}).status_code, 403)
                identity = dict(deviceId='device-1', instanceId=remote['instanceId'], port=remote['port'])
                args = dict(**identity, machineName='Studio B', localPort=remote['ingressPort'])
                def mount(**overrides):
                    return http.post(url, headers=auth, json={**args, **overrides})
                def drop():
                    return http.request('DELETE', url, headers=auth, json=identity)
                self.assertEqual(mount(instanceId='bad/name', code='invalid').status_code, 400)
                self.assertEqual(mount(code='invalid').status_code, 403)
                self.assertEqual(mount(code=share['code'],localPort=local['port']).status_code, 409)
                self.assertEqual(mount(code=share['code'],localPort=remote['port']).status_code, 409)
                result = mount(code=share['code'])
                self.assertEqual(result.status_code, 200, result.text)
                self.assertNotIn(share['code'], result.text)
                self.assertEqual(result.json(), mount().json())
                self.assertEqual(mount(instanceId='different').status_code, 409)
                item, = result.json()['items']
                self.assertFalse(item['active'])
                profile = a/'config/client-codex.json'
                target = dict(machineName='Studio B', port=remote['port'], instanceId=remote['instanceId'])
                asyncio.run(self.stdio(profile, target))
                config = json.loads(profile.read_text())
                self.assertEqual(selected_profile(profile, config)['instanceId'],local['instanceId'])
                def select(key):
                    return command(a/'config', dict(base=config['url'],instance=config['instanceId'],
                                   legacy={'url':''},action='select',key=key))
                select(item['key'])
                self.assertEqual(drop().status_code,409)
                for choice in (None, target):
                    with self.assertRaises(ValueError):
                        selected_profile(profile, dict(config, instanceId='changed'), choice)
                self.assertEqual(selected_profile(profile,config)['instanceId'],remote['instanceId'])
                # Simulate a lost mapping by pointing this isolated catalog at a reserved,
                # non-listening port. A failed operation must never change the active target.
                from workspace_targets import address, read, save
                from client import execute
                with socket.socket() as unavailable:
                    unavailable.bind(('127.0.0.1', 0))
                    lost = unavailable.getsockname()[1]
                    saved = read(profile.parent)
                    record = saved['items'][item['key']]
                    record['url'] = address('127.0.0.1', lost)
                    record['snv']['localPort'] = lost
                    save(profile.parent, saved)
                    with self.assertRaises(ConnectionError):
                        asyncio.run(execute(selected_profile(profile,config,target), 'list'))
                    self.assertTrue(http.get(url,headers=auth).json()['items'][0]['active'])
                    restored = mount().json()['items'][0]
                    self.assertEqual(restored['localPort'], remote['ingressPort'])
                    self.assertTrue(restored['active'])
                    self.assertEqual(restored['key'], item['key'])
                select('')
                from web_session import WebSessions
                WebSessions(b/'data/web-pairing.sqlite3').update(share['id'], False)
                self.assertEqual(mount().status_code,403)
                self.assertIn(http.get(ingress+'api/v1/catalog',headers=session).status_code,(401,403))
                self.assertEqual(drop().json()['items'],[])
                self.assertEqual(drop().json()['items'],[])
                with self.assertRaises(ValueError):
                    selected_profile(profile, config, target)
            self.assertFalse((a/'config/snv-mount.json').exists())

    def test_three_workspaces(self):
        from client import execute
        with tempfile.TemporaryDirectory() as tmp, httpx2.Client(trust_env=False,timeout=15) as http:
            roots = {i: Path(tmp)/i for i in 'ABC'}
            def link(source, dest, method='POST'):
                local, remote = states[source], states[dest]
                body = dict(deviceId=dest, instanceId=remote['instanceId'], port=remote['port'])
                if method == 'POST':
                    body.update(machineName='Peer '+dest, localPort=remote['ingressPort'],
                                code=json.loads((roots[dest]/'config/sandbox-share.json').read_text())['code'])
                response = http.request(method,local['controlUrl'],json=body,
                                        headers={'Authorization':'Bearer '+local['token']})
                self.assertEqual(response.status_code,200,response.text)
                return response.json()['items']
            def business(source,dest,**args):
                path = roots[source]/'config/client-codex.json'
                remote = states[dest]
                target = dict(machineName='Peer '+dest,port=remote['port'],instanceId=remote['instanceId'])
                paired = selected_profile(path,json.loads(path.read_text()),target)
                identity,result = asyncio.run(execute(paired,'call','table_workspace',args))
                self.assertEqual(identity['instanceId'],remote['instanceId'])
                return json.loads(result['content'][0]['text'])
            with sandbox(roots['B']) as b, sandbox(roots['C']) as c:
                with sandbox(roots['A']) as a:
                    states = dict(A=a,B=b,C=c)
                    link('A','B')
                    link('B','C')
                    with self.assertRaises(ValueError):
                        business('A','C')
                    self.assertEqual(len(link('A','C')),2)
                    row = business('A','C',action='create',level='knowledge_base',name='Only C')
                    self.assertEqual(business('B','C')['knowledgeBases'][0]['id'],row['id'])
                    self.assertEqual(len(link('A','C','DELETE')),1)
                    self.assertEqual(business('A','B')['knowledgeBases'],[])
                    with self.assertRaises(ValueError):
                        business('A','C')
                business('B','C',action='rename',level='knowledge_base',id=row['id'],name='From B')
                self.assertEqual(business('B','C')['knowledgeBases'][0]['name'],'From B')
                business('B','C',action='delete',level='knowledge_base',id=row['id'],cascade=True)
                self.assertEqual(link('B','C','DELETE'),[])

    async def stdio(self, profile, target):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters
        params = StdioServerParameters(command=sys.executable,
            args=['-B', str(HERE/'mcp_bridge.py'), '--profile', str(profile)])
        async with Client(params) as bridge:
            tools = {t.name:t for t in (await bridge.list_tools()).tools}
            self.assertIn('studio_workspace_list', tools)
            async def call(tool_name, **args):
                result = await bridge.call_tool(tool_name,args)
                self.assertFalse(result.is_error, str(result.content)[:120])
                return json.loads(result.content[0].text)
            listing = await call('studio_workspace_list')
            self.assertIn(target['instanceId'],[i['instanceId'] for i in listing['items']])
            async def remote(**args):
                return await call('table_workspace',studio_target=target,**args)
            created = await remote(action='create',level='knowledge_base',name='Isolated')
            self.assertEqual((await remote())['knowledgeBases'][0]['id'],created['id'])
            await remote(action='rename',level='knowledge_base',id=created['id'],name='Updated')
            self.assertEqual((await remote())['knowledgeBases'][0]['name'],'Updated')
            self.assertEqual((await call('table_workspace'))['knowledgeBases'],[])
            await remote(action='delete',level='knowledge_base',id=created['id'],cascade=True)
            self.assertEqual((await remote())['knowledgeBases'],[])
