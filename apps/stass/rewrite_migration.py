"""Offline conversion between the legacy manuscript JSON and transactional records."""
import argparse
from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import uuid

from release_gate import relative_file, select_offline, verify_package, verify_selected
from rewrite_storage import FILENAME, RewriteStore
from runtime_control import port_available, start, stop
from runtime_state import RuntimeState, atomic_json, installation_lock


def convert(data, target_schema, backup):
    """Convert a stopped instance's data. Keep the source and verify value-for-value."""
    source = data / 'rewrites.json'
    target = data / FILENAME
    backup.mkdir()
    if target_schema == 2:
        if source.exists():
            shutil.copy2(source, backup / source.name)
            document = json.loads((backup / source.name).read_text(encoding='utf-8'))
        else:
            document = {'version': 1, 'knowledgeBases': [], 'manuscripts': []}
        with TemporaryDirectory(dir=data, prefix='.rewrite-migration-') as scratch:
            staged = Path(scratch) / FILENAME
            store = RewriteStore(staged)
            store.initialize(document)
            with closing(store.connect()) as conn:
                if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise RuntimeError('Converted manuscript database failed its integrity check')
                if conn.execute('PRAGMA foreign_key_check').fetchone():
                    raise RuntimeError('Converted manuscript database has broken references')
            if store.read() != document:
                raise RuntimeError('Manuscript data did not round-trip through SQLite')
            if target.exists():
                with closing(RewriteStore(target).connect()) as old:
                    with closing(sqlite3.connect(backup / FILENAME)) as saved:
                        old.backup(saved)
                    old.execute('PRAGMA journal_mode = DELETE').fetchone()
            os.replace(staged, target)
    elif target_schema == 1:
        with closing(RewriteStore(target).connect()) as old:
            with closing(sqlite3.connect(backup / FILENAME)) as saved:
                old.backup(saved)
        document = RewriteStore(backup / FILENAME).read()
        if source.exists():
            shutil.copy2(source, backup / source.name)
        atomic_json(source, document)
        if json.loads(source.read_text(encoding='utf-8')) != document:
            raise RuntimeError('Manuscript export did not round-trip through JSON')
    else:
        raise ValueError('Unsupported manuscript migration target')


def activate(root, key, digest):
    runtime = RuntimeState(root)
    with installation_lock(runtime.root, 120_000):
        previous = runtime.read()
        if not port_available(previous['port']):
            raise RuntimeError('Stop the managed service and drain work before migrating')
        with installation_lock(runtime.root / 'config' / 'service-owner', 0):
            old = verify_selected(runtime, previous)
            package = relative_file(runtime.root, 'versions/' + key)
            candidate = verify_package(package, digest)
            if old['version'] != candidate['version'] or {old['dataSchema'], candidate['dataSchema']} != {1, 2}:
                raise ValueError('Expected a local same-version manuscript schema transition')
            suffix = datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8]
            backup = runtime.root / 'backups' / ('rewrite-schema-' + suffix)
            data = Path(previous['dataRoot'])
            convert(data, candidate['dataSchema'], backup)
            selected = select_offline(runtime.root, key, digest, previous['generation'], rewrite_migration=True)
        try:
            result = start(runtime.root)
            if result['dataSchema'] != candidate['dataSchema'] or result['manifestSha256'] != digest:
                raise RuntimeError('Running service does not match the manuscript migration')
        except (OSError, RuntimeError, ValueError):
            if not port_available(previous['port']):
                stop(runtime.root)
            with installation_lock(runtime.root / 'config' / 'service-owner', 0):
                convert(data, old['dataSchema'], backup.with_name(backup.name + '-recovery'))
                atomic_json(runtime.path, {**previous, 'generation': selected['generation'] + 1})
            start(runtime.root)
            raise
    return {'version':result['version'], 'schema':result['dataSchema'], 'commit':result['releaseCommit'],
            'manifestSha256':result['manifestSha256'], 'backup':str(backup)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True)
    parser.add_argument('--key', required=True)
    parser.add_argument('--digest', required=True)
    args = parser.parse_args()
    print(json.dumps(activate(args.root, args.key, args.digest)))
