# -*- coding: utf-8 -*-
"""跑团资料汇总站 · TRPG Hub —— 本地资料门户 + 外部情报流 + 资源导航 + 稳定 JSON API。

仅 Python 3.12 标准库。默认监听 127.0.0.1:8793；公网经 4180 网关鉴权（trpg.example.com, readonly）。
"""
from __future__ import annotations

import argparse
import json
import logging
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import intel as intel_mod  # noqa: E402
from server import translate as translate_mod  # noqa: E402

START_TS = time.time()
SETTINGS = intel_mod.load_settings()
HOST = SETTINGS.get("host", "127.0.0.1")
PORT = int(SETTINGS.get("port", 8793))
WEB_DIR = ROOT / "web"
LOG_PATH = ROOT / "data" / "server.log"
NO_FETCH = os.environ.get("TRPG_HUB_NO_FETCH") == "1"

_local_cache = {"mtime": None, "data": None}
_local_lock = threading.Lock()
_log = logging.getLogger("trpg_hub")


def setup_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    _log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    try:
        fh = RotatingFileHandler(LOG_PATH, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        _log.addHandler(fh)
    except Exception:
        pass
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    _log.addHandler(sh)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_local_index() -> dict:
    path = ROOT / SETTINGS.get("local_index", "data/local_index.json")
    try:
        mt = path.stat().st_mtime
    except OSError:
        return {"schema": "trpg-hub.local.v1", "stats": {}, "items": [], "entries": [], "notes": [], "tools": [],
                "lantern": {"ok": False, "units": [], "count": 0}, "error": f"缺少 {path}，请先运行 scripts/scan_local.py"}
    with _local_lock:
        if _local_cache["mtime"] != mt or _local_cache["data"] is None:
            _local_cache["data"] = json.loads(path.read_text(encoding="utf-8"))
            _local_cache["mtime"] = mt
        return _local_cache["data"]


def load_config(name: str) -> dict:
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def intel_conn():
    conn = intel_mod.connect(intel_mod.db_path(SETTINGS))
    intel_mod.init_db(conn)
    return conn


# ---------------------------------------------------------------- local 查询
def query_local(idx: dict, params: dict) -> dict:
    items = idx.get("items") or []
    q = (params.get("q") or "").strip()
    system = (params.get("system") or "").strip()
    typ = (params.get("type") or "").strip()
    lang = (params.get("lang") or "").strip()
    source = (params.get("source") or "").strip()
    ext = (params.get("ext") or "").strip().lower()
    top = (params.get("top") or "").strip()
    sort = (params.get("sort") or "").strip() or ("relevance" if q else "title")
    try:
        limit = max(1, min(int(params.get("limit") or 60), 200))
    except ValueError:
        limit = 60
    try:
        offset = max(0, int(params.get("offset") or 0))
    except ValueError:
        offset = 0
    tokens = [t.lower() for t in q.split()] if q else []

    def match(it: dict) -> bool:
        if system and it.get("system") != system:
            return False
        if typ and it.get("type") != typ:
            return False
        if lang and it.get("lang") != lang:
            return False
        if source and it.get("source") != source:
            return False
        if ext and it.get("ext") != ext:
            return False
        if top and it.get("top") != top:
            return False
        if tokens:
            hay = f"{it.get('title', '')} {it.get('rel', '')} {it.get('system', '')} {it.get('type', '')}".lower()
            for t in tokens:
                if t not in hay:
                    return False
        return True

    hit = [it for it in items if match(it)]

    def score(it: dict) -> int:
        if not tokens:
            return 0
        title = (it.get("title") or "").lower()
        s = 0
        for t in tokens:
            if t in title:
                s += 10
        return s

    if sort == "size":
        hit.sort(key=lambda it: (-it.get("size", 0), it.get("title", "")))
    elif sort == "mtime":
        hit.sort(key=lambda it: it.get("mtime") or "", reverse=True)
    elif sort == "relevance":
        hit.sort(key=lambda it: (-score(it), it.get("title", "")))
    else:
        hit.sort(key=lambda it: ((it.get("system") or ""), it.get("title") or ""))
    total = len(hit)
    page = hit[offset:offset + limit]
    return {"total": total, "limit": limit, "offset": offset, "sort": sort, "items": page}


# ---------------------------------------------------------------- HTTP Handler
class Handler(BaseHTTPRequestHandler):
    server_version = "TrpgHub/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: A003
        if self.path.startswith("/api/") or self.path.startswith("/files/"):
            return
        _log.info("%s %s", self.address_string(), fmt % args)

    # ---- 响应工具
    def _headers(self, status: int, ctype: str, length: int, cache: str = "no-store", extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()

    def _json(self, obj, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(body), extra={"Access-Control-Allow-Origin": "*"})
        if self.command != "HEAD":
            self.wfile.write(body)

    def _text(self, text: str, status: int = 200, ctype: str = "text/plain; charset=utf-8") -> None:
        body = text.encode("utf-8")
        self._headers(status, ctype, len(body))
        if self.command != "HEAD":
            self.wfile.write(body)

    def _bytes(self, body: bytes, status: int = 200, ctype: str = "application/json; charset=utf-8", cache: str = "no-store"):
        self._headers(status, ctype, len(body), cache=cache, extra={"Access-Control-Allow-Origin": "*"})
        if self.command != "HEAD":
            self.wfile.write(body)

    # ---- GET
    def do_GET(self):  # noqa: N802
        try:
            self._route_get()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:  # noqa: BLE001
            _log.exception("GET %s error", self.path)
            try:
                self._json({"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}, 500)
            except Exception:
                pass

    do_HEAD = do_GET

    def _route_get(self):
        u = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(u.path)
        params = {k: v[-1] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}

        if path.startswith("/files/"):
            return self._serve_file(path)
        if path == "/api/health":
            return self._api_health()
        if path == "/api/stats":
            return self._api_stats()
        if path == "/api/local":
            idx = load_local_index()
            res = query_local(idx, params)
            res.update({"ok": True, "generated_at": idx.get("generated_at"), "query": params})
            return self._json(res)
        if path == "/api/entries":
            idx = load_local_index()
            return self._json({"ok": True, "generated_at": idx.get("generated_at"), "entries": idx.get("entries") or [],
                               "lantern": idx.get("lantern") or {}, "notes": idx.get("notes") or [],
                               "tools": idx.get("tools") or []})
        if path == "/api/links":
            cfg = load_config("links.json")
            links = cfg.get("links") or []
            return self._json({"ok": True, "schema": "trpg-hub.links.v1", "categories": cfg.get("categories") or [],
                               "count": len(links), "ok_count": sum(1 for l in links if l.get("ok")),
                               "links": links})
        if path == "/api/intel":
            return self._api_intel(params)
        if path == "/api/intel/sources":
            return self._api_intel_sources()
        if path == "/api/intel/archive":
            conn = intel_conn()
            log_rows = [dict(r) for r in conn.execute("SELECT * FROM archive_log ORDER BY date DESC LIMIT 60").fetchall()]
            conn.close()
            return self._json({"ok": True, **intel_mod.list_archives(SETTINGS), "archive_log": log_rows})
        if path == "/api/refresh/status":
            return self._json({"ok": True, **intel_mod.get_refresh_status()})
        if path == "/api/background":
            uid = (params.get("id") or "").strip()
            if not uid:
                return self._json({"ok": False, "error": "id is required"}, 400)
            conn = intel_conn()
            try:
                row = conn.execute("SELECT * FROM intel WHERE uid=? OR CAST(id AS TEXT)=?", (uid, uid)).fetchone()
                if not row:
                    return self._json({"ok": False, "error": "item not found"}, 404)
                import ollama_bg
                material = (
                    f"标题：{row['title'] or ''}\n来源：{row['source_name'] or row['source'] or ''}\n"
                    f"类别：{row['category'] or ''}\n发布时间：{row['published_at'] or row['first_seen'] or ''}\n"
                    f"摘要：{(row['summary'] or '')[:1600]}"
                )
                res = ollama_bg.background_for(conn, "trpg:" + str(row["uid"] or uid), material, kind="跑团 / TRPG 情报")
                if res.get("ok"):
                    res["id"] = row["uid"] or uid
                return self._json(res, 200 if res.get("ok") else 503)
            finally:
                conn.close()
        if path in ("/", "/index.html"):
            return self._serve_static("index.html")
        if path in ("/intel.html", "/links.html", "/sources.html", "/favicon.svg", "/styles.css",
                    "/app.js", "/intel.js", "/links.js", "/sources.js", "/common.js", "/share-card.js"):
            return self._serve_static(path.lstrip("/"))
        return self._json({"ok": False, "error": "not found", "path": path}, 404)

    # ---- POST
    def do_POST(self):  # noqa: N802
        try:
            u = urllib.parse.urlsplit(self.path)
            path = u.path
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(min(length, 1_000_000)) if length > 0 else b""
            if path == "/api/translate":
                try:
                    body = json.loads(raw.decode("utf-8", "replace")) if raw else {}
                except Exception:
                    body = {}
                text = str(body.get("text") or "").strip()
                if not text:
                    return self._json({"ok": False, "error": "text is required"}, 400)
                conn = intel_conn()
                try:
                    res = translate_mod.translate_text(conn, text, str(body.get("target") or "zh-CN"))
                finally:
                    conn.close()
                return self._json(res, 200 if res.get("ok") else 503)
            if path == "/api/refresh":
                if NO_FETCH:
                    return self._json({"ok": False, "error": "fetch_disabled", "detail": "TRPG_HUB_NO_FETCH=1"}, 503)
                body = {}
                if raw:
                    try:
                        body = json.loads(raw.decode("utf-8", "replace"))
                    except Exception:
                        body = {}
                st = intel_mod.get_refresh_status()
                if st.get("running"):
                    return self._json({"ok": False, "error": "busy", "status": st}, 409)
                only = body.get("sources") if isinstance(body.get("sources"), list) else None
                force = bool(body.get("force", True))

                def work():
                    intel_mod.run_crawl(force=force, only=only, settings=SETTINGS)
                threading.Thread(target=work, name="manual-refresh", daemon=True).start()
                return self._json({"ok": True, "started": True, "force": force, "only": only}, 202)
            return self._json({"ok": False, "error": "not found"}, 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:  # noqa: BLE001
            _log.exception("POST error")
            try:
                self._json({"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}, 500)
            except Exception:
                pass

    # ---- API 实现
    def _api_health(self):
        conn = intel_conn()
        total = conn.execute("SELECT COUNT(*) c FROM intel").fetchone()["c"]
        ok_src = conn.execute("SELECT COUNT(*) c FROM sources_status WHERE enabled=1 AND ok=1").fetchone()["c"]
        en_src = conn.execute("SELECT COUNT(*) c FROM sources_status WHERE enabled=1").fetchone()["c"]
        last = intel_mod.kv_get(conn, "last_crawl")
        last_archive = conn.execute("SELECT date, updated_at FROM archive_log ORDER BY date DESC LIMIT 1").fetchone()
        conn.close()
        idx = load_local_index()
        st = idx.get("stats") or {}
        self._json({
            "ok": True, "service": SETTINGS.get("service", "trpg-hub"), "name": SETTINGS.get("name"),
            "version": SETTINGS.get("version"), "time": now_iso(), "uptime_sec": int(time.time() - START_TS),
            "host": HOST, "port": PORT, "public_host": SETTINGS.get("public_host"),
            "db": True, "fetch_enabled": not NO_FETCH,
            "local": {"items": st.get("items", 0), "entries": st.get("entries", 0),
                      "lantern_units": st.get("lantern_units", 0), "notes": st.get("notes", 0),
                      "generated_at": idx.get("generated_at")},
            "intel": {"items": total, "sources_enabled": en_src, "sources_ok": ok_src,
                      "last_crawl_at": (last or {}).get("finished_at") if isinstance(last, dict) else None,
                      "last_archive_date": last_archive["date"] if last_archive else None,
                      "archive_dir": SETTINGS.get("intel_archive_dir")},
        })

    def _api_stats(self):
        idx = load_local_index()
        conn = intel_conn()
        total = conn.execute("SELECT COUNT(*) c FROM intel").fetchone()["c"]
        by_source = {r["source"]: r["c"] for r in conn.execute("SELECT source, COUNT(*) c FROM intel GROUP BY source ORDER BY c DESC").fetchall()}
        by_category = {r["category"]: r["c"] for r in conn.execute("SELECT category, COUNT(*) c FROM intel GROUP BY category ORDER BY c DESC").fetchall()}
        free = conn.execute("SELECT COUNT(*) c FROM intel WHERE is_free=1").fetchone()["c"]
        en = conn.execute("SELECT COUNT(*) c FROM sources_status WHERE enabled=1").fetchone()["c"]
        ok = conn.execute("SELECT COUNT(*) c FROM sources_status WHERE enabled=1 AND ok=1").fetchone()["c"]
        latest_pub = conn.execute("SELECT MAX(COALESCE(published_at, first_seen)) m FROM intel").fetchone()["m"]
        last = intel_mod.kv_get(conn, "last_crawl")
        conn.close()
        self._json({"ok": True, "generated_at": now_iso(), "local": idx.get("stats") or {},
                    "intel": {"total": total, "free": free, "sources_enabled": en, "sources_ok": ok,
                              "by_source": by_source, "by_category": by_category, "latest_at": latest_pub,
                              "last_crawl": last},
                    "local_index_generated_at": idx.get("generated_at")})

    def _api_intel(self, params: dict):
        conn = intel_conn()
        try:
            res = intel_mod.query_intel(
                conn,
                q=params.get("q", ""), source=params.get("source", ""), category=params.get("category", ""),
                tag=params.get("tag", ""), lang=params.get("lang", ""), date=params.get("date", ""),
                since=params.get("since", ""), until=params.get("until", ""),
                free=str(params.get("free", "")).lower() in ("1", "true", "yes"),
                order=params.get("order", "published") or "published",
                limit=params.get("limit", 100) or 100, offset=params.get("offset", 0) or 0,
            )
        except ValueError as e:
            conn.close()
            return self._json({"ok": False, "error": f"bad param: {e}"}, 400)
        conn.close()
        self._json({"ok": True, **res})

    def _api_intel_sources(self):
        conn = intel_conn()
        rows = intel_mod.source_status_rows(conn)
        last = intel_mod.kv_get(conn, "last_crawl")
        conn.close()
        enabled = [r for r in rows if r["enabled"]]
        self._json({"ok": True, "schema": "trpg-hub.intel.sources.v1", "generated_at": now_iso(),
                    "summary": {"configured": len(rows), "enabled": len(enabled),
                                "ok": sum(1 for r in enabled if r["ok"] == 1),
                                "errors": sum(1 for r in enabled if r["ok"] == 0),
                                "never_fetched": sum(1 for r in enabled if r["ok"] is None)},
                    "refresh_status": intel_mod.get_refresh_status(), "last_crawl": last, "sources": rows})

    # ---- 静态文件与本地文件路由
    def _serve_static(self, name: str):
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+", name) or ".." in name:
            return self._json({"ok": False, "error": "bad name"}, 400)
        p = (WEB_DIR / name).resolve()
        if not p.is_file():
            return self._json({"ok": False, "error": "not found"}, 404)
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        body = p.read_bytes()
        self._headers(200, ctype, len(body), cache="no-cache")
        if self.command != "HEAD":
            self.wfile.write(body)

    def _serve_file(self, path: str):
        rel_all = path[len("/files/"):]
        root_id, _, rel = rel_all.partition("/")
        cfg = load_config("local_roots.json")
        spec = (cfg.get("file_roots") or {}).get(root_id)
        if not spec or not rel:
            return self._json({"ok": False, "error": "unknown root"}, 404)
        parts = [p for p in rel.replace("\\", "/").split("/") if p]
        if any(p in ("..", ".") or p.startswith(".") or p.startswith("~") for p in parts) or "\x00" in rel:
            return self._json({"ok": False, "error": "forbidden path"}, 403)
        if len(parts) > 1 and parts[0] in ("work", "_备份独有51文件-20261216") or parts[0].startswith("备份-"):
            return self._json({"ok": False, "error": "forbidden top"}, 403)
        allow_top = spec.get("allow_top")
        if allow_top and parts[0] not in allow_top:
            return self._json({"ok": False, "error": "top not allowed"}, 403)
        root = Path(spec["path"]).resolve()
        target = (root.joinpath(*parts)).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            return self._json({"ok": False, "error": "forbidden"}, 403)
        if not target.is_file():
            return self._json({"ok": False, "error": "not found"}, 404)
        # gassets 只开放素材，不递归暴露情报归档（体积/隐私考虑，默认仍在同盘）
        try:
            rel_target = str(target.relative_to(root)).replace("\\", "/")
        except ValueError:
            rel_target = ""
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix.lower() in (".md", ".csv", ".txt", ".json"):
            ctype = "text/plain; charset=utf-8"
        size = target.stat().st_size
        self._headers(200, ctype, size, cache="private, max-age=300",
                      extra={"Content-Disposition": "inline"})
        if self.command == "HEAD":
            return
        with open(target, "rb") as f:
            while True:
                chunk = f.read(256 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)


def scheduler_thread(stop_event: threading.Event) -> None:
    try:
        intel_mod.scheduler_loop(SETTINGS, stop_event)
    except Exception as e:  # noqa: BLE001
        _log.exception("scheduler crashed: %s", e)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> int:
    global HOST, PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--no-scheduler", action="store_true")
    args = ap.parse_args()
    HOST, PORT = args.host, args.port
    setup_logging()
    # 初始化 DB + 同步源状态
    try:
        conn = intel_conn()
        intel_mod.sync_source_rows(conn, intel_mod.load_sources_config(), SETTINGS)
        conn.close()
    except Exception as e:  # noqa: BLE001
        _log.exception("init db failed: %s", e)
    idx = load_local_index()
    st = idx.get("stats") or {}
    _log.info("starting %s v%s on http://%s:%s (local items=%s, fetch=%s)", SETTINGS.get("service"),
              SETTINGS.get("version"), HOST, PORT, st.get("items", 0), "on" if not NO_FETCH else "off")
    stop_event = threading.Event()
    if not NO_FETCH and not args.no_scheduler and SETTINGS.get("intel_scheduler", True):
        threading.Thread(target=scheduler_thread, args=(stop_event,), name="intel-scheduler", daemon=True).start()
    httpd = Server((HOST, PORT), Handler)
    print(f"TRPG Hub listening on http://{HOST}:{PORT}/", flush=True)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
