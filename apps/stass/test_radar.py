import tempfile
import unittest
from pathlib import Path
from object_serials import SerialRegistry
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
