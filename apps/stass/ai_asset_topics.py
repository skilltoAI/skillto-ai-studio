"""Shared personal Topic and item management for the AI asset libraries."""
from datetime import datetime, timezone
import ai_asset_characters
import red_white_cloud
from ai_asset_local import stable_id


LIBRARIES = {'motion', 'red-white', 'jianying', 'stcomp', 'character'}
MUTATIONS = {'create_topic', 'update_topic', 'delete_topic', 'create_item',
             'update_item', 'delete_item', 'rate_item'}
READS = {'list_topics', 'get_topic', 'list_items', 'get_item'}
SCOPES = {'all', 'local', 'official', 'server'}


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def named(value, limit, field):
    from ai_asset_library import text
    result = text(value, limit, field)
    if not result:
        raise ValueError(field + '不能为空')
    return result


def local_record(rows, key, library=None):
    row = next((entry for entry in rows if entry['id'] == key), None)
    if row is None or (library and row['library'] != library):
        raise ValueError('只可管理当前实例中的个人 Topic 和条目')
    return row


def list_topics(args, catalog, stcomp=None, motion=None):
    library = args.get('library', 'red-white')
    scope = args.get('scope', 'all')
    if library not in LIBRARIES or scope not in SCOPES:
        raise ValueError('无效的资产库或来源')
    topics, items = [], catalog['items']
    default, warning = None, None
    if scope in ('all', 'local'):
        topics.extend(dict(row, origin='local', editable=True)
                      for row in catalog['topics'] if row['library'] == library)
        if library == ai_asset_characters.LIBRARY:
            default = ai_asset_characters.DEFAULT_ID
            if not any(topic['id'] == default for topic in topics):
                topics.insert(0, dict(ai_asset_characters.default_topic(), origin='local', editable=True))
            for topic in topics:
                if topic['id'] == default:
                    topic['fixed'] = True
    if scope in ('all', 'server'):
        urls = {ref['url'].split('#')[0] for item in items if item['library'] == library
                for ref in item.get('references', [])}
        topics.extend(dict(row, origin='server', editable=False)
                      for row in catalog['sources'] if row['url'] in urls)
        if library == 'stcomp' and stcomp is not None:
            topics.extend(dict(row, origin='server', editable=False) for row in stcomp.topic_list())
            default = 'test' if any(row['id'] == 'test' for row in topics) else None
        if library == 'motion' and motion is not None:
            parents = {}
            for item in motion()['items']:
                source = item.get('source')
                category = item.get('category')
                if not source or not category:
                    continue
                parent = parents.setdefault(source, {
                    'id': 'motion:' + stable_id(source), 'title': source, 'origin': 'server',
                    'editable': False, 'source': source, 'categories': {},
                })
                entry = parent['categories'].setdefault(category, {
                    'id': 'motion:' + stable_id(source, category), 'title': category,
                    'origin': 'server', 'editable': False, 'parentId': parent['id'],
                    'source': source, 'category': category,
                })
                date = item.get('publishedAt') or ''
                for row in (parent, entry):
                    row['createdAt'] = max(row.get('createdAt', ''), date)
            for parent in parents.values():
                children = parent.pop('categories')
                topics.extend([parent, *children.values()])
    if library == 'red-white' and scope in ('all', 'official'):
        try:
            official = red_white_cloud.official_list()
            topics.extend(dict(row, origin='official', editable=False) for row in official['topics'])
            default = official['defaultTopicId']
        except (OSError, ValueError, KeyError, TypeError):
            warning = '官方专题暂不可用'
    return {'topics': [dict(row, library=library) for row in topics],
            'defaultTopicId': default, 'warning': warning}


