import tempfile
import unittest
from pathlib import Path
from object_serials import SerialRegistry
from studio_serials import StudioSerials
from modules.radar.radar import Radar, DAY

class RadarTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.now = 1800000000
        self.api = Radar(root, SerialRegistry(root), lambda: self.now)
        self.t = self.api.dispatch(dict(action="track", name="测试"))["id"]

    def call(self, action, **kw):
        return self.api.dispatch(dict(action=action, track=self.t, **kw))

    def add(self, sec="a"):
        return self.call("account", url="https://www.douyin.com/user/"+sec, state="重点")

    def feed(self, sec, counts, fans=29999, days=1):
        self.call("ingest",sec=sec,at=self.now,since=self.now-30*DAY,
                  profile=dict(sec_uid=sec,uid=sec,nickname=sec,follower_count=fans),
                  videos=[dict(sec=sec,id=str(100000+ord(sec)*100+i+(1000000 if self.now>1800000000+DAY else 0)),published=self.now-days*DAY,
                               collect=n,type="video",title="演示") for i,n in enumerate(counts)])

    def test_crud(self):
        x=self.add()
        self.assertTrue(x["serial"].startswith("STASR"))
        self.assertIn("error",self.call("remove",id=x["id"],revision=5))
        self.call("remove",id=x["id"],revision=1,dryRun=True)
        self.assertEqual(len(self.call("overview")["accounts"]),1)
        self.call("remove",id=x["id"],revision=1)
        self.assertFalse(self.call("overview")["accounts"])
        with self.assertRaises(ValueError):
            self.call("account",url="https://douyin.com.evil/user/a")

    def test_boundaries(self):
        for sec,counts,fans in [('a',[10001,10001],29999),('b',[10000,10001],29999),('c',[10001,10001],30000)]:
            self.add(sec)
            self.feed(sec,counts,fans)
        self.call("iterate")
        self.assertEqual([x["sec"] for x in self.call("overview")["accounts"] if x["viral"]],["a"])
        self.assertEqual(len(self.call('videos')['videos']),6)

    def test_two_windows(self):
        for sec in "ab":
            self.add(sec)
            self.feed(sec,[5000])
        self.now+=30*DAY
        self.feed("a",[5000])
        self.feed("b",[5001])
        self.call("iterate")
        self.assertEqual([x["sec"] for x in self.call("overview")["accounts"] if x["state"]=="淘汰"],["a"])
        with self.assertRaises(ValueError):
            self.feed("a",[6000])

    def test_publish(self):
        self.add()
        self.feed("a",[3000,2000,1000],days=5)
        ids=[v["id"] for v in self.call("videos")["videos"]]
        groups=[dict(slug="a",title="具体操作",ids=ids+ids)]
        self.assertEqual(self.call("publish",clusters=groups)["candidates"],0)
        self.now+=1
        self.feed("a",[3001,2000,1000],days=5)
        for _ in range(2):
            self.call("publish",clusters=groups)
        t,=self.call("today")["topics"]
        self.assertEqual((t["notice"],t["hot"],t["count"],t["median"]),("首次过线",True,3,2000))
        self.now+=2*DAY
        self.assertFalse(self.call("today")["topics"])

    def test_search(self):
        self.call("expand",keywords=["教学","案例"],title="课程")
        x,=self.call("queue")["pending"]
        self.call("search_result",id=x["id"],revision=x["revision"],status="running")
        self.assertFalse(self.call("queue")["pending"])
        self.assertIn("error",self.call("search_result",id=x["id"],revision=x["revision"],status="done"))

    def test_topic_like_period(self):
        self.add()
        ids = ["12345", "12346", "12347", "12348", "12349", "12350"]
        videos = [dict(id=ident, sec="a", type="video", title="演示", collect=4000,
                       like=likes, published=self.now-offset)
                  for ident, likes, offset in zip(ids, [6000, 6001, 9000, None, 5000, 10000],
                                                   [60, 45, 30, 20, 10, 1])]
        self.call("ingest", sec="a", at=self.now, videos=videos)
        self.call("publish", clusters=[
            dict(slug="period", title="两条达标", ids=ids[:4]),
            dict(slug="empty", title="未达标", ids=[ids[0], ids[3], ids[4]]),
            dict(slug="single", title="一条达标", ids=[ids[2]])])

        def period(topic):
            return topic["likeStart"], topic["likeEnd"]

        topics = {t["slug"]: t for t in self.call("overview")["topics"]}
        topic = topics["period"]
        expected = self.now-45, self.now-30
        self.assertEqual(period(topic), expected)
        self.assertEqual(period(topics["empty"]), (None, None))
        self.assertEqual(period(topics["single"]), (self.now-30, self.now-30))
        self.assertEqual(period(self.api.lookup("topics", topic["id"])), expected)
        self.assertIn(expected, [period(t) for t in self.call("today")["topics"]])

        self.now += 1
        self.call("ingest", sec="a", at=self.now, videos=[dict(videos[2], like=6000)])
        refreshed = self.api.dispatch(dict(action="get", kind="topics", id=topic["id"]), web=True)
        self.assertEqual(period(refreshed), (expected[0], expected[0]))
        self.assertEqual(refreshed["revision"], topic["revision"])

    def test_expansion_tables_and_scores(self):
        def collect(title, count):
            q=self.call("expand",keywords=["教学","案例"],title=title)
            video=dict(id="123456",collect=count,published=self.now)
            return self.call("search_result",id=q["id"],revision=1,status="done",results=[video])
        q=collect("示例",4000)
        o=self.call("overview")
        table,=[t for t in o["tables"] if t["tab"]=="expand"]
        row,=o["expansionRows"]
        self.assertTrue(table["serial"].startswith("STASP"))
        self.assertTrue(row["serial"].startswith("STASR"))
        serials=StudioSerials(self.api.path.parent,*([None]*8))
        serials.radar=self.api
        resolved,=serials.resolve(dict(serials=[row["serial"]]))["results"]
        self.assertEqual(resolved["location"],dict(tableId=table["id"],tableSerial=table["serial"]))
        self.assertIn("kind=expansionRows",resolved["url"])
        args=dict(action="rate",track=self.t,kind="expansionRows",id=row["id"],revision=1)
        for bad in (0,True,2.3,5.5,"4",float("nan")):
            with self.assertRaises(ValueError):
                self.api.dispatch(dict(args,score=bad),web=True)
        self.api.dispatch(dict(args,score=4.5,dryRun=True),web=True)
        self.assertNotIn("rating",self.api.lookup("expansionRows",row["id"]))
        self.api.dispatch(dict(args,score=4.5,note="实测"),web=True)
        self.assertIn("error",self.api.dispatch(dict(args,score=None)))
        self.call("rate",kind="tables",id=table["id"],revision=1,score=5)
        self.now+=1
        q2=collect("示例 · 排除原片",5000)
        collect("其他题目",6000)
        table=self.api.lookup("tables",table["id"])
        self.assertEqual(table["searchIds"],[q["id"],q2["id"]])
        self.assertEqual(table["rating"]["score"],5)
        self.assertEqual(len(self.call("overview")["expansionRows"]),2)
        latest=self.api.lookup("expansionRows",row["id"])
        self.assertEqual((latest["video"]["collect"],latest["rating"]["score"]),(5000,4.5))
        result=self.api.dispatch(dict(args,revision=latest["revision"],score=None))
        self.assertEqual(result["rating"],dict(note="实测",score=None))
        other=self.call("track",name="其他")["id"]
        with self.assertRaises(ValueError):
            self.api.dispatch(dict(args,track=other,score=1))

    def test_old_search_backfill(self):
        import sqlite3, json
        from contextlib import closing
        q=dict(id="old",at=self.now,title="示例",track=self.t,revision=4,status="partial",
               results=[dict(id="234567",collect=5001,published=self.now)])
        with closing(sqlite3.connect(self.api.path)) as db, db:
            db.execute("INSERT INTO records VALUES(?,?,?,?)",("searches","old",self.t,json.dumps(q)))
        def reopen():
            return Radar(self.api.path.parent,self.api.registry).dispatch(dict(action="overview",track=self.t))
        a,b=reopen(),reopen()
        self.assertEqual(a["searches"],[q])
        self.assertEqual(a["expansionRows"],b["expansionRows"])
        self.assertEqual(len(a["expansionRows"]),1)
        self.assertEqual(a["tables"],b["tables"])

    def test_stale_page(self):
        self.add()
        self.feed("a",[6000])
        self.now+=10
        record=self.call("ingest",sec="a",videos=[],since=self.now-30*DAY)
        self.assertIn("gap",record["account"])
        self.assertEqual(self.call("iterate")["incomplete"],1)
        self.call("quality",revision=1,warning="采集异常",verifiedThrough=self.now-DAY)
        self.assertEqual(self.call("today")["warnings"],["采集异常"])
        self.assertEqual(len(self.call("videos")["videos"]),1)
        self.call("quality",revision=2,warning="")
        self.assertFalse(self.call("today")["warnings"])

    def test_attempts_are_public_and_do_not_replace_inventory_or_rank(self):
        self.add()
        self.feed("a",[6000])
        self.call("iterate")
        before=self.call("overview")["accounts"]
        rows=[dict(status="not_submitted"),dict(status="failed",charged=0,refunded=2,
              route_uuid="10000000-0000-4000-8000-000000000001",settlement_status="released",provider="private"),
              dict(status="unknown",settlement_status="awaiting_cost")]
        args=dict(runId="one",status="覆盖未知",attempts=rows)
        self.call("run",**args,dryRun=True)
        self.assertFalse(self.call("overview")["runs"])
        self.call("run",**args)
        self.call("run",runId="one",note="核实中")
        view=self.api.dispatch(dict(action="overview",track=self.t),web=True)
        record,=view["runs"]
        self.assertNotIn("private",str(record))
        self.assertEqual(record["attempts"][1]["refunded"],2)
        self.assertIsNone(record["attempts"][2]["charged"])
        self.assertEqual(view["accounts"],before)
        self.assertEqual(len(self.call("videos")["videos"]),1)
        for invalid in [rows+rows,rows[:1],[dict(status="failed",route_uuid="/internal")]]:
            with self.assertRaises(ValueError):
                self.call("run",runId="one",attempts=invalid)
    def test_evidence_projection_is_opt_in_and_scoped(self):
        self.add()
        self.feed("a", [4000, 5000], days=5)
        ids = [v["id"] for v in self.call("videos")["videos"]]
        self.call("publish", clusters=[dict(slug="a", title="关联证据", ids=[ids[0]])])
        default = self.call("overview")
        self.assertNotIn("evidenceVideos", default)
        topic, = default["topics"]
        overview = self.api.dispatch(dict(action="overview", track=self.t, includeEvidence=True), web=True)
        self.assertEqual(overview["asOf"], self.now)
        self.assertEqual([v["id"] for v in overview["evidenceVideos"]], [ids[0]])
        get = dict(action="get", kind="topics", id=topic["id"], includeEvidence=True)
        self.assertEqual(self.api.dispatch(dict(get, track=self.t), web=True)["evidenceVideos"], overview["evidenceVideos"])
        other = self.api.dispatch(dict(action="track", name="独立赛道"))["id"]
        self.assertEqual(self.api.dispatch(dict(action="overview", track=other, includeEvidence=True))["evidenceVideos"], [])
        with self.assertRaisesRegex(ValueError, "选题与赛道不一致"):
            self.api.dispatch(dict(get, track=other), web=True)
