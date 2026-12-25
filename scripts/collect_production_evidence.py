# -*- coding: utf-8 -*-
"""采集 TRPG Hub 生产证据（可复跑）：进程/端口/配置/DB/归档/HTTP 探活/测试与 E2E 结果。输出 docs/PRODUCTION-EVIDENCE.json。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import intel  # noqa: E402

BASE = "http://127.0.0.1:8793"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def probe(path: str, timeout: float = 8.0) -> dict:
    t0 = time.time()
    try:
        with OPENER.open(BASE + path, timeout=timeout) as r:
            raw = r.read(200000)
            return {"status": r.status, "ct": r.headers.get("Content-Type", ""), "bytes": len(raw), "ms": round((time.time() - t0) * 1000, 1)}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "error": f"HTTP {e.code}", "ms": round((time.time() - t0) * 1000, 1)}
    except Exception as e:  # noqa: BLE001
        return {"status": 0, "error": f"{type(e).__name__}: {str(e)[:120]}", "ms": round((time.time() - t0) * 1000, 1)}


def main() -> int:
    settings = intel.load_settings()
    ev: dict = {"time": now(), "service": settings.get("service"), "version": settings.get("version"),
                "project_dir": str(ROOT), "host": settings.get("host"), "port": settings.get("port"),
                "public_host": settings.get("public_host")}
    # 进程 / 端口（PowerShell CIM）
    try:
        ps = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "$c=Get-NetTCPConnection -LocalPort 8793 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1; "
             "if($c){$p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$c.OwningProcess); "
             "[pscustomobject]@{pid=$c.OwningProcess;addr=$c.LocalAddress;port=$c.LocalPort;cmd=$p.CommandLine}|ConvertTo-Json -Compress}"],
            capture_output=True, text=True, timeout=20)
        ev["process"] = json.loads(ps.stdout.strip()) if ps.stdout.strip() else {"error": "not listening"}
    except Exception as e:  # noqa: BLE001
        ev["process"] = {"error": str(e)}
    # 配置
    ev["config"] = {
        "local_roots": json.loads((ROOT / "config" / "local_roots.json").read_text(encoding="utf-8")),
        "sources_enabled": [s["id"] for s in intel.load_sources_config()["sources"] if s.get("enabled")],
        "sources_disabled": [{"id": s["id"], "blocked": s.get("blocked")} for s in intel.load_sources_config()["sources"] if not s.get("enabled")],
        "intel_archive_dir": settings.get("intel_archive_dir"),
    }
    # 本地产物
    li = ROOT / "data" / "local_index.json"
    idx = json.loads(li.read_text(encoding="utf-8")) if li.exists() else {}
    ev["local_index"] = {"path": str(li), "bytes": li.stat().st_size if li.exists() else 0,
                         "generated_at": idx.get("generated_at"), "elapsed_sec": idx.get("elapsed_sec"),
                         "stats": idx.get("stats"), "lantern": {k: idx.get("lantern", {}).get(k) for k in ("ok", "port", "count", "checked_at")}}
    # 情报 DB 与源状态
    conn = intel.connect()
    intel.init_db(conn)
    total = conn.execute("SELECT COUNT(*) c FROM intel").fetchone()["c"]
    free = conn.execute("SELECT COUNT(*) c FROM intel WHERE is_free=1").fetchone()["c"]
    by_source = [dict(r) for r in conn.execute("SELECT source, COUNT(*) c, MIN(first_seen) f, MAX(last_seen) l FROM intel GROUP BY source ORDER BY c DESC").fetchall()]
    status = intel.source_status_rows(conn)
    last_crawl = intel.kv_get(conn, "last_crawl")
    archive_log = [dict(r) for r in conn.execute("SELECT * FROM archive_log ORDER BY date DESC").fetchall()]
    conn.close()
    ev["intel"] = {"db": str(intel.db_path(settings)), "total": total, "free": free, "by_source": by_source,
                   "sources": status, "last_crawl": last_crawl, "archive_log": archive_log,
                   "archive_dir_listing": []}
    ad = Path(settings.get("intel_archive_dir") or "")
    if ad.exists():
        for p in sorted(ad.rglob("*")):
            if p.is_file():
                st = p.stat()
                ev["intel"]["archive_dir_listing"].append({"path": str(p), "bytes": st.st_size, "mtime": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")})
    # 链接
    links = json.loads((ROOT / "config" / "links.json").read_text(encoding="utf-8"))
    ev["links"] = {"total": len(links["links"]), "ok": sum(1 for l in links["links"] if l.get("ok")),
                   "failed": [{"name": l["name"], "url": l["url"], "status": l.get("status_code"), "error": l.get("probe_error")} for l in links["links"] if not l.get("ok")],
                   "checked_at": max((l.get("checked_at") or "" for l in links["links"]), default="")}
    # HTTP 探活
    probes = {
        "home": probe("/"), "intel_page": probe("/intel.html"), "links_page": probe("/links.html"), "sources_page": probe("/sources.html"),
        "health": probe("/api/health"), "stats": probe("/api/stats"), "local": probe("/api/local?q=%E5%85%8B%E8%8B%8F%E9%B2%81&limit=5"),
        "entries": probe("/api/entries"), "links_api": probe("/api/links"), "intel": probe("/api/intel?limit=5"),
        "intel_sources": probe("/api/intel/sources"), "intel_archive": probe("/api/intel/archive"),
        "file_entry": probe("/files/trpg1214/%E5%BC%80%E5%9B%A2%E5%8C%8501/%E5%BC%80%E5%9B%A2%E7%9B%AE%E5%BD%95.html"),
        "file_forbidden_work": probe("/files/trpg1214/work/DW01/ui5.html"),
    }
    ev["http_probes"] = probes
    # 测试/E2E 结果文件
    for key, p in [("tests_e2e", ROOT / "docs" / "browser_test_results.json"), ("s4_eval", ROOT / "docs" / "s4_eval.json")]:
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            if key == "tests_e2e":
                ev[key] = {"total": d.get("total"), "passed": d.get("passed"), "failed": d.get("failed"), "time": d.get("time")}
            else:
                ev[key] = {"holdout_system_accuracy": d["holdout"]["system_accuracy"], "holdout_type_accuracy": d["holdout"]["type_accuracy"],
                           "negative_all_pass": d["negative_controls"]["all_pass"], "performance": d["performance"]}
    # 网关/子域状态（只读检查，不代表本站构建修改）
    subs = Path(r"<WORKSPACE>\有声书阅读器\web_player\web_auth\subdomains.json")
    try:
        sd = json.loads(subs.read_text(encoding="utf-8"))
        ev["gateway_subdomain"] = sd.get("trpg.example.com")
    except Exception as e:  # noqa: BLE001
        ev["gateway_subdomain"] = {"error": str(e)}
    ev["readme"] = str(ROOT / "README.md")
    out = ROOT / "docs" / "PRODUCTION-EVIDENCE.json"
    out.write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes); total_intel={total}; process={ev['process']}")
    print("probes:", {k: v.get("status") for k, v in probes.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