def read(args, catalog, stcomp, motion):
    action = args['action']
    if action == 'list_topics':
        result = list_topics(args, catalog, stcomp, motion)
        query = args.get('query', '').strip().casefold()
        order = args.get('sort', 'manual')
        if order not in ('manual', 'newest', 'oldest'):
            raise ValueError('无效的 Topic 排序')
        rows = result['topics']
        if query:
            matching = [row for row in rows if query in row['title'].casefold()]
            keys = {row['id'] for row in matching} | {row.get('parentId') for row in matching}
            rows = [row for row in rows if row['id'] in keys]
        if order != 'manual':
            dated = [row for row in rows if row.get('createdAt')]
            dated.sort(key=lambda row: row['createdAt'], reverse=order == 'newest')
            rows = dated + [row for row in rows if not row.get('createdAt')]
        result['topics'] = rows
        return result
    key = args.get('topicId')
    rows = list_topics(args, catalog, stcomp, motion)['topics']
    topic = next((row for row in rows if row['id'] == key), None)
    if not topic:
        raise ValueError('Topic 不存在或来源暂不可用')
    if topic['origin'] == 'official':
        if action != 'get_topic':
            raise ValueError('请通过官方专题页面查看条目')
        return {'topic': topic, 'open': red_white_cloud.official_embed(key)}
    if action == 'get_topic':
        return {'topic': topic}
    library = topic['library']
    if topic['editable']:
        items = [item for item in catalog['items'] if item.get('topicId') == key]
    elif library == 'stcomp':
        items = stcomp.call({'action': 'catalog', 'topic': key, 'limit': args.get('limit', 100)})['items']
    elif library == 'motion':
        items = [item for item in motion()['items'] if item.get('source') == topic['source']
                 and ('category' not in topic or item.get('category') == topic['category'])]
    else:
        items = [item for item in catalog['items'] if item['library'] == library
                 and any(ref['url'].split('#')[0] == topic['url'] for ref in item['references'])]
    if action == 'get_item':
        item = next((row for row in items if row['id'] == args.get('itemId')), None)
        if item is None:
            raise ValueError('条目不在此 Topic 中')
        return {'item': item}
    return {'items': items}


