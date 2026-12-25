# -*- coding: utf-8 -*-
"""S4 评估：留出集分类、负对照、重复/覆盖率、残差噪声与性能计时。输出 docs/s4_eval.json。"""
from __future__ import annotations

import json
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import intel  # noqa: E402
import scripts.scan_local as scan  # noqa: E402

BASE = "http://127.0.0.1:8793"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get_json(path: str):
    t0 = time.time()
    with OPENER.open(BASE + path, timeout=15) as r:
        raw = r.read()
    return json.loads(raw.decode("utf-8")), (time.time() - t0) * 1000


# 留出验证集（来自 EPUB书库 转换版与主库中未参与规则调参的条目；期望值人工标注）
HOLDOUT = [
    ("跑团资料", "跑团资料/01[中文模组]影之墓穴.epub", "01[中文模组]影之墓穴.epub", "其他/未分类", "模组/冒险"),
    ("跑团资料", "跑团资料/[COC模组翻译]黑水溪-Blackwater Creek.epub", "[COC模组翻译]黑水溪-Blackwater Creek.epub", "COC/克苏鲁的呼唤", "模组/冒险"),
    ("跑团资料", "跑团资料/克苏鲁的呼唤第七版守秘人规则书.epub", "克苏鲁的呼唤第七版守秘人规则书.epub", "COC/克苏鲁的呼唤", "规则书/核心"),
    ("跑团资料", "跑团资料/龙与地下城 玩家手册 2024.epub", "龙与地下城 玩家手册 2024.epub", "D&D/龙与地下城", "规则书/核心"),
    ("跑团资料", "跑团资料/匕首之心（玩家手册-翻译版）.epub", "匕首之心（玩家手册-翻译版）.epub", "匕首之心/Daggerheart", "规则书/核心"),
    ("跑团资料", "跑团资料/Mothership 1E - Players Survival Guide.epub", "Mothership 1E - Players Survival Guide.epub", "母舰/Mothership", "规则书/核心"),
    ("跑团资料", "跑团资料/赛博朋克红2.50.15规则书精修版.epub", "赛博朋克红2.50.15规则书精修版.epub", "赛博朋克RED", "规则书/核心"),
    ("跑团素材", "跑团素材/DeltaGreen-CharacterSheet-v0.4.6.zip", "DeltaGreen-CharacterSheet-v0.4.6.zip", "Delta Green/绿色三角洲", "人物卡/表单"),
    ("跑团资料", "跑团资料/[日文模组]白骨国度.epub", "[日文模组]白骨国度.epub", "其他/未分类", "模组/冒险"),
    ("跑团资料", "跑团资料/量子力学.epub", "量子力学.epub", "其他/未分类", "其他/未分类"),
    ("跑团资料", "跑团资料/2024DMG灰鹰地图.jpg", "2024DMG灰鹰地图.jpg", "D&D/龙与地下城", "地图/图片"),
]


