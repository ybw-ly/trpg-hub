# -*- coding: utf-8 -*-
"""TRPG Hub 外部情报：抓取 / 解析 / SQLite 存储 / 每日归档。

仅使用 Python 3.12 标准库。数据落在 data/intel.db（WAL）；每日归档写到
settings.intel_archive_dir（默认 <DRIVE>\\03-Assets\\G-跑团素材\\trpg-intel-archive）。
"""
from __future__ import annotations

import email.utils
import hashlib
import html as html_mod
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_INTEL = "trpg-hub.intel.v1"
SCHEMA_ARCHIVE = "trpg-hub.intel.archive.v1"
LOCAL_TZ = datetime.now().astimezone().tzinfo

_crawl_lock = threading.Lock()
_state_lock = threading.Lock()
_state = {"running": False, "phase": "", "started_at": None, "finished_at": None, "last": None}


# ---------------------------------------------------------------- 基础工具
def now_local() -> datetime:
    return datetime.now(LOCAL_TZ)


def iso_now() -> str:
    return now_local().isoformat(timespec="seconds")


def iso_from_dt(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=LOCAL_TZ)
    return dt.astimezone(LOCAL_TZ).isoformat(timespec="seconds")


def parse_date_any(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    # RFC 822 (RSS pubDate)
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt is not None:
            return iso_from_dt(dt)
    except Exception:
        pass
    # ISO 8601
    try:
        t = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(t)
        return iso_from_dt(dt)
    except Exception:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d"):
        try:
            return iso_from_dt(datetime.strptime(s, fmt))
        except Exception:
            continue
    return None


def strip_html(raw: str | None, limit: int = 420) -> str:
    if not raw:
        return ""
    s = str(raw)
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>", " ", s)
    s = re.sub(r"(?i)</p\s*>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html_mod.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    if limit and len(s) > limit:
        s = s[:limit].rstrip() + "…"
    return s


def uid_for(source: str, key: str) -> str:
    # 以完整 URL 为主键（跨来源同一链接合并为一条；保留 SPA 的 #/route?id= 片段，如魔都TRPG）；
    # 无 URL 时才退回 source|key。末尾斜杠差异做规范化。
    basis = key if (isinstance(key, str) and key.startswith("http")) else f"{source}|{key}"
    basis = basis.strip().rstrip("/")
    return "u" + hashlib.sha1(basis.encode("utf-8", "replace")).hexdigest()[:20]


def load_settings() -> dict:
    return json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))


def load_sources_config() -> dict:
    return json.loads((ROOT / "config" / "sources.json").read_text(encoding="utf-8"))


