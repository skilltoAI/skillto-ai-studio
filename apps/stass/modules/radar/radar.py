"""Studio topic radar. The server owns snapshots, account states and publication."""
import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import closing
from statistics import median
from math import ceil
from object_serials import Reference

DAY = 86400
STATES = ("重点", "非淘汰", "淘汰")
TYPES = {"tracks": "topic", "accounts": "card", "videos": "card", "topics": "card",
         "runs": "card", "searches": "card", "tables": "table", "expansionRows": "row"}


def key(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:24]


def new_id():
    return uuid.uuid4().hex


def valid_url(value):
    m = re.fullmatch(r"https://(?:www\.)?douyin\.com/user/([A-Za-z0-9_-]+)/*(?:[?#].*)?", value.strip())
    if not m:
        raise ValueError("请输入完整的抖音账号主页 URL")
    return m[1]


def number(n):
    if n is not None and (type(n) is not int or n < 0):
        raise ValueError("互动指标必须为非负整数或空")
    return n


def route_attempts(items):
    """One logical collection run. Store public references, never raw route payloads."""
    if not isinstance(items, list) or not 1 <= len(items) <= 3:
        raise ValueError("一次采集任务需保留 1–3 条线路记录")
    result = []
    for item in items:
        if not isinstance(item, dict) or item.get("status") not in (
                "not_submitted", "unknown", "running", "failed", "succeeded", "partial"):
            raise ValueError("采集尝试状态无效")
        row = {"status": item["status"]}
        for field in ("route_uuid", "batch_uuid"):
            value = item.get(field)
            if value is not None:
                if not isinstance(value, str) or not re.fullmatch(r"[\da-fA-F]{8}(?:-[\da-fA-F]{4}){3}-[\da-fA-F]{12}", value):
                    raise ValueError("请填写公开线路或批次 UUID")
                row[field] = value.lower()
        settlement = item.get("settlement_status")
        if settlement not in (None, "not_submitted", "awaiting_cost", "settled", "released", "refunded", "unknown"):
            raise ValueError("结算状态无效")
        row.update(settlement_status=settlement, charged=number(item.get("charged")), refunded=number(item.get("refunded")))
        result.append(row)
    return result


def stats(videos):
    counts = [v["collect"] for v in videos if v.get("collect") is not None]
    return dict(count=len(videos), authors=len({v["sec"] for v in videos}),
                total=sum(counts) if counts else None, median=median(counts) if counts else None,
                top=max(counts, default=None), known=len(counts), hits=sum(c > 10000 for c in counts))


def ref(kind, ident):
    return Reference("radar", TYPES[kind], (kind, ident))


