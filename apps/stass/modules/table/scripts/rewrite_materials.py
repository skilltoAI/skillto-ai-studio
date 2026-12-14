"""Manuscript-wide versions referencing independent shared multimedia tables."""
from copy import deepcopy


VISUAL_MODES = ["纯A-roll IP口播视频", "A-roll IP口播视频+B-roll素材的motion动画", "纯B-roll分镜", "多B-roll视频+motion"]
B_ROLL = {
    "01": "事件/品牌视频素材", "02": "事件/品牌图片素材", "03": "软件操作演示", "04": "产品展示",
    "05": "截图与证据", "06": "案例展示", "07": "对比展示", "08": "信息图", "09": "数据可视化",
    "10": "动效图形", "11": "原理动画", "12": "3D 可视化", "13": "文字卡片", "14": "视觉隐喻",
}
FIELDS = [
    {"name": "shot", "label": "镜号", "type": "text"},
    {"name": "startTime", "label": "开始时间（秒）", "type": "number"},
    {"name": "endTime", "label": "结束时间（秒）", "type": "number"},
    {"name": "speech", "label": "分镜口播稿", "type": "text"},
    {"name": "visualMode", "label": "分镜画面选型", "type": "single_choice", "strictOptions": True, "options": VISUAL_MODES},
    {"name": "aRollMedia", "label": "A-roll 口播视频", "type": "media_list"},
    {"name": "aRollDescription", "label": "A-roll 画面说明", "type": "text"},
    {"name": "bRollTypes", "label": "B-roll 类型", "type": "multiple_choice",
     "strictOptions": True, "options": list(B_ROLL), "optionLabels": B_ROLL},
    {"name": "bRollMedia", "label": "B-roll 素材", "type": "media_list"},
    {"name": "bRollDescription", "label": "B-roll 画面说明", "type": "text"},
    {"name": "materialSourceNote", "label": "素材来源及证据", "type": "text"},
    {"name": "materialGap", "label": "素材缺口", "type": "text"},
    {"name": "motionDesign", "label": "Motion 动效设计", "type": "text"},
    {"name": "transitionIn", "defaultVisible": True, "label": "分镜过渡动效", "type": "text"},
    {"name": "screenText", "label": "屏幕花字", "type": "text"},
    {"name": "userFeedback", "label": "人工修改意见", "type": "text"},
]
ACTIONS = {"get_material_storyboard", "prepare_material_storyboard", "ensure_material_table",
           "create_material_storyboard_version", "select_material_storyboard_version",
           "rename_material_storyboard_version", "delete_material_storyboard_version",
           "set_material_storyboard_video"}


def from_legacy(item, entries):
    sources = [v["id"] for v in item["transcriptVersions"]]
    versions = []
    for source in sources:
        for entry, _ in entries.values():
            if entry.get("materialSource") != {"manuscriptId": item["id"], "versionId": source}:
                continue
            number = len(versions) + 1
            versions.append({"id": f"v{number}", "label": f"V{number}", "tableId": entry["id"],
                             "sourceTranscriptVersionId": source})
    active = next((v["id"] for v in versions if v["sourceTranscriptVersionId"] == item["activeTranscriptVersionId"]),
                  versions[0]["id"] if versions else "")
    return {"versions": versions, "activeVersionId": active, "revision": 0, "lastNumber": len(versions)}


