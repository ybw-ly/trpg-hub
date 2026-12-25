# -*- coding: utf-8 -*-
"""查看每个来源最新一条入库样本（调试/验收用）。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import intel  # noqa: E402

conn = intel.connect()
intel.init_db(conn)
for row in conn.execute("SELECT id FROM sources_status WHERE enabled=1 ORDER BY id").fetchall():
    src = row["id"]
    r = conn.execute("SELECT * FROM intel WHERE source=? ORDER BY id LIMIT 1", (src,)).fetchone()
    if not r:
        print(f"[{src}] (空)")
        continue
    it = intel.row_to_item(r)
    print(f"[{src}] {it['title'][:54]} | {it['author'][:20]} | {it['published_at']} | free={it['is_free']} | price={it['price']} | {it['tags'][:4]} | {it['url'][:78]}")
    print("      ", it["summary"][:140])
print("---- counts")
for row in conn.execute("SELECT source, COUNT(*) c, SUM(is_free) f FROM intel GROUP BY source ORDER BY c DESC").fetchall():
    print(f"  {row['source']:22s} {row['c']:4d}  free={row['f'] or 0}")
print("total", conn.execute("SELECT COUNT(*) c FROM intel").fetchone()["c"])
