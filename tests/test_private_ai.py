import asyncio
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


script = Path(__file__).resolve().parents[1] / 'skills/skillto-ai-studio-private-ai/scripts/operations.py'
spec = importlib.util.spec_from_file_location('private_ai', script)
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


class PrivateAI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'SKILL.md').write_text('---\nname: skillto-int-skill-product\n---', encoding='utf-8-sig')
        ref = self.root / 'references/private-operations.md'
        ref.parent.mkdir()
        types = {'poster_url': 'image', 'short_video_publish_date': 'date'}
        ref.write_text(' '.join(f'`{key}`' for key in [*ops.TOOLS, 'asset_upload_resource', *ops.COURSE])
                       + ''.join(f'\n| {key} | `{key}` | {types.get(key, "text")} |' for key in ops.PRODUCT),
                       encoding='utf-8-sig')
        self.schema = ops.contract(self.root, 'products')
        self.assertEqual(len(ops.contract(self.root, 'courses')), 3)

    def test_upgrade_preserves_columns_and_rejects_conflicts(self):
        table = dict(id='target', name='AI资产商品')
        project = dict(id='project', name=ops.ROOT, tables=[table])
        catalog = dict(knowledgeBases=[dict(id='base', name=ops.ROOT, projects=[project])])
        writes = []

        async def call(tool, **params):
            if tool == 'table_workspace':
                self.assertEqual(params, {'action': 'list'})
                return catalog
            self.assertEqual(tool, 'table_define')
            self.assertEqual(params['tableId'], 'target')
            if 'fields' in params:
                writes.append(params['fields'])
                fields[:] = params['fields']
            return fields

        def run(action):
            return asyncio.run(ops.operate(call, dict(action=action, table='products'), self.schema))

        self.assertEqual([f['name'] for f in self.schema[9:]], ['order_pitch', 'limited_offer_pitch'])
        for count in (7, 8, 9, 10, 11):
            fields = [dict(f, label='custom') for f in self.schema[:count]]
            writes.clear()
            self.assertEqual(len(run('schema')['fields']), count)
            self.assertFalse(writes)
            self.assertEqual(len(run('init')['fields']), 11)
            self.assertEqual(fields[0]['label'], 'custom')
            run('init')
            self.assertEqual(len(writes), int(count < 11))
        fields[0]['type'] = 'image'
        with self.assertRaisesRegex(ValueError, '结构不匹配'):
            run('init')
        self.assertFalse(writes)

    def test_multiline_and_invalid_inputs(self):
        values = dict(deliverables=['教程', '模板'], wake_word='词一\n词二', bargaining_response='回复一\n回复二')
        row = ops.record(dict(id='row', fields=ops.normalize(values, set(ops.PRODUCT))))
        self.assertEqual(row['fields'], values)
        for invalid in [dict(poster_url='/local.jpg'), dict(deliverables=['a\nb']),
                        dict(short_video_publish_date='2026-02-30'), dict(product_url='https://example.test')]:
            with self.assertRaises(ValueError):
                ops.normalize(invalid, set(ops.PRODUCT))

    def test_poster_upload_contract(self):
        path = self.root / 'sample.jpg'
        path.write_bytes(b'\xff\xd8\xffsample')
        schema = dict(properties=dict.fromkeys(['filename', 'mime_type', 'expected_type', 'content_base64']))
        tool = dict(name='asset_upload_resource', inputSchema=schema, annotations=None, _meta=None)

        def result(**data):
            return SimpleNamespace(returncode=0, stdout=json.dumps(data))

        with patch.object(ops.subprocess, 'run') as run, patch.object(ops, 'verify_poster') as verify:
            run.side_effect = [result(tools=[tool]), result(structuredContent={'url': '/upload/images/a/b.jpg'})]
            ops.upload('cli', path)
            verify.assert_called_once_with('https://www.skillto.ai/resources/upload/images/a/b.jpg', path.read_bytes())
            self.assertIn('asset_upload_resource', run.call_args.args[0])
            for override in [dict(annotations=dict(billingHint='paid')), dict(_meta={'skillto.ai/quoteRequired': True})]:
                run.reset_mock()
                run.side_effect = [result(tools=[{**tool, **override}])]
                with self.assertRaisesRegex(ValueError, '报价'):
                    ops.upload('cli', path)
                run.assert_called_once()
