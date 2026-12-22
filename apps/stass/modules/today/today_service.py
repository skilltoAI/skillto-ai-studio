"""Today business operations shared by web and MCP."""
from datetime import date, datetime, time, timedelta, timezone
import re
import sqlite3
import uuid

from object_serials import Reference
from .markdown_pm import from_markdown, safe_link, validate_document
from .today_store import TodayStore, encode, read

STATUS = {"not_started": ("backlog", "未开始"), "research": ("doing", "预研"),
          "in_progress": ("doing", "进行中"), "blocked": ("doing", "阻塞"),
          "success": ("done", "成功"), "failed": ("done", "失败"), "cancelled": ("done", "已取消")}
STAGES = {"backlog": "not_started", "doing": "in_progress", "done": "success"}
PRIORITIES = ["P0", "P1", "P2", "P3", "P4"]
DEFAULTS = {"priorities": PRIORITIES[:4], "statusLabels": {key: pair[1] for key, pair in STATUS.items()},
            "weekStart": 1, "overviewLimit": 5, "selfMemberId": None, "revision": 0}
MAX_RANK = 10 ** 30 - 1
ITEM_FIELDS = {"title", "priority", "assigneeId", "status", "startAt", "deadline", "content",
               "contentMarkdown", "tags", "links", "blockerReason"}
EVENT_FIELDS = {"title", "start", "end", "allDay", "itemId", "memberIds", "location", "note"}
REPORT_STATUSES = ("completed", "delayed", "risk", "high_risk")
DAILY_REPORT_STATUSES = ("completed", "in_progress", "delayed", "high_risk", "shelved")
REPORT_LIMIT = 50


class NotFound(ValueError):
    pass


class Conflict(ValueError):
    def __init__(self, current):
        super().__init__("Revision conflict")
        self.current = current


def stamp(value=None):
    return (value or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="milliseconds")


