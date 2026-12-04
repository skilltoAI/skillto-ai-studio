"""StComp library, uploads, project revisions and renderer jobs."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import RLock
from uuid import uuid4
from zipfile import ZipFile

from runtime_state import atomic_json
from optional_components import setup_prompt

ENGINE = Path(__file__).resolve().parent / 'modules' / 'stcomp' / 'cli.mjs'
RANDOM_NAME = re.compile(r'[a-z][a-z0-9]{7}\.zip\Z')
HASH = re.compile(r'[a-f0-9]{64}\Z')
IDENT = re.compile(r'[a-f0-9]{32}\Z')
MEDIA = {'.png', '.jpg', '.jpeg', '.webp', '.avif', '.wav', '.m4a', '.mp3', '.aac',
         '.ogg', '.flac', '.mp4', '.webm', '.mov', '.mkv'}
CHUNK = 1024 * 1024
MAX_FILE = 512 * 1024 * 1024
SEMANTIC_ALIASES = {
    '数据增长': ('上涨', '增长', '增幅'), '数据下滑': ('大跌', '下降', '下跌'),
    '事件时间轴': ('时间线', '历史时间轴'), '产品展示': ('产品截图', '产品录屏'),
    '强调': ('重点', '强调数字', '关键数字'), '枚举': ('列表', '要点', '列举'),
    '案例展示': ('案例', '作品合集', '大量案例', '海量案例'),
}

def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    with path.open('rb') as data:
        return hashlib.file_digest(data, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def ident(value):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        raise ValueError('无效 StComp 资源 ID')
    return value


def rating(value):
    if value is not None and (type(value) not in (int, float) or not 0.5 <= value <= 5 or int(value * 2) != value * 2):
        raise ValueError('人工评分须为 0.5–5 星或空值')
    return value


def engine(command, *args):
    if os.environ.get('STASS_RELEASE_EDITION') == 'minimal':
        raise ValueError(setup_prompt('StComp 本地渲染', '需要安装 StComp 引擎'))
    try:
        process = subprocess.run(['node', str(ENGINE), command, *(str(arg) for arg in args)],
                                 stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8',
                                 errors='replace', timeout=45 * 60,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except FileNotFoundError as exc:
        raise ValueError('StComp 引擎需要已安装的 Node.js 22+、FFmpeg 和 Chromium') from exc
    try:
        response = json.loads(process.stdout)
    except ValueError as exc:
        detail = process.stderr.strip()[-2200:] or '引擎未返回 JSON'
        raise ValueError(detail) from exc
    if process.returncode or not response.get('ok'):
        details = json.dumps(response.get('details', []), ensure_ascii=False)
        raise ValueError(response.get('error', 'StComp 引擎失败') + (' ' + details if details != '[]' else ''))
    return response


class StCompService:
    def __init__(self, root):
        self.root = root / 'stcomp'
        self.lock = RLock()
        self.pool = ThreadPoolExecutor(1, thread_name_prefix='stcomp')
        self.jobs = {}
        self.commands = {
            'catalog': self.search, 'search': self.search, 'get': self.get, 'update': self.update,
            'archive': self.archive, 'publish': self.publish, 'begin_upload': self.begin_upload,
            'upload_chunk': self.upload_chunk, 'finish_upload': self.finish_upload, 'abort_upload': self.abort_upload,
            'create_topic': self.create_topic, 'project_create': self.project_create, 'project_get': self.project_get,
            'project_save': self.project_save, 'project_edit_template': self.project_edit_template, 'project_list': self.project_list,
            'project_accept_derivative': self.project_accept_derivative,
            'project_render': self.project_render, 'job': self.job, 'project_plan': self.project_plan,
        }

    def data(self):
        file = self.root / 'library.json'
        return read(file) if file.is_file() else {
            'items': {}, 'topics': {'test': '测试'}, 'assets': {}, 'history': [],
        }

    def save(self, data):
        self.root.mkdir(exist_ok=True)
        atomic_json(self.root / 'library.json', data)

    def call(self, args):
        if not isinstance(args, dict):
            raise ValueError('预期对象')
        handler = self.commands.get(args.get('action', 'catalog'))
        if not handler:
            raise ValueError('未知 StComp 操作')
        return handler(args)

    def begin_upload(self, args):
        name, digest, size = args.get('filename'), args.get('sha256'), args.get('size')
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,159}', name):
            raise ValueError('文件名须为简单的 ASCII basename')
        suffix = Path(name).suffix.lower()
        if (suffix not in MEDIA and not RANDOM_NAME.fullmatch(name)) or not isinstance(digest, str) or not HASH.fullmatch(digest):
            raise ValueError('只接受随机名 StComp ZIP 或支持的媒体及其 SHA-256')
        if type(size) is not int or not 0 < size <= MAX_FILE:
            raise ValueError('上传大小须在 1 字节至 512 MiB 内')
        key = hashlib.sha256((name + ':' + digest).encode()).hexdigest()[:32]
        info = {'id': key, 'filename': name, 'size': size, 'sha256': digest, 'suffix': suffix}
        with self.lock:
            data = self.data()
            if key in data['assets']:
                return dict(info, offset=size, maxChunk=CHUNK, complete=True)
            if args.get('dryRun'):
                return dict(info, offset=0, maxChunk=CHUNK, dryRun=True)
            folder = self.root / 'uploads' / key
            folder.mkdir(parents=True, exist_ok=True)
            (folder / 'bytes').touch(exist_ok=True)
            atomic_json(folder / 'upload.json', info)
            return dict(info, offset=(folder / 'bytes').stat().st_size, maxChunk=CHUNK)

    def upload_chunk(self, args):
        key = ident(args['uploadId'])
        offset, encoded = args['offset'], args['base64']
        if type(offset) is not int or not isinstance(encoded, str) or len(encoded) > 4 * ((CHUNK + 2) // 3):
            raise ValueError('上传分块格式无效')
        chunk = base64.b64decode(encoded, validate=True)
        if not chunk or len(chunk) > CHUNK:
            raise ValueError('上传分块长度无效')
        with self.lock:
            folder = self.root / 'uploads' / key
            info = read(folder / 'upload.json')
            path = folder / 'bytes'
            current = path.stat().st_size
            if offset != current:
                return {'id': key, 'offset': current}
            if current + len(chunk) > info['size']:
                raise ValueError('分块超过声明大小')
            with path.open('ab') as target:
                target.write(chunk)
            return {'id': key, 'offset': current + len(chunk)}

    def finish_upload(self, args):
        key = ident(args['uploadId'])
        with self.lock:
            data = self.data()
            if key in data['assets']:
                return data['assets'][key]
            folder = self.root / 'uploads' / key
            info = read(folder / 'upload.json')
            source = folder / 'bytes'
            if source.stat().st_size != info['size'] or sha256(source) != info['sha256']:
                raise ValueError('上传文件长度或摘要不一致')
            target = self.root / 'assets' / key / info['filename']
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, target)
            data['assets'][key] = info
            try:
                self.save(data)
            except Exception:
                os.replace(target, source)
                raise
            shutil.rmtree(folder)
            return info

    def abort_upload(self, args):
        with self.lock:
            folder = self.root / 'uploads' / ident(args['uploadId'])
            if folder.is_dir():
                shutil.rmtree(folder)
        return {'aborted': True}

    def asset(self, data, key):
        info = data['assets'][ident(key)]
        return self.root / 'assets' / info['id'] / info['filename'], info

    @staticmethod
    def matches(record, args):
        m = record['manifest']
        if not args.get('includeArchived') and record['archived']:
            return False
        if args.get('topic') and record['topic'] != args['topic']:
            return False
        hay = ' '.join([record['title'], m['description'], *m['semantics'], *m['themes']]).casefold()
        if args.get('query') and not all(term in hay for term in str(args['query']).casefold().split()):
            return False
        semantic_tags = set(m['semantics'])
        for value in args.get('semantics', []):
            if not any(value == tag or value in SEMANTIC_ALIASES.get(tag, ()) for tag in semantic_tags):
                return False
        if not set(args.get('themes', [])).issubset(m['themes']):
            return False
        if args.get('minRating') is not None and (record['rating'] is None or record['rating'] < args['minRating']):
            return False
        if args.get('seconds') is not None and not m['timing']['minFrames'] <= args['seconds'] * m['fps'] <= m['timing']['maxFrames']:
            return False
        if args.get('width') and args.get('height') and m['width'] * args['height'] != m['height'] * args['width']:
            return False
        for slot, count in args.get('mediaCounts', {}).items():
            spec = m['media'].get(slot)
            if not spec or not spec['min'] <= count <= spec['max']:
                return False
        for slot, count in args.get('itemCounts', {}).items():
            spec = record['contentSchema']['properties'].get(slot, {})
            if spec.get('type') != 'array' or not spec.get('minItems',0) <= count <= spec['maxItems']:
                return False
        return True

    def search(self, args):
        with self.lock:
            data = self.data()
            rows = [item for item in data['items'].values() if self.matches(item, args)]
            rows.sort(key=lambda item: (-(item['rating'] or 0), item['title'], item['id']))
            return {'topics': [{'id': key, 'title': title} for key, title in data['topics'].items()],
                    'items': rows[:max(1, min(100, int(args.get('limit', 60))))], 'count': len(rows)}

    def topic_list(self):
        with self.lock:
            data = self.data()
            dates = {}
            for item in data['items'].values():
                key = item['topic']
                dates[key] = max(dates.get(key, ''), item.get('createdAt', ''))
            return [{'id': key, 'title': title, 'createdAt': dates.get(key)}
                    for key, title in data['topics'].items()]

    def get(self, args):
        with self.lock:
            return self.data()['items'][ident(args['id'])]

    def create_topic(self, args):
        title = args.get('title', '').strip()
        if not title or len(title) > 80:
            raise ValueError('请提供不超过 80 字的专题名')
        with self.lock:
            data = self.data()
            key = next((key for key, value in data['topics'].items() if value == title), None)
            if key is None:
                key = uuid4().hex
                data['topics'][key] = title
                if not args.get('dryRun'):
                    self.save(data)
            return {'id': key, 'title': title}

    def update(self, args):
        with self.lock:
            data = self.data()
            record = data['items'][ident(args['id'])]
            if args.get('expectedRevision') != record['revision']:
                raise ValueError('StComp 已有更新，请刷新后重试')
            if 'rating' in args:
                record['rating'] = rating(args['rating'])
                record['ratingSource'] = 'human' if record['rating'] is not None else None
            if 'title' in args:
                title = args['title'].strip()
                if not title or len(title) > 160:
                    raise ValueError('无效模板标题')
                record['title'] = title
            if 'topic' in args:
                if args['topic'] not in data['topics']:
                    raise ValueError('专题不存在')
                record['topic'] = args['topic']
            if 'archived' in args:
                if type(args['archived']) is not bool:
                    raise ValueError('归档状态须为布尔值')
                record['archived'] = args['archived']
            record['revision'] += 1
            data['history'].append({'action': 'update', 'id': record['id'], 'revision': record['revision'],
                                    'rating': record['rating'], 'time': now()})
            self.save(data)
            return record

    def archive(self, args):
        return self.update({**args, 'archived': True})

    def submit(self, task, key=None):
        with self.lock:
            if key:
                for job in self.jobs.values():
                    if job.get('key') == key and job['state'] != 'error':
                        return {'jobId': job['id'], 'state': job['state']}
            if sum(job['state'] in ('queued', 'running') for job in self.jobs.values()) >= 12:
                raise ValueError('StComp 渲染队列已满')
            self.jobs = {key: value for key, value in self.jobs.items()
                         if value['state'] in ('queued', 'running') or len(self.jobs) < 250}
            job_id = uuid4().hex
            self.jobs[job_id] = {'id': job_id, 'state': 'queued', 'key': key}

        def work():
            with self.lock:
                self.jobs[job_id]['state'] = 'running'
            try:
                result = task(job_id)
            except Exception as exc:
                with self.lock:
                    self.jobs[job_id].update(state='error', error=str(exc))
            else:
                with self.lock:
                    self.jobs[job_id].update(state='ready', result=result)

        self.pool.submit(work)
        return {'jobId': job_id, 'state': 'queued'}

    def job(self, args):
        with self.lock:
            return {key: value for key, value in self.jobs[ident(args['jobId'])].items() if key != 'key'}

    def publish(self, args):
        with self.lock:
            data = self.data()
            package, info = self.asset(data, args['packageAssetId'])
            topic = args.get('topic', 'test')
            if not RANDOM_NAME.fullmatch(info['filename']) or topic not in data['topics']:
                raise ValueError('需要符合命名规则的 ZIP 和有效专题')
            if sha256(package) != info['sha256']:
                raise ValueError('上传文件摘要不一致')
            human = rating(args.get('rating'))
            inspection = engine('inspect', package)
            ref = inspection['template']
            for record in data['items'].values():
                if record['template']['id'] == ref['id'] and record['template']['version'] == ref['version']:
                    if record['template'] != ref:
                        raise ValueError('模板版本已发布且摘要不同')
                    return {'item': record, 'existing': True}
            if args.get('dryRun'):
                return {'dryRun': True, 'template': ref, 'topic': topic, 'title': inspection['manifest']['title']}

        def publish_job(job_id):
            output = self.root / 'outputs' / job_id
            validated = engine('validate', package, '--out', output, '--video')
            checked = validated['receipt']
            if checked['template'] != ref:
                raise ValueError('验收模板身份不一致')
            with self.lock:
                data = self.data()
                for current in data['items'].values():
                    if current['template']['id'] == ref['id'] and current['template']['version'] == ref['version']:
                        if current['template'] != ref:
                            raise ValueError('模板版本已发布且摘要不同')
                        return {'item': current}
                record_id = uuid4().hex
                artifacts = [self.output_ref(output, Path(path)) for path in validated['frames']]
                demo = self.output_ref(output, Path(validated['video']['file']))
                record = {'id': record_id, 'template': ref, 'manifest': inspection['manifest'],
                          'contentSchema': inspection['contentSchema'], 'title': inspection['manifest']['title'],
                          'topic': topic, 'rating': human, 'ratingSource': 'human' if human is not None else None,
                          'createdAt': now(), 'revision': 0, 'archived': False, 'packageAssetId': info['id'],
                          'packagePath': str(package), 'packageUrl': self.media_url('package', info['id']),
                          'receiptPath': validated['receiptFile'],
                          'demoVideo': self.media_url('output', demo), 'keyframes': [
                              self.media_url('output', artifact) for artifact in artifacts]}
                data['items'][record_id] = record
                data['history'].append({'action':'publish', 'id':record_id, 'time':now()})
                self.save(data)
                return {'item': record}

        return self.submit(publish_job, key='publish:' + ref['digest'])

    @staticmethod
    def media_url(kind, resource):
        return '/STASS/stcomp-media/' + kind + '/' + resource

    @staticmethod
    def output_ref(output, file):
        return output.name + '/' + file.relative_to(output).as_posix()

    def file(self, kind, resource):
        if kind == 'package':
            path, info = self.asset(self.data(), resource)
            if info['suffix'] != '.zip':
                raise ValueError('不是模板包')
            return path, 'application/zip'
        if kind != 'output':
            raise ValueError('未知资源类别')
        parts = resource.split('/')
        if not parts or not all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', part) for part in parts):
            raise ValueError('无效输出资源')
        ident(parts[0])
        root = (self.root / 'outputs' / parts[0]).resolve()
        path = root.joinpath(*parts[1:]).resolve()
        if path.suffix.lower() not in ('.png', '.mp4', '.json') or not path.is_relative_to(root) or not path.is_file():
            raise ValueError('输出资源不存在')
        return path, mimetypes.guess_type(path)[0] or 'application/octet-stream'

    def project_directory(self, key):
        return self.root / 'projects' / ident(key)

    @staticmethod
    def derivatives(project):
        path = project / 'derivatives.json'
        return read(path) if path.is_file() else {}

    def project_accept_derivative(self, args):
        key = ident(args['projectId'])
        with self.lock:
            project = self.project_get(args)
            source, info = self.asset(self.data(), args['packageAssetId'])
            purpose = args.get('purpose', '').strip()
            if info['suffix'] != '.zip' or not 0 < len(purpose) <= 2000:
                raise ValueError('需要独立 StComp 副本 ZIP 和修改目的')
            if sha256(source) != info['sha256']:
                raise ValueError('副本完整性检查失败')
            inspection = engine('inspect', source)
            parent = inspection['manifest'].get('parent')
            ref = inspection['template']
            if not parent or not any(row['template'] == parent for row in project['timeline']['instances']):
                raise ValueError('副本须来源于本工程锁定的模板版本')
            if parent['id'] != ref['id'] or parent['version'] == ref['version']:
                raise ValueError('副本须使用原模板标识和独立版本号')
            directory = self.project_directory(key)

        def accept_job(job_id):
            output = self.root / 'outputs' / job_id
            result = engine('validate', source, '--out', output, '--video')
            if result['receipt']['template'] != ref:
                raise ValueError('副本验收回执与提交版本不一致')
            with self.lock:
                copies = self.derivatives(directory)
                if any(row['template']['id'] == ref['id'] and row['template']['version'] == ref['version']
                       and row['template'] != ref for row in copies.values()):
                    raise ValueError('工程内该模板版本已被另一份副本使用')
                parent_registry = read(Path(project['registryPath']))
                original = next(row for row in parent_registry if row['template'] == parent)
                with ZipFile(original['path']) as archive:
                    base_files = json.loads(archive.read('integrity.json'))['files']
                files = result['receipt']['changes']['files']
                changes = [path for path in sorted(base_files.keys() | files.keys()) if base_files.get(path) != files.get(path)]
                copies[ref['digest']] = {'template': ref, 'parent': parent, 'packagePath': str(source),
                                         'receiptPath': result['receiptFile'], 'changes': changes, 'purpose': purpose,
                                         'title': inspection['manifest']['title'], 'manifest': inspection['manifest'],
                                         'contentSchema': inspection['contentSchema']}
                atomic_json(directory / 'derivatives.json', copies)
                return {'template': ref, 'parent': parent, 'purpose': purpose, 'changes': changes,
                        'frames': [self.media_url('output', self.output_ref(output, Path(frame))) for frame in result['frames']]}

        return self.submit(accept_job, key='derivative:' + key + ':' + ref['digest'])

    def registry(self, library, timeline, path, project):
        refs = {item['template']['digest']: item['template'] for item in timeline['instances']}
        records = {item['template']['digest']: item for item in library['items'].values()}
        records.update(self.derivatives(project))
        registry = []
        for hash_value, ref in refs.items():
            record = records.get(hash_value)
            if not record or record['template'] != ref:
                raise ValueError('时间线引用了未入库验收的模板版本')
            registry.append({'template': ref, 'path': record['packagePath'], 'receipt': record['receiptPath']})
        atomic_json(path, registry)

    def project_create(self, args):
        key = uuid4().hex
        project = self.project_directory(key)
        project.mkdir(parents=True)
        with self.lock:
            try:
                library = self.data()
                timeline = args.get('timeline')
                if timeline is None:
                    item = library['items'][ident(args['templateId'])]
                    if item['archived']:
                        raise ValueError('模板已归档')
                    timeline = self.demo_project(item, project)
                self.stage_inputs(args.get('assets', {}), project, library)
                return self.save_project(key, timeline, None, library)
            except Exception:
                shutil.rmtree(project)
                raise

    def demo_project(self, item, project):
        info = engine('inspect', item['packagePath'])
        demo, manifest = info['demo'], info['manifest']
        if not demo:
            raise ValueError('模板没有默认示例绑定')
        bindings = {}
        with ZipFile(item['packagePath']) as archive:
            for slot, files in demo.get('media', {}).items():
                bindings[slot] = []
                for file in files:
                    ext = Path(file).suffix.lower()
                    data = archive.read(file)
                    asset_hash = hashlib.sha256(data).hexdigest()
                    name = 'media/' + asset_hash + ext
                    path = project / 'inputs' / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    if not path.exists():
                        path.write_bytes(data)
                    bindings[slot].append({'file': name, 'kind': 'video' if ext in ('.mp4', '.webm', '.mov', '.mkv') else 'image',
                                           'sha256': asset_hash})
        duration = manifest['timing']['nativeFrames']
        return {'contractVersion': 1, 'title': manifest['title'], 'width': manifest['width'],
                'height': manifest['height'], 'fps': manifest['fps'], 'durationFrames': duration,
                'instances': [{'id': 'scene-1', 'template': item['template'], 'startFrame': 0,
                               'durationFrames': duration, 'track': 0, 'zIndex': 0, 'content': demo['content'],
                               'media': bindings}]}

    def stage_inputs(self, bindings, project, library):
        if not isinstance(bindings, dict):
            raise ValueError('素材映射须为对象')
        inputs = project / 'inputs'
        inputs.mkdir(exist_ok=True)
        (inputs / 'media').mkdir(exist_ok=True)
        for file, identity in bindings.items():
            source, info = self.asset(library, identity)
            suffix = info['suffix']
            if suffix not in MEDIA or file != ('media/' + info['sha256'] + suffix):
                raise ValueError('素材绑定须使用上传媒体摘要路径')
            target = inputs / file
            if not target.exists():
                temporary = target.with_name(target.name + '.' + uuid4().hex + '.tmp')
                try:
                    shutil.copyfile(source, temporary)
                    if sha256(temporary) != info['sha256']:
                        raise ValueError('上传素材摘要不一致')
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)

    def project_save(self, args):
        key = ident(args['projectId'])
        with self.lock:
            project = self.project_directory(key)
            previous = read(project / 'project.json')
            if args.get('expectedRevision') != previous['revision']:
                raise ValueError('工程版本已更新，请刷新后重试')
            library = self.data()
            self.stage_inputs(args.get('assets', {}), project, library)
            return self.save_project(key, args['timeline'], previous, library)

    def save_project(self, key, timeline, previous, library):
        project = self.project_directory(key)
        revision = 0 if previous is None else previous['revision'] + 1
        with tempfile.TemporaryDirectory(dir=project, prefix='stage-') as staged:
            stage = Path(staged)
            atomic_json(stage / 'timeline.json', timeline)
            self.registry(library, timeline, stage / 'registry.json', project)
            engine('check-project', stage / 'timeline.json', '--registry', stage / 'registry.json',
                   '--inputs', project / 'inputs', '--out', stage / 'check')
            target = project / 'revisions' / str(revision)
            target.mkdir(parents=True, exist_ok=True)
            for file in ('timeline.json', 'registry.json'):
                os.replace(stage / file, target / file)
            version = {'id': key, 'revision': revision, 'title': timeline.get('title', 'StComp 工程'),
                       'updatedAt': now(), 'timelinePath': str(target / 'timeline.json'),
                       'registryPath': str(target / 'registry.json'), 'inputsPath': str(project / 'inputs')}
            atomic_json(project / 'project.json', version)
        return {**version, 'timeline': timeline, 'derivatives': list(self.derivatives(project).values())}

    def project_edit_template(self, args):
        key = ident(args['projectId'])
        with self.lock:
            previous = self.project_get(args)
            if previous['revision'] != args.get('expectedRevision'):
                raise ValueError('工程版本已更新，请刷新后重试')
            library = self.data()
            chosen = library['items'][ident(args['templateId'])]
            if chosen['archived']:
                raise ValueError('模板已归档')
            timeline = previous['timeline']
            project = self.project_directory(key)
            demo = self.demo_project(chosen, project)
            instance = demo['instances'][0]
            if args.get('instanceId'):
                item = next((item for item in timeline['instances'] if item['id'] == args['instanceId']), None)
                if item is None:
                    raise ValueError('场景实例不存在')
                instance.update({field: item[field] for field in ('id','startFrame','durationFrames','track','zIndex')})
                timeline['instances'][timeline['instances'].index(item)] = instance
            else:
                if timeline.get('voice'):
                    raise ValueError('有旁白的工程请先替换场景或在已有区间内编排')
                instance['id'] = 'scene-' + uuid4().hex[:12]
                instance['startFrame'] = timeline['durationFrames']
                instance['durationFrames'] = round(instance['durationFrames'] * timeline['fps'] / demo['fps'])
                timeline['durationFrames'] += instance['durationFrames']
                timeline['instances'].append(instance)
            return self.save_project(key, timeline, previous, library)

    def project_get(self, args):
        key = ident(args['projectId'])
        with self.lock:
            project = self.project_directory(key)
            info = read(project / 'project.json')
            return {**info, 'timeline': read(project / 'revisions' / str(info['revision']) / 'timeline.json'),
                    'derivatives': list(self.derivatives(project).values())}

    def project_list(self, _):
        with self.lock:
            sources = (self.root / 'projects').glob('*/project.json')
            return {'projects': sorted((read(file) for file in sources), key=lambda item: item['updatedAt'], reverse=True)}

    def project_render(self, args):
        project = self.project_get(args)
        if project['revision'] != args.get('expectedRevision'):
            raise ValueError('只能渲染已选中的工程修订')
        mode = args.get('mode', 'video')
        if mode not in ('frame', 'video'):
            raise ValueError('渲染模式必须为 frame 或 video')
        frame = args.get('frame', 0)
        if type(frame) is not int or not 0 <= frame < project['timeline']['durationFrames']:
            raise ValueError('预览帧不在时间线内')

        def render_job(job_id):
            output = self.root / 'outputs' / job_id
            extra = ['--at', str(frame)] if mode == 'frame' else []
            row = engine('frame' if mode == 'frame' else 'render', project['timelinePath'],
                         '--registry', project['registryPath'], '--inputs', project['inputsPath'], '--out', output, *extra)
            path = Path(row['frames'][0] if mode == 'frame' else row['video']['file'])
            return {'url': self.media_url('output', self.output_ref(output,path)), 'file': str(path),
                    'revision': project['revision'], 'mode': mode, 'frame': frame, 'report': row['report']}

        return self.submit(render_job, key=f"{project['id']}:{project['revision']}:{mode}:{frame}")

    def project_plan(self, args):
        with self.lock, tempfile.TemporaryDirectory(prefix='stcomp-plan-') as directory:
            path = Path(directory) / 'brief.json'
            candidates = [item for item in self.data()['items'].values() if self.matches(item, args.get('filters', {}))]
            brief = {**args['brief'], 'candidates': candidates}
            if brief.get('voice') and not brief.get('durationFrames'):
                raise ValueError('请按实测音频时长提供 durationFrames')
            atomic_json(path, brief)
            return engine('plan', path)
