import asyncio
import base64
import contextlib
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

STASS = Path(__file__).resolve().parents[1] / 'apps/stass'
with patch.object(sys, 'path', [str(STASS), *sys.path]):
    import ai_asset_library
    import consumer_catalog
    from consumer_import import import_delivery, transfer

UID = 'b9981860-f563-412c-b6fd-8e734dc2b38b'


class Consumer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / 'payload'
        data = b'\x00\x00\x00\x00ftypisom'
        self.source.write_bytes(data)
        self.meta = dict(asset_uuid=UID, library='red-white', size=len(data),
                         title='demo', sha256=hashlib.sha256(data).hexdigest())

    def test_red_white_real_library_readback_and_reuse(self):
        store = SimpleNamespace(ROOT=self.source.parent, locked=contextlib.nullcontext,
            read_json=lambda p: json.loads(p.read_text()), now=lambda: '2026-12-16',
            write_json=lambda p,d: p.write_text(json.dumps(d)), event=lambda *args: {})

        async def execute(profile, op, name, args):
            self.assertEqual((op, name), ('call', 'ai_assets_action'))
            result = ai_asset_library.dispatch(args['arguments'], store)
            return {}, {'content': [{'text': json.dumps(result)}]}

        def deliver():
            return asyncio.run(import_delivery({'instanceId':'mock'}, self.source, self.meta, execute))

        first = deliver()
        self.assertEqual(first, deliver())
        self.assertEqual(len(ai_asset_library.dispatch({'action':'catalog'}, store)['items']), 1)
        self.source.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            deliver()

    def test_review_required_and_project_read_back(self):
        calls = []
        meta = dict(self.meta, library='stcomp', createProject=True)
        item = dict(id='demo', archived=False, template={'id':'sample'})
        project = dict(id='project', revision=0)
        uploaded = bytearray()

        async def call(action, **args):
            calls.append(action)
            if action == 'begin_upload':
                return dict(id='key', offset=0, maxChunk=5)
            if action == 'upload_chunk':
                uploaded.extend(base64.b64decode(args['base64']))
                return dict(offset=len(uploaded))
            if action == 'finish_upload':
                return dict(id='key', sha256=hashlib.sha256(uploaded).hexdigest())
            if action == 'publish':
                return {} if args.get('dryRun') else dict(jobId='local')
            return dict(job=dict(state='ready', result=dict(item=item)), get=item,
                        project_create=project, project_get=project)[action]

        with self.assertRaises(ValueError):
            asyncio.run(transfer(self.source, meta, call))
        self.assertFalse(calls)
        meta['reviewedSha256'] = meta['sha256']
        result = asyncio.run(transfer(self.source, meta, call))
        self.assertEqual(result['projectId'], 'project')
        self.assertEqual(calls[-3:], ['get', 'project_create', 'project_get'])

    def test_local_ui_projection_and_read_only_search(self):
        products = consumer_catalog.cards({'kind':'products', 'items':[
            {'title':'Demo', 'slug':'px49yc'}, {'title':'Wrong', 'slug':'../outside'}]}, 'stcomp')
        self.assertEqual(products, {'kind':'products', 'items':[{'title':'Demo', 'slug':'px49yc'}]})
        row = dict(asset_uuid=UID, title='sample', prompt='private', preview_url='https://www.skillto.ai/demo',
                   public_summary='demo summary', metadata={'width':1920, 'height':1080, 'fps':30, 'rating_source':'private'},
                   access={'state':'locked', 'product_url':'https://www.skillto.ai.evil/s/abc'})
        content = {'items':[row, dict(row, access={'state':'granted'})]}
        with patch.object(consumer_catalog.subprocess, 'run', return_value=SimpleNamespace(
                stdout=json.dumps(dict(structuredContent=content)).encode())) as run:
            items = consumer_catalog.search(dict(library='stcomp', query='--save'))['items']
            command = run.call_args.args[0]
            self.assertIn('--query=--save', command)
            self.assertIn('--catalog-only', command)
            consumer_catalog.search(dict(library='stcomp', query='Demo', slug='px49yc'))
            self.assertIn('--slug=px49yc', run.call_args.args[0])
            self.assertNotIn('--query=Demo', run.call_args.args[0])
        self.assertTrue(items[0]['locked'])
        self.assertEqual(items[0]['summary'], 'demo summary')
        self.assertEqual(items[0]['specifications'], ['1920×1080', '30 fps'])
        self.assertNotIn('private', json.dumps(items[0]))
        self.assertFalse({'prompt','preview','product'}.intersection(items[0]))
        self.assertEqual(items[1]['prompt'], 'private')
        with self.assertRaises(ValueError):
            consumer_catalog.search(dict(library='admin'))