def timestamp(value, name):
    try:
        return stamp(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except (AttributeError, ValueError, OverflowError, OSError):
        raise ValueError(f"Invalid {name}") from None


def day(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("Expected an ISO date") from None


def midnight(value):
    return stamp(datetime.combine(value, time.min))


def bounded(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def text(value, name, limit, *, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f"Invalid {name}")
    return value.strip()


def strings(value, name, limit=50):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f"Invalid {name}")
    return list(dict.fromkeys(text(entry, name, 500, required=True) for entry in value))


def patch(args, allowed, *, create=False):
    value = args if create else args.get("patch")
    if not isinstance(value, dict) or (not create and value.keys() - allowed):
        raise ValueError("Invalid patch fields")
    return {key: value[key] for key in allowed if key in value}


def revision(args, record):
    if bounded(args.get("revision"), "revision", 0, 2**53 - 1) != record["revision"]:
        raise Conflict(record)


def projected(record):
    return {key: value for key, value in record.items() if key != "content"}


def record_ref(ident):
    return Reference("today", "card", (ident,))


def report_period(args):
    kind = args.get("kind")
    if kind not in ("daily", "weekly"):
        raise ValueError("请选择日报或周报")
    value = args.get("date", date.today().isoformat())
    selected = day(value)
    if selected.isoformat() != value:
        raise ValueError("日期格式须为 YYYY-MM-DD")
    return kind, selected


def monday(selected):
    return selected - timedelta(days=selected.weekday())


class TodayService:
    def __init__(self, root, registry, media_info=None):
        self.store = TodayStore(root / "today.sqlite3")
        self.registry = registry
        self.media_info = media_info
        self.today_actions = {
            "get_item": self.get_item, "list_items": self.list_items, "item_history": self.item_history,
            "overview": self.overview, "list_events": self.list_events, "gantt": self.gantt,
            "report_calendar": self.report_calendar, "get_report": self.get_report, "save_report": self.save_report,
            "get_settings": lambda db, _: {"settings": self.settings(db)},
            **dict.fromkeys(("create_item", "update_item", "move_item", "delete_item", "restore_item"), self.change_item),
            "add_comment": self.add_comment,
            **dict.fromkeys(("create_event", "update_event", "delete_event"), self.change_event),
            "update_settings": self.update_settings,
        }
        self.team_actions = {
            "list_members": self.list_members, "get_member": self.get_member,
            **dict.fromkeys(("create_member", "update_member", "deactivate_member", "delete_member"), self.change_member),
        }
        self.reads = {"get_item", "list_items", "item_history", "overview", "gantt", "list_events", "get_settings",
                      "list_members", "get_member", "report_calendar", "get_report"}

    def dispatch(self, args, *, actor, team=False):
        actions = self.team_actions if team else self.today_actions
        if not isinstance(args, dict) or not isinstance(args.get("action"), str) or args["action"] not in actions:
            raise ValueError("Unknown Today action")
        action = args["action"]
        preview = args.get("dryRun", False)
        if type(preview) is not bool:
            raise ValueError("dryRun must be boolean")
        write = action not in self.reads
        try:
            with self.store.transaction(write=write, preview=preview) as db:
                result = actions[action](db, args, actor) if write else actions[action](db, args)
        except sqlite3.IntegrityError as exc:
            if "members.email_key" in str(exc):
                raise ValueError("成员邮箱已存在") from None
            raise ValueError("无法保存关联对象") from None
        except (TypeError, OverflowError, sqlite3.ProgrammingError):
            raise ValueError("无效参数") from None
        if preview and write:
            return {**result, "dryRun": True}
        self.add_serials(result)
        return result

    def mcp(self, args, *, actor, team=False):
        try:
            return self.dispatch(args, actor=actor, team=team)
        except Conflict as exc:
            self.add_serials({"current": exc.current})
            return {"error": "revision_conflict", "current": exc.current}
        except NotFound:
            return {"error": "not_found"}

    def add_serials(self, result):
        collections = [result.get(key, []) for key in ("items", "doing", "backlog", "done")]
        collections.append(result.get("gantt", {}).get("items", []))
        items = [item for group in collections for item in group]
        items.extend(result[key] for key in ("item", "current") if "stage" in result.get(key, {}))
        refs = [record_ref(item["id"]) for item in items]
        page = Reference("pages", "page", ("today",))
        if "metrics" in result:
            refs.append(page)
        if refs:
            serials = self.registry.allocate(refs)
            for item in items:
                item["serial"] = serials[record_ref(item["id"])]
            if page in serials:
                result["serial"] = serials[page]

    def item_id(self, args):
        if args.get("id"):
            return args["id"]
        serial = args.get("serial")
        ref = self.registry.lookup(serial.upper()) if isinstance(serial, str) else None
        if ref and ref.module == "today" and ref.kind == "card":
            return ref.identity[0]
        raise NotFound("事项不存在")

    @staticmethod
    def item(db, ident, *, deleted=False):
        item = read(db.execute("SELECT body FROM items WHERE id=?", (ident,)).fetchone())
        if item is None or (item["deletedAt"] and not deleted):
            raise NotFound("事项不存在")
        return item

    def serial_objects(self):
        with self.store.transaction() as db:
            return [projected(read(row)) for row in db.execute("SELECT body FROM items")]

    def serial_item(self, ident):
        with self.store.transaction() as db:
            try:
                return projected(self.item(db, ident))
            except NotFound:
                return None

    def require_attachment_target(self, ident, include_deleted):
        with self.store.transaction() as db:
            self.item(db, ident, deleted=include_deleted)

    @staticmethod
    def settings(db):
        stored = read(db.execute("SELECT body FROM settings WHERE id=1").fetchone()) or {}
        return {**DEFAULTS, **stored}

    @staticmethod
    def save_settings(db, settings):
        db.execute("INSERT OR REPLACE INTO settings VALUES (1, ?)", (encode(settings),))

    def update_settings(self, db, args, actor):
        old = self.settings(db)
        revision(args, old)
        updates = patch(args, DEFAULTS.keys() - {"revision"})
        new = {**old, **updates}
        priorities = strings(new["priorities"], "priorities", 5)
        if not priorities or any(priority not in PRIORITIES for priority in priorities):
            raise ValueError("Invalid priorities")
        labels = updates.get("statusLabels", {})
        if not isinstance(labels, dict) or labels.keys() - STATUS.keys():
            raise ValueError("Invalid status labels")
        new["statusLabels"] = {**old["statusLabels"], **{key: text(label, key, 24, required=True)
                                                        for key, label in labels.items()}}
        new["priorities"] = priorities
        bounded(new["weekStart"], "weekStart", 1, 7)
        bounded(new["overviewLimit"], "overviewLimit", 1, 30)
        self.active_member(db, new["selfMemberId"])
        new["revision"] += 1
        self.save_settings(db, new)
        return {"settings": new}

    @staticmethod
    def active_member(db, ident, previous=None):
        if ident is None:
            return
        exists = db.execute("SELECT active FROM members WHERE id=?", (ident,)).fetchone()
        if not exists or (not exists["active"] and ident != previous):
            raise ValueError("责任人或参与人不可用")

    def history(self, db, ident, args):
        limit = bounded(args.get("limit", 30), "limit", 1, 100)
        before = bounded(args.get("before", 2**53 - 1), "before", 1, 2**53 - 1)
        rows = db.execute("SELECT position, body FROM item_history WHERE item_id=? AND position<? "
                          "ORDER BY position DESC LIMIT ?", (ident, before, limit + 1)).fetchall()
        history = [{**read(row), "position": row["position"]} for row in rows[:limit]]
        for entry in history:
            entry.pop("snapshot", None)
        return {"history": history, "nextBefore": rows[limit-1]["position"] if len(rows) > limit else None}

    @staticmethod
    def note(db, item, actor, action, *, old=None, note=None, snapshot=None):
        diffs = []
        for field, value in item.items():
            if field in {"revision", "updatedAt", "createdAt", "id", "content", "contentText"}:
                continue
            previous = (old or {}).get(field)
            if previous != value:
                diffs.append({"field": field, "from": previous, "to": value})
        if (old or {}).get("content") != item["content"]:
            diffs.append({"field": "content", "from": len((old or {}).get("contentText", "")),
                          "to": len(item["contentText"])})
        payload = {"itemId": item["id"], "at": stamp(), "actor": actor, "action": action,
                   "changes": diffs, "note": note}
        if snapshot is not None:
            payload["snapshot"] = snapshot
        db.execute("INSERT INTO item_history(item_id, body) VALUES (?, ?)", (item["id"], encode(payload)))

    def get_item(self, db, args):
        ident = self.item_id(args)
        return {"item": self.item(db, ident, deleted=args.get("includeDeleted") is True),
                **self.history(db, ident, {"limit": 10})}

    def item_history(self, db, args):
        ident = self.item_id(args)
        self.item(db, ident, deleted=True)
        return self.history(db, ident, args)

    def list_items(self, db, args):
        records = self.filtered_items(db, args)
        limit = bounded(args.get("limit", 50), "limit", 1, 200)
        cursor = bounded(args.get("cursor", 0), "cursor", 0, 2**53 - 1)
        return {"items": [projected(item) for item in records[cursor:cursor + limit]], "total": len(records),
                "nextCursor": cursor + limit if cursor + limit < len(records) else None}

    @staticmethod
    def filtered_items(db, args):
        sql = "SELECT body FROM items WHERE " + ("deleted_at IS NOT NULL" if args.get("deleted") else "deleted_at IS NULL")
        params = []
        for key, column in (("stage", "stage"), ("assigneeId", "assignee_id")):
            if args.get(key):
                sql += f" AND {column}=?"
                params.append(args[key])
        low = midnight(day(args["dueFrom"])) if args.get("dueFrom") else None
        high = midnight(day(args["dueTo"]) + timedelta(days=1)) if args.get("dueTo") else None
        keyword = text(args.get("q", ""), "q", 500).casefold()
        records = []
        for row in db.execute(sql + " ORDER BY stage, rank, id", params):
            item = read(row)
            if any(args.get(key) and args[key] != item[key] for key in ("status", "priority")):
                continue
            due = item["deadline"]
            if (low and (not due or due < low)) or (high and (not due or due >= high)):
                continue
            if keyword and keyword not in (item["title"] + " " + item["contentText"] + " " + " ".join(item["tags"])).casefold():
                continue
            records.append(item)
        return records

    def rank(self, db, stage, ident, args):
        rows = db.execute("SELECT id, rank, body FROM items WHERE stage=? AND deleted_at IS NULL AND id!=? "
                          "ORDER BY rank, id", (stage, ident or "")).fetchall()
        ids = [row["id"] for row in rows]
        before, after = args.get("beforeId"), args.get("afterId")
        if (before and before not in ids) or (after and after not in ids):
            if ident:
                raise Conflict(self.item(db, ident, deleted=True))
            raise ValueError("排序目标已变化")
        index = ids.index(before) if before else ids.index(after) + 1 if after else len(ids)
        if before and after and index != ids.index(after) + 1:
            raise Conflict(self.item(db, ident, deleted=True))
        low = int(rows[index-1]["rank"]) if index else 0
        high = int(rows[index]["rank"]) if index < len(rows) else MAX_RANK
        if high - low < 2:
            spacing = MAX_RANK // (len(rows) + 2)
            for position, row in enumerate(rows, 1):
                record = read(row)
                record["rank"] = f"{position * spacing:030d}"
                self.store.save_item(db, record)
            low, high = index * spacing, (index + 1) * spacing
        return f"{(low + high) // 2:030d}"

    def item_values(self, db, item, updates, old):
        if "content" in updates and "contentMarkdown" in updates:
            raise ValueError("Provide content or contentMarkdown")
        item.update({key: value for key, value in updates.items() if key not in ("contentMarkdown", "content")})
        item["title"] = text(item["title"], "title", 300, required=True)
        item["blockerReason"] = text(item["blockerReason"], "blockerReason", 2000)
        if item["status"] not in STATUS:
            raise ValueError("Unknown status")
        if item["priority"] != old.get("priority") and item["priority"] not in self.settings(db)["priorities"]:
            raise ValueError("Unknown priority")
        self.active_member(db, item["assigneeId"], old.get("assigneeId"))
        for key in ("startAt", "deadline"):
            if key in updates:
                item[key] = timestamp(item[key], key) if item[key] is not None else None
        if item["startAt"] and item["deadline"] and item["deadline"] < item["startAt"]:
            raise ValueError("截止时间不能早于开始时间")
        item["tags"] = strings(item["tags"], "tags")
        item["links"] = [entry if re.fullmatch(r"STA[SP](?:P[A-Z0-9]{6}|R[A-Z0-9]{8})", entry)
                         else safe_link(entry) for entry in strings(item["links"], "links")]
        if "content" in updates or "contentMarkdown" in updates:
            doc = from_markdown(updates["contentMarkdown"]) if "contentMarkdown" in updates else updates["content"]
            item["content"], item["contentText"] = validate_document(doc)

            def check_media(node):
                if node["type"] == "image":
                    self.require_image(node["attrs"]["src"].rsplit("/", 1)[1])
                for child in node.get("content", []):
                    check_media(child)

            check_media(item["content"])

    def change_item(self, db, args, actor):
        action = args["action"].removesuffix("_item")
        now = stamp()
        if action == "create":
            settings = self.settings(db)
            default = "P2" if "P2" in settings["priorities"] else settings["priorities"][0]
            old = {}
            item = {"id": str(uuid.uuid4()), "title": "", "priority": default, "assigneeId": None,
                    "status": "not_started", "startAt": None, "deadline": None, "completedAt": None,
                    "deletedAt": None, "revision": 0, "createdAt": now, "blockerReason": "",
                    "content": from_markdown(""), "contentText": "", "tags": [], "links": []}
            self.item_values(db, item, patch(args, ITEM_FIELDS, create=True), old)
        else:
            old = self.item(db, self.item_id(args), deleted=action == "restore")
            revision(args, old)
            item = old.copy()
            if action == "update":
                self.item_values(db, item, patch(args, ITEM_FIELDS), old)
            elif action == "move":
                stage = args.get("stage")
                status = args.get("status", STAGES.get(stage))
                if status not in STATUS or (stage is not None and STATUS[status][0] != stage):
                    raise ValueError("Unknown status or inconsistent stage")
                item["status"] = status
            elif action == "delete":
                item["deletedAt"] = now
            elif action == "restore":
                if not old["deletedAt"]:
                    return {"item": old}
                item["deletedAt"] = None
        stage = STATUS[item["status"]][0]
        item["stage"] = stage
        if stage != old.get("stage"):
            item["completedAt"] = now if stage == "done" else None
        if action in ("create", "restore", "move") or stage != old.get("stage"):
            item["rank"] = self.rank(db, stage, old.get("id"), args)
        if item == old:
            return {"item": old}
        item.update(revision=item["revision"] + 1, updatedAt=now)
        self.store.save_item(db, item)
        self.note(db, item, actor, action, old=old, snapshot=old if action == "delete" else None)
        return {"item": item}

    def add_comment(self, db, args, actor):
        ident = self.item_id(args)
        item = self.item(db, ident)
        if "revision" in args:
            revision(args, item)
        message = text(args.get("text"), "text", 10000, required=True)
        self.note(db, item, actor, "comment", old=item, note=message)
        return self.history(db, ident, {"limit": 1})

    @staticmethod
    def member(db, ident):
        member = read(db.execute("SELECT body FROM members WHERE id=?", (ident,)).fetchone())
        if not member:
            raise NotFound("成员不存在")
        return member

    def get_member(self, db, args):
        return {"member": self.member(db, args.get("id"))}

    @staticmethod
    def list_members(db, args):
        query = "SELECT body FROM members"
        if args.get("activeOnly"):
            query += " WHERE active=1"
        members = [read(row) for row in db.execute(query)]
        return {"members": sorted(members, key=lambda member: (not member["active"], member["name"].casefold(), member["id"]))}

    def require_image(self, ident):
        if self.media_info:
            try:
                mime = self.media_info(ident)["mime"]
            except (ValueError, OSError):
                raise ValueError("图片资源不可用") from None
            if not mime.startswith("image/"):
                raise ValueError("媒体资源不是图片")

    def change_member(self, db, args, actor):
        action = args["action"]
        fields = {"name", "email", "role", "avatarMediaId"}
        if action == "create_member":
            member = {"id": str(uuid.uuid4()), "name": "", "email": "", "role": "",
                      "avatarMediaId": None, "active": True, "revision": 0, "createdAt": stamp()}
            member.update(patch(args, fields, create=True))
        else:
            member = self.member(db, args.get("id"))
            revision(args, member)
            if action == "delete_member":
                if (db.execute("SELECT 1 FROM items WHERE assignee_id=?", (member["id"],)).fetchone() or
                        db.execute("SELECT 1 FROM event_members WHERE member_id=?", (member["id"],)).fetchone() or
                        db.execute("SELECT 1 FROM reports WHERE member_id=?", (member["id"],)).fetchone() or
                        db.execute("""SELECT 1 FROM item_history, json_each(item_history.body, '$.changes') AS change
                        WHERE json_extract(change.value, '$.field') = 'assigneeId'
                        AND (json_extract(change.value, '$.from') = ? OR json_extract(change.value, '$.to') = ?)
                        LIMIT 1""", (member["id"], member["id"])).fetchone()):
                    raise ValueError("成员仍有关联事项、日程或报告，请停用")
                self.clear_self(db, member["id"])
                db.execute("DELETE FROM members WHERE id=?", (member["id"],))
                return {"id": member["id"], "deleted": True}
            if action == "deactivate_member":
                self.transfer(db, member["id"], args.get("transferTo"), actor)
                self.clear_self(db, member["id"])
                member["active"] = False
            else:
                updates = patch(args, fields | {"active"})
                if "active" in updates and updates["active"] is not True:
                    raise ValueError("停用成员请使用 deactivate_member")
                member.update(updates)
        for key, length in (("name", 100), ("email", 254), ("role", 100)):
            member[key] = text(member[key], key, length, required=key != "role")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", member["email"]):
            raise ValueError("邮箱格式无效")
        if member["avatarMediaId"] is not None:
            text(member["avatarMediaId"], "avatarMediaId", 100, required=True)
            self.require_image(member["avatarMediaId"])
        member.update(revision=member["revision"] + 1, updatedAt=stamp())
        self.store.save_member(db, member)
        return {"member": member}

    def clear_self(self, db, ident):
        settings = self.settings(db)
        if settings["selfMemberId"] == ident:
            settings.update(selfMemberId=None, revision=settings["revision"] + 1)
            self.save_settings(db, settings)

    def transfer(self, db, ident, target, actor):
        if target == ident:
            raise ValueError("请选择另一位成员")
        self.active_member(db, target)
        assigned = db.execute("SELECT body FROM items WHERE assignee_id=? AND deleted_at IS NULL AND stage!='done'",
                              (ident,)).fetchall()
        events = db.execute("SELECT events.body FROM events JOIN event_members ON events.id=event_members.event_id "
                            "WHERE member_id=? AND end_at>=?", (ident, stamp())).fetchall()
        if (assigned or events) and not target:
            raise ValueError("请先选择接收未完成事项和未来日程的成员")
        for row in assigned:
            old = read(row)
            item = {**old, "assigneeId": target, "revision": old["revision"] + 1, "updatedAt": stamp()}
            self.store.save_item(db, item)
            self.note(db, item, actor, "update", old=old, note="停用成员并转交")
        for row in events:
            event = read(row)
            event["memberIds"] = list(dict.fromkeys(target if key == ident else key for key in event["memberIds"]))
            event.update(revision=event["revision"] + 1, updatedAt=stamp())
            self.store.save_event(db, event)

    def change_event(self, db, args, actor):
        action = args["action"]
        now = stamp()
        if action == "create_event":
            event = {"id": str(uuid.uuid4()), "revision": 0, "createdAt": now, "title": "",
                     "start": None, "end": None, "allDay": False, "itemId": None, "memberIds": [],
                     "location": "", "note": ""}
            changes = patch(args, EVENT_FIELDS, create=True)
        else:
            event = read(db.execute("SELECT body FROM events WHERE id=?", (args.get("id"),)).fetchone())
            if not event:
                raise NotFound("日程不存在")
            revision(args, event)
            if action == "delete_event":
                db.execute("DELETE FROM events WHERE id=?", (event["id"],))
                return {"id": event["id"], "deleted": True}
            changes = patch(args, EVENT_FIELDS)
        previous_members = event["memberIds"]
        event.update(changes)
        for key, maximum in (("title", 300), ("location", 300), ("note", 10000)):
            event[key] = text(event[key], key, maximum, required=key == "title")
        if type(event["allDay"]) is not bool:
            raise ValueError("allDay must be boolean")
        for key in ("start", "end"):
            if key in changes:
                event[key] = timestamp(event[key], key)
            if not event[key]:
                raise ValueError(f"Missing {key}")
            if event["allDay"] and datetime.fromisoformat(event[key]).astimezone().time() != time.min:
                raise ValueError("全天日程需按自然日设置起止")
        if event["start"] >= event["end"]:
            raise ValueError("日程结束时间须晚于开始时间")
        if event["itemId"] is not None:
            self.item(db, event["itemId"])
        event["memberIds"] = strings(event["memberIds"], "memberIds")
        for ident in event["memberIds"]:
            self.active_member(db, ident, ident if ident in previous_members else None)
        event.update(revision=event["revision"] + 1, updatedAt=now)
        self.store.save_event(db, event)
        return {"event": event}

    def calendar(self, db, start, end, args):
        events = [read(row) for row in db.execute("SELECT body FROM events WHERE start_at < ? AND end_at > ? "
                                                 "ORDER BY start_at, id", (end, start))]
        if args.get("assigneeId"):
            events = [event for event in events if args["assigneeId"] in event["memberIds"]]
        items = self.filtered_items(db, {"assigneeId": args.get("assigneeId")})
        milestones = [{"id": item["id"], "title": item["title"], "start": at, "kind": kind, "itemId": item["id"],
                       "assigneeId": item["assigneeId"]}
                      for item in items for key, kind in (("startAt", "start"), ("deadline", "deadline"))
                      if (at := item[key]) and start <= at < end]
        return {"events": events, "milestones": sorted(milestones, key=lambda entry: entry["start"])}

    def list_events(self, db, args):
        today = date.today()
        start = timestamp(args.get("from", today.isoformat()), "from")
        end = timestamp(args.get("to", (today + timedelta(days=31)).isoformat()), "to")
        if start >= end:
            raise ValueError("日期范围无效")
        return self.calendar(db, start, end, args)

    def report_calendar(self, db, args):
        kind, selected = report_period(args)
        if kind == "daily":
            start = monday(selected)
            end = start + timedelta(days=7)
            step = 1
        else:
            month = selected.replace(day=1)
            start = monday(month)
            end = (month + timedelta(days=32)).replace(day=1)
            step = 7
        dates = [(start + timedelta(days=offset)).isoformat() for offset in range(0, (end - start).days, step)]
        today = date.today().isoformat()
        reports = {}
        for row in db.execute("SELECT body FROM reports WHERE kind=? AND period>=? AND period<? ORDER BY period, member_id",
                              (kind, start.isoformat(), end.isoformat())):
            report = read(row)
            reports[(report["memberId"], report["date"])] = self.normalize_report(report)
        members = self.list_members(db, {})["members"]
        if kind == "daily" and today in dates:
            for member in members:
                key = member["id"], today
                if member["active"] and key not in reports:
                    report = self.daily_carryover(db, member["id"], today)
                    if report["items"]:
                        reports[key] = report
        summaries = []
        for report in reports.values():
            counts = dict.fromkeys(DAILY_REPORT_STATUSES if kind == "daily" else REPORT_STATUSES, 0)
            for item in report["items"]:
                if item["status"] is not None:
                    counts[item["status"]] += 1
            summaries.append({"memberId": report["memberId"], "date": report["date"],
                              "total": len(report["items"]), "counts": counts})
        historical = {entry["memberId"] for entry in summaries}
        members = [{key: member[key] for key in ("id", "name", "active", "avatarMediaId")}
                   for member in members if member["active"] or member["id"] in historical]
        return {"date": selected.isoformat(), "today": today, "dates": dates, "members": members,
                "summaries": summaries, "selfMemberId": self.settings(db)["selfMemberId"]}

    @staticmethod
    def normalize_report(report):
        if report["kind"] == "daily":
            report["items"] = [
                {"text": item["text"], "status": "in_progress" if item["status"] == "risk" else item["status"],
                 "dueDate": item.get("dueDate")}
                for item in report["items"]
            ]
        return report

    def daily_carryover(self, db, member_id, period):
        previous = read(db.execute(
            "SELECT body FROM reports WHERE kind='daily' AND member_id=? AND period<? ORDER BY period DESC LIMIT 1",
            (member_id, period)).fetchone())
        items = [item for item in self.normalize_report(previous)["items"]
                 if item["status"] not in ("completed", "shelved")] if previous else []
        return {"kind": "daily", "date": period, "memberId": member_id, "revision": 0, "items": items}

    def report_record(self, db, args):
        kind, selected = report_period(args)
        member = self.member(db, args.get("memberId"))
        period = (selected if kind == "daily" else monday(selected)).isoformat()
        report = read(db.execute("SELECT body FROM reports WHERE kind=? AND period=? AND member_id=?",
                                 (kind, period, member["id"])).fetchone())
        if report:
            return member, self.normalize_report(report)
        if kind == "daily" and member["active"] and selected == date.today():
            return member, self.daily_carryover(db, member["id"], period)
        return member, {"kind": kind, "date": period, "memberId": member["id"], "revision": 0, "items": []}

    def get_report(self, db, args):
        _, report = self.report_record(db, args)
        return {"report": report}

    def save_report(self, db, args, actor):
        if not args.get("date"):
            raise ValueError("请选择报告日期")
        member, current = self.report_record(db, args)
        if not member["active"]:
            raise ValueError("已停用成员的报告只供查看")
        revision(args, current)
        weekly = current["kind"] == "weekly"
        entries = args.get("items")
        if not isinstance(entries, list) or len(entries) > REPORT_LIMIT:
            raise ValueError(f"事项列表最多包含 {REPORT_LIMIT} 条")
        items = []
        fields = {"text", "status", "review"} if weekly else {"text", "status", "dueDate"}
        for entry in entries:
            if not isinstance(entry, dict) or entry.keys() - fields:
                raise ValueError("报告事项字段无效")
            content = text(entry.get("text"), "事项", 1500, required=True)
            state = entry.get("status")
            due = entry.get("dueDate")
            if due is not None and day(due).isoformat() != due:
                raise ValueError("预计完成日格式须为 YYYY-MM-DD")
            if not weekly and state is None and due and due >= current["date"]:
                state = "in_progress"
            if state not in (REPORT_STATUSES if weekly else DAILY_REPORT_STATUSES) and not (weekly and state is None):
                raise ValueError("请选择事项状态")
            item = {"text": content, "status": state}
            if weekly:
                item["review"] = text(entry.get("review", ""), "周复盘", 1500)
            else:
                item["dueDate"] = due
            items.append(item)
        report = {**current, "items": items, "revision": current["revision"] + 1, "updatedAt": stamp()}
        self.store.save_report(db, report)
        return {"report": report}

    def period(self, db, args):
        selected = day(args["date"]) if args.get("date") else date.today()
        mode = args.get("range", "week")
        if mode == "week":
            weekday = self.settings(db)["weekStart"]
            start = selected - timedelta(days=(selected.isoweekday() - weekday) % 7)
            end = start + timedelta(days=7)
        elif mode == "month":
            start = selected.replace(day=1)
            end = (start + timedelta(days=32)).replace(day=1)
        elif mode == "custom":
            start, end = day(args.get("from")), day(args.get("to")) + timedelta(days=1)
            if not 0 < (end - start).days <= 366:
                raise ValueError("请输入不超过 366 天的有效范围")
        else:
            raise ValueError("未知日期范围")
        return start, end

    def gantt(self, db, args):
        start, end = self.period(db, args)
        low, high = midnight(start), midnight(end)
        items = [projected(item) for item in self.filtered_items(db, args)
                 if (item["startAt"] or item["deadline"]) and (item["startAt"] or item["deadline"]) < high
                 and (item["deadline"] or item["startAt"]) >= low]
        return {"from": start.isoformat(), "to": (end - timedelta(days=1)).isoformat(), "items": items}

    def overview(self, db, args):
        selected = day(args["date"]) if args.get("date") else date.today()
        start_week, end_week = self.period(db, {**args, "range": "week"})
        first, last = midnight(selected), midnight(selected + timedelta(days=1))
        week_from, week_to = midnight(start_week), midnight(end_week)
        settings = self.settings(db)
        limit = settings["overviewLimit"]
        filters = {"assigneeId": args.get("assigneeId")}
        if args.get("mine"):
            if not settings["selfMemberId"]:
                raise ValueError("请在设置中选择本人责任人")
            filters["assigneeId"] = settings["selfMemberId"]
        items = self.filtered_items(db, filters)
        backlog = [projected(item) for item in items if item["stage"] == "backlog"]
        doing = [projected(item) for item in items if item["stage"] == "doing"]
        done = [projected(item) for item in items if item["completedAt"] and week_from <= item["completedAt"] < week_to]
        done.sort(key=lambda item: item["completedAt"], reverse=True)
        now = stamp()
        pending = [item for item in items if item["stage"] != "done" and item["deadline"]]
        calendar = self.calendar(db, first, last, filters)
        future = [{"start": item["deadline"], "title": item["title"], "itemId": item["id"],
                   "assigneeId": item["assigneeId"]} for item in pending if item["deadline"] >= now]
        upcoming = self.calendar(db, now, "9999-01-01", filters)["events"]
        future.extend({**event, "assigneeId": next(iter(event["memberIds"]), None)}
                      for event in upcoming if event["start"] >= now)
        metrics = {"overdue": sum(item["deadline"] < now for item in pending),
                   "dueToday": sum(first <= item["deadline"] < last for item in pending), "doing": len(doing),
                   "blocked": sum(item["status"] == "blocked" for item in doing), "completed": len(done),
                   "backlog": len(backlog)}
        for item in doing[:limit]:
            item["history"] = self.history(db, item["id"], {"limit": 3})["history"]
        week = []
        for index in range(7):
            current = start_week + timedelta(days=index)
            lower, upper = midnight(current), midnight(current + timedelta(days=1))
            due = [item for item in pending if lower <= item["deadline"] < upper]
            week.append({"date": current.isoformat(), "due": len(due), "overdue": any(item["deadline"] < now for item in due)})
        return {"date": selected.isoformat(), "today": date.today().isoformat(), "now": now, "week": week,
                "metrics": metrics, "next": min(future, key=lambda entry: entry["start"], default=None),
                "backlog": backlog[:limit], "doing": doing[:limit], "done": done[:limit],
                "calendar": calendar, "gantt": self.gantt(db, {**filters, "date": selected.isoformat()})}
