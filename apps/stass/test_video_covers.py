from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from video_covers import VideoCoverCache, as_jpeg, is_heif, source_url


SOURCE = 'https://p3-sign.douyinpic.com/tos-cn-i-dy/example~tplv.image?x=1&y=2'


class VideoCoverTests(unittest.TestCase):
    def test_only_douyin_image_cdn_paths_are_allowed(self):
        self.assertEqual(source_url(SOURCE), SOURCE)
        self.assertTrue(source_url(SOURCE.replace('i-dy', 'i-0813c000-ce')))
        self.assertTrue(source_url(SOURCE.replace('i-dy', 'p-0015c000-ce')))
        for invalid in (
            None, '//127.0.0.1/tos-cn-i-dy/example', SOURCE.replace('https:', 'http:'),
            SOURCE.replace('.com/', '.com.evil.test/'), SOURCE.replace('.com/', '.com:443/'),
            SOURCE.replace('p3-sign.', 'user@p3-sign.'), SOURCE.replace('i-dy/', 'private/'),
            SOURCE + '#fragment', SOURCE + '\n',
        ):
            with self.subTest(source=invalid), self.assertRaises(ValueError):
                source_url(invalid)

    def test_heif_detection_distinguishes_mp4(self):
        self.assertTrue(is_heif(bytes.fromhex('00000018') + b'ftypmif1\0\0\0\0mif1heic'))
        self.assertFalse(is_heif(bytes.fromhex('00000018') + b'ftypmp42\0\0\0\0mp42isom'))
        self.assertFalse(is_heif(bytes.fromhex('ffffffff') + b'ftypheic'))

    def test_thumbnail_survives_source_failure_and_cache_reopen(self):
        with BytesIO() as buffer:
            Image.new('RGBA', (1280, 640), 'red').save(buffer, format='PNG')
            png = buffer.getvalue()
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / 'cache'
            with patch('video_covers.fetch_cover', return_value=png) as upstream:
                result = VideoCoverCache(root).get(SOURCE)
                upstream.assert_called_once_with(SOURCE)
            with Image.open(BytesIO(result)) as image:
                self.assertEqual((image.format, image.size), ('JPEG', (640, 320)))
            with patch('video_covers.fetch_cover', side_effect=OSError) as upstream:
                self.assertEqual(VideoCoverCache(root).get(SOURCE), result)
                upstream.assert_not_called()

    def test_rejects_non_images(self):
        with self.assertRaises(OSError):
            as_jpeg(b'<html>not an image</html>')
