"""STASS serial projection and lookup through the existing module data owners."""
from dataclasses import dataclass, field
from urllib.parse import urlencode

from object_serials import Reference, SERIAL, SerialRegistry

MAIN = "/STASS/"
PAGES = {
    "home": ("个人工作台 · 常用入口", MAIN + "?section=settings"),
    "today": ("今日", MAIN),
    "radar": ("选题雷达", MAIN + "radar/"),
    "tables": ("表格", MAIN + "?section=tables"),
    "reports": ("报表", MAIN + "?section=reports"),
    "rewrites": ("视频制作", MAIN + "?section=rewrites"),
    "motions": ("AI资产", MAIN + "?section=motions"),
    "docs": ("文档", MAIN + "?section=docs"),
    "schedule": ("排稿", MAIN + "?section=schedule"),
    "tools": ("工具", MAIN + "?section=tools"),
    "breakdowns": ("拉片", MAIN + "breakdowns"),
    "browser-users": ("浏览器用户", MAIN + "browser-users"),
    "features": ("设置 · 组件与技能", MAIN + "features.html"),
    "about": ("关于", MAIN + "about"),
    "research": ("研究", MAIN + "research"),
    "short-videos": ("短视频", MAIN + "short-videos"),
    "extension-install": ("浏览器扩展安装", MAIN + "workbench-install"),
}
LIBRARIES = {"motion": "Motion 模版", "red-white": "AI红白模库", "jianying": "剪映AI模版库", "stcomp": "StComp库", "character": "角色库"}
SAFE_ASSET_FIELDS = {
    "featureName", "media",
    "id", "library", "topicId", "topic", "title", "description", "prompt", "rating",
    "source", "category", "createdAt", "updatedAt", "playback", "filename", "hasCover",
    "revision", "tags", "contentSchema", "aspect", "duration", "parentId", "editable", "origin",
}


def home(**query):
    return MAIN + "?" + urlencode(query)


def ref(module, kind, *keys):
    return Reference(module, kind, tuple(keys))


@dataclass
class Object:
    reference: Reference
    object_id: str
    url: str
    data: dict
    location: dict = field(default_factory=dict)


