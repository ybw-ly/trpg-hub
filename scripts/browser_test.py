# -*- coding: utf-8 -*-
"""Playwright（系统 Chrome）端到端验收：桌面 1600x1100 + 移动 390x844。
用法：C:\\py\\python.exe -X utf8 scripts\\browser_test.py [base_url]
输出：docs/shots/*.png、docs/browser_test_results.json
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8793"
ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "shots"
SHOTS.mkdir(parents=True, exist_ok=True)
RESULTS: list[dict] = []


def check(name: str, cond, detail: str = "") -> bool:
    RESULTS.append({"name": name, "pass": bool(cond), "detail": str(detail)[:300]})
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(detail)[:160]) if detail else ""), flush=True)
    return bool(cond)


def run() -> int:
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--no-proxy-server"])
        ctx = browser.new_context(viewport={"width": 1600, "height": 1100}, locale="zh-CN")
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)[:200]))
        page.on("console", lambda m: errors.append("console: " + m.text[:200]) if m.type == "error" and "Failed to load resource" not in m.text else None)

        # ---------------- 首页 ----------------
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_function("() => document.querySelector('#sLocal').textContent.trim() !== '—'", timeout=20000)
        check("home title", "跑团资料汇总站" in page.title(), page.title())
        check("home hero local items >= 2000", int(page.locator("#sLocal").inner_text()) >= 2000, page.locator("#sLocal").inner_text())
        check("home hero entries >= 20", int(page.locator("#sEntries").inner_text()) >= 20, page.locator("#sEntries").inner_text())
        check("home hero lantern == 44", page.locator("#sLantern").inner_text().strip() == "44", page.locator("#sLantern").inner_text())
        check("home hero notes == 22", page.locator("#sNotes").inner_text().strip() == "22", page.locator("#sNotes").inner_text())
        check("home hero intel > 300", int(page.locator("#sIntel").inner_text()) > 300, page.locator("#sIntel").inner_text())
        check("home entry cards >= 20", page.locator("#entryGrid .entry-card").count() >= 20, page.locator("#entryGrid .entry-card").count())
        check("home entry group chips >= 4", page.locator("#entryGroups .chip").count() >= 4, page.locator("#entryGroups .chip").count())
        check("home lantern chips visible", page.locator("#lanternUnits .unit-chip").count() >= 10, page.locator("#lanternUnits .unit-chip").count())
        page.locator("#lanternMore").click()
        check("home lantern expand to 44", page.locator("#lanternUnits .unit-chip").count() == 44, page.locator("#lanternUnits .unit-chip").count())
        check("home notes cards == 22", page.locator("#notesGrid .card").count() == 22, page.locator("#notesGrid .card").count())
        check("home tools cards >= 5", page.locator("#toolsGrid .card").count() >= 5, page.locator("#toolsGrid .card").count())
        page.wait_for_selector("#libList .item", timeout=20000)
        n_items = page.locator("#libList .item").count()
        check("home library initial 60 items", n_items == 60, n_items)
        check("home library count badge", "命中" in page.locator("#libCount").inner_text(), page.locator("#libCount").inner_text())
        check("home pager info page1", "第 1 /" in page.locator("#pgInfo").inner_text(), page.locator("#pgInfo").inner_text())

        # 筛选：类型=模组/冒险
        opt = page.locator("#fType option", has_text="模组/冒险").first.get_attribute("value")
        with page.expect_response(lambda r: "/api/local?" in r.url and "type=" in r.url, timeout=15000):
            page.select_option("#fType", opt)
        page.wait_for_timeout(300)
        check("home filter type badge all 模组/冒险", page.locator("#libList .item").count() > 0 and page.locator("#libList .item .badge.teal", has_text="模组/冒险").count() == page.locator("#libList .item").count(), page.locator("#libCount").inner_text())

        # 搜索：克苏鲁（配合重置）
        page.click("#fReset")
        page.wait_for_timeout(400)
        with page.expect_response(lambda r: "/api/local?" in r.url and "q=" in r.url, timeout=15000):
            page.fill("#fQ", "克苏鲁")
        page.wait_for_timeout(500)
        check("home search 克苏鲁 hits > 0", page.locator("#libList .item").count() > 0, page.locator("#libCount").inner_text())

        # 分页
        page.click("#fReset")
        page.wait_for_timeout(500)
        page.click("#pgNext")
        page.wait_for_timeout(600)
        check("home pager next -> page 2", "第 2 /" in page.locator("#pgInfo").inner_text(), page.locator("#pgInfo").inner_text())

        # 入口分组切换
        page.locator("#entryGroups .chip", has_text="匕首之心").click()
        page.wait_for_timeout(200)
        check("home entry group 匕首之心", 1 <= page.locator("#entryGrid .entry-card").count() <= 6, page.locator("#entryGrid .entry-card").count())
        page.locator("#entryGroups .chip", has_text="全部").click()
        href = page.locator("#entryGrid .entry-card a.btn").first.get_attribute("href")
        resp = page.request.get(BASE + href)
        check("home first entry opens via /files (200 html)", resp.status == 200 and "html" in (resp.headers.get("content-type") or ""), f"{href} -> {resp.status}")
        page.screenshot(path=str(SHOTS / "desktop-home.png"), full_page=False)

        # ---------------- 外部情报 ----------------
        page.goto(BASE + "/intel.html", wait_until="domcontentloaded")
        page.wait_for_selector("#intelList .item", timeout=20000)
        check("intel title", "外部情报流" in page.title(), page.title())
        check("intel total > 300", int(page.locator("#iTotal").inner_text()) > 300, page.locator("#iTotal").inner_text())
        check("intel free > 0", int(page.locator("#iFreeCount").inner_text()) > 0, page.locator("#iFreeCount").inner_text())
        n1 = page.locator("#intelList .item").count()
        check("intel initial 60 cards", n1 == 60, n1)
        check("intel more button visible", page.locator("#intelMore").is_visible())
        check("intel archive table has rows", page.locator("#archTable tbody tr").count() >= 1 and "天归档" in page.locator("#archCount").inner_text(), page.locator("#archCount").inner_text())

        # 来源筛选 cnmods
        with page.expect_response(lambda r: "/api/intel?" in r.url and "source=cnmods" in r.url, timeout=15000):
            page.select_option("#iSource", "cnmods")
        page.wait_for_timeout(400)
        cnt = page.locator("#intelList .item").count()
        check("intel source=cnmods filtered", cnt > 0 and page.locator("#intelList .item .badge", has_text="魔都TRPG").count() == cnt, f"cards={cnt}")
        # 重置 + 免费
        page.click("#iReset")
        page.wait_for_timeout(400)
        with page.expect_response(lambda r: "/api/intel?" in r.url and "free=1" in r.url, timeout=15000):
            page.check("#iFree")
        page.wait_for_timeout(400)
        cnt2 = page.locator("#intelList .item").count()
        check("intel free filter shows free badges", cnt2 > 0 and page.locator("#intelList .item:has(.badge.green)").count() == cnt2, f"cards={cnt2}")
        # 搜索
        page.click("#iReset")
        page.wait_for_timeout(400)
        with page.expect_response(lambda r: "/api/intel?" in r.url and "q=" in r.url, timeout=15000):
            page.fill("#iQ", "模组")
        page.wait_for_timeout(500)
        check("intel search 模组 hits > 0", page.locator("#intelList .item").count() > 0, page.locator("#intelPagerInfo").inner_text())
        # 加载更多
        page.click("#iReset")
        page.wait_for_timeout(500)
        page.click("#intelMore")
        page.wait_for_timeout(700)
        n2 = page.locator("#intelList .item").count()
        check("intel load more -> 120", n2 == 120, n2)
        check("intel updated text", "服务端生成" in page.locator("#intelUpdated").inner_text() or "最近抓取" in page.locator("#intelUpdated").inner_text(), page.locator("#intelUpdated").inner_text())
        page.screenshot(path=str(SHOTS / "desktop-intel.png"), full_page=False)

        # ---------------- 资源导航 ----------------
        page.goto(BASE + "/links.html", wait_until="domcontentloaded")
        page.wait_for_selector("#linksRoot .card", timeout=15000)
        check("links title", "资源导航" in page.title(), page.title())
        check("links total >= 40", int(page.locator("#lTotal").inner_text()) >= 40, page.locator("#lTotal").inner_text())
        check("links ok >= 35", int(page.locator("#lOk").inner_text()) >= 35, page.locator("#lOk").inner_text())
        check("links chips >= 7", page.locator("#catChips .chip").count() >= 7, page.locator("#catChips .chip").count())
        check("links cards rendered >= 30", page.locator("#linksRoot .card").count() >= 30, page.locator("#linksRoot .card").count())
        check("links status badges present", page.locator("#linksRoot .badge.green, #linksRoot .badge.rose").count() >= 30, page.locator("#linksRoot .badge.green, #linksRoot .badge.rose").count())
        page.locator("#catChips .chip", has_text="开放规则").click()
        page.wait_for_timeout(250)
        check("links category filter 开放规则", 5 <= page.locator("#linksRoot .card").count() <= 14, page.locator("#linksRoot .card").count())
        page.locator("#catChips .chip", has_text="全部").click()
        page.fill("#lQ", "github")
        page.wait_for_timeout(250)
        check("links search github hits > 0", page.locator("#linksRoot .card").count() > 0, page.locator("#linkCount").inner_text())
        page.fill("#lQ", "")
        page.wait_for_timeout(200)
        page.screenshot(path=str(SHOTS / "desktop-links.png"), full_page=False)

        # ---------------- 信源与 API ----------------
        page.goto(BASE + "/sources.html", wait_until="domcontentloaded")
        page.wait_for_selector("#srcTable tbody tr", timeout=15000)
        page.wait_for_timeout(300)
        rows = page.locator("#srcTable tbody tr").count()
        check("sources table rows >= 18", rows >= 18, rows)
        check("sources enabled stat", int(page.locator("#sEnabled").inner_text()) >= 15, page.locator("#sEnabled").inner_text())
        check("sources ok stat >= 12", int(page.locator("#sOk").inner_text()) >= 12, page.locator("#sOk").inner_text())
        check("sources api docs >= 10", page.locator("#apiList .api-row").count() >= 10, page.locator("#apiList .api-row").count())
        check("sources archive table rows", page.locator("#archTable tbody tr").count() >= 1, page.locator("#archTable tbody tr").count())
        txt = page.locator("#srcTable").inner_text()
        check("sources shows kickstarter blocked note", "Kickstarter" in txt and "受限" in txt, "")
        page.screenshot(path=str(SHOTS / "desktop-sources.png"), full_page=False)

        # ---------------- 移动端 ----------------
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="zh-CN", is_mobile=True, device_scale_factor=2)
        mp = mctx.new_page()
        m_errors: list[str] = []
        mp.on("pageerror", lambda e: m_errors.append(str(e)[:200]))
        for path, sel, shot in [("/", "#libList .item", "mobile-home.png"), ("/intel.html", "#intelList .item", "mobile-intel.png"),
                                ("/links.html", "#linksRoot .card", "mobile-links.png"), ("/sources.html", "#srcTable tbody tr", "mobile-sources.png")]:
            mp.goto(BASE + path, wait_until="domcontentloaded")
            mp.wait_for_selector(sel, timeout=20000)
            mp.wait_for_timeout(400)
            overflow = mp.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            check(f"mobile {path} no horizontal overflow", overflow <= 1, f"overflow={overflow}")
            if path in ("/", "/intel.html"):
                mp.screenshot(path=str(SHOTS / shot), full_page=False)
        check("mobile no pageerror", not m_errors, "; ".join(m_errors))
        mctx.close()

        check("desktop no console/page errors", not errors, "; ".join(errors[:4]))
        ctx.close()
        browser.close()

    passed = sum(1 for r in RESULTS if r["pass"])
    out = {"base": BASE, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "elapsed_sec": round(time.time() - t0, 1),
           "total": len(RESULTS), "passed": passed, "failed": len(RESULTS) - passed, "results": RESULTS}
    (ROOT / "docs" / "browser_test_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nE2E: {passed}/{len(RESULTS)} PASS in {out['elapsed_sec']}s")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(run())
