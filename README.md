# 跑团资料汇总站 · TRPG Hub

> **2026-12-20 六站更新**　[本机入口](http://127.0.0.1:8793/) · [逐源审计](../deliverables/intel-suite-20261220/report.html) · [界面预览](../deliverables/intel-suite-20261220/preview.html)
>
> 配置 27 个来源，启用 25 个。本轮新增 9 个，包括Kobold Press、The Alexandrian、Modiphius Entertainment、Gnome Stew、Tabletop Gaming News · RPG、Cannibal Halfling Gaming、Monte Cook Games、Sly Flourish、World Anvil Blog。本轮只扩充外部情报订阅。本地书库、开团文件和资料导航保持独立。没有发布日期的项目只标收录时间。
>
> 默认使用浅色报刊版式，可在页首切换深色。选择「信源体检」查看本站最近采集状态，按异常、新增、变更或停用筛选。文末旧版实测数字仅对应各自的测试时间。[界面维护说明](../tools/intel-suite/README.md)

> 本地跑团资料统一门户 + 外部 TRPG 情报流 + 资源导航 + 稳定 JSON API。
> 一个 Python 3.12 标准库进程 + SQLite(WAL) + 原生 JS 前端，无 npm、无构建步骤、无外部 CDN/字体；默认只监听 `127.0.0.1:8793`。

![资料门户](docs/shots/desktop-home.png)

| 外部情报流 | 资源导航 |
|---|---|
| ![外部情报](docs/shots/desktop-intel.png) | ![资源导航](docs/shots/desktop-links.png) |

| 信源与 API | 移动端 |
|---|---|
| ![信源](docs/shots/desktop-sources.png) | ![移动端](docs/shots/mobile-home.png) |

---

## 1. 立即使用

```text
双击 <WORKSPACE>\agentworkplace3\trpg-hub\start.vbs     # 无窗口后台启动（C:\py\pythonw.exe）
或    <WORKSPACE>\agentworkplace3\trpg-hub\run.bat      # 前台运行，看输出
或    C:\py\python.exe -X utf8 <WORKSPACE>\agentworkplace3\trpg-hub\server\app.py --port 8793
```

| 项 | 值 |
|---|---|
| 监听端口 | **127.0.0.1:8793**（仅回环） |
| 本机首页 | <http://127.0.0.1:8793/> |
| 外部情报流 | <http://127.0.0.1:8793/intel.html> |
| 资源导航 | <http://127.0.0.1:8793/links.html> |
| 信源健康 / API 文档 | <http://127.0.0.1:8793/sources.html> |
| 健康检查 | `curl http://127.0.0.1:8793/api/health` |
| 稳定情报 API | `curl http://127.0.0.1:8793/api/intel?limit=5` |
| 运行日志 | `<WORKSPACE>\agentworkplace3\trpg-hub\data\server.log`（2MB × 3 轮转） |
| 数据库 | `data\intel.db`（WAL） |
| 本地资料索引 | `data\local_index.json`（只读扫描产物，1.5MB） |
| 每日抓取归档目录 | **`<DRIVE>\03-Assets\G-跑团素材\trpg-intel-archive\`** |
| 依赖 | 仅 Python 3.12 标准库（`C:\py\python.exe`）；浏览器端零外部请求 |
| 凭据 | 无（所有情报源均为公开免登录 RSS/API/页面；不调用任何 LLM/付费接口） |

启动后后台调度线程立即抓取到期信源（首启全量约 20 秒），之后每 120 秒巡检一次：按各源 `refresh_minutes` 到期抓取；每天 06:00 后若当日尚无归档则补写当日归档。

---

## 2. 页面

| 页面 | 路径 | 内容 |
|---|---|---|
| 资料门户 | `/` | 六项总览统计；**开团入口** 28 个（母舰开团包 01/02、全场景版、分层版、母舰复核版、匕首之心 01/02、DND 龙金之劫、无法入眠、高危差事资料库 v2.1/v2）；**LanternTable 44 个团**（只读）；**本地资料库 2064 条**（搜索 + 来源/规则系统/类型/语言/格式筛选 + 排序 + 分页）；**织笔记 22 篇**；本机工具 6 个 |
| 外部情报流 | `/intel.html` | 搜索、来源/类别/时间窗/排序/仅免费筛选、加载更多；每日归档列表；「立即刷新信源」（POST，网关只读账号会收到 403 提示） |
| 资源导航 | `/links.html` | 7 大类 48 个外部公开资源：名称/简介/标签/域名/语言 + 最近一次自动探测状态（状态码、直连或代理、时间）；可按分类/关键词/仅可达筛选 |
| 信源健康与 API | `/sources.html` | 27 个信源（25 启用，Kickstarter 与 Dicebreaker 停用）状态/条数/新增/耗时/最近成功/错误；归档清单；11 条 API 速查 |

> 默认浅色，可从页首切换为深色。资料门户、外部情报、资源导航和信源页共用导航与主题。

---

## 3. 本地资料盘点（只读扫描）

扫描脚本：`scripts\scan_local.py`（8.3 秒，**不改原文件**）。索引字段：`id/root/source/rel/top/name/title/ext/size/mtime/system/type/lang/url`。

| 来源 | 路径 | 文件数 | 体积 |
|---|---|---|---|
| 电子书·桌游（主库） | `<DRIVE>\02-Books\电子书\桌游` | 1685 | 15.32 GB |
| EPUB书库·桌游（转换版） | `<DRIVE>\02-Books\EPUB书库\桌游` | 312 | 4.85 GB |
| G-跑团素材 | `<DRIVE>\03-Assets\G-跑团素材`（排除 `trpg-intel-archive`） | 67 | 0.81 GB |
| **合计** | | **2064** | **20.98 GB** |

- 规则系统归类（规则关键词 + 顶层目录）：D&D/龙与地下城、COC/克苏鲁的呼唤、赛博朋克RED、母舰/Mothership、匕首之心/Daggerheart、Delta Green/绿色三角洲、World of Darkness、三界宙/Cosmere、Pathfinder 等 15 类；无把握归 `其他/未分类`（928 条，不臆测）。
- 类型：模组/冒险、规则书/核心、人物卡/表单、地图/图片、设定集/世界观、合集/归档、素材/工具、视频、音频、文档/其他、压缩包/未分类。
- 语言：中文 / 英文 / 日文。
- 开团入口 28 个：`config\local_roots.json` 的 `entries`（12 个主入口）+ 自动发现（母舰复核版 10 个监守台、匕首之心 4 个主持台等）；全部经 `/files/trpg1214/...` 只读直开原 HTML（保留相对路径的场景图/脚本）。
- LanternTable：运行时读取本机 `http://127.0.0.1:57250/entryUnits`（只读 GET，44 个团；平台未启动时降级为空并提示）；入口 `http://127.0.0.1:57250/entry` 仅本机可开。
- 织笔记：`<WORKSPACE>\NoteVault\跑团模组`（17）+ `<WORKSPACE>\NoteVault\希尔凡跑团`（5）= 22 篇 `.weave.json` 元数据索引；实际查看走本机织 `http://127.0.0.1:5179/`。

**只读文件路由白名单**：`ebook` / `epub` / `gassets` / `trpg1214`（仅 `开团包01`、`开团包02`、`全场景版`、`分层版`、`母舰复核版-1215`、`匕首之心01`、`匕首之心02`、`DND长战役`、`无法入眠·三圈水印` 与 8 个盘点 CSV/MD；**禁止 `work/`、`备份-*`、`_备份*`**）/ `highrisk-v21` / `highrisk-v2`。拒绝 `..`、隐藏文件、符号链接逃逸（实测 403）。

---

## 4. 外部情报源（25 启用，2 停用）

配置：`config\sources.json`；首轮实测 2026-12-20 13:13，**17/17 启用源 OK，397 条**（跨源同 URL 合并去重，0 重复；其中免费/开源/PWYW 171 条），耗时约 21 秒（6 线程并发）。

| 信源 | 类别 | 接入方式 | 通道 | 首轮条数 | 备注 |
|---|---|---|---|---|---|
| 魔都TRPG · 最新模组 | 中文模组 | 公开 JSON `https://www.cnmods.net/prod-api/index.do` | 直连 | 24 | `latestModuleList + commandModuleList`（去重后 24），含版本/年代/人数/时长标签 |
| 骰声回响 Dicecho · 最新/热门 | 中文模组 | 首页 SSR HTML 卡片解析 | 直连 | 23 | 标题/规则/作者/评分/详情链接 |
| DriveThruRPG · 新品 RSS | 新品上架 | `https://www.drivethrurpg.com/rss.php` | 直连 | 25 | 解析 Publisher/Price，$0/PWYW 标免费 |
| DMs Guild · 新品 RSS | 新品上架 | `https://www.dmsguild.com/rss.php` | 直连 | 25 | 同 DTRPG 格式（首页 403 但 rss 可抓） |
| Storytellers Vault · 新品 RSS | 新品上架 | `https://www.storytellersvault.com/rss.php` | 直连 | 25 | WoD 社区内容 |
| itch.io · 桌游/Tabletop 最新 | 独立/免费 | `https://itch.io/games/tag-tabletop/newest.xml` | 代理 7897 | 11 | 标题标签 + 关键词过滤（残留少量卡牌/桌游） |
| itch.io · Tabletop RPG 最新 | 独立/免费 | `https://itch.io/games/tag-tabletop-rpg/newest.xml` | 代理 7897 | 34 | 与上源同 URL 去重合并（解析 36，2 条与他源重复） |
| itch.io · OSR 最新 | 独立/免费 | `https://itch.io/games/tag-osr/newest.xml` | 代理 7897 | 29 | 同上（解析 36，7 条与他源重复） |
| EN World · 新闻 RSS | 行业新闻 | `https://www.enworld.org/forums/-/index.rss` | 直连 | 40 | 论坛/新闻混合，含少量闲聊帖 |
| Geek Native · RSS | 行业新闻 | `https://www.geeknative.com/feed/` | 直连 | 10 | |
| Rascal News · RSS | 行业新闻 | `https://rascal.news/feed/` | 直连 | 15 | |
| Dicebreaker · RSS | 行业新闻 | `https://www.dicebreaker.com/feed` | 直连 | 30 | 部分文章日期较旧（源站 feed 现状） |
| ICv2 · RSS | 行业新闻 | `https://icv2.com/rss` | 直连 | 30 | 产业新闻 |
| Humble Bundle · Books 相关 | 捆绑包/折扣 | 页面内嵌产品 JSON（`/books/`） | 直连 | 7 | 按 TRPG/RPG 关键词过滤（Dune RPG、13th Age、Draco Dossier 等） |
| Bundle of Holding · 当前包 | 捆绑包/折扣 | 首页 `og:` + `/presents/*` 链接 | 直连 | 9 | 当前主包 Rogue Trader + 多包 |
| GitHub · topic:trpg | 开源素材/工具 | GitHub Search API（匿名） | 直连 | 30 | 最近推送；星数/语言/主题 |
| GitHub · topic:tabletop-rpg | 开源素材/工具 | GitHub Search API（匿名） | 直连 | 30 | 同上 |


**每日抓取归档（目录约定：`<DRIVE>\03-Assets\G-跑团素材`）**：

```text
<DRIVE>\03-Assets\G-跑团素材\trpg-intel-archive\
├─ 2026-12-20\
│  ├─ items.json     # 与 /api/intel 同结构（schema=trpg-hub.intel.v1）+ date + counts{sources}
│  ├─ digest.md      # 人读日报：按来源分组的标题链接列表
│  └─ meta.json      # 归档元数据 + 各源状态
├─ latest.json       # 最近一次归档快照（= 当日 items.json）
└─ index.json        # 所有归档日期索引（schema=trpg-hub.intel.archive-index.v1）
```

- 服务端每次抓取完成即写入当日归档；后台线程每天 `daily_archive_hour`（06:00）后检查当日归档是否缺失并补齐。
- 手动跑一轮：`C:\py\python.exe -X utf8 -c "import sys; sys.path.insert(0, r'<WORKSPACE>\agentworkplace3\trpg-hub'); from server import intel; print(intel.run_crawl(force=True)['archive'])"`
  （或 `POST /api/refresh`）。
- 每日抓取程序读取入口：`GET http://127.0.0.1:8793/api/intel?date=YYYY-MM-DD&limit=500`（经网关需登录 Cookie；本机直读无需）。

---

## 5. API 一览

全部 `GET`（除 `POST /api/refresh`）。本机 `http://127.0.0.1:8793`；公网经 4180 网关需登录 Cookie（未登录 HTML 302 `/auth/login`，`/api/*` 401）。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务/版本/运行时长/端口；本地条目/入口/团/笔记数；情报条数/启用源/正常源/最近抓取/最近归档日 |
| GET | `/api/stats` | 本地统计（`by_source/by_system/by_type/by_lang/by_ext/by_top`，`by_source` 含 count/bytes）+ 情报统计（total/free/sources_enabled/sources_ok/by_source/by_category/latest_at/last_crawl） |
| GET | `/api/local` | 参数：`q`（空格分词 AND，匹配 title/rel/system/type）、`source`、`system`、`type`、`lang`、`ext`、`top`、`sort=relevance\|title\|size\|mtime`、`limit`(≤200 默认 60)、`offset` → `{ok,total,limit,offset,sort,items[]}` |
| GET | `/api/entries` | `{entries[], lantern{ok,port,entry_url,count,units[]}, notes[], tools[]}` |
| GET | `/api/links` | 资源导航：`{schema:"trpg-hub.links.v1", categories[], count, ok_count, links[]}`，每条含 `status_code/ok/via/checked_at/probe_error` |
| GET | **`/api/intel`** | **稳定情报 API**（见下） |
| GET | `/api/intel/sources` | 信源健康：summary + refresh_status + last_crawl + sources[]（含 disabled/blocked 源） |
| GET | `/api/intel/archive` | 归档：archive_dir/exists/dates[]/latest/archive_log[] |
| POST | `/api/refresh` | 触发后台抓取；body 可选 `{"force":true,"sources":["cnmods"]}`；本机可用，公网非管理员 403；运行中 409；`TRPG_HUB_NO_FETCH=1` 时 503 |
| GET | `/api/refresh/status` | `{running,phase,started_at,finished_at,last{...}}` |
| GET/HEAD | `/files/<root>/<path>` | 只读直开本地文件（root 见 §3 白名单；`Content-Disposition: inline`；无目录列表） |

### `/api/intel` 稳定结构（`schema: "trpg-hub.intel.v1"`）

查询参数：

| 参数 | 说明 |
|---|---|
| `q` | 空格分词 AND：匹配 title/summary/author/tags/source_name |
| `source` | 信源 id（`cnmods`/`dicecho`/`drivethrurpg`/`dmsguild`/`storytellersvault`/`itch-tabletop`/`itch-ttrpg`/`itch-osr`/`enworld`/`geeknative`/`rascal`/`dicebreaker`/`icv2`/`humble`/`boh`/`github-trpg`/`github-tabletop-rpg`） |
| `category` | `中文模组` / `新品上架` / `独立/免费` / `行业新闻` / `捆绑包/折扣` / `开源素材/工具` / `众筹` |
| `tag` / `lang` | 标签精确匹配（如 `coc7th`）/ 语言 `zh`/`en` |
| `date` | `YYYY-MM-DD`：匹配 `first_seen` 或 `published_at` 当日 |
| `since` / `until` | ISO 时间：按 `COALESCE(published_at, first_seen)` 过滤（UI 时间窗用 `since`） |
| `free=1` | 仅免费 / PWYW / 开源 |
| `order` | `published`（默认，按发布时间降序、缺失回退 first_seen）/ `first_seen` / `title` |
| `limit` / `offset` | `limit` 1–500（默认 100），`offset` ≥0 |

响应：

```json
{
  "ok": true,
  "schema": "trpg-hub.intel.v1",
  "generated_at": "2026-12-20T13:10:00+08:00",
  "query": {"q": "", "source": "", "category": "", "tag": "", "lang": "", "date": "", "since": "", "until": "", "free": false, "order": "published", "limit": 100, "offset": 0},
  "counts": {"total": 397, "filtered": 397, "returned": 100, "by_source": {"enworld": 40}, "by_category": {"行业新闻": 125}, "all_by_category": {}},
  "sources": [{"id": "cnmods", "name": "魔都TRPG · 最新模组", "category": "中文模组", "lang": "zh", "enabled": true, "ok": 1, "http_status": 200, "fetched_at": "...", "last_success": "...", "item_count": 24, "new_count": 24, "last_error": "", "blocked": ""}],
  "items": [{
    "id": 1, "uid": "u0123456789abcdef0123", "source": "cnmods", "source_name": "魔都TRPG · 最新模组",
    "category": "中文模组", "title": "血之爱", "url": "https://www.cnmods.net/#/moduleDetail?keyId=5108",
    "summary": "…", "author": "白昼", "published_at": "2026-12-16T00:00:00+08:00",
    "first_seen": "2026-12-20T13:09:30+08:00", "last_seen": "…", "archived_date": "2026-12-20",
    "tags": ["coc7th", "当代", "线性", "3-3人", "中文模组"], "lang": "zh", "price": "", "is_free": true, "extra": {"keyId": 5108, "version": "coc7th"}
  }]
}
```

稳定性承诺：`schema`/字段名/类型在 v1 内不变；新增字段只增不改；`uid` 以规范化 URL（去 `#` 后）sha1 生成，跨来源同链接合并为一条。示例：

```bash
curl "http://127.0.0.1:8793/api/intel?limit=5"
curl "http://127.0.0.1:8793/api/intel?source=cnmods&date=2026-12-20"
curl "http://127.0.0.1:8793/api/intel?category=新品上架&free=1&limit=50"
curl "http://127.0.0.1:8793/api/intel?q=克苏鲁&since=2026-12-13T00:00:00%2B08:00"
```

---

## 6. 架构与目录

```text
<WORKSPACE>\agentworkplace3\trpg-hub\
├─ start.vbs / run.bat             无窗口后台启动 / 前台运行
├─ config\
│  ├─ settings.json                端口 8793、代理 127.0.0.1:7897、DB/索引路径、归档目录、调度参数、LanternTable 端口
│  ├─ local_roots.json             3 个资料库根 + 6 个 /files 路由根 + 12 个主入口
│  ├─ sources.json                 27 个情报源（25 启用，2 停用）
│  └─ links.json                   7 类 48 个外部资源导航 + 探测状态字段
├─ server\
│  ├─ app.py                       HTTP 服务（ThreadingHTTPServer，/api/* + /files/* + web 静态）
│  └─ intel.py                     抓取（直连/代理回退）/ 8 种解析器 / SQLite / 查询 / 归档 / 调度
├─ scripts\
│  ├─ scan_local.py                扫描 I 盘资料 + LanternTable + 织笔记 → data\local_index.json
│  ├─ check_links.py               探测 48 个外部链接并回写 links.json 状态
│  ├─ s4_eval.py                   留出集/负对照/重复检查/性能计时 → docs\s4_eval.json
│  ├─ browser_test.py              Playwright 系统 Chrome E2E（桌面+移动）→ docs\browser_test_results.json
│  ├─ probe_sources.py / probe_samples.py / inspect_intel.py   源探测与调试工具
│  └─ collect_production_evidence.py                           生产证据采集（可复跑）
├─ tests\test_core.py              21 项：解析器单元 + 存储/归档 + HTTP 集成（独立端口 18793）
├─ web\                            index.html / intel.html / links.html / sources.html + common.js/app.js/intel.js/links.js/sources.js + styles.css + favicon.svg
├─ data\                           intel.db（WAL）、local_index.json、server.log
└─ docs\                           shots\*.png、browser_test_results.json、s4_eval.json、probe_sources.json、PRODUCTION-EVIDENCE.json
```

数据流：`config\sources.json` → `intel.py` 并发抓取（每源按 `prefer` 先直连或代理，403/429/5xx/网络错误自动换另一条通道）→ 8 种解析器归一化 → SQLite `intel`（uid 去重，`sources_status` 记录每源健康）→ `write_archive()` 写每日归档 → `/api/intel` 查询 → 前端渲染。本地资料由 `scan_local.py` 离线扫描成 JSON，`app.py` 按 mtime 热加载缓存在内存。

---

## 7. 配置与扩展

- **加情报源**：在 `config\sources.json` 增一条（`id/name/kind/category/lang/url/prefer/enabled/refresh_minutes/max_items/home/note`）；`kind` 支持 `rss`、`dtrpg_rss`、`cnmods_api`、`dicecho_html`、`itch_xml`、`humble_books`、`boh_html`、`github_search`；然后 `POST /api/refresh` 或重启。
- **加导航**：编辑 `config\links.json` 后跑 `check_links.py` 刷新状态字段。
- **加本地资料库/入口**：编辑 `config\local_roots.json`（`library_roots` / `file_roots` / `entries`）→ 重跑 `scan_local.py`（LanternTable 列表也在这一步刷新）。
- **禁抓取模式**（测试/离线）：环境变量 `TRPG_HUB_NO_FETCH=1`（不启动调度，`POST /api/refresh` 返回 503）。

---

## 8. 运维、备份与回退

- **当前进程**：`C:\py\pythonw.exe -X utf8 <WORKSPACE>\agentworkplace3\trpg-hub\server\app.py`，监听 `127.0.0.1:8793`（PID 见 `docs\PRODUCTION-EVIDENCE.json` 或 `Get-NetTCPConnection -LocalPort 8793`）。
- **无开机自启/守护**：本轮未建计划任务（不擅自改系统计划任务）；需要时双击 `start.vbs`，或另开一轮加守护。
- **重启**：停掉监听 8793 的 pythonw 进程后重新运行 `start.vbs`；服务启动即自动抓到期源（不必等下一周期）。
- **备份/回退**：本项目为新建独立目录，不修改既有站点/网关/数据库。回退 = 停 8793 进程 + 删除 `<WORKSPACE>\agentworkplace3\trpg-hub\`（只读扫描与抓取可重建 `data\`；`<DRIVE>\03-Assets\G-跑团素材\trpg-intel-archive\` 为新增归档子目录，可保留或删除）；brain/端口表改动均留有 `.bak-*` 备份。
- **数据体积**：`intel.db` 数百 KB 起、每日归档 `items.json` 约 0.5–1 MB/日；当前 `trpg-intel-archive` 首日约 1 MB。

---

## 9. 验证记录（2026-12-20）

| 项 | 结果 | 证据 |
|---|---|---|
| 本地扫描 | 2064 文件（20.98 GB）/ 8.3 s；LanternTable 44 团；织笔记 22；入口 28 | `data\local_index.json`、`docs\s4_eval.json` |
| 首轮真实抓取 | **17/17 启用源 OK，0 错误，397 条（免费/开源 171），0 重复 URL，约 21 秒**；归档 `<DRIVE>\03-Assets\G-跑团素材\trpg-intel-archive\2026-12-20\`（items.json 405KB / digest.md 103KB / meta.json 7KB） | `docs\PRODUCTION-EVIDENCE.json`、归档目录 |
| 单元 + HTTP 集成测试 | **21 / 21 PASS**（解析器 10 + 存储归档 2 + HTTP 9：health/stats/local/entries/links/intel/sources/archive/static/files 安全/refresh 503/404） | `tests\test_core.py` |
| Playwright E2E（系统 Chrome） | **51 / 51 PASS**，桌面 1600×1100 + 移动 390×844；无 console/pageerror；移动端 4 页横向溢出 0 | `docs\browser_test_results.json`、`docs\shots\*.png` |
| S4 评估 | 留出集 system/type 准确率 11/11；负对照 5/5（非 TRPG 不误报、路径穿越被拦）；API P95 19–100 ms（avg 11–46ms；`/api/local` 最快、`/api/intel?limit=100` 约 46ms avg） | `docs\s4_eval.json` |

---

## 10. 已知限制与未闭合

2. **DriveThruRPG 首页 / BOOTH / RPGGeek / PF2e AoN / Basic Fantasy 403 或超时**：仅作导航入口（浏览器通常可开），已标「自动探测受限」。
3. **分类只读文件名与路径**：未解析 epub/pdf 正文元数据；`其他/未分类` 928 条（45%）；后续可补 OPF/PDF metadata 提取。
4. **噪声**：EN World 论坛 RSS 含少量非 TRPG 闲聊帖；itch tag-tabletop 含卡牌/桌游。未做语义过滤，可通过来源/类别筛选规避。
5. **无站内账号体系**：本机无鉴权（仅回环），公网只读由 4180 网关强制；管理员经网关可 POST `/api/refresh`。
6. **调度依赖进程存活**：无 Windows 计划任务/开机自启；进程退出期间不抓取（重启后自动补抓到期源与当日归档）。
