# -*- coding: utf-8 -*-
"""探测 TRPG 外部情报/导航候选源的可达性（直连 + 代理各一次）。结果写 docs/probe_sources.json。"""
from __future__ import annotations
import json, re, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "docs" / "probe_sources.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/<IP> Safari/537.36 TrpgHub/1.0"

URLS = [
    # 中文模组站
    ("cnmods", "https://www.cnmods.net/"),
    ("dicecho", "https://www.dicecho.com/zh"),
    ("dicecho-scenario", "https://www.dicecho.com/zh/scenario"),
    ("dicecho-en", "https://www.dicecho.com/en"),
    ("trow", "http://www.goddessfantasy.net/bbs/"),
    ("pure-egg", "https://www.pureegg.com/"),
    # 国际商店/平台
    ("drivethrurpg-home", "https://www.drivethrurpg.com/en"),
    ("drivethrurpg-rss", "https://www.drivethrurpg.com/en/rss"),
    ("drivethrurpg-rss2", "https://www.drivethrurpg.com/rss.php"),
    ("dmsguild", "https://www.dmsguild.com/en"),
    ("kickstarter-rss", "https://www.kickstarter.com/discover/advanced?category_id=13&format=rss"),
    ("kickstarter-rss2", "https://www.kickstarter.com/discover/advanced?category_id=13&sort=newest&format=rss"),
    ("humble-books", "https://www.humblebundle.com/books"),
    ("humble-rss", "https://www.humblebundle.com/rss/books"),
    ("humble-blog-rss", "https://www.humblebundle.com/blog/rss"),
    ("itch-physical", "https://itch.io/games/physical-games/newest"),
    ("itch-physical-xml", "https://itch.io/games/physical-games/newest.xml"),
    ("itch-tabletop", "https://itch.io/games/tag-tabletop/newest"),
    ("itch-tabletop-xml", "https://itch.io/games/tag-tabletop/newest.xml"),
    ("itch-rss", "https://itch.io/games/physical-games.rss"),
    ("bundleofholding-rss", "https://bundleofholding.com/rss"),
    ("bundleofholding", "https://bundleofholding.com/"),
    # 新闻/社区
    ("enworld-rss", "https://www.enworld.org/forums/-/index.rss"),
    ("rpgnet", "https://www.rpg.net/"),
    ("rpggeek-rss", "https://rpggeek.com/rss"),
    ("reddit-rpg-rss", "https://www.reddit.com/r/rpg/new/.rss"),
    ("reddit-coc-rss", "https://www.reddit.com/r/callofcthulhu/new/.rss"),
    ("github-tabletop-atom", "https://github.com/topics/tabletop-rpg.atom"),
    ("github-trpg-atom", "https://github.com/topics/trpg.atom"),
    ("github-tabletop-search", "https://api.github.com/search/repositories?q=trpg+tool&sort=updated&per_page=5"),
    # 工具/规则开放资源（导航）
    ("open5e", "https://open5e.com/"),
    ("5esrd", "https://5esrd.com/"),
    ("d20srd", "https://www.d20srd.org/"),
    ("foundryvtt", "https://foundryvtt.com/"),
    ("owlbear", "https://www.owlbear.rodeo/"),
    ("roll20", "https://roll20.net/"),
    ("daggerheart-srd", "https://www.daggerheart.com/"),
    ("paizo", "https://paizo.com/"),
    ("storytellersvault", "https://www.storytellersvault.com/"),
]


def fetch(url: str, proxy: str | None, timeout: float = 15.0) -> dict:
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml,application/rss+xml,application/json,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })
    t0 = time.time()
    try:
        with opener.open(req, timeout=timeout) as r:
            raw = r.read(400000)
            status = r.status
            ct = r.headers.get("Content-Type", "")
            final = r.geturl()
    except urllib.error.HTTPError as e:
        raw = b""
        try:
            raw = e.read(120000)
        except Exception:
            pass
        status = e.code
        ct = (e.headers.get("Content-Type", "") if e.headers else "")
        final = url
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "status": 0, "error": f"{type(e).__name__}: {str(e)[:140]}", "ms": int((time.time() - t0) * 1000)}
    ms = int((time.time() - t0) * 1000)
    text = raw.decode("utf-8", "replace")
    m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    title = re.sub(r"\s+", " ", m.group(1)).strip()[:120] if m else ""
    is_feed = bool(re.search(r"<(rss|feed)\b", text[:4000], re.I))
    return {"ok": 200 <= status < 400, "status": status, "ct": ct[:60], "len": len(raw), "final": final,
            "title": title, "feed": is_feed, "ms": ms}


def main():
    proxy = "http://127.0.0.1:7897"
    def work(item):
        name, url = item
        d = fetch(url, None)
        p = fetch(url, proxy) if not d.get("ok") or d.get("status") in (0, 403, 429, 503) else None
        return {"name": name, "url": url, "direct": d, "proxy": p}
    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(work, URLS))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in results:
        d = r["direct"]
        p = r["proxy"]
        best = d if d.get("ok") else (p or {})
        print(f"{r['name']:26s} D={d.get('status')} P={(p or {}).get('status')} feed={best.get('feed')} {best.get('ct','')[:30]} {best.get('title','')[:50]}")


if __name__ == "__main__":
    main()