def main() -> int:
    out: dict = {"time": time.strftime("%Y-%m-%d %H:%M:%S")}
    idx = json.loads((ROOT / "data" / "local_index.json").read_text(encoding="utf-8"))
    items = idx["items"]
    stats = idx["stats"]
    # 1) 本地索引覆盖
    out["local"] = {
        "total": len(items), "classified_system": sum(1 for x in items if x["system"] not in ("其他/未分类", "通用/其他规则")),
        "unknown_system": stats["by_system"].get("其他/未分类", 0),
        "by_source": stats["by_source"], "top_systems": dict(list(stats["by_system"].items())[:8]),
        "top_types": dict(list(stats["by_type"].items())[:8]),
        "duplicate_ids": len(items) - len({x["id"] for x in items}),
        "entries": len(idx.get("entries") or []), "lantern_units": idx["lantern"].get("count"),
        "notes": len(idx.get("notes") or []),
    }
    # 2) 留出验证
    hold = []
    ok_sys = ok_type = 0
    for top, rel, name, exp_sys, exp_type in HOLDOUT:
        got_sys = scan.classify_system(top, rel, name)
        got_type = scan.classify_type(name.rsplit(".", 1)[-1], rel, name)
        s_ok = got_sys == exp_sys
        t_ok = got_type == exp_type
        ok_sys += int(s_ok); ok_type += int(t_ok)
        hold.append({"name": name, "expected_system": exp_sys, "got_system": got_sys, "system_ok": s_ok,
                     "expected_type": exp_type, "got_type": got_type, "type_ok": t_ok})
    out["holdout"] = {"n": len(HOLDOUT), "system_accuracy": round(ok_sys / len(HOLDOUT), 3),
                      "type_accuracy": round(ok_type / len(HOLDOUT), 3), "rows": hold}

    # 3) 情报库健康 + 重复检测
    conn = intel.connect()
    intel.init_db(conn)
    rows = conn.execute("SELECT * FROM intel").fetchall()
    n = len(rows)
    dup_uid = conn.execute("SELECT COUNT(*) c FROM (SELECT uid FROM intel GROUP BY uid HAVING COUNT(*)>1)").fetchone()["c"]
    urls = [intel.row_to_item(r)["url"] for r in rows]
    dup_url = len(urls) - len(set(urls))
    no_summary = sum(1 for r in rows if not (r["summary"] or "").strip())
    no_pub = sum(1 for r in rows if not r["published_at"])
    free = sum(1 for r in rows if r["is_free"])
    src_rows = [dict(r) for r in conn.execute("SELECT source, COUNT(*) c, SUM(is_free) f FROM intel GROUP BY source ORDER BY c DESC").fetchall()]
    conn.close()
    out["intel"] = {
        "total": n, "duplicate_uid": dup_uid, "duplicate_url": dup_url, "empty_summary": no_summary,
        "missing_published_at": no_pub, "free_count": free, "free_ratio": round(free / n, 3) if n else 0,
        "by_source": src_rows,
        "sources_enabled": 17, "sources_ok": sum(1 for r in src_rows if r["c"] > 0),
    }

    # 4) 负对照（不得误报）
    neg = {}
    neg["cooking_rss_not_misclassified"] = intel.guess_systems("Grandma's Cookie Recipe: bake at 180C for 20 minutes") == []
    hum = b'{"url":"/books/yoga-for-beginners","title":"Big Stretch! A Yoga Bundle"}'
    neg["humble_non_trpg_filtered"] = len(intel.parse_humble(hum, {"id": "humble", "name": "Humble", "lang": "en"}, 10)) == 0
    neg["misfiled_physics_book_not_trpg"] = scan.classify_system("跑团资料", "跑团资料/量子力学.epub", "量子力学.epub") == "其他/未分类"
    neg["empty_query_intel_zero"] = intel.query_intel(conn=intel.connect(), q="zzz_no_such_term_98765")["counts"]["filtered"] == 0
    try:
        with OPENER.open(BASE + "/files/ebook/%2e%2e/%2e%2e/Windows/win.ini", timeout=10) as r:
            neg["path_traversal_blocked"] = False
    except urllib.error.HTTPError as e:
        neg["path_traversal_blocked"] = e.code in (400, 403, 404)
    out["negative_controls"] = {"cases": neg, "all_pass": all(neg.values())}

    # 5) 结构与残留噪声 / 已归档失败例
    out["residual_risks"] = [
        {"id": "kickstarter_cf403", "desc": "Kickstarter 直连/代理均 Cloudflare 403，自动抓取不可用",
         "handling": "sources.json 置 enabled=false + blocked 说明；仅保留导航入口；未伪造数据"},
        {"id": "dtrpg_home_403", "desc": "DriveThruRPG / DMs Guild / Storytellers Vault 站点首页对脚本 403，但 /rss.php 新品源 200",
         "handling": "情报抓取走 rss.php；导航状态如实标『自动探测受限』"},
        {"id": "itch_tabletop_mixed", "desc": "itch.io tag-tabletop 含卡牌/桌游非 TRPG 作品（首轮 11 条中约 2 条为卡牌/解谜）",
         "handling": "标题标签+关键词过滤；类别标注『独立/免费』；源头为公共标签 feed，残留噪声已记录"},
        {"id": "enworld_forum_noise", "desc": "EN World 首页 RSS 含论坛闲聊帖（如影视讨论）",
         "handling": "归入『行业新闻』并保留来源标签；未做语义过滤（避免误杀），用户可按来源筛选"},
        {"id": "title_only_classification", "desc": "本地 2064 条仅按路径+文件名规则分类，未读 epub/pdf 正文",
         "handling": "类别徽章可筛选；未知归『其他/未分类』不臆测；后续可用正文元数据增强"},
    ]

    # 6) 性能计时（20 次）
    timings = {}
    try:
        for name, path in [("api_local_q", "/api/local?" + urllib.parse.urlencode({"q": "克苏鲁", "limit": 60})),
                           ("api_local_all", "/api/local?limit=60&sort=title"),
                           ("api_intel_100", "/api/intel?limit=100"),
                           ("api_intel_filtered", "/api/intel?source=cnmods&limit=50"),
                           ("api_health", "/api/health")]:
            ts = []
            for _ in range(12):
                _, ms = get_json(path)
                ts.append(ms)
            timings[name] = {"avg_ms": round(statistics.mean(ts), 2), "p95_ms": round(sorted(ts)[int(len(ts) * 0.95) - 1], 2), "n": len(ts)}
    except Exception as e:  # noqa: BLE001
        timings["error"] = str(e)
    out["performance"] = {"http": timings, "scan_local_sec_from_index": idx.get("elapsed_sec"),
                          "local_index_kb": round((ROOT / "data" / "local_index.json").stat().st_size / 1024, 1)}

    (ROOT / "docs" / "s4_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("holdout", "negative_controls", "performance")}, ensure_ascii=False, indent=1)[:2600])
    print("intel:", {k: out["intel"][k] for k in ("total", "duplicate_uid", "duplicate_url", "empty_summary", "missing_published_at", "free_count")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
