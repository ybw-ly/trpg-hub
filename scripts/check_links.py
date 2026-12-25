# -*- coding: utf-8 -*-
"""探测 config/links.json 的外部资源可达性并回写状态字段（直连优先，失败回退代理）。"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINKS = ROOT / "config" / "links.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/<IP> Safari/537.36 TrpgHub/1.0"
PROXY = "http://127.0.0.1:7897"


def probe(url: str, timeout: float = 15.0) -> dict:
    attempts = [(None, "direct"), (PROXY, "proxy")]
    last = {"ok": False, "status": 0, "via": "", "error": ""}
    for px, via in attempts:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": px, "https": px} if px else {}))
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                                                   "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8", "Range": "bytes=0-65535"})
        try:
            with opener.open(req, timeout=timeout) as r:
                r.read(2048)
                st = int(getattr(r, "status", 200) or 200)
                if 200 <= st < 400:
                    return {"ok": True, "status": st, "via": via, "error": ""}
                last = {"ok": False, "status": st, "via": via, "error": f"HTTP {st}"}
        except urllib.error.HTTPError as e:
            last = {"ok": False, "status": int(e.code), "via": via, "error": f"HTTP {e.code}"}
            try:
                e.read(512)
            except Exception:
                pass
        except Exception as e:  # noqa: BLE001
            last = {"ok": False, "status": 0, "via": via, "error": f"{type(e).__name__}: {str(e)[:100]}"}
    return last


def main() -> int:
    data = json.loads(LINKS.read_text(encoding="utf-8"))
    links = data.get("links") or []
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(lambda l: probe(l["url"]), links))
    ok = 0
    for l, r in zip(links, results):
        l["checked_at"] = stamp
        l["status_code"] = r["status"]
        l["ok"] = bool(r["ok"])
        l["via"] = r["via"]
        l["probe_error"] = r["error"] if not r["ok"] else ""
        if r["ok"]:
            ok += 1
        print(f"{'OK ' if r['ok'] else 'ERR'} {r['status']:>4} {r['via']:6s} {l['name'][:34]:34s} {l['url']}")
    LINKS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"links={len(links)} ok={ok} failed={len(links) - ok} at {stamp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