def db_path(settings: dict | None = None) -> Path:
    settings = settings or load_settings()
    p = Path(settings.get("db_path", "data/intel.db"))
    if not p.is_absolute():
        p = ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def connect(db: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db or db_path()), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS intel (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT UNIQUE NOT NULL,
            source TEXT NOT NULL,
            source_name TEXT,
            category TEXT,
            title TEXT NOT NULL,
            url TEXT,
            summary TEXT,
            author TEXT,
            published_at TEXT,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            tags TEXT,
            lang TEXT,
            price TEXT,
            is_free INTEGER DEFAULT 0,
            extra TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_intel_source ON intel(source);
        CREATE INDEX IF NOT EXISTS idx_intel_pub ON intel(published_at);
        CREATE INDEX IF NOT EXISTS idx_intel_first ON intel(first_seen);
        CREATE TABLE IF NOT EXISTS sources_status (
            id TEXT PRIMARY KEY,
            name TEXT, category TEXT, lang TEXT,
            enabled INTEGER DEFAULT 0,
            ok INTEGER,
            http_status INTEGER,
            fetched_at TEXT,
            last_success TEXT,
            last_error TEXT,
            item_count INTEGER DEFAULT 0,
            new_count INTEGER DEFAULT 0,
            total_seen INTEGER DEFAULT 0,
            parsed_count INTEGER DEFAULT 0,
            ms INTEGER DEFAULT 0,
            blocked TEXT,
            kind TEXT,
            home TEXT
        );
        CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS archive_log (
            date TEXT PRIMARY KEY,
            items INTEGER,
            new_items INTEGER,
            path TEXT,
            updated_at TEXT
        );
        """
    )
    conn.commit()


def kv_get(conn, k: str, default=None):
    row = conn.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row["v"])
    except Exception:
        return default


def kv_set(conn, k: str, v) -> None:
    conn.execute("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, json.dumps(v, ensure_ascii=False)))
    conn.commit()


# ---------------------------------------------------------------- 抓取
def fetch_url(url: str, prefer: str, proxy: str, timeout: float, ua: str) -> tuple[int, bytes, str]:
    """返回 (status, body, error)。prefer: direct | proxy | auto。

    direct：先直连，网络错误或 403/429/503 时回退代理；
    proxy ：先代理，失败回退直连；
    auto  ：同 direct。
    """
    attempts = []
    if prefer == "proxy":
        attempts = [proxy, None]
    elif prefer == "direct":
        attempts = [None, proxy]
    else:
        attempts = [None, proxy]
    last_err = ""
    last_status = 0
    for px in attempts:
        if px and not proxy:
            continue
        handlers = [urllib.request.ProxyHandler({"http": px, "https": px} if px else {})]
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers={
            "User-Agent": ua,
            "Accept": "application/json,application/xml,application/rss+xml,text/xml,text/html,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cache-Control": "no-cache",
        })
        try:
            with opener.open(req, timeout=timeout) as r:
                body = r.read(3_000_000)
                return int(getattr(r, "status", 200) or 200), body, ""
        except urllib.error.HTTPError as e:
            last_status = int(e.code)
            last_err = f"HTTP {e.code}"
            try:
                e.read(20000)
            except Exception:
                pass
            if e.code not in (403, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524):
                break
        except Exception as e:  # noqa: BLE001
            last_status = 0
            last_err = f"{type(e).__name__}: {str(e)[:140]}"
            continue
    return last_status, b"", last_err or "fetch failed"


# ---------------------------------------------------------------- 解析器
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def parse_rss_items(xml_bytes: bytes) -> list[dict]:
    """通用 RSS 2.0 / RDF / Atom 解析。"""
    text = xml_bytes.decode("utf-8-sig", "replace").strip()
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1).strip()
    root = ET.fromstring(text)
    out: list[dict] = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        d = {"title": "", "link": "", "pub": "", "desc": "", "author": "", "cats": []}
        for ch in list(el):
            t = _local(ch.tag)
            txt = (ch.text or "").strip()
            if t == "title":
                d["title"] = txt
            elif t == "link":
                href = ch.attrib.get("href")
                if href:
                    d["link"] = href.strip()
                elif txt and not d["link"]:
                    d["link"] = txt
                elif txt and d["link"].startswith("/"):
                    d["link"] = txt
            elif t in ("pubdate", "published", "updated", "date"):
                if txt and not d["pub"]:
                    d["pub"] = txt
            elif t in ("description", "summary", "content", "encoded"):
                if txt and not d["desc"]:
                    d["desc"] = txt
            elif t in ("creator", "author"):
                if txt and not d["author"]:
                    d["author"] = re.sub(r"<[^>]+>", "", txt).strip()
            elif t == "category":
                if txt:
                    d["cats"].append(txt)
        out.append(d)
    return out


_SYS_PATTERNS = [
    ("D&D 5e", r"\b(5e|5th edition|d&d|dnd)\b"),
    ("Pathfinder", r"\b(pathfinder|pf2e|pf1e|starfinder)\b"),
    ("OSR", r"\b(osr|old[- ]school)\b"),
    ("Call of Cthulhu", r"\b(call of cthulhu|coc|cthulhu)\b"),
    ("World of Darkness", r"\b(world of darkness|vampire|werewolf|mage|wraith|chronicle)\b"),
    ("Warhammer", r"\b(warhammer|wfrp|40k)\b"),
    ("Daggerheart", r"\b(daggerheart)\b"),
    ("Cyberpunk", r"\b(cyberpunk|cp red)\b"),
    ("Mothership", r"\b(mothership)\b"),
    ("Delta Green", r"\b(delta green)\b"),
    ("Shadowrun", r"\b(shadowrun)\b"),
    ("Traveller", r"\b(traveller)\b"),
]


def guess_systems(text: str) -> list[str]:
    out = []
    for name, pat in _SYS_PATTERNS:
        if re.search(pat, text or "", re.I):
            out.append(name)
    return out[:3]


def parse_dtrpg(xml_bytes: bytes, src: dict, max_items: int) -> list[dict]:
    items = []
    for r in parse_rss_items(xml_bytes):
        title = html_mod.unescape(r["title"]).strip()
        link = (r["link"] or "").strip()
        if not title or not link:
            continue
        raw_desc = r["desc"] or ""
        pub = ""
        m = re.search(r"(?is)<b>\s*Publisher\s*</b>\s*:?\s*(.*?)(?:<br|</p>|$)", raw_desc)
        if m:
            pub = strip_html(m.group(1), 80)
        price = ""
        m = re.search(r"(?is)<strong>\s*Price\s*</strong>\s*:?\s*([^<]{1,40})", raw_desc)
        if m:
            price = html_mod.unescape(m.group(1)).strip()
        plain = strip_html(raw_desc, 520)
        if pub:
            plain = re.sub(r"^\s*Publisher\s*:\s*" + re.escape(pub) + r"\s*", "", plain, flags=re.I)
        plain = re.sub(r"\s*Price\s*:\s*\$?\s*[\d.,]+\s*(?:USD)?\s*$", "", plain, flags=re.I).strip()
        plain = re.sub(r"^Price\s*:\s*\$?\s*[\d.,]+\s*", "", plain, flags=re.I).strip()
        is_free = bool(re.search(r"(\$\s*0(\.00+)?\b|free|pay what you want|pwyw)", price or "", re.I))
        sys_tags = guess_systems(title + " " + plain)
        tags = sys_tags + (["免费/PWYW"] if is_free else [])
        items.append({
            "uid": uid_for(src["id"], link),
            "title": title,
            "url": link,
            "summary": plain or f"新品上架（{src['name']}）",
            "author": pub,
            "published_at": parse_date_any(r["pub"]),
            "tags": tags,
            "lang": src.get("lang", "en"),
            "price": price,
            "is_free": 1 if is_free else 0,
            "extra": {"publisher": pub, "price": price},
        })
        if len(items) >= max_items:
            break
    return items


def parse_cnmods(json_bytes: bytes, src: dict, max_items: int) -> list[dict]:
    data = json.loads(json_bytes.decode("utf-8", "replace"))
    body = data.get("data") or data
    items, seen = [], set()
    for list_key in ("latestModuleList", "commandModuleList"):
        for m in body.get(list_key) or []:
            kid = m.get("keyId")
            if kid in seen:
                continue
            seen.add(kid)
            title = (m.get("title") or "").strip()
            if not title:
                continue
            tags = []
            ver = (m.get("moduleVersion") or "").strip()
            age = (m.get("moduleAge") or "").strip()
            structure = (m.get("structure") or "").strip()
            if ver and ver != "暂无":
                tags.append(ver)
            if age and age != "暂无":
                tags.append(age)
            if structure and structure != "暂无":
                tags.append(structure)
            if m.get("minAmount") or m.get("maxAmount"):
                tags.append(f"{m.get('minAmount', '?')}-{m.get('maxAmount', '?')}人")
            if m.get("minDuration") or m.get("maxDuration"):
                tags.append(f"{m.get('minDuration', '?')}-{m.get('maxDuration', '?')}时")
            if m.get("original") is True:
                tags.append("原创")
            published = None
            rd = (m.get("releaseDate") or "").strip()
            if rd:
                published = parse_date_any(rd)
            if not published:
                published = parse_date_any(m.get("createTime"))
            detail_url = f"https://www.cnmods.net/#/moduleDetail?keyId={kid}"
            items.append({
                "uid": uid_for("u", detail_url),
                "title": title,
                "url": detail_url,
                "summary": strip_html(m.get("opinion") or "", 400) or "魔都TRPG 最新模组",
                "author": (m.get("article") or "").strip(),
                "published_at": published,
                "tags": tags[:8] + ["中文模组"],
                "lang": "zh",
                "price": "",
                "is_free": 1,
                "extra": {"keyId": kid, "version": ver, "list": list_key,
                          "place": (m.get("occurrencePlace") or "").strip(),
                          "freeLevel": (m.get("freeLevel") or "").strip()},
            })
            if len(items) >= max_items:
                return items
    return items


def parse_dicecho(html_bytes: bytes, src: dict, max_items: int) -> list[dict]:
    text = html_bytes.decode("utf-8", "replace")
    matches = list(re.finditer(r'<a href="(/zh/scenario/[0-9a-f]{16,32})"', text))
    seen, items = set(), []
    for i, m in enumerate(matches):
        path = m.group(1)
        if path in seen:
            continue
        end = matches[i + 1].start() if i + 1 < len(matches) else min(len(text), m.start() + 6000)
        chunk = text[m.start():min(end, m.start() + 6000)]
        tm = re.search(r'<p class="truncate text-sm text-nowrap md:text-base">([^<]+)</p>', chunk)
        if not tm:
            continue
        title = html_mod.unescape(tm.group(1)).strip()
        sm = re.search(r'data-slot="badge"[^>]*>([^<]+)</span>', chunk)
        system = html_mod.unescape(sm.group(1)).strip() if sm else ""
        am = re.search(r'class="text-muted-foreground truncate text-xs text-nowrap md:text-sm">([^<]+)</span>', chunk)
        author = html_mod.unescape(am.group(1)).strip() if am else ""
        rm = re.search(r'class="text-muted-foreground text-sm">([^<]+)</div>', chunk)
        rating = html_mod.unescape(rm.group(1)).strip() if rm else ""
        seen.add(path)
        tags = [t for t in (system, "骰声回响") if t]
        summary = f"规则：{system or '未知'} · 作者：{author or '未知'}" + (f" · 评分：{rating}" if rating else "")
        items.append({
            "uid": uid_for(src["id"], path),
            "title": title,
            "url": "https://www.dicecho.com" + path,
            "summary": summary,
            "author": author,
            "published_at": None,
            "tags": tags[:5],
            "lang": "zh",
            "price": "",
            "is_free": 1,
            "extra": {"system": system, "rating": rating, "section": "homepage"},
        })
        if len(items) >= max_items:
            break
    return items


_ITCH_TRPG_RE = re.compile(r"(rpg|role.?play|trpg|ttrpg|osr|d&d|dnd|dungeon|adventure|tabletop|zine|hex|crawler|one.?shot|quest|gm|game.?master|solo|story|narrative|5e|pathfinder|mothership|cthulhu|pbta|powered by the apocalypse|forged in the dark|lasers|blades)", re.I)


def parse_itch(xml_bytes: bytes, src: dict, max_items: int) -> list[dict]:
    text = xml_bytes.decode("utf-8", "replace").strip()
    root = ET.fromstring(text)
    items, seen = [], set()
    for it in root.iter():
        if _local(it.tag) != "item":
            continue
        f = {}
        for ch in list(it):
            t = _local(ch.tag)
            f[t] = (ch.text or "").strip()
        link = f.get("link") or f.get("guid") or ""
        full_title = html_mod.unescape(f.get("title") or "").strip()
        plain = html_mod.unescape(f.get("plaintitle") or "").strip()
        if not link or not (plain or full_title):
            continue
        if link in seen or link == "https://itch.io/games/newest":
            continue
        tags_raw = re.findall(r"\[([^\]]{1,40})\]", full_title)
        desc = strip_html(f.get("description") or "", 380)
        if src["id"] == "itch-tabletop":
            hay = " ".join([plain, desc, " ".join(tags_raw)])
            if not (any(t.lower() in ("role playing", "rpg", "tabletop rpg") for t in tags_raw) or _ITCH_TRPG_RE.search(hay)):
                continue
        if not plain:
            plain = re.sub(r"\s*\[[^\]]+\]\s*", " ", full_title).strip()
        price = f.get("price") or ""
        is_free = bool(price in ("$0.00", "0", "") or any(t.lower() == "free" for t in tags_raw) or "[Free]" in full_title)
        sys_tags = guess_systems(plain + " " + desc)
        clean_raw = [t for t in tags_raw if t.lower() != "free" and not t.strip().startswith("$") and not re.fullmatch(r"[\d.,]+\s*\w*", t.strip())]
        tags = clean_raw[:5] + sys_tags + (["免费"] if is_free else []) + ["itch.io"]
        seen.add(link)
        items.append({
            "uid": uid_for(src["id"], link),
            "title": plain or full_title,
            "url": link,
            "summary": desc or " · ".join(tags_raw[:4]) or "itch.io 桌游/TRPG 新作",
            "author": "",
            "published_at": parse_date_any(f.get("pubdate") or f.get("createdate")),
            "tags": tags[:8],
            "lang": "en",
            "price": price,
            "is_free": 1 if is_free else 0,
            "extra": {"image": f.get("imageurl", ""), "raw_tags": tags_raw, "raw_title": full_title},
        })
        if len(items) >= max_items:
            break
    return items


def parse_generic_rss(xml_bytes: bytes, src: dict, max_items: int) -> list[dict]:
    items = []
    for r in parse_rss_items(xml_bytes):
        title = html_mod.unescape(re.sub(r"<[^>]+>", "", r["title"] or "")).strip()
        link = (r["link"] or "").strip()
        if not title or not link:
            continue
        desc = strip_html(r["desc"], 420)
        author = re.sub(r"\s*<[^>]*>\s*", " ", r["author"] or "").strip()[:80]
        if "@" in author:
            author = ""
        cats = [html_mod.unescape(c).strip() for c in (r["cats"] or []) if c and len(c) < 40][:4]
        tags = guess_systems(title + " " + desc) + cats
        items.append({
            "uid": uid_for(src["id"], link),
            "title": title,
            "url": link,
            "summary": desc or title,
            "author": author,
            "published_at": parse_date_any(r["pub"]),
            "tags": list(dict.fromkeys(tags))[:6],
            "lang": src.get("lang", "en"),
            "price": "",
            "is_free": 0,
            "extra": {},
        })
        if len(items) >= max_items:
            break
    return items


_HUMBLE_KW = re.compile(
    r"(rpg|d&d|dnd|dungeons?\s*&?\s*dragons?|pathfinder|daggerheart|cthulhu|warhammer|tabletop|ttrpg|osr|"
    r"13th age|dune rpg|dracula dossier|delta green|solo rpg|shadowrun|world of darkness|vampire|starfinder|"
    r"traveller|mothership|blades in the dark|coriolis|forbidden lands|cosmere|mistborn|stormlight|"
    r"critical role|marvel multiverse|adnd|ad&d|game ?master|dm guide|monster manual|one[- ]?shot|zine|dice|tabletop)",
    re.I,
)


def parse_humble(html_bytes: bytes, src: dict, max_items: int) -> list[dict]:
    h = html_bytes.decode("utf-8", "replace")
    u = h.replace('\\"', '"').replace("\\u0026", "&").replace("\\/", "/")
    pairs = re.findall(r'"url":"(/books/[a-z0-9\-]+)","title":"([^"]{3,180})"', u)
    items, seen = [], set()
    for path, title in pairs:
        if path in seen:
            continue
        title = html_mod.unescape(title).strip()
        if not _HUMBLE_KW.search(title + " " + path):
            continue
        seen.add(path)
        url = "https://www.humblebundle.com" + path
        items.append({
            "uid": uid_for(src["id"], url),
            "title": title,
            "url": url,
            "summary": f"Humble Bundle 图书/桌游包：{title}（限时捆绑包，具体档位与截止时间以页面为准）",
            "author": "Humble Bundle",
            "published_at": None,
            "tags": ["Humble Bundle", "捆绑包"] + guess_systems(title),
            "lang": "en",
            "price": "",
            "is_free": 0,
            "extra": {"path": path},
        })
        if len(items) >= max_items:
            break
    return items


def parse_boh(html_bytes: bytes, src: dict, max_items: int) -> list[dict]:
    h = html_bytes.decode("utf-8", "replace")
    items, seen = [], set()

    def og(prop: str) -> str:
        m = re.search(r'<meta\s+property="og:%s"\s+content="([^"]*)"' % prop, h)
        return html_mod.unescape(m.group(1)).strip() if m else ""

    og_url, og_title, og_desc = og("url"), og("title"), og("description")
    if og_url:
        slug = og_url.rstrip("/").rsplit("/", 1)[-1]
        if slug and slug not in seen:
            seen.add(slug)
            items.append({
                "uid": uid_for(src["id"], og_url),
                "title": f"{og_title} · Bundle of Holding",
                "url": og_url,
                "summary": og_desc[:400] or f"Bundle of Holding 当前主包：{og_title}",
                "author": "Bundle of Holding",
                "published_at": None,
                "tags": ["Bundle of Holding", "当前主包"] + guess_systems(og_title + " " + og_desc),
                "lang": "en",
                "price": "",
                "is_free": 0,
                "extra": {"slug": slug, "kind": "featured"},
            })
    for m in re.finditer(r'<a href="https://bundleofholding\.com/presents/([A-Za-z0-9_\-]+)"[^>]*>(.*?)</a>', h, re.S):
        slug = m.group(1)
        inner = re.sub(r"(?s)<[^>]+>", " ", m.group(2))
        name = html_mod.unescape(re.sub(r"\s+", " ", inner)).strip()
        name = re.sub(r"\s*[⏳⌛]\s*$", "", name).strip()
        if slug in seen or not name or "countdown" in name.lower():
            continue
        seen.add(slug)
        items.append({
            "uid": uid_for(src["id"], slug),
            "title": f"{name} · Bundle of Holding",
            "url": f"https://bundleofholding.com/presents/{slug}",
            "summary": f"Bundle of Holding 当前多包：{name}（限时，详情见页面）",
            "author": "Bundle of Holding",
            "published_at": None,
            "tags": ["Bundle of Holding", "多包"] + guess_systems(name),
            "lang": "en",
            "price": "",
            "is_free": 0,
            "extra": {"slug": slug, "kind": "multi"},
        })
        if len(items) >= max_items:
            break
    return items


def parse_github(json_bytes: bytes, src: dict, max_items: int) -> list[dict]:
    d = json.loads(json_bytes.decode("utf-8", "replace"))
    items = []
    for it in d.get("items") or []:
        full = it.get("full_name") or ""
        url = it.get("html_url") or ""
        if not full or not url:
            continue
        lang = it.get("language") or ""
        stars = it.get("stargazers_count") or 0
        desc = (it.get("description") or "").strip()
        summary = (desc + " · " if desc else "") + f"★{stars} · {lang or '未知语言'} · 最近推送 {str(it.get('pushed_at') or '')[:10]}"
        topics = [t for t in (it.get("topics") or []) if isinstance(t, str)][:5]
        items.append({
            "uid": uid_for(src["id"], url),
            "title": full,
            "url": url,
            "summary": summary[:420],
            "author": (it.get("owner") or {}).get("login", ""),
            "published_at": parse_date_any(it.get("pushed_at")),
            "tags": list(dict.fromkeys(topics + (["开源"] if "开源" not in topics else [])))[:7],
            "lang": src.get("lang", "en"),
            "price": "",
            "is_free": 1,
            "extra": {"stars": stars, "language": lang, "forks": it.get("forks_count"),
                      "created_at": it.get("created_at"), "updated_at": it.get("updated_at")},
        })
        if len(items) >= max_items:
            break
    return items


def parse_source(src: dict, status: int, body: bytes, max_items: int) -> list[dict]:
    kind = src.get("kind")
    if kind == "rss":
        return parse_generic_rss(body, src, max_items)
    if kind == "dtrpg_rss":
        return parse_dtrpg(body, src, max_items)
    if kind == "cnmods_api":
        return parse_cnmods(body, src, max_items)
    if kind == "dicecho_html":
        return parse_dicecho(body, src, max_items)
    if kind == "itch_xml":
        return parse_itch(body, src, max_items)
    if kind == "humble_books":
        return parse_humble(body, src, max_items)
    if kind == "boh_html":
        return parse_boh(body, src, max_items)
    if kind == "github_search":
        return parse_github(body, src, max_items)
    return []


# ---------------------------------------------------------------- 入库与查询
def _item_row(item: dict, src: dict, now_iso: str, today: str) -> dict:
    return {
        "uid": item["uid"], "source": src["id"], "source_name": src["name"],
        "category": src.get("category", ""), "title": item["title"][:300], "url": item.get("url", ""),
        "summary": (item.get("summary") or "")[:800], "author": (item.get("author") or "")[:120],
        "published_at": item.get("published_at"), "now": now_iso,
        "tags": json.dumps(item.get("tags") or [], ensure_ascii=False),
        "lang": item.get("lang") or src.get("lang") or "",
        "price": item.get("price") or "", "is_free": int(1 if item.get("is_free") else 0),
        "extra": json.dumps(item.get("extra") or {}, ensure_ascii=False),
    }


def upsert_items(conn: sqlite3.Connection, src: dict, items: list[dict], now_iso: str, today: str) -> tuple[int, int]:
    new = updated = 0
    for it in items:
        r = {**_item_row(it, src, now_iso, today), "today": today}
        old = conn.execute("SELECT id, first_seen FROM intel WHERE uid=?", (r["uid"],)).fetchone()
        if old is None:
            conn.execute(
                """INSERT INTO intel(uid,source,source_name,category,title,url,summary,author,published_at,first_seen,last_seen,tags,lang,price,is_free,extra)
                   VALUES(:uid,:source,:source_name,:category,:title,:url,:summary,:author,:published_at,:now,:now,:tags,:lang,:price,:is_free,:extra)""",
                r,
            )
            new += 1
        else:
            conn.execute(
                """UPDATE intel SET source_name=:source_name, category=:category, title=:title, url=:url,
                       summary=CASE WHEN length(:summary) >= length(COALESCE(summary,'')) THEN :summary ELSE summary END,
                       author=CASE WHEN :author <> '' THEN :author ELSE author END,
                       published_at=COALESCE(published_at, :published_at),
                       last_seen=:now, tags=:tags, lang=:lang, price=:price, is_free=:is_free, extra=:extra
                   WHERE uid=:uid""",
                r,
            )
            updated += 1
    conn.commit()
    return new, updated


def row_to_item(row: sqlite3.Row) -> dict:
    def j(s, default):
        try:
            return json.loads(s) if s else default
        except Exception:
            return default
    return {
        "id": row["id"], "uid": row["uid"], "source": row["source"], "source_name": row["source_name"],
        "category": row["category"], "title": row["title"], "url": row["url"], "summary": row["summary"],
        "author": row["author"], "published_at": row["published_at"], "first_seen": row["first_seen"],
        "last_seen": row["last_seen"], "archived_date": (row["first_seen"] or "")[:10],
        "tags": j(row["tags"], []), "lang": row["lang"], "price": row["price"],
        "is_free": bool(row["is_free"]), "extra": j(row["extra"], {}),
    }


def source_status_rows(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM sources_status ORDER BY category, id").fetchall()
    return [dict(r) for r in rows]


def sync_source_rows(conn, sources_cfg: dict, settings: dict) -> None:
    for s in sources_cfg.get("sources", []):
        conn.execute(
            """INSERT INTO sources_status(id,name,category,lang,enabled,blocked,kind,home)
               VALUES(?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name,category=excluded.category,lang=excluded.lang,
                 enabled=excluded.enabled,blocked=excluded.blocked,kind=excluded.kind,home=excluded.home""",
            (s["id"], s["name"], s.get("category", ""), s.get("lang", ""), 1 if s.get("enabled") else 0,
             s.get("blocked") or "", s.get("kind", ""), s.get("home", "")),
        )
    conn.commit()


def source_due(conn, src: dict) -> bool:
    row = conn.execute("SELECT last_success FROM sources_status WHERE id=?", (src["id"],)).fetchone()
    if not row or not row["last_success"]:
        return True
    try:
        last = datetime.fromisoformat(row["last_success"])
    except Exception:
        return True
    mins = int(src.get("refresh_minutes") or 720)
    return now_local() - last >= timedelta(minutes=mins)


def get_refresh_status() -> dict:
    with _state_lock:
        return dict(_state)


def query_intel(conn, *, q="", source="", category="", tag="", lang="", date="", since="", until="",
                free=False, order="published", limit=100, offset=0) -> dict:
    limit = max(1, min(int(limit or 100), 500))
    offset = max(0, int(offset or 0))
    where, args = [], []
    if source:
        where.append("source = ?"); args.append(source)
    if category:
        where.append("category = ?"); args.append(category)
    if lang:
        where.append("lang = ?"); args.append(lang)
    if tag:
        where.append("(',' || COALESCE(tags,'') || ',') LIKE ?"); args.append(f'%"{tag}"%')
    if date:
        where.append("(first_seen LIKE ? OR published_at LIKE ?)"); args += [date + "%", date + "%"]
    if since:
        where.append("(COALESCE(published_at, first_seen) >= ?)"); args.append(since)
    if until:
        where.append("(COALESCE(published_at, first_seen) <= ?)"); args.append(until)
    if free:
        where.append("is_free = 1")
    if q:
        for tok in str(q).split():
            where.append("(title LIKE ? OR summary LIKE ? OR author LIKE ? OR tags LIKE ? OR source_name LIKE ?)")
            like = f"%{tok}%"
            args += [like, like, like, like, like]
    wsql = (" WHERE " + " AND ".join(where)) if where else ""
    total_all = conn.execute("SELECT COUNT(*) c FROM intel").fetchone()["c"]
    matched = conn.execute("SELECT COUNT(*) c FROM intel" + wsql, args).fetchone()["c"]
    order_map = {
        "published": "COALESCE(published_at, first_seen) DESC, id DESC",
        "first_seen": "first_seen DESC, id DESC",
        "title": "title COLLATE NOCASE ASC",
    }
    osql = order_map.get(order, order_map["published"])
    rows = conn.execute(f"SELECT * FROM intel{wsql} ORDER BY {osql} LIMIT ? OFFSET ?", args + [limit, offset]).fetchall()
    items = [row_to_item(r) for r in rows]
    src_counts = {r["source"]: r["c"] for r in conn.execute(
        "SELECT source, COUNT(*) c FROM intel" + wsql + " GROUP BY source", args).fetchall()}
    cat_counts = {r["category"]: r["c"] for r in conn.execute(
        "SELECT category, COUNT(*) c FROM intel" + wsql + " GROUP BY category", args).fetchall()}
    all_by_cat = {r["category"]: r["c"] for r in conn.execute("SELECT category, COUNT(*) c FROM intel GROUP BY category").fetchall()}
    status = source_status_rows(conn)
    return {
        "schema": SCHEMA_INTEL,
        "generated_at": iso_now(),
        "query": {"q": q, "source": source, "category": category, "tag": tag, "lang": lang,
                  "date": date, "since": since, "until": until, "free": bool(free),
                  "order": order, "limit": limit, "offset": offset},
        "counts": {"total": total_all, "filtered": matched, "returned": len(items),
                   "by_source": src_counts, "by_category": cat_counts, "all_by_category": all_by_cat},
        "sources": [{"id": s["id"], "name": s["name"], "category": s["category"], "lang": s["lang"],
                     "enabled": bool(s["enabled"]), "ok": s["ok"], "http_status": s["http_status"],
                     "fetched_at": s["fetched_at"], "last_success": s["last_success"],
                     "item_count": s["item_count"], "new_count": s["new_count"],
                     "last_error": s["last_error"], "blocked": s["blocked"]} for s in status],
        "items": items,
    }


# ---------------------------------------------------------------- 每日归档
def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_archive(conn, settings: dict, today: str | None = None, now_iso: str | None = None) -> dict:
    now = now_local()
    today = today or now.strftime("%Y-%m-%d")
    now_iso = now_iso or iso_from_dt(now)
    archive_dir = Path(settings.get("intel_archive_dir") or (ROOT / "data" / "archive"))
    rows = conn.execute(
        "SELECT * FROM intel WHERE first_seen LIKE ? OR last_seen LIKE ? ORDER BY COALESCE(published_at, first_seen) DESC, id DESC",
        (today + "%", today + "%"),
    ).fetchall()
    items = [row_to_item(r) for r in rows]
    status = source_status_rows(conn)
    total_all = conn.execute("SELECT COUNT(*) c FROM intel").fetchone()["c"]
    by_source: dict[str, int] = {}
    for it in items:
        by_source[it["source"]] = by_source.get(it["source"], 0) + 1
    payload = {
        "schema": SCHEMA_INTEL,
        "generated_at": now_iso,
        "date": today,
        "counts": {"total_in_db": total_all, "items_this_date": len(items), "by_source": by_source},
        "sources": [{k: s[k] for k in ("id", "name", "category", "enabled", "ok", "http_status", "fetched_at",
                                        "last_success", "last_error", "item_count", "new_count", "blocked")} for s in status],
        "items": items,
    }
    day_dir = archive_dir / today
    items_json = json.dumps(payload, ensure_ascii=False, indent=1)
    _atomic_write_text(day_dir / "items.json", items_json)
    # 人读日报
    lines = [f"# 跑团情报日报 · {today}", "", f"生成时间：{now_iso} · 当日收录 {len(items)} 条 · 库内合计 {total_all} 条", ""]
    grouped: dict[str, list[dict]] = {}
    for it in items:
        grouped.setdefault(it["source_name"] or it["source"], []).append(it)
    for sname, lst in grouped.items():
        lines.append(f"## {sname}（{len(lst)}）")
        for it in lst[:40]:
            date = (it["published_at"] or it["first_seen"] or "")[:10]
            free = " · 免费" if it["is_free"] else ""
            lines.append(f"- [{it['title']}]({it['url']}) — {date}{free}" + (f" · {it['summary'][:120]}" if it["summary"] else ""))
        lines.append("")
    _atomic_write_text(day_dir / "digest.md", "\n".join(lines) + "\n")
    meta = {
        "schema": SCHEMA_ARCHIVE, "date": today, "generated_at": now_iso,
        "items": len(items), "total_in_db": total_all, "by_source": by_source,
        "files": {"items": str(day_dir / "items.json"), "digest": str(day_dir / "digest.md"), "meta": str(day_dir / "meta.json")},
        "sources": payload["sources"],
    }
    _atomic_write_text(day_dir / "meta.json", json.dumps(meta, ensure_ascii=False, indent=1))
    _atomic_write_text(archive_dir / "latest.json", items_json)
    # index.json
    idx_path = archive_dir / "index.json"
    try:
        index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {}
        if not isinstance(index, dict):
            index = {}
    except Exception:
        index = {}
    index["schema"] = "trpg-hub.intel.archive-index.v1"
    index["archive_dir"] = str(archive_dir)
    index["updated_at"] = now_iso
    dates = index.get("dates") if isinstance(index.get("dates"), dict) else {}
    dates[today] = {"date": today, "items": len(items), "total_in_db": total_all, "by_source": by_source,
                    "dir": str(day_dir), "updated_at": now_iso}
    index["dates"] = dates
    _atomic_write_text(idx_path, json.dumps(index, ensure_ascii=False, indent=1))
    conn.execute(
        "INSERT INTO archive_log(date,items,new_items,path,updated_at) VALUES(?,?,?,?,?) "
        "ON CONFLICT(date) DO UPDATE SET items=excluded.items,new_items=excluded.new_items,path=excluded.path,updated_at=excluded.updated_at",
        (today, len(items), sum(1 for it in items if (it["first_seen"] or "").startswith(today)), str(day_dir), now_iso),
    )
    conn.commit()
    return {"date": today, "items": len(items), "dir": str(day_dir),
            "files": ["items.json", "digest.md", "meta.json"], "updated_at": now_iso}


def list_archives(settings: dict) -> dict:
    archive_dir = Path(settings.get("intel_archive_dir") or "")
    out = {"archive_dir": str(archive_dir), "exists": archive_dir.exists(), "dates": [], "latest": None}
    idx_path = archive_dir / "index.json"
    if idx_path.exists():
        try:
            idx = json.loads(idx_path.read_text(encoding="utf-8"))
            dates = idx.get("dates") or {}
            out["dates"] = sorted(
                [{"date": d, "items": v.get("items", 0), "updated_at": v.get("updated_at", ""), "dir": v.get("dir", "")}
                 for d, v in dates.items()], key=lambda x: x["date"], reverse=True)
            out["updated_at"] = idx.get("updated_at")
        except Exception as e:  # noqa: BLE001
            out["error"] = f"index.json 解析失败: {e}"
    if out["dates"]:
        latest = out["dates"][0]
        out["latest"] = {**latest, "files": [f"{latest['dir']}\\items.json", f"{latest['dir']}\\digest.md", f"{latest['dir']}\\meta.json"]}
    return out


# ---------------------------------------------------------------- 抓取主流程
def _crawl_one(src: dict, settings: dict) -> dict:
    t0 = time.time()
    url = src["url"]
    max_items = int(src.get("max_items") or settings.get("max_items_per_source") or 60)
    status, body, err = fetch_url(url, src.get("prefer", "direct"), settings.get("proxy", ""),
                                  float(settings.get("fetch_timeout") or 25), settings.get("user_agent", "TrpgHub/1.0"))
    result = {"id": src["id"], "name": src["name"], "ok": False, "http_status": status, "items": [],
              "error": err, "ms": int((time.time() - t0) * 1000), "parsed": 0}
    if not (200 <= status < 300) or not body:
        result["error"] = err or f"HTTP {status}"
        return result
    try:
        items = parse_source(src, status, body, max_items)
    except Exception as e:  # noqa: BLE001
        result["error"] = f"parse {type(e).__name__}: {str(e)[:160]}"
        return result
    result["items"] = items
    result["parsed"] = len(items)
    result["ok"] = True
    result["ms"] = int((time.time() - t0) * 1000)
    return result


def run_crawl(force: bool = False, only: list[str] | None = None, settings: dict | None = None,
              write_archive_flag: bool = True) -> dict:
    """执行一轮抓取。force=True 忽略 refresh_minutes；only 指定源 id 列表。"""
    settings = settings or load_settings()
    started = iso_now()
    if not _crawl_lock.acquire(blocking=False):
        return {"ok": False, "busy": True, "error": "抓取已在进行中", "started_at": started}
    try:
        with _state_lock:
            _state.update({"running": True, "phase": "crawl", "started_at": started, "finished_at": None})
        now = now_local()
        now_iso = iso_from_dt(now)
        today = now.strftime("%Y-%m-%d")
        conn = connect(db_path(settings))
        init_db(conn)
        sources_cfg = load_sources_config()
        sync_source_rows(conn, sources_cfg, settings)
        enabled = [s for s in sources_cfg.get("sources", []) if s.get("enabled") and s.get("kind") != "none"]
        due = []
        for s in enabled:
            if only is not None and s["id"] not in only:
                continue
            if force or only is not None or source_due(conn, s):
                due.append(s)
        summary = {"ok": True, "started_at": started, "finished_at": None, "today": today,
                   "due": [s["id"] for s in due], "sources": [], "new": 0, "updated": 0, "parsed": 0,
                   "errors": 0, "archive": None, "forced": bool(force)}
        if due:
            results: dict[str, dict] = {}
            workers = max(1, min(int(settings.get("fetch_workers") or 6), len(due)))
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = {ex.submit(_crawl_one, s, settings): s for s in due}
                for fut in as_completed(futs):
                    s = futs[fut]
                    try:
                        results[s["id"]] = fut.result()
                    except Exception as e:  # noqa: BLE001
                        results[s["id"]] = {"id": s["id"], "name": s["name"], "ok": False, "http_status": 0,
                                            "items": [], "error": f"{type(e).__name__}: {e}", "ms": 0, "parsed": 0}
            for s in due:
                r = results[s["id"]]
                new, upd = (0, 0)
                err = r.get("error") or ""
                if r["ok"]:
                    try:
                        new, upd = upsert_items(conn, s, r["items"], now_iso, today)
                    except Exception as e:  # noqa: BLE001
                        conn.rollback()
                        r["ok"] = False
                        err = f"db {type(e).__name__}: {str(e)[:160]}"
                total_seen = conn.execute("SELECT COUNT(*) c FROM intel WHERE source=?", (s["id"],)).fetchone()["c"]
                conn.execute(
                    """UPDATE sources_status SET ok=?, http_status=?, fetched_at=?,
                           last_success=COALESCE(?, last_success), last_error=?,
                           item_count=?, new_count=?, total_seen=?, parsed_count=?, ms=? WHERE id=?""",
                    (1 if r["ok"] else 0, r.get("http_status") or 0, now_iso,
                     now_iso if r["ok"] else None, err, len(r["items"]) if r["ok"] else 0, new, total_seen,
                     r.get("parsed") or 0, r.get("ms") or 0, s["id"]),
                )
                conn.commit()
                rec = {"id": s["id"], "name": s["name"], "ok": r["ok"], "http_status": r.get("http_status"),
                       "parsed": r.get("parsed", 0), "new": new, "updated": upd, "ms": r.get("ms", 0),
                       "error": err}
                summary["sources"].append(rec)
                summary["new"] += new
                summary["updated"] += upd
                summary["parsed"] += r.get("parsed", 0)
                if not r["ok"]:
                    summary["errors"] += 1
        summary["finished_at"] = iso_now()
        kv_set(conn, "last_crawl", summary)
        # 归档（哪怕没有到期源：若今日尚无归档且库里有数据，也生成）
        if write_archive_flag:
            idx = list_archives(settings)
            has_today = any(d["date"] == today for d in idx["dates"])
            if due or not has_today:
                summary["archive"] = write_archive(conn, settings, today=today, now_iso=summary["finished_at"])
        conn.close()
        with _state_lock:
            _state.update({"running": False, "phase": "idle", "finished_at": summary["finished_at"], "last": summary})
        return summary
    except Exception as e:  # noqa: BLE001
        with _state_lock:
            _state.update({"running": False, "phase": "error", "finished_at": iso_now(),
                           "last": {"ok": False, "error": f"{type(e).__name__}: {e}"}})
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    finally:
        _crawl_lock.release()


def scheduler_loop(settings: dict, stop_event: threading.Event) -> None:
    """后台调度：启动时抓到期源；之后每 tick 检查到期源与每日归档。"""
    tick = max(30, int(settings.get("scheduler_tick_sec") or 120))
    while not stop_event.is_set():
        try:
            conn = connect(db_path(settings))
            init_db(conn)
            sources_cfg = load_sources_config()
            sync_source_rows(conn, sources_cfg, settings)
            due = [s for s in sources_cfg.get("sources", []) if s.get("enabled") and s.get("kind") != "none" and source_due(conn, s)]
            archived = [r["date"] for r in conn.execute("SELECT date FROM archive_log").fetchall()]
            conn.close()
            now = now_local()
            today = now.strftime("%Y-%m-%d")
            need_archive = (today not in archived) and now.hour >= int(settings.get("daily_archive_hour") or 6)
            if due:
                run_crawl(force=False, settings=settings)
            elif need_archive:
                conn = connect(db_path(settings)); init_db(conn)
                has_items = conn.execute("SELECT COUNT(*) c FROM intel").fetchone()["c"] > 0
                if has_items:
                    write_archive(conn, settings, today=today)
                conn.close()
        except Exception as e:  # noqa: BLE001
            print(f"[scheduler] error: {type(e).__name__}: {e}", flush=True)
        stop_event.wait(tick)
