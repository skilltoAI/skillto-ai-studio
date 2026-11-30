import base64
from contextlib import nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from uuid import uuid4

import page_materials


class PageMaterialTests(unittest.TestCase):
    def test_new_rows_are_downloadable_and_removed_rows_are_revoked(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fonts = root/'fonts'
            fonts.mkdir()
            table_id = str(uuid4())
            table = {'fields':[{'name':k} for k in ('family','exportPath','name')], 'rows':[]}
            tables = SimpleNamespace(locked=nullcontext, load_table=lambda key: table,
                                     catalog=lambda: {'knowledgeBases':[{'projects':[{'tables':[{'id':table_id}]}]}]})
            args = {'action':'page_files','page':'table','pageId':table_id}
            def call(host='codex', **kwargs):
                return page_materials.dispatch({**args,**kwargs},host,tables,None,root)
            (root/'shared-materials').mkdir()
            (root/'shared-materials/page-sources.json').write_text(json.dumps({'codex':{'fontRoots':[str(fonts)]}}))
            self.assertEqual(call()['files'], [])
            font = fonts/'new.ttf'
            font.write_bytes(b'\x00\x01\x00\x00test')
            table['rows'].append({'id':'r','fields':{'name':'new','exportPath':str(fonts/'old.ttf')+'\n'+str(font)}})
            item, = call()['files']
            self.assertTrue(item['available'])
            self.assertEqual(base64.b64decode(call(action='read_page',id=item['id'])['base64']),font.read_bytes())
            self.assertEqual(call('claude')['files'], [])
            table['rows'][0]['fields']['exportPath']=str(root/'outside.ttf')
            self.assertFalse(call()['files'][0]['available'])
            table['rows'].clear()
            with self.assertRaises(ValueError):call(action='read_page',id=item['id'])
            with self.assertRaises(PermissionError):call('web')
            with self.assertRaises(ValueError):call(pageId='../data')
            self.assertEqual(list(page_materials.page_reference(root,'key','name','/STASS/generated/../token.png')), [])
