# -*- coding: utf-8 -*-
"""抓取样例到 _probe/samples 供解析器开发；同时测第二批候选源。"""
from __future__ import annotations
import json, re, sys, time, urllib.request, urllib.error
from pathlib import Path

BASE = Path(r"<WORKSPACE>\brain\surveys\20261220-trpg-hub\_probe")
S = BASE / "samples"; S.mkdir(parents=True, exist_ok=True)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/<IP> Safari/537.36 TrpgHub/1.0"
PROXY = "http://127.0.0.1:7897"

def get(url, proxy=False, timeout=20):
    h = urllib.request.ProxyHandler({"http": PROXY, "https": PROXY} if proxy else {})
    op = urllib.request.build_opener(h)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
    try:
        with op.open(req, timeout=timeout) as r:
            return r.status, r.headers.get("Content-Type",""), r.read(600000)
    except urllib.error.HTTPError as e:
        try: b = e.read(100000)
        except Exception: b = b""
        return e.code, (e.headers.get("Content-Type","") if e.headers else ""), b
    except Exception as e:
        return 0, repr(e)[:120], b""

SAMPLES = [
    ("cnmods.html", "https://www.cnmods.net/", False),
    ("dicecho.html", "https://www.dicecho.com/zh", False),
    ("dicecho_scenario.html", "https://www.dicecho.com/zh/scenario", False),
    ("dtrpg_newest.xml", "https://www.drivethrurpg.com/rss.php", False),
    ("enworld.xml", "https://www.enworld.org/forums/-/index.rss", False),
    ("itch_physical.xml", "https://itch.io/games/physical-games/newest.xml", True),
    ("itch_tabletop.xml", "https://itch.io/games/tag-tabletop/newest.xml", True),
    ("humble_books.html", "https://www.humblebundle.com/books", False),
    ("boh.html", "https://bundleofholding.com/", False),
    ("github_search.json", "https://api.github.com/search/repositories?q=topic:trpg+OR+topic:tabletop-rpg+OR+topic:ttrpg&sort=updated&order=desc&per_page=20", False),
]
for name, url, px in SAMPLES:
    st, ct, body = get(url, px)
    (S / name).write_bytes(body)
    print(f"{name:24s} status={st} ct={ct[:35]:35s} len={len(body)}")

MORE = [
    ("dmsguild-rss", "https://www.dmsguild.com/rss.php"),
    ("storytellers-rss", "https://www.storytellersvault.com/rss.php"),
    ("ks-rss-a", "https://www.kickstarter.com/discover/categories/tabletop%20games?format=rss"),
    ("ks-rss-b", "https://www.kickstarter.com/projects/category/tabletop-games?format=rss"),
    ("ks-rss-c", "https://www.kickstarter.com/discover/advanced?category_id=13&sort=newest&format=rss&seed=1"),
    ("boh-rss-a", "https://bundleofholding.com/rss/new"),
    ("boh-rss-b", "https://bundleofholding.com/feed"),
    ("itch-tag-ttrpg", "https://itch.io/games/tag-ttrpg/newest.xml"),
    ("itch-tag-tabletop-rpg", "https://itch.io/games/tag-tabletop-rpg/newest.xml"),
    ("itch-tag-osr", "https://itch.io/games/tag-osr/newest.xml"),
    ("geeknative", "https://www.geeknative.com/feed/"),
    ("rascal", "https://rascal.news/feed/"),
    ("dicebreaker", "https://www.dicebreaker.com/feed"),
    ("icv2", "https://icv2.com/rss"),
    ("polygon", "https://www.polygon.com/rss/tabletop/index.xml"),
    ("drivethru-publisher", "https://www.drivethrurpg.com/rss.php?filter=0"),
    ("dtrpg-rss-alt", "https://www.drivethrurpg.com/rss.php?src=latest"),
    ("kickstarter-discover", "https://www.kickstarter.com/discover/categories/tabletop%20games"),
    ("humble-books-json", "https://www.humblebundle.com/store/api/search?sort=bestsell&request=1&page_size=10&search=trpg"),
]
res = []
for name, url in MORE:
    d = get(url, False, 15)
    p = None
    if d[0] in (0, 403, 429, 503):
        p = get(url, True, 15)
    best = d if 200 <= d[0] < 400 else (p or (0, "", b""))
    feed = bool(re.search(rb"<(rss|feed)\b", best[2][:3000], re.I))
    m = re.search(rb"<title[^>]*>(.*?)</title>", best[2], re.I | re.S)
    title = m.group(1).decode("utf-8", "replace")[:60] if m else ""
    res.append({"name": name, "url": url, "d_status": d[0], "p_status": p[0] if p else None, "feed": feed, "title": title, "ct": best[1][:40], "len": len(best[2])})
    print(f"{name:24s} D={d[0]} P={p[0] if p else '-'} feed={feed} {best[1][:25]:25s} {title[:45]}")
(BASE / "probe2.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
