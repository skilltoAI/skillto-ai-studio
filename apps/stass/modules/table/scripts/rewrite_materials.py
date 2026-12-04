"""One material-planning table per manuscript and transcript version."""
import uuid

FIELDS = (
    ("shot", "镜号"), ("time", "时码"), ("speech", "分镜台词"), ("context", "前后三句"),
    ("effect", "潜台词及对指标的帮助"), ("videos", "视频素材list"), ("images", "图片素材list"),
    ("numbers", "数字"), ("claims", "观点"), ("items", "枚举"), ("captions", "花字候选list"),
    ("reasons", "花字原因"), ("status", "素材与数字核验"), ("video", "主视频"), ("image", "主图"),
)


def ensure_material_table(store, manuscript, version, kb_id, project_id):
    if store is None:
        raise ValueError("表格服务未连接")
    source = {"manuscriptId": manuscript["id"], "versionId": version["id"]}
    with store.locked():
        catalog = store.catalog()
        for kb in catalog["knowledgeBases"]:
            for project in kb["projects"]:
                for table in project["tables"]:
                    if table.get("materialSource") == source:
                        store.load_table(table["id"])
                        return table
        destination = store.locate(catalog, "table", {"knowledgeBaseId": kb_id, "projectId": project_id})
        title = f'{manuscript["title"]}｜{version["label"]} 新稿分镜素材表'
        entry = {"id": str(uuid.uuid4()), "name": title, "description": "", "materialSource": source}
        path = store.table_path(entry["id"])
        fields = [{"name": key, "label": label, "type": key if key in ("image", "video") else "text"}
                  for key, label in FIELDS]
        table = {"version": 2, "id": entry["id"], "title": title, "subtitle": "", "fields": fields,
                 "dataLineage": store.empty_lineage(), "tags": [], "rows": [], "history": []}
        store.write_json(path, table)
        destination.append(entry)
        try:
            store.write_json(store.CATALOG, catalog)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return entry