def dispatch(store, item, args, save, video_lookup=None):
    if store is None:
        raise ValueError("表格服务未连接")
    with store.locked():
        catalog = store.catalog()
        entries = {t["id"]: (t, p) for kb in catalog["knowledgeBases"] for p in kb["projects"] for t in p["tables"]}
        board = item.get("materialStoryboard")
        legacy = board is None
        if legacy:
            board = from_legacy(item, entries)
        action = args["action"]
        if action == "get_material_storyboard":
            return board
        versions = board["versions"]
        ensure = action == "ensure_material_table"
        prepare = action == "prepare_material_storyboard"
        if not ensure and (type(args.get("expectedRevision")) is not int or args["expectedRevision"] != board["revision"]):
            raise ValueError("分镜版本已改变，请刷新后核对")
        if prepare and (not legacy or not versions):
            return board
        before = deepcopy(board)
        source = args.get("versionId") if ensure else args.get("sourceTranscriptVersionId", item["activeTranscriptVersionId"])
        if ensure:
            matched = next((v for v in versions if v["sourceTranscriptVersionId"] == source), None)
            if matched and not legacy:
                store.load_table(matched["tableId"])
                return entries[matched["tableId"]][0]
            prepare = bool(matched)

        def find(vid):
            version = next((v for v in versions if v["id"] == vid), None)
            if not version:
                raise ValueError("分镜版本不存在")
            return version

        def label(default):
            value = args.get("label", default)
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= 120:
                raise ValueError("版本名称需为1–120个字符")
            return value.strip()

        clone_from = None
        new_table = None
        if not prepare and (ensure or action == "create_material_storyboard_version"):
            if len(versions) >= 30:
                raise ValueError("最多30个分镜版本")
            number = board["lastNumber"] + 1
            name = label(f"V{number}")
            if versions and not ensure and not args.get("blank"):
                base = find(args.get("baseVersionId", board["activeVersionId"]))
                source = base["sourceTranscriptVersionId"]
                if args.get("sourceTranscriptVersionId", source) != source:
                    raise ValueError("复制分镜沿用来源文案，请新建空白方案以更换来源")
                clone_from = base["tableId"]
                new_table = store.load_table(clone_from)
                destination = entries[base["tableId"]][1]["tables"]
                new_table["history"].append(store.event("clone_material_table", sourceTableId=base["tableId"]))
            else:
                destination = store.locate(catalog, "table", args)
                new_table = {"version": 2, "fields": FIELDS, "subtitle": "", "tags": [], "rows": [],
                             "dataLineage": store.empty_lineage(), "history": []}
            if source not in {v["id"] for v in item["transcriptVersions"]}:
                raise ValueError("来源文案版本不存在")
            table_id = store.identifier()
            title = f'{item["title"]}｜分镜&素材表 V{number}'
            new_table.update(id=table_id, title=title)
            new_table.pop("serial", None)
            for row in new_table["rows"]:
                row.pop("serial", None)
            entry = {"id": table_id, "name": title, "description": ""}
            destination.append(entry)
            version = {"id": f"v{number}", "tableId": table_id, "sourceTranscriptVersionId": source, "label": name}
            versions.append(version)
            board.update(lastNumber=number, activeVersionId=version["id"])
        elif not prepare:
            version = find(args.get("versionId"))
            if action == "select_material_storyboard_version":
                store.load_table(version["tableId"])
                board["activeVersionId"] = version["id"]
            elif action == "rename_material_storyboard_version":
                version["label"] = label("")
            elif action == "set_material_storyboard_video":
                media_id = args.get("mediaId")
                if media_id == "":
                    version.pop("finalVideoUrl", None)
                else:
                    if not isinstance(media_id, str) or not video_lookup:
                        raise ValueError("请上传最终完整视频")
                    version["finalVideoUrl"] = video_lookup(media_id)
            elif action == "delete_material_storyboard_version":
                if args.get("confirm") is not True:
                    raise ValueError("请确认解除此版本关联")
                versions.remove(version)
                if board["activeVersionId"] == version["id"]:
                    board["activeVersionId"] = versions[-1]["id"] if versions else ""

        # Add missing columns only at adoption. Later schema changes belong to each table.
        originals = {}
        if legacy:
            for v in before["versions"]:
                table = store.load_table(v["tableId"])
                originals[v["tableId"]] = table
        published = False
        try:
            for tid, table in originals.items():
                upgraded = deepcopy(table)
                names = {f["name"] for f in table["fields"]}
                upgraded["fields"].extend(f for f in FIELDS if f["name"] not in names)
                if upgraded != table:
                    upgraded["history"].append(store.event("extend_material_schema", table["fields"], upgraded["fields"]))
                    store.write_json(store.table_path(tid), upgraded)
                if tid == clone_from:
                    new_table["fields"] = upgraded["fields"]
            if new_table:
                store.write_json(store.table_path(table_id), new_table)
                store.write_json(store.CATALOG, catalog)
                published = True
            at = store.now()
            board.update(revision=board["revision"] + 1, updatedAt=at)
            item.update(materialStoryboard=board, updatedAt=at)
            item["history"].append({"at": at, "action": action, "storyboardKey": "materialStoryboard", "before": before})
            save(item)
        except Exception:
            if published:
                destination.remove(entry)
                store.write_json(store.CATALOG, catalog)
            if new_table:
                store.table_path(table_id).unlink(missing_ok=True)
            for tid, original in originals.items():
                store.write_json(store.table_path(tid), original)
            raise
        if ensure:
            return entries[matched["tableId"]][0] if matched else entry
        return board
