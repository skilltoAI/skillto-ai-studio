"""Fetch and normalize public Douyin table covers for browser display."""
from hashlib import sha256
from http.client import HTTPException
from io import BytesIO
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import BoundedSemaphore, Lock
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image


COVER_PATH = '/STASS/api/v1/table/video-cover'
MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 16 * 1024 * 1024
CACHE_ENTRIES = 512
TIMEOUT = 8
HEIF_BRANDS = {b'heic', b'heix', b'hevc', b'hevx', b'heim', b'heis', b'hevm', b'hevs'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def source_url(value):
    if not isinstance(value, str) or len(value) > 4096 or re.search(r'[\x00-\x20\x7f#\\]', value):
        raise ValueError('Invalid cover source')
    url = urlsplit(value)
    if (url.scheme != 'https' or not re.fullmatch(r'p[0-9]{1,2}(?:-sign)?\.douyinpic\.com', url.netloc)
            or not re.fullmatch(r'/tos-cn-[ip]-[a-z0-9-]+/[a-zA-Z0-9_./~%:-]+', url.path)):
        raise ValueError('Invalid cover source')
    return value


def fetch_cover(source):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    deadline = monotonic() + TIMEOUT
    content = bytearray()
    try:
        with opener.open(Request(source, headers={'User-Agent': 'STASS/1.0'}), timeout=TIMEOUT) as response:
            while len(content) <= MAX_BYTES:
                if monotonic() > deadline:
                    raise TimeoutError('Cover fetch timed out')
                chunk = response.read1(min(65536, MAX_BYTES + 1 - len(content)))
                if not chunk:
                    return bytes(content)
                content.extend(chunk)
    except HTTPException as exc:
        raise OSError('Invalid cover server response') from exc
    raise ValueError('Cover exceeds size limit')


def is_heif(content):
    box_size = int.from_bytes(content[:4], 'big')
    return (content[4:8] == b'ftyp' and 16 <= box_size <= min(256, len(content)) and
            (content[8:12] in HEIF_BRANDS or
             any(content[i:i+4] in HEIF_BRANDS for i in range(16, box_size - 3, 4))))


def as_jpeg(content):
    if is_heif(content):
        # HEIF's MOV demuxer needs a seekable input. Only the scratch file is opened.
        with TemporaryDirectory(prefix='stass-video-cover-') as scratch:
            path = Path(scratch) / 'cover.heic'
            path.write_bytes(content)
            result = subprocess.run([
                get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-nostdin',
                '-protocol_whitelist', 'file,pipe', '-enable_drefs', '0',
                '-max_pixels', str(MAX_PIXELS), '-threads', '1', '-f', 'mov', '-i', str(path),
                '-map', '0:v:0', '-frames:v', '1',
                '-vf', r'scale=w=min(640\,iw):h=min(640\,ih):force_original_aspect_ratio=decrease',
                '-threads', '1', '-q:v', '3', '-c:v', 'mjpeg', '-f', 'image2pipe', 'pipe:1',
            ], capture_output=True, timeout=TIMEOUT, check=True,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        content = result.stdout
    with Image.open(BytesIO(content), formats=['JPEG', 'PNG', 'WEBP']) as image:
        if image.width * image.height > MAX_PIXELS:
            raise ValueError('Cover exceeds pixel limit')
        image.thumbnail((640, 640))
        with BytesIO() as output:
            image.convert('RGB').save(output, 'JPEG', quality=88)
            return output.getvalue()


class VideoCoverCache:
    def __init__(self, root):
        self.root = root
        self.slots = BoundedSemaphore(4)
        self.writes = Lock()

    def get(self, source):
        path = self.root / (sha256(source.encode('utf-8')).hexdigest() + '.jpg')
        with self.slots:
            try:
                return path.read_bytes()
            except OSError:
                pass
            content = as_jpeg(fetch_cover(source))
            try:
                self.save(path, content)
            except OSError:
                # The thumbnail remains usable when the optional cache is unavailable.
                pass
            return content

    def save(self, path, content):
        with self.writes:
            self.root.mkdir(parents=True, exist_ok=True)
            scratch = None
            try:
                with NamedTemporaryFile(dir=self.root, delete=False) as temporary:
                    scratch = Path(temporary.name)
                    temporary.write(content)
                scratch.replace(path)
            finally:
                if scratch is not None:
                    scratch.unlink(missing_ok=True)
            entries = sorted(self.root.glob('*.jpg'), key=lambda file: file.stat().st_mtime)
            for stale in entries[:-CACHE_ENTRIES]:
                stale.unlink(missing_ok=True)