def mutate(args, store, path, data):
    from ai_asset_library import text

    action = args['action']
    if args.get('scope', 'local') != 'local':
        raise ValueError('官方和服务端资产在来源端维护')
    library = args.get('library')
    if library is not None and library not in LIBRARIES:
        raise ValueError('无效的资产库')
    topics = data.setdefault('localTopics', [])
    if ((library == ai_asset_characters.LIBRARY or args.get('topicId') == ai_asset_characters.DEFAULT_ID)
            and not any(topic['id'] == ai_asset_characters.DEFAULT_ID for topic in topics)):
        topics.append(ai_asset_characters.default_topic())
    items = data.setdefault('localItems', [])
    dry_run = bool(args.get('dryRun'))
    before = None

    if action == 'create_topic':
        library = library or 'red-white'
        title = named(args.get('title'), 200, 'Topic 名称')
        parent = args.get('parentId') or None
        validate_parent(topics, library, parent)
        existing = next((row for row in topics if row['library'] == library
                         and row.get('parentId') == parent and row['title'].casefold() == title.casefold()), None)
        if existing:
            return {'topic': existing, 'created': False, 'dryRun': dry_run}
        # Preserve stable IDs for clients that dry-run and retry a new Topic.
        identity = ['local-topic', title.casefold()]
        if library != 'red-white' or parent:
            identity.extend([library, parent or ''])
        used = {row['id'] for row in topics} | {
            event['before']['id'] for event in data['history'] if event.get('action') == 'delete_topic'
        }
        key = stable_id(*identity)
        suffix = 0
        while key in used:
            suffix += 1
            key = stable_id(*identity, str(suffix))
        row = {'id': key, 'library': library, 'title': title, 'parentId': parent, 'createdAt': timestamp()}
        topics.append(row)
        kind = 'topic'
    elif action in ('update_topic', 'delete_topic'):
        row = local_record(topics, args.get('topicId'), library)
        before = dict(row)
        key = row['id']
        if key == ai_asset_characters.DEFAULT_ID:
            raise ValueError('角色库的「缺省」Topic 固定保留')
        children = [topic for topic in topics if topic.get('parentId') == key]
        if action == 'delete_topic':
            if children or any(item['topicId'] == key for item in items):
                raise ValueError('请先移出子 Topic 和条目，再删除 Topic')
            topics.remove(row)
            row = None
        else:
            parent = args.get('parentId', row.get('parentId')) or None
            if parent == key or (parent and children):
                raise ValueError('Topic 最多支持两级，含子 Topic 的父级不可下移')
            validate_parent(topics, row['library'], parent)
            title = named(args.get('title', row['title']), 200, 'Topic 名称')
            if any(topic is not row and topic['library'] == row['library']
                   and topic.get('parentId') == parent and topic['title'].casefold() == title.casefold()
                   for topic in topics):
                raise ValueError('同级 Topic 名称已存在')
            row.update(title=title, parentId=parent, updatedAt=timestamp())
            if 'beforeId' in args or parent != before.get('parentId'):
                before_id = args.get('beforeId')
                target = local_record(topics, before_id, row['library']) if before_id else None
                if target is row or (target and target.get('parentId') != parent):
                    raise ValueError('排序目标必须是同级 Topic')
                topics.remove(row)
                if target:
                    topics.insert(topics.index(target), row)
                else:
                    topics.append(row)
        kind = 'topic'
    else:
        if action == 'create_item':
            topic = local_record(topics, args.get('topicId'), library)
            if topic['library'] == ai_asset_characters.LIBRARY:
                raise ValueError('角色使用 import_character 导入三视图和其他素材')
            item_key = named(args.get('itemKey'), 100, '条目键')
            key = stable_id('topic-item', topic['id'], item_key)
            existing = next((item for item in items if item['id'] == key), None)
            if existing:
                return {'item': existing, 'created': False, 'dryRun': dry_run}
            if key in data.get('removedItems', []):
                raise ValueError('此条目键已删除，请使用新键')
            row = {'id': key, 'library': topic['library'], 'topicId': topic['id'],
                   'createdAt': timestamp(), 'references': [], 'playback': 'none', 'filename': ''}
            items.append(row)
        else:
            key = args.get('itemId')
            row = local_record(items, key, library)
            before = dict(row)
        if action == 'delete_item':
            items.remove(row)
            data.setdefault('removedItems', []).append(key)
            row = None
        elif action == 'rate_item':
            value = args.get('rating')
            if 'rating' not in args or (value is not None and
                    (type(value) not in (int, float) or not 0.5 <= value <= 5 or value * 2 % 1)):
                raise ValueError('评分为 0.5–5 星，支持半星，null 清除评分')
            row.update(rating=value, updatedAt=timestamp())
        else:
            if 'topicId' in args:
                topic = local_record(topics, args['topicId'], row['library'])
                row['topicId'] = topic['id']
            if row['library'] == ai_asset_characters.LIBRARY and 'featureName' in args:
                row['featureName'] = named(args['featureName'], 8, '角色特征名')
            row.update(title=named(args.get('title', row.get('title')), 200, '条目名称'),
                       description=text(args.get('description', row.get('description', '')), 1000, '描述'),
                       prompt=text(args.get('prompt', row.get('prompt', '')), 40000, '提示词'),
                       updatedAt=timestamp())
        kind = 'item'
    if not dry_run:
        data['history'].append(store.event(action, before, row))
        store.write_json(path, data)
    return {kind: row, 'id': key, 'dryRun': dry_run,
            'created': action.startswith('create_') and not dry_run,
            'deleted': row is None and not dry_run}


def validate_parent(topics, library, parent):
    if parent and local_record(topics, parent, library).get('parentId'):
        raise ValueError('上级必须为当前库的一级 Topic')
