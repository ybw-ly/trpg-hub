# -*- coding: utf-8 -*-
"""扫描本机跑团资料资产，生成 data/local_index.json（只读扫描，不改原文件）。

用法：C:\\py\\python.exe -I -X utf8 scripts\\scan_local.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import intel as intel_mod  # noqa: E402


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def url_for(root_id: str, rel: str) -> str:
    segs = [s for s in rel.replace("\\", "/").split("/") if s]
    return f"/files/{root_id}/" + "/".join(urllib.parse.quote(s, safe="") for s in segs)


# ---------------------------------------------------------------- 分类器
TOP_SYSTEM = {
    "Dark Sun（浩劫残阳）": "D&D/龙与地下城", "Eberron": "D&D/龙与地下城", "Greyhawk（灰鹰）": "D&D/龙与地下城",
    "Spelljammer（魔法船）": "D&D/龙与地下城", "龙与地下城（Dungeons & Dragons）": "D&D/龙与地下城",
    "龙与地下城": "D&D/龙与地下城", "Legend of the Five Rings（五轮传奇）": "五轮传奇/L5R",
    "Magic the Gathering（万智牌）": "万智牌", "Pathfinder Tales": "Pathfinder/开拓者",
    "World of Darkness（黑暗世界）": "World of Darkness/黑暗世界", "光环（Halo）": "光环/Halo",
    "星球大战（Star Wars Legends）": "星球大战/Star Wars", "Delta Green（绿色三角洲）": "Delta Green/绿色三角洲",
    "绿色三角洲": "Delta Green/绿色三角洲", "克苏鲁的呼唤（COC）": "COC/克苏鲁的呼唤",
    "COC模组": "COC/克苏鲁的呼唤", "母舰TRPG": "母舰/Mothership", "母舰": "母舰/Mothership",
    "匕首之心": "匕首之心/Daggerheart", "三界宙TRPG": "三界宙/Cosmere", "Endless Quest（无尽任务）": "其他/未分类",
    "希尔凡跑团": "希尔凡跑团", "万剑伐天": "其他/未分类", "Fatherfog": "其他/未分类", "MGR": "其他/未分类",
}

SYSTEM_RULES = [
    ("匕首之心/Daggerheart", r"匕首之心|daggerheart|黑木林信使|雾谷借声|西塔的最后一班|月河的逆流客|秽野之息|DH车卡"),
    ("母舰/Mothership", r"mothership|母舰|死寂行星|宇普西龙|一磅肉|焦灼先知|排水渠|神怒|绞肉机|孙悟空|箭在弦上|无法入眠|骸骨宇航员"),
    ("Delta Green/绿色三角洲", r"delta[\s_-]*green|绿色三角洲|外勤特工手册|Delta测试"),
    ("赛博朋克RED", r"赛博朋克|cyberpunk|夜之城|鲨鱼包|赤红传说|CPR\b|cyberpunkred|RED官方|RED黑市|2077"),
    ("World of Darkness/黑暗世界", r"world of darkness|黑暗世界|vampire|werewolf|mage the|wraith|changeling|吸血鬼|狼人|法师"),
    ("三界宙/Cosmere", r"三界宙|cosmere|迷雾之子|mistborn|飓光志|stormlight|metalborn"),
    ("COC/克苏鲁的呼唤", r"克苏鲁|\bcoc\b|cthulhu|奈亚拉托提普|守秘人|调查员|insane|卡森德拉|疯狂山脉|黑水溪|阿卡姆|印斯茅斯|敦威治|克苏鲁迷踪|绿色三角洲"),
    ("D&D/龙与地下城", r"\bdnd\b|\bd&d\b|龙与地下城|\b5e\b|\b3r\b|\b3e\b|\b5r\b|城主手册|玩家手册|费伦|被遗忘的国度|龙枪|剑湾|灰鹰|eberron|艾伯伦|spelljammer|魔法船|ravenloft|鸦阁|dragonlance|龙后之影|施特拉德|龙金|冰风谷|d20|5\.5e|5e2024|怪物图鉴|塔莎|Tasha|Xanathar|浩劫残阳|夺心魔|巫光|破碎方尖碑|龙后的宝山|逃离深渊|凡达林|失落矿坑|施特拉德"),
    ("Pathfinder/开拓者", r"pathfinder|开拓者|starfinder"),
    ("五轮传奇/L5R", r"five rings|五轮传奇|\bl5r\b"),
    ("万智牌", r"magic the gathering|万智牌"),
    ("星球大战/Star Wars", r"star wars|星球大战"),
    ("光环/Halo", r"\bhalo\b|光环"),
    ("通用/其他规则", r"gurps|fate\b|狂野世界|savage worlds|无限恐怖|忍神|魔导书|剑世界|insane|inSANe|后室|潜渊症"),
]

EXT_VIDEO = {"mp4", "mkv", "avi", "mov", "webm", "flv", "wmv", "m4v"}
EXT_AUDIO = {"mp3", "m4a", "wav", "flac", "ogg", "aac", "wma"}
EXT_IMAGE = {"png", "jpg", "jpeg", "bmp", "avif", "webp", "gif", "svg", "tif", "tiff", "psd"}

TYPE_RULES = [
    ("人物卡/表单", r"人物卡|角色卡|空白卡|卡表|人物表|sheet|车卡|自动卡|黑市|价格表|购物|物品|武器|防具|装备|速查|帷幕|空白|人物卡|token|表单|卡\b|道具|点数|模组选择|速查表"),
    ("地图/图片", r"地图|地图集|\bmap\b|立绘|预览|画面|封面|战斗图|场景|token|头像|战术图|区域图|插图|立绘"),
    ("规则书/核心", r"规则|rulebook|核心|core\b|玩家手册|守秘人|城主手册|三宝书|handbook|指南|easy mode|速读|精修|整合|战役框架|游玩指南|player|keeper|manual|规则集|扩展|errata|勘误|入门|dmg|phb|mm\b|三宝|宝典|全书|教程|规则书"),
    ("模组/冒险", r"模组|module|冒险|adventure|scenario|剧本|小剧本|短模组|试阅|遭遇|任务|战役|序章|one.?shot|chronicle|长战役|冒险集|冒险模组|剧本集|战役书"),
    ("设定集/世界观", r"设定集|campaign setting|编年史|背景|世界观|设定|国度|lore|atlas|地理|年鉴|图鉴|百科"),
    ("合集/归档", r"合集|合辑|大全|全集|套装|全收集|collection|anthology|omnibus|bowl|精选|资料集|资源包"),
    ("素材/工具", r"素材|生成器|随机|template|模板|builder|工具|日历|screen|卡|字体|bgm|music|音乐|音效|软件|程序"),
]
RE_CJK = re.compile(r"[\u4e00-\u9fff]")
RE_KANA = re.compile(r"[\u3040-\u30ff]")


def classify_system(top: str, rel: str, name: str) -> str:
    if top in TOP_SYSTEM:
        return TOP_SYSTEM[top]
    hay = f"{rel} {name}"
    for sysname, pat in SYSTEM_RULES:
        if re.search(pat, hay, re.I):
            return sysname
    # 未知顶层目录（如作者/系列名）但有 TRPG 泛称；纯容器目录（跑团资料/跑团合辑/跑团素材）不参与判定
    if re.search(r"跑团|trpg", top or "", re.I) and top not in ("跑团资料", "跑团合辑", "跑团素材", "_待复核"):
        return "通用/其他规则"
    return "其他/未分类"


def classify_type(ext: str, rel: str, name: str) -> str:
    e = ext.lower().lstrip(".")
    if e in EXT_VIDEO:
        return "视频"
    if e in EXT_AUDIO:
        return "音频"
    if e in EXT_IMAGE:
        return "地图/图片" if re.search(r"地图|map|token|战斗|战术|区域|平面|grid", rel, re.I) else "地图/图片"
    if e in ("exe", "msi", "iso", "torrent"):
        return "工具/程序"
    if e in ("xlsx", "xls", "csv"):
        return "人物卡/表单"
    for tname, pat in TYPE_RULES:
        if re.search(pat, f"{rel} {name}", re.I):
            return tname
    if e in ("txt", "docx", "doc", "md", "pptx", "ppt", "chm", "mobi", "azw3"):
        return "文档/其他"
    if e in ("zip", "rar", "7z", "tar", "gz"):
        return "压缩包/未分类"
    return "其他/未分类"


def classify_lang(name: str, hay: str) -> str:
    if re.search(r"日文|日本語|日语", hay) or (RE_KANA.search(name) and not re.search(r"[A-Za-z]{4,}", name)):
        return "日文"
    if RE_CJK.search(name):
        return "中文"
    return "英文"


def scan_library(root_cfg: dict) -> tuple[list[dict], int]:
    root = Path(root_cfg["path"])
    items: list[dict] = []
    if not root.exists():
        return items, 0
    excluded = set(root_cfg.get("exclude_top") or [])
    total_bytes = 0
    root_id = root_cfg["id"]
    stack = [root]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for ent in it:
                    try:
                        if ent.is_dir(follow_symlinks=False):
                            if cur == root and ent.name in excluded:
                                continue
                            stack.append(Path(ent.path))
                        elif ent.is_file(follow_symlinks=False):
                            st = ent.stat(follow_symlinks=False)
                            rel = str(Path(ent.path).relative_to(root)).replace("\\", "/")
                            parts = rel.split("/")
                            top = parts[0] if len(parts) > 1 else ""
                            name = ent.name
                            stem, _, ext = name.rpartition(".")
                            if not stem:
                                stem, ext = name, ""
                            system = classify_system(top, rel, name)
                            typ = classify_type(ext, rel, name)
                            lang = classify_lang(name, rel + " " + (top or ""))
                            total_bytes += st.st_size
                            items.append({
                                "id": f"{root_id}:{rel}", "root": root_id, "source": root_cfg["label"],
                                "rel": rel, "top": top, "name": name, "title": stem or name,
                                "ext": ext.lower(), "size": st.st_size,
                                "mtime": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds"),
                                "system": system, "type": typ, "lang": lang,
                                "url": url_for(root_id, rel),
                            })
                    except OSError:
                        continue
        except OSError:
            continue
    return items, total_bytes


def fetch_lantern(settings: dict) -> dict:
    out = {"ok": False, "port": None, "entry_url": "", "count": 0, "units": [], "checked_at": now_iso(), "error": ""}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for port in settings.get("lantern_ports") or [57250, 62136]:
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/entryUnits", headers={"Accept": "application/json"})
            with opener.open(req, timeout=3.5) as r:
                raw = r.read(600000)
            data = json.loads(raw.decode("utf-8", "replace"))
            units = [{"id": u.get("id", ""), "name": u.get("name", ""), "system": u.get("system", ""),
                      "open": bool(u.get("open"))} for u in (data.get("units") or [])]
            out.update({"ok": True, "port": port, "entry_url": f"http://127.0.0.1:{port}/entry",
                        "count": len(units), "units": units, "error": ""})
            return out
        except Exception as e:  # noqa: BLE001
            out["error"] = f"{type(e).__name__}: {str(e)[:80]}"
    return out


def scan_notes(settings: dict) -> list[dict]:
    notes: list[dict] = []
    vault = Path(r"<WORKSPACE>\NoteVault")
    for sub in ("跑团模组", "希尔凡跑团"):
        d = vault / sub
        if not d.exists():
            continue
        for p in sorted(d.rglob("*.weave.json")):
            try:
                st = p.stat()
            except OSError:
                continue
            title = p.name[:-len(".weave.json")]
            rel = str(p.relative_to(vault)).replace("\\", "/")
            notes.append({"title": title, "group": sub, "rel": rel, "size": st.st_size,
                          "mtime": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds"),
                          "url": settings.get("weave_url", "http://127.0.0.1:5179/"), "local_only": True})
    return notes


def build_entries(cfg: dict) -> list[dict]:
    entries = []
    seen = set()
    for e in cfg.get("entries") or []:
        root = Path(cfg["file_roots"][e["root"]]["path"])
        full = root / e["rel"].replace("/", os.sep)
        if not full.exists():
            continue
        item = dict(e)
        item["url"] = url_for(e["root"], e["rel"])
        item["exists"] = True
        item["local_only"] = True
        entries.append(item)
        seen.add((e["root"], e["rel"]))
    # 追加：母舰复核版-1215 各分区监守台 / 匕首之心 4 个主持台
    extra_specs = [
        ("trpg1214", "母舰复核版-1215", "监守台.html", "母舰 / 复核版 监守台"),
        ("trpg1214", "匕首之心01", "主持台.html", "匕首之心 主持台"),
        ("trpg1214", "匕首之心02", "主持台.html", "匕首之心 主持台"),
    ]
    for root_id, base, fname, group in extra_specs:
        base_dir = Path(cfg["file_roots"][root_id]["path"]) / base
        if not base_dir.exists():
            continue
        for p in sorted(base_dir.rglob(fname)):
            rel = str(p.relative_to(Path(cfg["file_roots"][root_id]["path"]))).replace("\\", "/")
            if (root_id, rel) in seen:
                continue
            seen.add((root_id, rel))
            parts = rel.split("/")
            modname = parts[-2] if len(parts) >= 2 else parts[-1]
            sysname = "母舰/Mothership" if base.startswith("母舰") else "匕首之心/Daggerheart"
            entries.append({"id": "auto-" + str(len(entries)), "group": group,
                            "title": f"{modname} · {fname.replace('.html', '')}", "desc": f"{base} / {modname}",
                            "root": root_id, "rel": rel, "system": sysname, "badge": fname.replace(".html", ""),
                            "url": url_for(root_id, rel), "exists": True, "local_only": True})
    return entries


def build_tools(settings: dict, lantern: dict) -> list[dict]:
    lport = lantern.get("port") or 57250
    return [
        {"name": "织 · 概念画布", "url": settings.get("weave_url", "http://127.0.0.1:5179/"), "desc": "本机笔记库（含跑团模组 17 篇 + 希尔凡跑团 5 篇）", "local_only": True},
        {"name": "Battlemap Studio 地图工坊", "url": "http://127.0.0.1:5180/", "desc": "本机战斗地图工坊", "local_only": True},
        {"name": "灯下跑团 LanternTable", "url": f"http://127.0.0.1:{lport}/entry", "desc": f"本机跑团平台（{lantern.get('count', 0)} 个团）", "local_only": True},
        {"name": "高危差事资料库 v2.1", "url": "/files/highrisk-v21/index.html", "desc": "离线 HTML 资料库（经本站文件路由打开）", "local_only": True},
        {"name": "经纬 · 新闻时间线", "url": "http://127.0.0.1:8765/", "desc": "本机新闻情报站", "local_only": True},
        {"name": "跑团情报归档", "url": "<DRIVE>\\03-Assets\\G-跑团素材\\trpg-intel-archive", "desc": "每日外部情报归档目录（文件系统路径）", "local_only": True},
    ]


def compute_stats(items: list[dict], lantern: dict, notes: list[dict], entries: list[dict]) -> dict:
    def count(key: str) -> dict:
        out: dict[str, int] = {}
        for it in items:
            v = it.get(key) or "未分类"
            out[v] = out.get(v, 0) + 1
        return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))

    by_source: dict[str, dict] = {}
    for it in items:
        s = by_source.setdefault(it["source"], {"count": 0, "bytes": 0})
        s["count"] += 1
        s["bytes"] += it.get("size", 0)
    return {
        "items": len(items), "bytes": sum(it.get("size", 0) for it in items),
        "by_source": by_source, "by_system": count("system"), "by_type": count("type"),
        "by_lang": count("lang"), "by_ext": count("ext"), "by_top": count("top"),
        "entries": len(entries), "lantern_units": lantern.get("count", 0), "notes": len(notes),
    }


def main() -> int:
    t0 = time.time()
    settings = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    cfg = json.loads((ROOT / "config" / "local_roots.json").read_text(encoding="utf-8"))
    items: list[dict] = []
    for root_cfg in cfg.get("library_roots") or []:
        got, nbytes = scan_library(root_cfg)
        print(f"scan {root_cfg['id']}: {len(got)} files / {nbytes / 1024**3:.2f} GB ({root_cfg['path']})")
        items.extend(got)
    lantern = fetch_lantern(settings)
    print(f"lantern: ok={lantern['ok']} port={lantern['port']} units={lantern['count']} {lantern['error']}")
    notes = scan_notes(settings)
    print(f"notes: {len(notes)}")
    entries = build_entries(cfg)
    print(f"entries: {len(entries)}")
    tools = build_tools(settings, lantern)
    stats = compute_stats(items, lantern, notes, entries)
    out = {
        "schema": "trpg-hub.local.v1",
        "generated_at": now_iso(),
        "elapsed_sec": round(time.time() - t0, 2),
        "roots": cfg.get("library_roots") or [],
        "stats": stats,
        "items": items,
        "entries": entries,
        "lantern": lantern,
        "notes": notes,
        "tools": tools,
    }
    target = ROOT / settings.get("local_index", "data/local_index.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)
    print(f"wrote {target} ({target.stat().st_size / 1024:.0f} KB) in {time.time() - t0:.1f}s; items={len(items)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