class StudioSerials:
    def __init__(self, data, tables, ai_assets, motion, stcomp, reports, rewrites, workbench, cloud):
        self.data = data
        self.tables = tables
        self.ai_assets = ai_assets
        self.motion = motion
        self.stcomp = stcomp
        self.reports = reports
        self.rewrites = rewrites
        self.workbench = workbench
        self.today = None
        self.radar = None
        self.cloud = cloud
        self.registry = SerialRegistry(data)

    def page(self, key, title=None, url=None, module=None):
        if key in PAGES:
            title, url = PAGES[key]
        return Object(ref(module or "pages", "page", key), key, url, {"id": key, "title": title})

    def pages(self):
        for key in PAGES:
            yield self.page(key)
        for key, title in LIBRARIES.items():
            yield self.page(key, title, home(section="motions", assetLibrary=key), "assets")

    def catalog_objects(self, catalog):
        for base in catalog["knowledgeBases"]:
            base_id = base["id"]
            yield Object(ref("tables", "page", base_id), base_id,
                         home(section="tables", knowledgeBase=base_id),
                         {k: v for k, v in base.items() if k != "projects"})
            for project in base["projects"]:
                project_id = project["id"]
                yield Object(ref("tables", "page", project_id), project_id,
                             home(section="tables", knowledgeBase=base_id, project=project_id),
                             {k: v for k, v in project.items() if k != "tables"},
                             {"knowledgeBaseId": base_id})
                for entry in project["tables"]:
                    table_id = entry["id"]
                    yield Object(ref("tables", "table", table_id), table_id, home(table=table_id), entry,
                                 {"knowledgeBaseId": base_id, "projectId": project_id, "tableId": table_id})

    def table_objects(self, table, entry=None):
        table_id = table["id"]
        metadata = {k: v for k, v in table.items() if k not in ("rows", "history", "serial")}
        metadata["rowCount"] = len(table["rows"])
        yield Object(ref("tables", "table", table_id), table_id, home(table=table_id), metadata,
                     entry.location if entry else {"tableId": table_id})
        for index, row in enumerate(table["rows"], 1):
            row_id = row["id"]
            yield Object(ref("tables", "row", table_id, row_id), row_id,
                         home(table=table_id, serialRow=row_id), row,
                         {"tableId": table_id, "rowId": row_id, "rowNumber": index})

    def reserve_table_write(self, path, data):
        if path == self.tables.CATALOG:
            self.registry.allocate(item.reference for item in self.catalog_objects(data))
        elif path.parent == self.tables.TABLES:
            self.registry.allocate(item.reference for item in self.table_objects(data))

    def decorate_catalog(self, data):
        objects = list(self.catalog_objects(data))
        numbers = self.registry.allocate(item.reference for item in objects)
        by_id = {item.object_id: numbers[item.reference] for item in objects}
        for base in data["knowledgeBases"]:
            base["serial"] = by_id[base["id"]]
            for project in base["projects"]:
                project["serial"] = by_id[project["id"]]
                for entry in project["tables"]:
                    entry["serial"] = by_id[entry["id"]]
        return data

    def decorate_table(self, data):
        objects = list(self.table_objects(data))
        numbers = self.registry.allocate(item.reference for item in objects)
        data["serial"] = numbers[objects[0].reference]
        for row, item in zip(data["rows"], objects[1:]):
            row["serial"] = numbers[item.reference]
        return data

    def table_result(self, name, args, result):
        if name == "table_workspace":
            if args.get("action", "list") == "list":
                return self.decorate_catalog(result)
            if args.get("action") in ("create", "rename"):
                kind = "table" if args["level"] == "table" else "page"
                return self.decorate(result, ref("tables", kind, result["id"]))
        if name == "table_query":
            self.decorate_table({"id": args["tableId"], "rows": result["rows"]})
            result["table"] = self.decorate(result["table"], ref("tables", "table", args["tableId"]))
        if name in ("table_save_row", "table_review", "table_select_candidates") and isinstance(result, dict):
            if "id" in result:
                return self.decorate(result, ref("tables", "row", args["tableId"], result["id"]))
        return result

    def decorate(self, data, reference):
        return {**data, "serial": self.registry.allocate([reference])[reference]}

    def topic_ref(self, library, key):
        return ref("assets", "topic", library, key)

    def asset_ref(self, library, item):
        return ref("assets", "card", library, item.get("serialIdentity") or item["id"])

    def asset_result(self, args, result):
        if args.get("dryRun") or not isinstance(result, dict):
            return result
        if args.get("action") == "ingest":
            catalog = self.ai_assets({"action": "catalog"})
            sources = {record["url"] for record in catalog["sources"] if record["id"] == result["sourceId"]}
            items = [item for item in catalog["items"]
                     if any(link["url"].split("#")[0] in sources for link in item.get("references", []))]
            result["items"] = [{k: item[k] for k in ("id", "library", "serialIdentity") if k in item} for item in items]
        for name in ("topic", "topics", "item", "items"):
            records = result.get(name)
            if records is None:
                continue
            rows = records if isinstance(records, list) else [records]
            references = []
            for row in rows:
                library = row.get("library") or args.get("library", "red-white")
                if row.get("origin") == "official" or not row.get("id"):
                    continue
                reference = self.topic_ref(library, row["id"]) if name.startswith("topic") else self.asset_ref(library, row)
                references.append((row, reference))
            numbers = self.registry.allocate(reference for _, reference in references)
            for row, reference in references:
                row["serial"] = numbers[reference]
                row.pop("serialIdentity", None)
        return result

    def local_assets(self, library):
        catalog = self.ai_assets({"action": "catalog"})
        topics = {}
        for scope in ("local", "server"):
            result = self.ai_assets({"action": "list_topics", "library": library, "scope": scope})
            topics.update((topic["id"], topic) for topic in result["topics"])
        for key, topic in topics.items():
            location = dict(library=library, topicId=key, parentId=topic.get("parentId"))
            yield Object(self.topic_ref(library, key), key,
                         home(section="motions", assetLibrary=library, assetTopic=key),
                         {k: v for k, v in topic.items() if k in SAFE_ASSET_FIELDS}, location)
        items = [item for item in catalog["items"] if item["library"] == library]
        if library == "motion":
            items.extend(self.motion({"action": "catalog"})["items"])
        if library == "stcomp":
            with self.stcomp.lock:
                items.extend(self.stcomp.data()["items"].values())
        for item in items:
            topic_ids = []
            if item.get("topicId") or item.get("topic"):
                topic_ids = [item.get("topicId") or item["topic"]]
            elif library == "motion":
                topic_ids = [key for key, topic in topics.items()
                             if topic.get("source") and topic["source"] == item.get("source")
                             and topic.get("category") == item.get("category")]
            elif item.get("references"):
                sources = {reference["url"].split("#")[0] for reference in item["references"]}
                topic_ids = [key for key, topic in topics.items() if topic.get("url") in sources]
            target = {key: value for key, value in dict(section="motions", assetLibrary=library,
                                                       assetTopic=next(iter(topic_ids), None),
                                                       serialItem=item["id"]).items() if value}
            yield Object(self.asset_ref(library, item), item["id"], home(**target),
                         {k: v for k, v in item.items() if k in SAFE_ASSET_FIELDS},
                         {"library": library, "topicIds": topic_ids})

    def manuscript_objects(self, manuscript):
        key = manuscript["id"]
        url = home(section="rewrites", manuscript=key)
        yield Object(ref("rewrites", "page", key), key, url, manuscript)
        groups = (
            ("script", manuscript.get("transcriptVersions", [])),
            ("openingStoryboard", (manuscript.get("openingStoryboard") or {}).get("versions", [])),
            ("motionStoryboard", (manuscript.get("motionStoryboard") or {}).get("versions", [])),
        )
        for tab, versions in groups:
            for version in versions:
                version_id = version["id"]
                yield Object(ref("rewrites", "card", key, tab, version_id), version_id,
                             home(section="rewrites", manuscript=key, rewriteTab=tab, serialItem=version_id),
                             version, {"manuscriptId": key, "versionId": version_id, "tab": tab})

    def rewrite_objects(self, *, include_history=True):
        state = self.rewrites.dispatch({"action": "list"}, include_history=include_history)
        for manuscript in state["manuscripts"]:
            yield from self.manuscript_objects(manuscript)

    def action_result(self, module, args, result):
        if not isinstance(result, dict):
            return result
        key = result.get("id")
        if module == "rewrites" and key and "transcriptVersions" in result and args.get("action") != "delete":
            references = list(self.manuscript_objects(result))
            numbers = self.registry.allocate(item.reference for item in references)
            return {**result, "serial": numbers[references[0].reference],
                    "versionSerials": [{"tab": item.location["tab"], "id": item.object_id,
                                        "serial": numbers[item.reference]} for item in references[1:]]}
        if module == "reports" and key and "metabaseDashboardId" in result:
            return self.decorate(result, ref(module, "page", key))
        if module == "reports" and "card" in result:
            card = result["card"]
            if args.get("operation") in ("create_card", "update_card", "read_card"):
                reference = ref(module, "card", args["reportId"], str(card["id"]))
                return {**result, "card": self.decorate(card, reference)}
        if module == "stcomp" and key and "revision" in result and "title" in result:
            return self.decorate(result, ref(module, "page", key))
        if module == "breakdowns" and key:
            return self.decorate(result, ref(module, "card", key))
        if module == "assets" and key and args.get("action") in ("add", "update"):
            return self.decorate(result, self.asset_ref("motion", result))
        return result

    def miscellaneous(self, module):
        if module == "reports":
            for report in self.reports.catalog()["reports"]:
                key = report["id"]
                yield Object(ref(module, "page", key), key, home(section="reports", report=key), report)
                for card_id in report.get("cardIds", []):
                    ident = str(card_id)
                    yield Object(ref(module, "card", key, ident), ident,
                                 home(section="reports", report=key, serialItem=ident),
                                 {"id": card_id}, {"reportId": key, "cardId": ident})
        elif module == "rewrites":
            yield from self.rewrite_objects()
        elif module == "breakdowns":
            for record in self.workbench.workspace().items():
                key = record["id"]
                url = MAIN + "breakdowns?" + urlencode({"id": key})
                yield Object(ref(module, "page", key), key, url, record)
                yield Object(ref(module, "card", key), key, url, record)
        elif module == "stcomp":
            projects = self.stcomp.project_list({})["projects"]
            for project in projects:
                key = project["id"]
                url = home(section="motions", assetLibrary="stcomp", stcompProject=key)
                yield Object(ref(module, "page", key), key, url, project)
                yield Object(ref(module, "card", key), key, url, project)
        elif module == "browser-users":
            for user in self.tables.read_json(self.data / "browser-profiles" / "users.json", []):
                key = user["id"]
                yield Object(ref(module, "card", key), key, PAGES[module][1] + "?" + urlencode({"serialItem": key}),
                             {"id": key, "name": user["name"]})
        elif module == "docs":
            for document in self.tables.read_json(self.data / "document-links.json", []):
                key = document["id"]
                yield Object(ref(module, "card", key), key, home(section="docs", serialItem=key),
                             {"id": key, "title": document["title"]})

    def objects(self):
        yield from self.pages()
        if self.today:
            for item in self.today.serial_objects():
                yield self.today_object(item)
        for entry in self.catalog_objects(self.tables.catalog()):
            if entry.reference.kind == "table":
                yield from self.table_objects(self.tables.load_table(entry.object_id), entry)
            else:
                yield entry
        for library in LIBRARIES:
            yield from self.local_assets(library)
        for module in ("reports", "rewrites", "breakdowns", "stcomp", "docs", "browser-users"):
            yield from self.miscellaneous(module)

    def backfill(self):
        objects = list(self.objects())
        if len(objects) != len({item.reference for item in objects}):
            raise ValueError("Duplicate object identity in serial migration")
        numbers = self.registry.allocate(item.reference for item in objects)
        counts = {}
        for item in objects:
            group = f"{item.reference.module}/{item.reference.kind}"
            counts[group] = counts.get(group, 0) + 1
        return {"counts": counts, "total": len(numbers)}

    @staticmethod
    def today_object(item):
        key = item["id"]
        return Object(ref("today", "card", key), key, MAIN + "today/item/" + key, item)

    def find(self, reference):
        module, kind, keys = reference.module, reference.kind, reference.identity
        if module == "radar" and self.radar:
            item = self.radar.lookup(*keys)
            if item:
                query = urlencode(dict(track=item.get("track", ""), kind=keys[0], id=keys[1]))
                location = {"tableId": item["tableId"]} if kind == "row" else {}
                return Object(reference, keys[1], MAIN+"radar/?"+query, item, location)
            return None
        if module == "today" and kind == "card" and self.today:
            item = self.today.serial_item(keys[0])
            return self.today_object(item) if item else None
        if module == "pages" or module == "assets" and kind == "page":
            return next((item for item in self.pages() if item.reference == reference), None)
        if module == "tables":
            entries = self.catalog_objects(self.tables.catalog())
            if kind == "page":
                return next((item for item in entries if item.reference == reference), None)
            entry = next((item for item in entries if item.reference.kind == "table" and item.object_id == keys[0]), None)
            if entry:
                return next((item for item in self.table_objects(self.tables.load_table(keys[0]), entry)
                             if item.reference == reference), None)
        elif module == "assets":
            return next((item for item in self.local_assets(keys[0]) if item.reference == reference), None)
        else:
            return next((item for item in self.miscellaneous(module) if item.reference == reference), None)
        return None

    def resolve(self, args, *, local_only=False, local_peer=False):
        serials = args.get("serials")
        if not isinstance(serials, list) or not 1 <= len(serials) <= 50:
            raise ValueError("serials must contain 1 to 50 identifiers")
        results = []
        for value in serials:
            serial = value.upper() if isinstance(value, str) else ""
            fallback = {"serial": serial, "status": "not_found"}
            if not SERIAL.fullmatch(serial):
                results.append({**fallback, "status": "invalid"})
            elif serial.startswith(("STAPP", "STAPR")):
                results.append(fallback if local_only else self.cloud(serial))
            else:
                reference = self.registry.lookup(serial)
                # Document links are a loopback-web capability, not an MCP data source.
                item = self.find(reference) if reference and (reference.module not in ("docs", "browser-users") or local_peer) else None
                if item is None:
                    results.append(fallback)
                    continue
                location = dict(item.location)
                if reference.module == "reports" and reference.kind == "card":
                    try:
                        item.data = self.reports.dispatch({"action": "content", "operation": "read_card",
                                                           "reportId": location["reportId"], "cardId": location["cardId"]})["card"]
                    except (OSError, ValueError, KeyError, RuntimeError):
                        results.append({**fallback, "status": "content_unavailable"})
                        continue
                if reference.kind == "row":
                    table = (ref("radar", "table", "tables", location["tableId"]) if reference.module == "radar"
                             else ref("tables", "table", location["tableId"]))
                    location["tableSerial"] = self.registry.allocate([table])[table]
                results.append({"serial": serial, "status": "ok", "origin": "local", "module": reference.module,
                                "kind": reference.kind, "objectId": item.object_id, "url": item.url,
                                "location": location, "data": {**item.data, "serial": serial}})
        return {"results": results}

    def view(self, module, library=None, *, local_peer=False):
        if module == "assets" and library in LIBRARIES:
            objects = list(self.local_assets(library))
            if library == "stcomp":
                objects.extend(self.miscellaneous("stcomp"))
        elif module in ("docs", "browser-users") and not local_peer:
            objects = []
        elif module == "tables":
            objects = [item for item in self.catalog_objects(self.tables.catalog()) if item.reference.kind == "page"]
        elif module == "rewrites":
            objects = list(self.rewrite_objects(include_history=False))
        elif module in ("docs", "reports", "breakdowns", "browser-users"):
            objects = list(self.miscellaneous(module))
        else:
            objects = []
        pages = list(self.pages())
        numbers = self.registry.allocate(item.reference for item in pages + objects)
        return {"pages": {item.object_id: numbers[item.reference] for item in pages},
                "objects": [{"id": item.object_id, "kind": item.reference.kind,
                             "location": item.location, "serial": numbers[item.reference]} for item in objects]}
