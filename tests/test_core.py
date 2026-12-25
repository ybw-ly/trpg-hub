# -*- coding: utf-8 -*-
"""TRPG Hub 核心测试：解析器单元 + 存储/归档 + HTTP 集成（独立端口 18793）。

运行：C:\\py\\python.exe -X utf8 tests\\test_core.py
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import intel  # noqa: E402
import scripts.scan_local as scan  # noqa: E402

TEST_PORT = 18793
BASE = f"http://127.0.0.1:{TEST_PORT}"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http(path: str, method: str = "GET", body: bytes | None = None, headers: dict | None = None):
    req = urllib.request.Request(BASE + path, data=body, method=method,
                                 headers={"Accept": "application/json", **(headers or {})})
    try:
        with OPENER.open(req, timeout=15) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def jget(path: str, method: str = "GET", body: bytes | None = None, headers: dict | None = None):
    st, hd, raw = http(path, method, body, headers)
    try:
        return st, json.loads(raw.decode("utf-8"))
    except Exception:
        return st, {"_raw": raw[:200].decode("utf-8", "replace")}


class ParserTests(unittest.TestCase):
    def test_strip_html(self):
        self.assertEqual(intel.strip_html("<p>Hello <b>world</b>&amp; more</p>"), "Hello world & more")

    def test_uid_url_canonical(self):
        a = intel.uid_for("s1", "https://example.com/x/")
        b = intel.uid_for("s2", "https://example.com/x")
        self.assertEqual(a, b)
        # SPA hash 路由（魔都TRPG #/moduleDetail?keyId=...）必须保留差异
        c = intel.uid_for("u", "https://www.cnmods.net/#/moduleDetail?keyId=5108")
        d = intel.uid_for("u", "https://www.cnmods.net/#/moduleDetail?keyId=5109")
        self.assertNotEqual(c, d)
        self.assertTrue(a.startswith("u"))

    def test_parse_rss_items(self):
        xml = b"""<?xml version="1.0"?><rss><channel><item><title>T1</title><link>https://e.com/1</link>
        <pubDate>Sat, 19 Dec 2026 22:46:44 CST</pubDate><description><![CDATA[<p>Hi</p>]]></description><category>Cat</category></item>
        <item><title>T2</title><link>https://e.com/2</link></item></channel></rss>"""
        items = intel.parse_rss_items(xml)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["link"], "https://e.com/1")
        self.assertEqual(items[0]["cats"], ["Cat"])
        self.assertIsNotNone(intel.parse_date_any(items[0]["pub"]))

    def test_dtrpg(self):
        xml = b"""<rss><channel><item><title>Cool &amp; Game</title><link>https://drivethrurpg.com/product/1/x</link>
        <pubDate>Sat, 19 Dec 2026 22:46:44 +0000</pubDate>
        <description><![CDATA[<b>Publisher</b>: Acme Press<br /><p>A 5e adventure module.</p><br /><strong>Price</strong>: $0.00]]></description></item></channel></rss>"""
        src = {"id": "drivethrurpg", "name": "DTRPG", "lang": "en"}
        out = intel.parse_dtrpg(xml, src, 10)
        self.assertEqual(len(out), 1)
        it = out[0]
        self.assertEqual(it["title"], "Cool & Game")
        self.assertEqual(it["author"], "Acme Press")
        self.assertEqual(it["price"], "$0.00")
        self.assertEqual(it["is_free"], 1)
        self.assertNotIn("Publisher", it["summary"])
        self.assertNotIn("Price", it["summary"])
        self.assertIn("D&D 5e", it["tags"])

    def test_cnmods(self):
        payload = {"code": 1, "data": {"latestModuleList": [
            {"keyId": 5108, "title": "血之爱", "releaseDate": "2026-12-16", "moduleVersion": "coc7th", "moduleAge": "当代",
             "structure": "线性", "minAmount": 3, "maxAmount": 3, "minDuration": 24, "maxDuration": 45,
             "article": "白昼", "opinion": "<p>简介</p>", "original": True}],
            "commandModuleList": [{"keyId": 5108, "title": "血之爱", "releaseDate": "2026-12-16"},
                                  {"keyId": 5084, "title": "回到费伦", "releaseDate": "2026-12-15", "moduleVersion": "D&D5E"}]}}
        out = intel.parse_cnmods(json.dumps(payload).encode("utf-8"), {"id": "cnmods", "name": "魔都", "lang": "zh"}, 20)
        self.assertEqual([x["title"] for x in out], ["血之爱", "回到费伦"])
        self.assertEqual(out[0]["author"], "白昼")
        self.assertEqual(out[0]["url"], "https://www.cnmods.net/#/moduleDetail?keyId=5108")
        self.assertIn("coc7th", out[0]["tags"])
        self.assertTrue(out[0]["published_at"].startswith("2026-12-16"))

    def test_dicecho(self):
        html = '''<a href="/zh/scenario/69a58e28aaee5ab2dd481f02"><div><span data-slot="badge" class="x">克苏鲁的呼唤</span>
        <p class="truncate text-sm text-nowrap md:text-base">苍柏山逸闻</p>
        <span class="text-muted-foreground truncate text-xs text-nowrap md:text-sm">ane-</span>
        <div class="text-muted-foreground text-sm">评价过少</div></div></a>'''
        out = intel.parse_dicecho(html.encode("utf-8"), {"id": "dicecho", "name": "Dicecho", "lang": "zh"}, 10)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["title"], "苍柏山逸闻")
        self.assertEqual(out[0]["author"], "ane-")
        self.assertEqual(out[0]["url"], "https://www.dicecho.com/zh/scenario/69a58e28aaee5ab2dd481f02")
        self.assertIn("克苏鲁的呼唤", out[0]["tags"])

    def test_itch(self):
        xml = b"""<rss><channel><item><guid>https://a.itch.io/x</guid><title>My Game [Free] [Role Playing]</title>
        <plainTitle>My Game</plainTitle><link>https://a.itch.io/x</link><price>$0.00</price>
        <description><![CDATA[<p>A dungeon crawler</p>]]></description><pubDate>Sun, 20 Dec 2026 01:29:00 GMT</pubDate></item></channel></rss>"""
        out = intel.parse_itch(xml, {"id": "itch-ttrpg", "name": "itch", "lang": "en"}, 10)
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]["is_free"])
        self.assertEqual(out[0]["title"], "My Game")
        self.assertNotIn("Free", out[0]["tags"])

    def test_boh_and_github(self):
        html = '''<meta property="og:title" content="Rogue Trader Bundle"><meta property="og:url" content="https://bundleofholding.com/presents/RogueTrader">
        <meta property="og:description" content="Rogue Trader tabletop RPG bundle">
        <a href="https://bundleofholding.com/presents/BlackCrusade" title="x">Black Crusade <i></i></a>'''
        out = intel.parse_boh(html.encode("utf-8"), {"id": "boh", "name": "BOH", "lang": "en"}, 10)
        self.assertEqual(len(out), 2)
        self.assertTrue(any("Rogue Trader" in x["title"] for x in out))
        gh = {"items": [{"full_name": "a/b", "html_url": "https://github.com/a/b", "description": "tool",
                         "stargazers_count": 7, "language": "Python", "pushed_at": "2026-12-20T04:40:44Z",
                         "topics": ["trpg"], "owner": {"login": "a"}}]}
        g = intel.parse_github(json.dumps(gh).encode(), {"id": "github-trpg", "name": "GH", "lang": "en"}, 5)
        self.assertEqual(g[0]["title"], "a/b")
        self.assertIn("★7", g[0]["summary"])

    def test_humble(self):
        html = '''<script>{"url":"\\/books\\/dune-rpg-bundle\\",\\"title\\":\\"The Complete Dune RPG\\"} {"url":"/books/yoga-bundle","title":"Yoga Books"}'''
        out = intel.parse_humble(html.encode("utf-8"), {"id": "humble", "name": "Humble", "lang": "en"}, 10)
        self.assertEqual(len(out), 1)
        self.assertIn("Dune RPG", out[0]["title"])

    def test_classifiers(self):
        self.assertEqual(scan.classify_system("跑团资料", "跑团资料/x.epub", "匕首之心（玩家手册-翻译版）.epub"), "匕首之心/Daggerheart")
        self.assertEqual(scan.classify_system("跑团资料", "跑团资料/x.epub", "克苏鲁的呼唤第七版守秘人规则书.epub"), "COC/克苏鲁的呼唤")
        self.assertEqual(scan.classify_system("跑团资料", "跑团资料/x.epub", "DND 5E2024角色卡.epub"), "D&D/龙与地下城")
        self.assertEqual(scan.classify_system("跑团资料", "跑团资料/x.epub", "量子力学.epub"), "其他/未分类")
        self.assertEqual(scan.classify_type("epub", "x", "[中文模组]影之墓穴.epub"), "模组/冒险")
        self.assertEqual(scan.classify_type("pdf", "x", "克苏鲁的呼唤第七版守秘人规则书.pdf"), "规则书/核心")
        self.assertEqual(scan.classify_type("xlsx", "x", "人物卡.xlsx"), "人物卡/表单")
        self.assertEqual(scan.classify_type("mp4", "x", "a.mp4"), "视频")
        self.assertEqual(scan.classify_lang("黑木林信使.epub", ""), "中文")
        self.assertEqual(scan.classify_lang("Mothership Dead planet.epub", ""), "英文")


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="trpg_test_"))
        self.conn = sqlite3.connect(str(self.tmp / "t.db"))
        self.conn.row_factory = sqlite3.Row
        intel.init_db(self.conn)
        self.src = {"id": "s1", "name": "Source One", "category": "中文模组", "lang": "zh"}
        self.now = "2026-12-20T13:00:00+08:00"

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_upsert_query_archive(self):
        items = [
            {"uid": intel.uid_for("u", "https://e.com/1"), "title": "模组甲", "url": "https://e.com/1",
             "summary": "克苏鲁短模组", "author": "作者A", "published_at": "2026-12-19T10:00:00+08:00",
             "tags": ["coc7th", "中文模组"], "lang": "zh", "is_free": 1, "extra": {"k": 1}},
            {"uid": intel.uid_for("u", "https://e.com/2"), "title": "免费规则", "url": "https://e.com/2",
             "summary": "5e", "tags": ["免费"], "is_free": 1},
        ]
        new, upd = intel.upsert_items(self.conn, self.src, items, self.now, "2026-12-20")
        self.assertEqual((new, upd), (2, 0))
        new2, upd2 = intel.upsert_items(self.conn, self.src, items[:1], "2026-12-20T14:00:00+08:00", "2026-12-20")
        self.assertEqual((new2, upd2), (0, 1))
        res = intel.query_intel(self.conn, q="克苏鲁")
        self.assertEqual(res["schema"], "trpg-hub.intel.v1")
        self.assertEqual(res["counts"]["filtered"], 1)
        self.assertEqual(res["items"][0]["title"], "模组甲")
        self.assertEqual(intel.query_intel(self.conn, source="s1", free=True)["counts"]["filtered"], 2)
        self.assertEqual(intel.query_intel(self.conn, tag="coc7th")["counts"]["filtered"], 1)
        self.assertEqual(intel.query_intel(self.conn, date="2026-12-19")["counts"]["filtered"], 1)
        self.assertEqual(intel.query_intel(self.conn, q="不存在xyz")["counts"]["filtered"], 0)
        # 归档
        settings = {"intel_archive_dir": str(self.tmp / "archive")}
        a = intel.write_archive(self.conn, settings, today="2026-12-20", now_iso=self.now)
        self.assertEqual(a["items"], 2)
        for fn in ("items.json", "digest.md", "meta.json"):
            self.assertTrue((Path(a["dir"]) / fn).exists(), fn)
        self.assertTrue((self.tmp / "archive" / "latest.json").exists())
        idx = json.loads((self.tmp / "archive" / "index.json").read_text(encoding="utf-8"))
        self.assertIn("2026-12-20", idx["dates"])
        arc = json.loads((Path(a["dir"]) / "items.json").read_text(encoding="utf-8"))
        self.assertEqual(arc["schema"], "trpg-hub.intel.v1")
        self.assertEqual(len(arc["items"]), 2)

    def test_due(self):
        intel.sync_source_rows(self.conn, {"sources": [{"id": "s1", "name": "S1", "enabled": True, "kind": "rss", "refresh_minutes": 60}]}, {})
        self.assertTrue(intel.source_due(self.conn, {"id": "s1", "refresh_minutes": 60}))
        self.conn.execute("UPDATE sources_status SET last_success=? WHERE id='s1'", (intel.iso_now(),))
        self.conn.commit()
        self.assertFalse(intel.source_due(self.conn, {"id": "s1", "refresh_minutes": 60}))