class Radar:
    def __init__(self, root, registry, clock=time.time):
        self.path = root / "radar.sqlite3"
        self.registry, self.clock = registry, clock
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS records(kind TEXT,id TEXT,scope TEXT,body TEXT,
                      PRIMARY KEY(kind,id));
                CREATE INDEX IF NOT EXISTS scoped ON records(kind,scope);
                CREATE TABLE IF NOT EXISTS snapshots(id TEXT,stamp INTEGER,body TEXT,PRIMARY KEY(id,stamp));
                CREATE TABLE IF NOT EXISTS coverage(sec TEXT,start INTEGER,end INTEGER,PRIMARY KEY(sec,end));
                PRAGMA user_version=1;
            """)
            # Index pre-existing batches without changing their contents or worker revisions.
            with db:
                db.execute("BEGIN IMMEDIATE")
                store = Store(db, registry, int(self.clock()))
                indexed = {i for t in store.rows("tables") for i in t.get("searchIds", [])}
                for q in sorted(store.rows("searches"), key=lambda r: r["at"]):
                    if q["id"] not in indexed:
                        store.index_search(q)

    def lookup(self, kind, ident):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            store = Store(db, self.registry, int(self.clock()))
            item = store.get(kind, ident, required=False)
            if kind == "topics" and item:
                store.add_like_periods([item])
            return item

    def dispatch(self, args, web=False):
        if not isinstance(args, dict) or not isinstance(args.get("action"), str):
            raise ValueError("无效操作")
        action = args["action"]
        if web and action not in {"overview","today","videos","track","account","remove","expand","get","recompute","rate"}:
            raise ValueError("此操作需要采集客户端")
        with closing(sqlite3.connect(self.path, timeout=30)) as db:
            dry = args.get("dryRun", False)
            if type(dry) is not bool:
                raise ValueError("dryRun 必须为布尔值")
            s = Store(db, self.registry, int(self.clock()), dry)
            db.execute("BEGIN" if action in ("overview","today","get","queue") else "BEGIN IMMEDIATE")
            try:
                result = s.run(action, args)
                if dry or result.get("error"):
                    db.rollback()
                else:
                    db.commit()
                return result
            except (TypeError, AttributeError, KeyError, IndexError) as e:
                raise ValueError("选题雷达参数无效") from e


class Store:
    def __init__(self, db, registry, now, dry=False):
        self.db, self.registry, self.now, self.dry = db, registry, now, dry

    def rows(self, kind, scope=None):
        sql, params = "SELECT body FROM records WHERE kind=?", (kind,)
        if scope is not None:
            sql += " AND scope=?"
            params += (scope,)
        return [json.loads(r[0]) for r in self.db.execute(sql, params)]

    def get(self, kind, ident, required=True):
        r = self.db.execute("SELECT body FROM records WHERE kind=? AND id=?", (kind, ident)).fetchone()
        if not r and required:
            raise ValueError("记录不存在，请刷新")
        return json.loads(r[0]) if r else {}

    def save(self, kind, obj, scope=""):
        ident = obj["id"]
        obj["revision"] = obj.get("revision", 0) + 1
        if not self.dry and not obj.get("serial"):
            r = ref(kind, ident)
            obj["serial"] = self.registry.allocate([r])[r]
        self.db.execute("INSERT OR REPLACE INTO records VALUES(?,?,?,?)",
                        (kind, ident, scope, json.dumps(obj, ensure_ascii=False, allow_nan=False)))
        return obj

    def evidence_videos(self, topics):
        ids = {ident for topic in topics for ident in topic["ids"]}
        if not ids:
            return []
        rows = self.db.execute("""
            SELECT records.body FROM json_each(?) AS evidence
            JOIN records ON records.kind='videos' AND records.id=evidence.value
        """, (json.dumps(list(ids)),))
        return [json.loads(body) for (body,) in rows]

    def add_like_periods(self, topics, videos=None):
        if videos is None:
            videos = self.evidence_videos(topics)
        published = {v["id"]: v["published"] for v in videos
                     if (v.get("like") or 0) > 6000 and v.get("published")}
        for topic in topics:
            dates = [published[ident] for ident in topic["ids"] if ident in published]
            topic["likeStart"] = min(dates, default=None)
            topic["likeEnd"] = max(dates, default=None)

    def index_search(self, q):
        tid = q["track"]
        name = q["title"].removesuffix(" · 排除原片").strip()
        topic = q.get("topicId") or next((t["id"] for t in self.rows("topics", tid)
                                         if t["title"] == name), None)
        tables = [t for t in self.rows("tables", tid) if t["tab"] == "expand"]
        table = next((t for t in tables if q["id"] in t["searchIds"]), None)
        if not table:
            table = next((t for t in tables if (topic and t.get("topicId") == topic)
                          or (t["name"] == name and not (topic and t.get("topicId")))), None)
            if not table:
                table = dict(id=key(tid, "expand", topic or name), tab="expand", track=tid,
                             name=name, searchIds=[])
            table["topicId"] = topic or table.get("topicId")
            table["searchIds"].append(q["id"])
            self.save("tables", table, tid)
        for v in q.get("results", []):
            if not isinstance(v, dict) or not v.get("id"):
                continue
            ident = key(table["id"], str(v["id"]))
            old = self.get("expansionRows", ident, False)
            if old.get("at", 0) > q["at"]:
                continue
            self.save("expansionRows", dict(old, id=ident, track=tid, tableId=table["id"],
                      videoId=str(v["id"]), video=v, searchId=q["id"], at=q["at"]), tid)

    def rate(self, tid, a):
        kind = a["kind"]
        if kind not in ("tables", "expansionRows"):
            raise ValueError("请选择拓展表或表内视频")
        obj = self.get(kind, a["id"])
        if obj["track"] != tid or (kind == "tables" and obj["tab"] != "expand"):
            raise ValueError("不属于当前赛道的拓展表")
        if type(a.get("revision")) is not int or a["revision"] != obj["revision"]:
            return dict(error="revision_conflict", current=obj)
        if "score" not in a and "note" not in a:
            raise ValueError("请提供评分或理由")
        rating = obj.setdefault("rating", {"score": None, "note": ""})
        if "score" in a:
            score = a["score"]
            if score is not None and (type(score) not in (int, float) or
                                      not 0.5 <= score <= 5 or score * 2 % 1):
                raise ValueError("评分应为 0.5–5 分，步长 0.5")
            rating["score"] = score
        if "note" in a:
            if not isinstance(a["note"], str) or len(a["note"]) > 2000:
                raise ValueError("评分理由最多 2000 字")
            rating["note"] = a["note"].strip()
        return self.save(kind, obj, tid)

    def run(self, action, a):
        now = self.now
        tracks = self.rows("tracks")
        tid = a.get("track") or (tracks[0]["id"] if tracks else "")
        if action == "track":
            name = a["name"].strip()
            if not name or len(name) > 80:
                raise ValueError("赛道名称需为 1–80 字")
            old = next((t for t in tracks if t["name"] == name), None)
            if old:
                return old
            tid = new_id()
            for tab, label in (("accounts","赛道账号表"),("videos","赛道账号视频表"),("topics","候选选题表")):
                self.save("tables", dict(id=key(tid,tab), name=label, tab=tab, track=tid), tid)
            return self.save("tracks", dict(id=tid, name=name))
        if action == "today":
            end = min(now, int(a.get("until", now)))
            topics = [t for t in self.rows("topics") if end-2*DAY < t.get("pushed",0) <= end]
            self.add_like_periods(topics)
            return {"topics":sorted(topics, key=lambda t:t["pushed"], reverse=True),
                    "warnings":[t["warning"] for t in tracks if t.get("warning")]}
        if action == "queue":
            return {"pending":[r for r in self.rows("searches") if r["status"]=="queued"]}
        if action == "get":
            item = self.get(a["kind"],a["id"])
            if a["kind"] == "topics":
                if a.get("includeEvidence"):
                    if item["track"] != tid:
                        raise ValueError("选题与赛道不一致")
                    videos = self.evidence_videos([item])
                    self.add_like_periods([item], videos)
                    item["evidenceVideos"] = videos
                else:
                    self.add_like_periods([item])
            return item
        if action == "overview":
            page = Reference("pages","page",("radar",))
            out = dict(tracks=tracks,track=tid,serial=self.registry.allocate([page])[page] if not self.dry else None)
            for kind in ("tables","accounts","topics","searches","runs","expansionRows"):
                out[kind] = self.rows(kind,tid)
            out["accounts"] = [x for x in out["accounts"] if not x.get("deleted")]
            out["topics"] = sorted([t for t in out["topics"] if t.get("active") or (a.get("includeInactive"))],key=lambda x:-(x["total"] or 0))
            videos = self.evidence_videos(out["topics"])
            self.add_like_periods(out["topics"], videos)
            if a.get("includeEvidence"):
                out.update(asOf=now, evidenceVideos=videos)
            out["runs"].sort(key=lambda x:-x["at"])
            out["searches"].sort(key=lambda x:-x["at"])
            return out
        track = self.get("tracks",tid)
        if action=="rate":
            return self.rate(tid, a)
        if action=="quality":
            if track["revision"]!=a.get("revision"):
                return dict(error="revision_conflict",current=track)
            warning = a["warning"].strip()[:400]
            if warning:
                # Keep the videos and metrics. Withdraw only the erroneous coverage assertions.
                after = int(a["verifiedThrough"])
                if not 0 < after <= now:
                    raise ValueError("核实截止时间无效")
                for x in self.rows("accounts",tid):
                    if x["state"]!="淘汰" and not x.get("deleted"):
                        self.db.execute("DELETE FROM coverage WHERE sec=? AND end>?",(x["sec"],after))
                        self.save("accounts",dict(x,complete=False),tid)
            return self.save("tracks",dict(track,warning=warning))
        if action in ("account","remove"):
            sec = valid_url(a["url"]) if action=="account" else None
            ident = a.get("id") or key(tid,sec)
            old = self.get("accounts",ident,False)
            if old and old["track"]!=tid:
                raise ValueError("账号与赛道不一致")
            if old and a.get("ifAbsent"):
                return old
            if old and old.get("deleted") and not a.get("id"):
                old = dict(old,deleted=False)
                a = dict(a,revision=old["revision"])
            if old and old["revision"]!=a.get("revision"):
                return dict(error="revision_conflict",current=old)
            if action=="remove":
                if not old:
                    raise ValueError("账号不存在")
                return self.save("accounts",dict(old,deleted=True),tid)
            if ident != key(tid,sec):
                if not old or self.get("accounts",key(tid,sec),False):
                    raise ValueError("该主页已存在或原账号不存在")
                self.save("accounts",dict(old,deleted=True),tid)
                old = {}
            state = a.get("state",old.get("state","非淘汰"))
            if state not in STATES:
                raise ValueError("无效账号状态")
            return self.save("accounts",dict(old,id=key(tid,sec),track=tid,sec=sec,state=state,
                name=a.get("name") or old.get("name") or sec[:12],deleted=False,
                url="https://www.douyin.com/user/"+sec,added=old.get("added",now),
                source=old.get("source",a.get("source","手动")),reason="手动设置" if old else ""),tid)
        accounts = [x for x in self.rows("accounts",tid) if not x.get("deleted") and x["state"]!="淘汰"]
        active = {x["sec"]:x for x in accounts}
        if action=="ingest":
            return self.ingest(a,active)
        if action=="iterate":
            return self.iterate(tid,accounts)
        if action=="videos":
            group = [x for x in accounts if not a.get("focus") or x["state"]=="重点"]
            if a.get("sec"):
                group = [x for x in group if x["sec"]==a["sec"]]
            return {"videos":[v for x in group for v in self.rows("videos",x["sec"])
                              if now-min(60,int(a.get("days",30)))*DAY<=v["published"]<=now]}
        if action=="publish":
            return self.publish(tid,accounts,a["clusters"],a.get("partial",False))
        if action=="recompute":
            return self.publish(tid,accounts,self.rows("topics",tid),False)
        if action=="run":
            ident = key(tid,a["runId"])
            entry = self.get("runs",ident,required=False)
            entry.update({k:a[k] for k in ("task","estimated","charged","refund","coverage","status","note","batches") if k in a})
            if "attempts" in a:
                attempts = route_attempts(a["attempts"])
                old = entry.get("attempts",[])
                if len(attempts)<len(old) or attempts[:max(0,len(old)-1)]!=old[:-1]:
                    raise ValueError("请保留既有线路尝试记录")
                entry["attempts"] = attempts
            return self.save("runs",dict(entry,id=ident,track=tid,at=now),tid)
        if action=="expand":
            words = list(dict.fromkeys(w.strip() for w in a["keywords"] if w.strip()))
            if not 2<=len(words)<=5 or any(len(w)>80 for w in words):
                raise ValueError("请输入 2–5 个不同的关键词")
            title = a["title"].strip()[:160]
            if not title:
                raise ValueError("请输入选题")
            topic = a.get("topicId")
            if topic and self.get("topics", topic)["track"] != tid:
                raise ValueError("选题与赛道不一致")
            q = self.save("searches",dict(id=new_id(),track=tid,title=title,keywords=words,topicId=topic,
                          pages=max(1,min(int(a.get("pages",3)),10)),at=now,status="queued"),tid)
            self.index_search(q)
            return q
        if action=="search_result":
            q = self.get("searches",a["id"])
            if q["track"]!=tid or q["revision"]!=a["revision"]:
                return dict(error="revision_conflict",current=q)
            q.update(status=a["status"],results=a.get("results",[]),note=a.get("note",""))
            self.index_search(q)
            return self.save("searches",q,tid)
        raise ValueError("未知选题雷达操作")

    def ingest(self, a, active):
        sec = a["sec"]
        if sec not in active:
            raise ValueError("账号已停用或不在赛道内")
        account = active[sec]
        at = int(a.get("at", self.now))
        if at > self.now + 60:
            raise ValueError("采集时间不能晚于当前时间")
        p = a.get("profile")
        if p and at >= account.get("profileAt",0):
            if p["sec_uid"] != sec:
                raise ValueError("账号身份不匹配")
            account.update(name=p["nickname"],uid=p["uid"],fans=number(p.get("follower_count")),
                           bio=p.get("bio",""),profileAt=at)
        saved = 0
        for v in a.get("videos",[]):
            if v.get("type") != "video":
                continue
            if v["sec"]!=sec or not re.fullmatch(r"[0-9]{5,30}",v["id"]):
                raise ValueError("视频归属或 ID 错误")
            old = self.get("videos",v["id"],False)
            if old and old["sec"]!=sec:
                raise ValueError("作者不一致")
            metrics = {k:number(v.get(k)) for k in ("collect","like","comment","share","play")}
            self.db.execute("INSERT OR IGNORE INTO snapshots VALUES(?,?,?)",
                            (v["id"],at,json.dumps(metrics)))
            if old and abs(old["published"]-int(v["published"]))>3600:
                raise ValueError("视频发布时间发生变化")
            if old.get("at",-1)>=at:
                continue
            self.save("videos",dict(old,**metrics,id=v["id"],sec=sec,title=v["title"][:3000],
                published=int(v["published"]),at=at,url="https://www.douyin.com/video/"+v["id"]),sec)
            saved += 1
        if a.get("since") is not None:
            start = int(a["since"])
            if start>=at or at-start>31*DAY:
                raise ValueError("采集区间不正确")
            latest = max((v["published"] for v in self.rows("videos",sec)
                          if start<=v["published"]<=at),default=0)
            returned = max((int(v["published"]) for v in a.get("videos",[]) if v.get("type")=="video"),default=0)
            if latest>returned:
                account["complete"] = False
                account["gap"] = "作品列表遗漏库中已知的新作"
            else:
                account.pop("gap",None)
                self.db.execute("INSERT OR IGNORE INTO coverage VALUES(?,?,?)",(sec,start,at))
        account["captured"] = max(at,account.get("captured",0))
        self.save("accounts",account,account["track"])
        return {"saved":saved,"account":account}

    def iterate(self,tid,accounts):
        now = self.now
        month = 30*DAY
        eligible = []
        for x in accounts:
            sec = x["sec"]
            vs = self.rows("videos",sec)
            recent = [v for v in vs if now-month<=v["published"]<=now]
            prior = [v for v in vs if now-2*month<=v["published"]<now-month]
            # Stitch verified collection intervals. Allow a short gap for the current batch.
            boundary = now
            for start,end in self.db.execute("SELECT start,end FROM coverage WHERE sec=? ORDER BY end DESC",(sec,)):
                if end < boundary-(3600 if boundary==now else 0):
                    break
                boundary = min(start,boundary)
            x.update(stats(recent))
            x["complete"] = not x.get("gap") and boundary<=now-month and x["known"]==len(recent)
            if not x["complete"]:
                self.save("accounts",x,tid)
                continue
            if (boundary<=now-2*month and prior and recent and
                    all(v.get("collect") is not None and v["collect"]<=5000 for v in prior+recent)):
                x.update(state="淘汰",reason="连续两个30天窗口单条最高收藏均未超过5,000",rank=None,viral=False)
                self.save("accounts",x,tid)
                continue
            eligible.append(x)
        incomplete = len([x for x in accounts if not x["complete"]])
        for i,x in enumerate(sorted(eligible,key=lambda x:(-(x["total"] or 0),x["id"])),1):
            viral = x.get("fans") is not None and x["fans"]<30000 and x["hits"]>=2
            top = i<=15 and x["count"]>0
            reasons = ([f"近30天收藏第 {i} 名"] if top else []) + ([f"低粉爆款 · {x['hits']} 条收藏过万"] if viral else [])
            if not incomplete or viral or top:
                x.update(state="重点" if top or viral else "非淘汰",reason=" · ".join(reasons))
            x.update(previousRank=x.get("rank"),rank=i,viral=viral)
            self.save("accounts",x,tid)
        return dict(eligible=len(eligible),incomplete=incomplete,focus=sum(x["state"]=="重点" for x in accounts))

    def publish(self,tid,accounts,clusters,partial):
        vs = {v["id"]:v for x in accounts if x["state"]=="重点" for v in self.rows("videos",x["sec"])
              if self.now-14*DAY<=v["published"]<=self.now}
        previous = {t["id"]:t for t in self.rows("topics",tid)}
        current = {}
        for c in clusters:
            slug = c["slug"].strip()
            if not slug or not c["title"].strip():
                raise ValueError("选题标识及题目不能为空")
            ident = key(tid,slug)
            if ident in current:
                raise ValueError("同一轮选题标识重复")
            old = previous.get(ident,{})
            group = [vs[i] for i in dict.fromkeys(c["ids"]) if i in vs]
            if not group:
                continue
            group.sort(key=lambda v:-(v.get("collect") or 0))
            first = min([old.get("first",self.now)]+[v["published"] for v in group])
            t = dict(old,**stats(group),id=ident,track=tid,first=first,slug=slug,
                     ids=[v["id"] for v in group],updated=self.now)
            for field in ("title","vendor","product","step","event","hook","benefit","words","analysis","source","eventDate"):
                t[field] = str(c.get(field) or "")[:3000]
            if t["source"] and not re.fullmatch(r"https?://[^\s]+", t["source"]):
                raise ValueError("无效来源网址")
            t["active"] = (t["top"] or 0)>3000
            if t["active"] and not t.get("crossed"):
                t["crossed"] = self.now
                if self.now-first<=2*DAY or (old and not old.get("active")) or c.get("verifiedCrossing") is True:
                    t["pushed"] = self.now
                    t["notice"] = "48小时新题" if self.now-first<=2*DAY else "首次过线"
            current[ident] = t
        ranked = [x for x in current.values() if x["active"]]
        n = ceil(len(ranked)/5)
        if n:
            cut = {k:sorted((x[k] for x in ranked),reverse=True)[n-1] for k in ("total","count")}
        for t in current.values():
            t["hot"] = bool(t["active"] and not partial and t["count"]>=3 and all(t[k]>=v for k,v in cut.items()))
            t["alerts"] = ([t["notice"]] if self.now-t.get("pushed",0)<2*DAY and t.get("notice") else [])
            if t["hot"]:
                t["alerts"].append("高热")
            if t["event"]:
                t["alerts"].append("突发事件" if t["source"] else "事件待核实")
            self.save("topics",t,tid)
        if not partial:
            for ident,t in previous.items():
                if ident not in current and t["active"]:
                    self.save("topics",dict(t,active=False),tid)
        return dict(candidates=len(ranked),videos=len(vs),partial=partial)
