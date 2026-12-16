"""Local-browser only, read-only projection of the ordinary Studio CLI."""
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit
from uuid import UUID


def media(raw):
    if isinstance(raw, str) and raw.startswith('https://www.skillto.ai/') and '\\' not in raw:
        parsed = urlsplit(raw)
        if parsed.netloc == 'www.skillto.ai' and not parsed.fragment:
            return raw


def specifications(row):
    source = row.get('metadata')
    if not isinstance(source, dict):
        return []
    parts = []
    if all(type(source.get(key)) is int and source[key] > 0 for key in ('width', 'height')):
        parts.append(f"{source['width']}×{source['height']}")
    for key, unit in [('duration_seconds', ' 秒'), ('fps', ' fps'), ('rating', ' 星')]:
        if type(source.get(key)) in (int, float):
            parts.append(f'{source[key]}{unit}')
    for key in ('aspect_ratio', 'version', 'style', 'media_slots_summary'):
        if isinstance(source.get(key), str) and source[key]:
            parts.append(source[key])
    for key in ('tags', 'themes', 'semantics'):
        if isinstance(source.get(key), list):
            parts.extend(v for v in source[key] if isinstance(v, str) and v)
    if source.get('overlay') is True:
        parts.append('可叠加')
    return list(dict.fromkeys(parts))


def cards(result, library):
    rows = []
    if result.get('kind') == 'products':
        for row in result['items']:
            slug = row.get('slug', '')
            if re.fullmatch(r'[a-zA-Z0-9_-]{1,120}', slug):
                rows.append(dict(slug=slug, title=str(row.get('title') or slug)))
        return {'kind': 'products', 'items': rows}
    for row in result['items']:
        if row.get('library', library) != library:
            continue
        uid = str(UUID(row['asset_uuid']))
        access = row.get('access') or row
        unlocked = (not row.get('locked') and not access.get('locked')
                    and access.get('allowed') is not False and access.get('has_access') is not False
                    and (access.get('state') in ('owned', 'purchased', 'granted', 'unlocked', 'free')
                         if access.get('state') else access.get('allowed') is True or access.get('has_access') is True
                         or access.get('purchased') is True or access.get('entitled') is True))
        card = dict(asset_uuid=uid, title=str(row.get('title') or uid), library=library,
                    cover=media(row.get('cover_url')), locked=not unlocked, serial=row.get('serial'))
        card['specifications'] = specifications(row)
        if isinstance(row.get('public_summary'), str):
            card['summary'] = row['public_summary']
        slug = row.get('slug') or access.get('product_slug')
        if slug and re.fullmatch(r'[a-zA-Z0-9_-]{1,120}', slug):
            card['slug'] = slug
        if unlocked:
            card.update(prompt=str(row.get('prompt') or ''), preview=media(row.get('preview_url')))
        else:
            url = access.get('product_url') or ''
            match = re.fullmatch(r'https://www\.skillto\.ai/s/([a-zA-Z0-9_-]{1,120})', url)
            if match and match[1] == (access.get('product_slug') or match[1]):
                card['product'] = url
        rows.append(card)
    return {'items': rows, 'has_more': result.get('has_more') is True}


def search(args):
    library, query = args.get('library'), args.get('query', '')
    if library not in ('stcomp', 'red-white') or not isinstance(query, str) or len(query) > 120:
        raise ValueError('无效的查询')
    root = Path(__file__).resolve().parents[2]
    cli = Path(os.environ.get('STUDIO_CONSUMER_CLI', root / 'skills/skillto-ai-studio-cli/scripts/skilltoai.mjs'))
    if not cli.is_absolute() or not cli.is_file() or cli.name != 'skilltoai.mjs':
        raise ValueError('缺少 Studio CLI')
    command = ['node', str(cli), 'assets', 'list', '--library', library, '--no-open', '--json', '--catalog-only']
    if args.get('slug'):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,120}', args['slug']):
            raise ValueError('无效的商品标识')
        command.append('--slug=' + args['slug'])
    elif query.strip():
        command.append('--query=' + query.strip())
    process = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=True)
    return cards(json.loads(process.stdout)['structuredContent'], library)