class HttpTests(unittest.TestCase):
    proc = None

    @classmethod
    def setUpClass(cls):
        env = dict(os.environ)
        env["TRPG_HUB_NO_FETCH"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        cls.proc = subprocess.Popen([sys.executable, "-X", "utf8", str(ROOT / "server" / "app.py"),
                                     "--port", str(TEST_PORT), "--no-scheduler"],
                                    cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                with socket.create_connection(("127.0.0.1", TEST_PORT), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("test server not listening")

    @classmethod
    def tearDownClass(cls):
        if cls.proc:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except Exception:
                cls.proc.kill()

    def test_01_health(self):
        st, d = jget("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(d["ok"])
        self.assertEqual(d["service"], "trpg-hub")
        self.assertEqual(d["version"], "1.0.0")
        self.assertEqual(d["port"], TEST_PORT)
        self.assertGreaterEqual(d["local"]["items"], 2000)
        self.assertGreaterEqual(d["local"]["entries"], 20)
        self.assertEqual(d["local"]["lantern_units"], 44)
        self.assertEqual(d["local"]["notes"], 22)
        self.assertFalse(d["fetch_enabled"])

    def test_02_stats(self):
        st, d = jget("/api/stats")
        self.assertEqual(st, 200)
        self.assertIn("COC/克苏鲁的呼唤", d["local"]["by_system"])
        self.assertGreater(d["intel"]["total"], 300)
        self.assertGreaterEqual(d["intel"]["sources_enabled"], 15)
        self.assertGreaterEqual(d["intel"]["sources_ok"], 12)

    def test_03_local_query(self):
        st, d = jget("/api/local?" + urllib.parse.urlencode({"q": "克苏鲁", "limit": 5}))
        self.assertEqual(st, 200)
        self.assertGreater(d["total"], 0)
        self.assertLessEqual(len(d["items"]), 5)
        st, d2 = jget("/api/local?" + urllib.parse.urlencode({"system": "匕首之心/Daggerheart", "limit": 10}))
        self.assertTrue(all(x["system"] == "匕首之心/Daggerheart" for x in d2["items"]))
        st, d3 = jget("/api/local?" + urllib.parse.urlencode({"sort": "size", "limit": 3}))
        sizes = [x["size"] for x in d3["items"]]
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        st, d4 = jget("/api/local?q=" + urllib.parse.quote("绝对不存在xyz123"))
        self.assertEqual(d4["total"], 0)
        # 分页不重叠
        st, a = jget("/api/local?limit=5&offset=0&sort=title")
        st, b = jget("/api/local?limit=5&offset=5&sort=title")
        self.assertNotEqual([x["id"] for x in a["items"]], [x["id"] for x in b["items"]])

    def test_04_entries_links(self):
        st, d = jget("/api/entries")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(d["entries"]), 20)
        self.assertTrue(any(e["rel"] == "开团包01/开团目录.html" for e in d["entries"]))
        self.assertTrue(d["lantern"]["ok"])
        self.assertEqual(d["lantern"]["count"], 44)
        self.assertEqual(len(d["notes"]), 22)
        self.assertGreaterEqual(len(d["tools"]), 5)
        st, l = jget("/api/links")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(l["count"], 40)
        self.assertGreaterEqual(len(l["categories"]), 6)
        self.assertGreaterEqual(l["ok_count"], 35)
        self.assertTrue(all("checked_at" in x for x in l["links"]))

    def test_05_intel_api(self):
        st, d = jget("/api/intel?limit=5")
        self.assertEqual(st, 200)
        self.assertTrue(d["ok"])
        self.assertEqual(d["schema"], "trpg-hub.intel.v1")
        self.assertEqual(len(d["items"]), 5)
        req = {"uid", "source", "source_name", "category", "title", "url", "summary", "author",
               "published_at", "first_seen", "archived_date", "tags", "lang", "price", "is_free", "extra"}
        self.assertTrue(req.issubset(set(d["items"][0].keys())))
        st, c = jget("/api/intel?source=cnmods&limit=50")
        self.assertTrue(all(x["source"] == "cnmods" for x in c["items"]))
        self.assertEqual(c["counts"]["filtered"], c["counts"]["by_source"]["cnmods"])
        st, f = jget("/api/intel?free=1&limit=100")
        self.assertTrue(all(x["is_free"] for x in f["items"]))
        st, q = jget("/api/intel?q=" + urllib.parse.quote("模组") + "&limit=10")
        self.assertGreater(q["counts"]["filtered"], 0)
        st, p1 = jget("/api/intel?limit=3&offset=0&order=first_seen")
        st, p2 = jget("/api/intel?limit=3&offset=3&order=first_seen")
        self.assertEqual(len({x["uid"] for x in p1["items"]} & {x["uid"] for x in p2["items"]}), 0)
        st, big = jget("/api/intel?limit=9999")
        self.assertEqual(big["query"]["limit"], 500)

    def test_06_intel_sources_archive(self):
        st, d = jget("/api/intel/sources")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(d["summary"]["enabled"], 15)
        self.assertTrue(any(s["id"] == "kickstarter" and s["enabled"] == 0 and s["blocked"] for s in d["sources"]))
        enabled = [s for s in d["sources"] if s["enabled"]]
        self.assertTrue(all(s["kind"] != "none" for s in enabled))
        st, a = jget("/api/intel/archive")
        self.assertEqual(st, 200)
        self.assertTrue(a["exists"])
        self.assertGreaterEqual(len(a["dates"]), 1)
        self.assertIn("trpg-intel-archive", a["archive_dir"])

    def test_07_static(self):
        for p, marker in [("/", "跑团资料"), ("/intel.html", "外部"), ("/links.html", "资源导航"), ("/sources.html", "API")]:
            st, hd, raw = http(p)
            self.assertEqual(st, 200, p)
            self.assertIn("text/html", hd.get("Content-Type", ""))
            self.assertIn(marker, raw.decode("utf-8", "replace"))
        for p in ["/styles.css", "/common.js", "/app.js", "/intel.js", "/links.js", "/sources.js", "/favicon.svg"]:
            st, hd, raw = http(p)
            self.assertEqual(st, 200, p)
            self.assertGreater(len(raw), 100)

    def test_08_files_route(self):
        p = "/files/trpg1214/" + urllib.parse.quote("开团包01/开团目录.html")
        st, hd, raw = http(p)
        self.assertEqual(st, 200)
        self.assertIn("text/html", hd.get("Content-Type", ""))
        self.assertIn("开团包 01", raw.decode("utf-8", "replace"))
        # 禁止 work / 备份 / 穿越 / 隐藏文件 / 未知根
        for bad in ["/files/trpg1214/work/DW01/ui5.html",
                    "/files/trpg1214/" + urllib.parse.quote("备份-匕首之心01/从这里开始.html"),
                    "/files/trpg1214/..%2f..%2fWindows%2fwin.ini",
                    "/files/ebook/%2e%2e/%2e%2e/Windows/win.ini",
                    "/files/ebook/.env", "/files/nope/x.html",
                    "/files/trpg1214/" + urllib.parse.quote("开团包01/../../work/x")]:
            st, _, _ = http(bad)
            self.assertIn(st, (400, 403, 404), bad)

    def test_09_post_refresh_disabled_and_404(self):
        st, d = jget("/api/refresh", "POST", b"{}", {"Content-Type": "application/json"})
        self.assertEqual(st, 503)
        self.assertEqual(d.get("error"), "fetch_disabled")
        st, d = jget("/api/does-not-exist")
        self.assertEqual(st, 404)
        self.assertFalse(d.get("ok"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
