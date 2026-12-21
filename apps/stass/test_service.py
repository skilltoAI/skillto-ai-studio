import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch


class ServiceTests(unittest.TestCase):
    def test_mcp_and_api_share_data_and_enforce_auth_origin_host(self):
        import httpx2
        with tempfile.TemporaryDirectory() as tmp:
            token=Path(tmp)/'token';token.write_text('fixture-'*8)
            external_origin = 'https://studio.example.test:8443'
            os.environ.update(STASS_DATA_ROOT=tmp,STASS_TOKEN_FILE=str(token),STASS_ALLOWED_HOSTS='localhost:8080,192.168.3.55:8091',
                              STASS_EXTERNAL_HTTPS_ORIGIN=external_origin,
                              SKILLTO_REPORT_CONFIG=str(Path(tmp) / 'reporting.json'))
            import service
            async def run():
                async with service.inner.router.lifespan_context(service.inner):
                    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=service.app),base_url='http://localhost:8080') as client:
                        self.assertEqual((await client.post('/STASS/mcp',json={})).status_code,401)
                        self.assertEqual((await client.get('/STASS/health',headers={'Host':'evil.test'})).status_code,403)
                        self.assertEqual((await client.get('/STASS/health',headers={'Origin':'http://evil.test'})).status_code,403)
                        self.assertEqual((await client.get('/STASS/',headers={'Sec-Fetch-Site':'cross-site'})).status_code,403)
                        self.assertEqual((await client.post('/STASS/api/v1/workspace',json={})).status_code,403)
                        self.assertEqual((await client.get('/STASS/api/v1/pair-code')).status_code,401)
                        cover_path = '/STASS/api/v1/table/video-cover'
                        cover_args = {'source': 'https://p3-sign.douyinpic.com/tos-cn-i-dy/example'}
                        self.assertEqual((await client.get(cover_path, params={'source': 'http://127.0.0.1'})).status_code, 400)
                        self.assertEqual((await client.get(cover_path, params=cover_args,
                                                           headers={'Sec-Fetch-Site': 'cross-site'})).status_code, 403)
                        empty_reports = await client.get('/STASS/api/v1/reports/catalog')
                        self.assertEqual(empty_reports.status_code, 200)
                        self.assertEqual(empty_reports.json()['knowledgeBases'], [])
                        self.assertFalse(empty_reports.json()['configured'])
                        links = '/STASS/api/v1/document-links'
                        self.assertEqual((await client.get(links)).json(), [])
                        local = {'Origin': 'http://localhost:8080'}
                        response = await client.post(links, headers=local, json={
                            'action': 'add', 'title': 'Example', 'url': 'https://example.test/doc'})
                        self.assertEqual(response.status_code, 200, response.text)
                        saved = (await client.get(links)).json()
                        self.assertEqual(saved[0]['url'], 'https://example.test/doc')
                        unsafe = await client.post(links, headers=local, json={
                            'action': 'add', 'title': 'Example', 'url': 'javascript:alert(1)'})
                        self.assertEqual(unsafe.status_code, 400)
                        removed = await client.post(links, headers=local, json={'action': 'remove', 'id': saved[0]['id']})
                        self.assertEqual(removed.json(), [])
                        today_path = '/STASS/api/v1/today/action'
                        self.assertEqual((await client.post(today_path, json={'action':'overview'})).status_code, 403)
                        web_item = (await client.post(today_path, headers=local,
                            json={'action':'create_item','title':'Browser work'})).json()['item']
                        self.assertRegex(web_item['serial'], r'^STASR[A-Z0-9]{8}$')
                        resolved = await client.get('/STASS/resolve', params={'serial':web_item['serial']})
                        self.assertEqual(resolved.headers['location'], '/STASS/today/item/' + web_item['id'])
                        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=service.app,client=('192.168.3.60',32100)),base_url='http://localhost:8080') as remote:
                            denied=await remote.get('/STASS/',headers={'X-Forwarded-For':'127.0.0.1'})
                            self.assertEqual(denied.headers['location'],'/STASS/pair')
                        query = '?section=rewrites&manuscript=example&rewriteTab=script&serialItem=v25'
                        lan = 'http://192.168.3.55:8091'
                        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=service.app,client=('192.168.3.60',32100)),base_url=lan) as browser:
                            self.assertEqual((await browser.get(cover_path, params=cover_args)).status_code, 401)
                            initial = await browser.get('/STASS/' + query)
                            self.assertEqual(initial.headers['location'], '/STASS/pair' + query)
                            admin = {'Authorization': 'Bearer ' + 'fixture-'*8}
                            pairing = '/STASS/api/v1/pair-code'
                            codes = (await client.post(pairing, headers=admin, json={'action':'list'})).json()
                            self.assertEqual(set(codes['origins']), {lan, external_origin})
                            self.assertEqual((await client.get(pairing, headers=admin)).status_code, 400)
                            record = (await client.post(pairing, headers=admin, json={
                                'action':'issue','origin':lan,'username':'测试用户',
                                'duration':{'amount':2,'unit':'day'}})).json()
                            code = record['code']
                            ticket_path = '/STASS/pair/ticket'
                            args = {'instanceId': service.INSTANCE, 'bridge': 'http://127.0.0.1:43210', 'code': code}
                            native = {'X-STASS-Launcher': '1'}
                            self.assertEqual((await browser.post(ticket_path, json=args)).status_code, 403)
                            self.assertEqual((await browser.post(ticket_path, json=args, headers={
                                **native, 'Origin': lan})).status_code, 403)
                            mismatch = await browser.post(ticket_path, json={**args, 'instanceId': 'other'}, headers=native)
                            self.assertEqual(mismatch.status_code, 400)
                            result = await browser.post(ticket_path, json=args, headers=native)
                            self.assertEqual(result.status_code, 200)
                            self.assertEqual(result.headers['cache-control'], 'no-store')
                            handoff = {'ticket': result.json()['ticket']}
                            for invalid in ('http://127.0.0.1:43211', 'https://other.example.test', 'null'):
                                response = await browser.post('/STASS/pair/bridge', data=handoff, headers={'Origin': invalid})
                                self.assertEqual(response.status_code, 403)
                            replay = await browser.post('/STASS/pair/finish', data=handoff, headers={'Origin': lan})
                            self.assertEqual(replay.status_code, 403)
                            self.assertEqual(record['expiresIn'], 2 * 86400)
                            self.assertTrue(record['reusable'])
                            self.assertIsInstance(record['expiresAt'], int)
                            listed = (await client.post(pairing, headers=admin,
                                json={'action':'list'})).json()['codes'][0]
                            self.assertEqual(listed['username'], '测试用户')
                            self.assertNotIn('code', listed)
                            self.assertEqual((await client.post(pairing, headers=admin,
                                json={'action':'update','id':record['id'],'active':False})).status_code, 200)
                            self.assertEqual((await browser.post('/STASS/pair', data={'code':code},
                                headers={'Origin':lan})).status_code, 400)
                            self.assertEqual((await client.post(pairing, headers=admin,
                                json={'action':'update','id':record['id'],'active':True})).status_code, 200)
                            local_profiles = await client.post('/STASS/api/v1/browser', headers=admin, json={'action':'list'})
                            self.assertEqual(local_profiles.status_code, 200, local_profiles.text)
                            paired = await browser.post(initial.headers['location'], data={'code': code}, headers={'Origin': lan})
                            self.assertEqual(paired.status_code, 303)
                            attributes = paired.headers['set-cookie']
                            for attribute in ('HttpOnly', 'SameSite=strict', 'Path=/STASS/'):
                                self.assertIn(attribute, attributes)
                            cookie_ttl = int(attributes.split('Max-Age=', 1)[1].split(';', 1)[0])
                            self.assertGreater(cookie_ttl, 12 * 3600)
                            self.assertLessEqual(cookie_ttl, record['expiresIn'])
                            self.assertEqual(paired.headers['location'], '/STASS/' + query)
                            self.assertEqual((await browser.get(paired.headers['location'])).status_code, 200)
                            with patch.object(service.video_covers, 'get', return_value=b'jpeg fixture') as cover:
                                image = await browser.get(cover_path, params=cover_args)
                                self.assertEqual((image.status_code, image.headers['content-type']), (200, 'image/jpeg'))
                                self.assertEqual(image.content, b'jpeg fixture')
                                cover.assert_called_once_with(cover_args['source'])
                            workspace = '/STASS/api/v1/workspace'
                            created = await browser.post(workspace, json={'action':'create','level':'knowledge_base','name':'LAN'}, headers={'Origin':lan})
                            self.assertEqual(created.status_code, 200)
                            shared = await client.post(workspace, json={}, headers=local)
                            self.assertEqual(shared.json()['knowledgeBases'][0]['id'], created.json()['id'])
                            removed = await browser.post(workspace, json={'action':'delete','level':'knowledge_base','id':created.json()['id']}, headers={'Origin':lan})
                            self.assertEqual(removed.status_code, 200)
                            self.assertEqual((await browser.get('/STASS/browser-users')).status_code, 403)
                            self.assertEqual((await browser.get('/STASS/api/v1/pair-code')).status_code, 403)
                            second_transport = httpx2.ASGITransport(app=service.app, client=('192.168.3.61', 32100))
                            async with httpx2.AsyncClient(transport=second_transport, base_url=lan) as second:
                                paired_again = await second.post('/STASS/pair', data={'code': code}, headers={'Origin': lan})
                                self.assertEqual(paired_again.status_code, 303)
                                self.assertNotEqual(second.cookies.get('stass_session'), browser.cookies.get('stass_session'))
                                self.assertEqual((await second.get('/STASS/')).status_code, 200)
                                updated = await client.post(pairing, headers=admin, json={
                                    'action': 'update', 'id': record['id'], 'active': False})
                                self.assertEqual(updated.status_code, 200)
                                for paired_browser in (browser, second):
                                    self.assertEqual((await paired_browser.get('/STASS/api/v1/reports/catalog')).status_code, 401)
                                    self.assertEqual((await paired_browser.get('/STASS/' + query)).headers['location'],
                                                     '/STASS/pair' + query)
                        authority = 'studio.example.test:8443'
                        forwarded = {'X-Forwarded-Host': authority, 'X-Forwarded-Proto': 'https',
                                     'X-Forwarded-For': '100.64.0.10'}
                        local_proxy = httpx2.ASGITransport(app=service.app, client=('127.0.0.1', 32100))
                        async with httpx2.AsyncClient(transport=local_proxy, base_url=external_origin) as browser:
                            self.assertEqual((await browser.get('/STASS/')).status_code, 403)
                            self.assertEqual((await browser.get('/STASS/', headers={
                                **forwarded, 'Tailscale-Funnel-Request': '?1'})).status_code, 403)
                            self.assertEqual((await browser.get('/STASS/', headers={
                                **forwarded, 'X-Forwarded-For': '::ffff:127.0.0.1'})).status_code, 403)
                            initial = await browser.get('/STASS/', headers={
                                **forwarded, 'Authorization': 'Bearer ' + 'fixture-'*8})
                            self.assertEqual(initial.headers['location'], '/STASS/pair')
                            pair_code_path = '/STASS/api/v1/pair-code'
                            self.assertEqual((await browser.get(pair_code_path, headers=forwarded)).status_code, 403)
                            code = (await client.post(pair_code_path, headers=admin, json={
                                'action':'issue','origin': external_origin})).json()['code']
                            paired = await browser.post('/STASS/pair', data={'code': code},
                                                        headers={**forwarded, 'Origin': external_origin})
                            self.assertEqual(paired.status_code, 303, paired.text)
                            self.assertIn('Secure', paired.headers['set-cookie'])
                            self.assertIn('Max-Age=43200', paired.headers['set-cookie'])
                            repeated = await browser.post('/STASS/pair', data={'code': code},
                                                          headers={**forwarded, 'Origin': external_origin})
                            self.assertEqual(repeated.status_code, 400)
                            workbench = await browser.get('/STASS/?section=motions', headers=forwarded)
                            self.assertEqual(workbench.status_code, 200)
                            self.assertIn('data-stass-section-loader async', workbench.text)
                            self.assertIn('src="/STASS/browser-tools.js" defer', workbench.text)
                            for module in ('rewrite-system.js', 'ai-assets.js', 'asset-topics.js', 'motion-system.js', 'stcomp.js'):
                                self.assertNotIn(f'src="/STASS/{module}"', workbench.text)
                            self.assertEqual((await browser.get('/STASS/browser-users', headers=forwarded)).status_code, 403)
                            self.assertEqual((await browser.post('/STASS/mcp', headers=forwarded, json={})).status_code, 403)
                            self.assertEqual((await browser.post(workspace, headers={
                                **forwarded, 'Origin': 'http://' + authority}, json={})).status_code, 403)
                            listed = await browser.post(workspace, headers={**forwarded, 'Origin': external_origin}, json={})
                            self.assertEqual(listed.status_code, 200, listed.text)
                        remote_proxy = httpx2.ASGITransport(app=service.app, client=('192.168.3.60', 32100))
                        async with httpx2.AsyncClient(transport=remote_proxy, base_url=external_origin) as browser:
                            self.assertEqual((await browser.get('/STASS/', headers=forwarded)).status_code, 403)
                        shared_config = Path(tmp) / 'installation-test.json'
                        new_host = 'another.example.test'
                        new_forwarded = {**forwarded, 'X-Forwarded-Host': new_host}
                        with patch.object(service, 'EXTERNAL_HTTPS_CONFIG', str(shared_config)):
                            async with httpx2.AsyncClient(transport=local_proxy, base_url='https://' + new_host) as browser:
                                self.assertEqual((await browser.get('/STASS/', headers=new_forwarded)).status_code, 403)
                                shared_config.write_text(json.dumps({'externalHttpsDomains': [
                                    {'origin': external_origin, 'alias': 'studio'},
                                    {'origin': 'https://' + new_host, 'alias': 'another'}]}), encoding='utf-8')
                                self.assertEqual((await browser.get('/STASS/', headers=new_forwarded)).status_code, 307)
                                self.assertEqual((await browser.get('/STASS/', headers={
                                    **new_forwarded, 'Host': 'another', 'X-Forwarded-Host': 'another'})).status_code, 403)
                                shared_config.write_text('{"externalHttpsDomains":[]}', encoding='utf-8')
                                self.assertEqual((await browser.get('/STASS/', headers=new_forwarded)).status_code, 403)
                        health=(await client.get('/STASS/health')).json()
                        self.assertEqual(health['service'],'STASS');self.assertTrue(health['instanceId'])
                        headers={'Authorization':'Bearer '+'fixture-'*8,'Accept':'application/json, text/event-stream'}
                        response=await client.post('/STASS/mcp',headers=headers,json={'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'test','version':'1'}}})
                        self.assertEqual(response.status_code,200)
                        response=await client.post('/STASS/mcp',headers=headers,json={'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'table_workspace','arguments':{'action':'create','level':'knowledge_base','name':'MCP test'}}})
                        result=response.json()['result'];self.assertFalse(result.get('isError'))
                        ident=json.loads(result['content'][0]['text'])['id']
                        response=await client.post('/STASS/api/v1/tools/table_workspace',headers=headers,json={})
                        self.assertEqual(response.status_code,200)
                        self.assertEqual(response.json()['result']['knowledgeBases'][0]['id'],ident)
                        self.assertTrue((Path(tmp)/'catalog.json').is_file())
                        async def call_tool(name, arguments):
                            response = await client.post('/STASS/mcp',headers=headers,json={
                                'jsonrpc':'2.0','id':4,'method':'tools/call',
                                'params':{'name':name,'arguments':arguments}})
                            result = response.json()['result']
                            self.assertFalse(result.get('isError'), result)
                            return json.loads(result['content'][0]['text'])

                        async def today_action(action, **payload):
                            return await call_tool('today_action', {'arguments': {'action': action, **payload}})

                        from_mcp = (await today_action('get_item', serial=web_item['serial']))['item']
                        self.assertEqual(from_mcp, web_item)
                        revised = (await today_action('update_item', id=web_item['id'], revision=web_item['revision'],
                            patch={'contentMarkdown': '# Shared text'}))['item']
                        web_read = (await client.post(today_path, headers=local,
                            json={'action':'get_item','id':web_item['id']})).json()
                        self.assertEqual(web_read['item'], revised)
                        self.assertEqual(web_read['history'][0]['actor']['kind'], 'mcp')
                        self.assertEqual(revised['contentText'], 'Shared text')
                        conflict = await client.post(today_path, headers=local, json={
                            'action': 'update_item', 'id': web_item['id'], 'revision': web_item['revision'],
                            'patch': {'title': 'Stale'}})
                        self.assertEqual(conflict.status_code, 409)
                        self.assertEqual(conflict.json()['current'], revised)

                        member = (await client.post('/STASS/api/v1/today/team', headers=local, json={
                            'action': 'create_member', 'name': 'Reports', 'email': 'reports@example.test'})).json()['member']
                        report_key = {'kind': 'daily', 'date': '2026-12-21', 'memberId': member['id']}
                        saved = await client.post(today_path, headers=local, json={
                            'action': 'save_report', **report_key, 'revision': 0,
                            'items': [{'text': 'Browser report', 'status': 'high_risk'}]})
                        self.assertEqual(saved.status_code, 200)
                        self.assertEqual(await today_action('get_report', **report_key), saved.json())
                        mcp_saved = await today_action('save_report', **report_key, revision=1,
                                                       items=[{'text': 'MCP report', 'status': 'completed'}])
                        report_conflict = await client.post(today_path, headers=local, json={
                            'action': 'save_report', **report_key, 'revision': 1, 'items': []})
                        self.assertEqual(report_conflict.status_code, 409)
                        self.assertEqual(report_conflict.json()['current'], mcp_saved['report'])

                        async def asset_action(action, **payload):
                            return await call_tool('ai_assets_action', {'arguments': {'action': action, **payload}})

                        base = (await call_tool('table_workspace', {}))['knowledgeBases'][0]
                        project = await call_tool('table_workspace', {'action': 'create', 'level': 'project',
                            'knowledgeBaseId': base['id'], 'name': 'Serial fixtures'})
                        table = await call_tool('table_workspace', {'action': 'create', 'level': 'table',
                            'knowledgeBaseId': base['id'], 'projectId': project['id'], 'name': 'Serial fixtures'})
                        row = await call_tool('table_save_row', {'action': 'create', 'tableId': table['id'], 'fields': {}})
                        self.assertRegex(table['serial'], r'^STASP[A-Z0-9]{6}$')
                        self.assertRegex(row['serial'], r'^STASR[A-Z0-9]{8}$')
                        results = (await call_tool('stass_resolve',
                            {'serials': [table['serial'], row['serial'].lower(), 'STASP-too-long']}))['results']
                        self.assertEqual([item['status'] for item in results], ['ok', 'ok', 'invalid'])
                        self.assertEqual(results[1]['location']['rowNumber'], 1)
                        self.assertEqual(results[1]['location']['tableSerial'], table['serial'])
                        self.assertEqual(results[1]['data']['id'], row['id'])
                        browser_table = (await client.get('/STASS/api/v1/table', params={'id': table['id']})).json()
                        self.assertEqual(browser_table['rows'][0]['serial'], row['serial'])
                        redirect = await client.get('/STASS/resolve', params={'serial': row['serial']})
                        self.assertEqual(redirect.status_code, 303)
                        self.assertEqual(redirect.headers['location'], results[1]['url'])
                        await call_tool('table_workspace', {'action': 'rename', 'level': 'table', 'id': table['id'],
                            'knowledgeBaseId': base['id'], 'projectId': project['id'], 'name': 'Renamed'})
                        resolved = (await call_tool('stass_resolve', {'serials': [table['serial']]}))['results'][0]
                        self.assertEqual(resolved['data']['title'], 'Renamed')
                        await call_tool('table_save_row', {'action': 'delete', 'tableId': table['id'], 'rowId': row['id']})
                        deleted = (await call_tool('stass_resolve', {'serials': [row['serial']]}))['results'][0]
                        self.assertEqual(deleted['status'], 'not_found')

                        preview = await asset_action('create_topic', title='Local fixtures', dryRun=True)
                        self.assertEqual((await asset_action('catalog'))['topics'], [])
                        created = await asset_action('create_topic', title='Local fixtures')
                        topic = created['topic']
                        self.assertEqual(topic['id'], preview['topic']['id'])
                        self.assertNotIn('serial', preview['topic'])
                        self.assertRegex(topic['serial'], r'^STASP[A-Z0-9]{6}$')
                        found = (await call_tool('stass_resolve', {'serials': [topic['serial']]}))['results'][0]
                        self.assertEqual(found['data']['id'], topic['id'])
                        self.assertIn('createdAt', topic)
                        self.assertFalse((await asset_action('create_topic', title='Local fixtures'))['created'])
                        topic_api = '/STASS/api/v1/ai-assets/topics'
                        body = {'action': 'list_topics', 'library': 'red-white', 'scope': 'local'}
                        topic_response = await client.post(topic_api, json=body, headers={'Origin': 'http://localhost:8080'})
                        self.assertEqual(topic_response.json()['topics'][0]['id'], topic['id'])
                        self.assertEqual((await client.post(topic_api, json=body, headers={
                            'Origin': 'http://evil.test'})).status_code, 403)
                        clip = b'\x00\x00\x00\x18ftypisom' + b'fixture' * 10
                        metadata = {'topicId': topic['id'], 'itemKey': 'fixture-01', 'title': 'Local shot',
                                    'filename': '测试.mp4', 'size': len(clip), 'sha256': hashlib.sha256(clip).hexdigest()}
                        begun = await asset_action('begin_upload', **metadata)
                        key = begun['uploadId']
                        first = {'uploadId': key, 'offset': 0, 'base64': base64.b64encode(clip[:28]).decode()}
                        self.assertEqual((await asset_action('upload_chunk', **first))['offset'], 28)
                        self.assertEqual((await asset_action('upload_chunk', **first))['offset'], 28)
                        self.assertEqual((await asset_action('begin_upload', **metadata))['offset'], 28)
                        self.assertEqual((await asset_action('catalog'))['items'], [])
                        await asset_action('upload_chunk', uploadId=key, offset=28,
                                           base64=base64.b64encode(clip[28:]).decode())
                        finished = await asset_action('finish_upload', uploadId=key)
                        self.assertTrue(finished['complete'])
                        self.assertEqual((await asset_action('finish_upload', uploadId=key))['item'], finished['item'])
                        local_media = '/STASS/api/v1/ai-assets/media/' + key
                        sliced = await client.get(local_media, headers={'Range': 'bytes=4-7'})
                        self.assertEqual((sliced.status_code, sliced.content), (206, b'ftyp'))
                        download = await client.get(local_media + '?download=1')
                        self.assertIn('attachment;', download.headers['Content-Disposition'])
                        self.assertEqual(download.content, clip)
                        poster = local_media + '?cover=1'
                        self.assertEqual((await client.get(poster)).status_code, 404)
                        self.assertFalse((await asset_action('catalog'))['items'][0]['hasCover'])
                        jpeg = b'\xff\xd8fixture\xff\xd9'
                        with patch('dependencies.ffmpeg_path', return_value='ffmpeg'), \
                                patch('ai_asset_local.subprocess.run', return_value=SimpleNamespace(stdout=jpeg)):
                            cover = await asset_action('set_cover', itemId=key, timeMs=1200)
                        self.assertEqual(cover, {'itemId': key, 'timeMs': 1200, 'hasCover': True})
                        self.assertTrue((await asset_action('catalog'))['items'][0]['hasCover'])
                        cover_response = await client.get(poster)
                        self.assertEqual((cover_response.status_code, cover_response.content), (200, jpeg))
                        self.assertEqual(cover_response.headers['Content-Type'], 'image/jpeg')
                        self.assertEqual((await client.get(poster, headers={'Origin': 'http://evil.test'})).status_code, 403)
                        self.assertEqual((await client.get(local_media)).content, clip)
                        project = await call_tool('table_workspace',{'action':'create','level':'project','knowledgeBaseId':ident,'name':'Ratings'})
                        table = await call_tool('table_workspace',{'action':'create','level':'table','knowledgeBaseId':ident,'projectId':project['id'],'name':'Ratings'})
                        row = await call_tool('table_save_row',{'tableId':table['id'],'fields':{'title':'Example'}})
                        rated = await call_tool('table_review',{'tableId':table['id'],'rowId':row['id'],'score':2.5,'note':'Keep note'})
                        self.assertEqual(rated['rating'],{'score':2.5,'note':'Keep note'})
                        queried = await call_tool('table_query',{'tableId':table['id'],'filters':[{'field':'score','operator':'between','value':[2,3]}]})
                        self.assertEqual(queried['rows'][0]['rating']['score'],2.5)
                        asset_batch = {'action':'ingest','source':{'url':'https://my.feishu.cn/wiki/PublicExample','title':'Example','access':'anonymous'},
                            'items':[{'library':'red-white','sourceBlockId':'Block1','title':'Example','prompt':'Complete prompt',
                                'filename':'example.mp4','fileToken':'File1','playback':'source-page'}]}
                        before_ingest = (Path(tmp)/'ai-assets.json').read_bytes()
                        dry = await call_tool('ai_assets_action',{'arguments':{**asset_batch,'dryRun':True}})
                        self.assertTrue(dry['dryRun'])
                        self.assertEqual((Path(tmp)/'ai-assets.json').read_bytes(), before_ingest)
                        await call_tool('ai_assets_action',{'arguments':asset_batch})
                        assets = await call_tool('ai_assets_action',{'arguments':{'action':'catalog'}})
                        catalog = (await client.get('/STASS/api/v1/ai-assets/catalog',headers=headers)).json()
                        self.assertEqual(assets,catalog)
                        self.assertEqual(catalog['items'][0]['prompt'],'Complete prompt')
                        self.assertEqual(catalog['items'][1]['topicId'], topic['id'])
                        import io
                        class Video(io.BytesIO):
                            status=206
                            headers={'Content-Type':'video/mp4','Content-Length':'8','Content-Range':'bytes 0-7/100'}
                        upstream=Video(b'ftypdata')
                        media_url='/STASS/api/v1/ai-assets/media/'+catalog['items'][0]['id']
                        with patch.object(service.ai_asset_media,'open_media',return_value=upstream) as open_media:
                            video=await client.get(media_url+'?download=1',headers={**headers,'Range':'bytes=0-7'})
                            self.assertEqual(video.status_code,206)
                            self.assertEqual(video.content,b'ftypdata')
                            self.assertEqual(video.headers['content-range'],'bytes 0-7/100')
                            self.assertIn('attachment;',video.headers['content-disposition'])
                            self.assertTrue(upstream.closed)
                            self.assertEqual(open_media.call_args.args[1],'bytes=0-7')
                            denied=await client.get(media_url,headers={'Sec-Fetch-Site':'cross-site'})
                            self.assertEqual(denied.status_code,403)
                        with patch.object(service.ai_asset_media,'open_media',side_effect=ValueError('private upstream details')):
                            failed=await client.get(media_url,headers=headers)
                            self.assertEqual(failed.status_code,502)
                            self.assertNotIn('private upstream details',failed.text)
                        response=await client.post('http://192.168.3.55:8091/STASS/mcp',headers=headers,json={'jsonrpc':'2.0','id':3,'method':'tools/list'})
                        self.assertEqual(response.status_code,200)
                        self.assertTrue(response.json()['result']['tools'])
            asyncio.run(run())


if __name__ == '__main__':unittest.main()
