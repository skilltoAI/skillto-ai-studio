import contextlib
import base64
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ai_asset_library as assets
import ai_asset_media as media


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SimpleNamespace(ROOT=Path(self.temp.name), locked=contextlib.nullcontext,
            read_json=lambda p: json.loads(p.read_text()),
            write_json=lambda p,d: p.write_text(json.dumps(d)),
            event=lambda action,before,after: {'action':action,'before':before,'after':after})
        self.batch = {'action':'ingest','source':{'url':'https://my.feishu.cn/wiki/Example1','title':'Example','access':'anonymous','checkedAt':'2026-11-19'},
            'items':[{'library':'red-white','sourceBlockId':'Block1','title':'Test <action>','prompt':'Line 1\nLine 2',
                      'filename':'example.mp4','fileToken':'PublicFile1','mediaDigest':'a'*64,'playback':'source-page'}]}

    def test_character_default_topic_and_idempotent_import(self):
        def action(name, **args):
            return assets.dispatch({'action': name, 'library': 'character', **args}, self.store)

        listing = action('list_topics', scope='local')
        topic = listing['topics'][0]
        self.assertEqual((topic['title'], topic['id']), ('缺省', listing['defaultTopicId']))
        image = base64.b64encode(b'\x89PNG\r\n\x1a\nreference').decode()
        request = {'title': '小与', 'featureName': '白衣短发女人', 'itemKey': 'xiaoyu',
                   'media': {'turnaround': {'filename': 'views.png', 'base64': image}}}
        self.assertTrue(action('import_character', **request, dryRun=True)['dryRun'])
        self.assertEqual(action('list_items', topicId=topic['id'])['items'], [])
        self.assertFalse((self.store.ROOT / 'ai-character-media').exists())
        with self.assertRaisesRegex(ValueError, '长度'):
            action('import_character', **{**request, 'featureName': '一二三四五六七八九'})
        imported = action('import_character', **request)
        self.assertTrue(imported['created'])
        self.assertFalse(action('import_character', **request)['created'])
        row = action('get_item', topicId=topic['id'], itemId=imported['item']['id'])['item']
        self.assertEqual(set(row['media']), {'turnaround'})
        self.assertEqual(len(list((self.store.ROOT / 'ai-character-media').iterdir())), 1)
        with self.assertRaisesRegex(ValueError, '固定保留'):
            action('delete_topic', topicId=topic['id'])

    def test_update_character_voice(self):
        import hashlib
        from studio_media import StudioMedia

        def action(name, **kwargs):
            return assets.dispatch(dict(action=name, library='character', **kwargs), self.store)

        def upload(name, raw):
            store = StudioMedia(self.store.ROOT)
            digest = hashlib.sha256(raw).hexdigest()
            from runtime_state import atomic_json
            key = digest[:32]
            directory = store.entry(key)
            directory.mkdir(parents=True)
            (directory / 'content').write_bytes(raw)
            atomic_json(directory / 'info.json', dict(filename=name, sha256=digest, size=len(raw),
                                                      mime='audio/wav', complete=True))
            return key

        image = dict(filename='view.png', base64=base64.b64encode(b'\x89PNG\r\n\x1a\nimg').decode())
        mp3 = dict(filename='old.mp3', base64=base64.b64encode(b'ID3old').decode())
        original = action('import_character', title='角色', featureName='短发', itemKey='ref',
                          media=dict(turnaround=image, expressions=image, voice=mp3))['item']
        first = original['media']['voice']
        args = dict(itemId=original['id'], expectedVoiceSha256=first['sha256'],
                    mediaId=upload('new.wav', b'RIFF0000WAVEdata'))
        name = 'update_character_voice'
        path = self.store.ROOT/'ai-assets.json'
        initial = path.read_bytes()
        preview = action(name, dryRun=True, **args)
        self.assertTrue(preview['changed'])
        self.assertEqual(path.read_bytes(), initial)
        self.assertFalse(assets.ai_asset_characters.media_path(self.store, preview['item']['media']['voice']).exists())
        for extra in [dict(scope='official'), dict(expectedVoiceSha256=None), dict(mediaId='../invalid')]:
            with self.assertRaises(ValueError):
                action(name, **{**args, **extra})
        result = action(name, **args)['item']
        self.assertEqual(result['id'], original['id'])
        self.assertEqual(result['media'], {**original['media'], 'voice': preview['item']['media']['voice']})
        self.assertEqual(assets.ai_asset_characters.media_path(self.store, first).read_bytes(), b'ID3old')
        self.assertEqual(assets.ai_asset_characters.media_path(self.store, result['media']['voice']).read_bytes(),
                         b'RIFF0000WAVEdata')
        written = path.read_bytes()
        self.assertFalse(action(name, **args)['changed'])
        self.assertEqual(written, path.read_bytes())
        self.assertEqual(json.loads(written)['history'][-1]['before'], original)

    def test_bad_local_upload_never_enters_catalog(self):
        def action(name, **args):
            return assets.dispatch({'action': name, **args}, self.store)

        topic = action('create_topic', title='本机专题')['topic']
        upload = {'topicId': topic['id'], 'itemKey': 'clip-1', 'title': '本机片段',
                  'filename': 'clip.mp4', 'size': 12, 'sha256': 'a' * 64}
        with self.assertRaises(ValueError):
            action('begin_upload', **{**upload, 'filename': '../clip.mp4'})
        key = action('begin_upload', **upload)['uploadId']
        with self.assertRaises(ValueError):
            action('upload_chunk', uploadId=key, offset=1, base64='AAAA')
        action('upload_chunk', uploadId=key, offset=0, base64='AAAAAGZ0eXBpc29t')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            action('finish_upload', uploadId=key)
        self.assertEqual(action('catalog')['items'], [])
        self.assertTrue(action('abort_upload', uploadId=key)['aborted'])
        self.assertEqual(list((self.store.ROOT / 'ai-asset-media').iterdir()), [])

    def tearDown(self):
        self.temp.cleanup()

    def test_personal_topics_preserve_hierarchy_and_protect_external_assets(self):
        def action(name, **args):
            return assets.dispatch({'action': name, 'library': 'red-white', **args}, self.store)

        def topic(title, parent=None):
            return action('create_topic', title=title, parentId=parent)['topic']['id']

        first, second = topic('第一组'), topic('第二组')
        child = topic('子专题', first)
        with self.assertRaises(ValueError):
            topic('第三级', child)
        with self.assertRaises(ValueError):
            action('update_topic', topicId=first, parentId=second)
        action('update_topic', topicId=child, parentId=second)
        action('update_topic', topicId=second, beforeId=first)
        rows = action('list_topics', scope='local')['topics']
        self.assertEqual([row['id'] for row in rows if not row['parentId']], [second, first])
        self.assertEqual([row['id'] for row in action('list_topics', scope='local', query='子专题')['topics']],
                         [second, child])
        item = action('create_item', topicId=child, itemKey='shot-1', title='条目')['item']
        action('update_item', topicId=first, itemId=item['id'], title='更新')
        action('rate_item', rating=4.5, itemId=item['id'])
        self.assertEqual(action('get_item', scope='local', topicId=first, itemId=item['id'])['item']['rating'], 4.5)
        with self.assertRaises(ValueError):
            action('delete_topic', topicId=first)
        action('delete_item', itemId=item['id'])
        action('delete_topic', topicId=first)
        self.assertNotEqual(topic('第一组'), first)
        action('ingest', source=self.batch['source'], items=self.batch['items'])
        server = action('list_topics', scope='server')['topics'][0]
        imported = action('list_items', scope='server', topicId=server['id'])['items'][0]
        with self.assertRaises(ValueError):
            action('rate_item', itemId=imported['id'], rating=1)
        with self.assertRaises(ValueError):
            action('delete_topic', topicId=server['id'])
        official = {'id': 'sto_fixture', 'title': '官方'}
        with patch('red_white_cloud.official_list', return_value={'topics': [official], 'defaultTopicId': official['id']}), \
                patch('red_white_cloud.official_embed', return_value={'protocolVersion': 1}):
            self.assertFalse(action('get_topic', topicId=official['id'])['topic']['editable'])
            self.assertEqual(action('get_topic', topicId=official['id'])['open']['protocolVersion'], 1)

    def test_atomic_idempotent_metadata_only_and_duplicate_attribution(self):
        assets.dispatch({**self.batch,'dryRun':True},self.store)
        self.assertFalse((self.store.ROOT/'ai-assets.json').exists())
        assets.dispatch(self.batch,self.store)
        self.assertFalse(assets.dispatch(self.batch,self.store)['changed'])
        other = {**self.batch,'source':{**self.batch['source'],'url':'https://my.feishu.cn/wiki/Example2'}}
        assets.dispatch(other,self.store)
        data = assets.dispatch({},self.store)
        self.assertEqual(len(data['items']),1)
        self.assertEqual(len(data['items'][0]['references']),2)
        self.assertEqual(data['items'][0]['prompt'],'Line 1\nLine 2')
        self.assertEqual([p.name for p in self.store.ROOT.iterdir()],['ai-assets.json'])
        before=(self.store.ROOT/'ai-assets.json').read_bytes()
        for url in ('http://localhost/x','https://evil.test/wiki/X','https://my.feishu.cn/wiki/A?secret=x'):
            with self.assertRaises(ValueError):
                assets.dispatch({**self.batch,'source':{**self.batch['source'],'url':url}},self.store)
        with self.assertRaises(ValueError):
            assets.dispatch({**self.batch,'items':self.batch['items']+[{'library':'invalid'}]},self.store)
        self.assertEqual((self.store.ROOT/'ai-assets.json').read_bytes(),before)

    def test_stream_is_bounded_and_closed_without_files(self):
        response=io.BytesIO(b'video'*50000)
        self.assertEqual(sum(map(len,media.stream_chunks(response))),250000)
        self.assertTrue(response.closed)
        self.assertEqual(list(self.store.ROOT.iterdir()),[])
        with patch.object(media,'MAX_MEDIA',10), self.assertRaises(ValueError):
            list(media.stream_chunks(io.BytesIO(b'video'*100)))

    def test_media_range_and_type_checks(self):
        item={'fileToken':'PublicFile1','sourceUrl':'https://my.feishu.cn/wiki/Example1#Block1'}
        with self.assertRaises(ValueError):media.open_media(item,'bytes=0-4,8-12')
        response=SimpleNamespace(status=200,headers={'Content-Type':'text/html'},close=lambda:None)
        with patch.object(media,'anonymous_headers',return_value={}), patch.object(media.urllib.request,'build_opener') as opener:
            opener.return_value.open.return_value=response
            with self.assertRaisesRegex(ValueError,'可播放视频'):media.open_media(item)


if __name__=='__main__': unittest.main()
