/* 信源健康与 API 文档 */
(function () {
  'use strict';
  const { $, esc, fmtDate, api, toast } = window.TH;
  let pollTimer = null, reloaded = false;

  const API_DOCS = [
    ['GET', '/api/health', '服务健康：版本、运行时长、本地条目数、情报条目数、启用/正常信源数、最近抓取与归档日期。'],
    ['GET', '/api/stats', '本地资料统计（by_source / by_system / by_type / by_lang / by_ext）+ 情报统计（by_source / by_category / free）。'],
    ['GET', '/api/local', '本地资料检索：q、source、system、type、lang、ext、top、sort=relevance|title|size|mtime、limit(≤200)、offset → {total, items[]}。'],
    ['GET', '/api/entries', '开团/主持入口、LanternTable 团列表、织笔记索引、本机工具列表。'],
    ['GET', '/api/links', '外部资源导航（分类、可达性探测状态、checked_at）。'],
    ['GET', '/api/intel', '★ 稳定情报 API（schema=trpg-hub.intel.v1）：q、source、category、tag、lang、date=YYYY-MM-DD、since、until、free=1、order=published|first_seen|title、limit(≤500,默认100)、offset。返回 schema、generated_at、counts、sources、items[]（uid/source/source_name/category/title/url/summary/author/published_at/first_seen/archived_date/tags/lang/price/is_free/extra）。'],
    ['GET', '/api/intel/sources', '信源健康明细、最近抓取状态、上次抓取摘要。'],
    ['GET', '/api/intel/archive', '每日归档索引（日期、条目数、目录）与 archive_log。'],
    ['GET', '/api/refresh/status', '后台抓取状态 running / last。'],
    ['POST', '/api/refresh', '触发刷新（body 可 {"force":true,"sources":["cnmods"]}）；本机可用，公网经网关仅管理员可写；返回 202/409。'],
    ['GET', '/files/<root>/<path>', '只读直开本地文件：root ∈ ebook / epub / gassets / trpg1214 / highrisk-v21 / highrisk-v2；trpg1214 仅开放开团与资料目录（禁止 work/、备份/、路径穿越）。'],
  ];

  function renderApi() {
    $('#apiList').innerHTML = API_DOCS.map(([m, p, d]) => `<div class="api-row"><span class="method${m === 'POST' ? ' post' : ''}">${esc(m)}</span><span class="mono">${esc(p)}</span><span class="desc">${esc(d)}</span></div>`).join('');
  }

  function srcRows(d) {
    return (d.sources || []).map((s) => {
      let st;
      if (!s.enabled) st = `<span class="status-dot off"></span>停用/受限`;
      else if (s.ok === 1) st = `<span class="status-dot ok"></span>正常`;
      else if (s.ok === 0) st = `<span class="status-dot err"></span>失败`;
      else st = `<span class="status-dot"></span>未抓取`;
      const note = s.blocked || s.last_error || (s.home ? s.home : '');
      return `<tr>
        <td><b>${esc(s.name)}</b><div class="mono" style="color:var(--dim)">${esc(s.id)} · ${esc(s.home || '')}</div></td>
        <td>${esc(s.category || '—')}</td>
        <td class="mono">${esc(s.kind || '—')}</td>
        <td>${s.enabled ? '是' : '否'}</td>
        <td>${st}</td>
        <td class="num">${s.item_count || 0}</td>
        <td class="num">${s.new_count || 0}</td>
        <td class="num">${s.ms ? (s.ms / 1000).toFixed(1) + 's' : '—'}</td>
        <td class="num">${esc(fmtDate(s.last_success))}</td>
        <td style="max-width:340px">${s.blocked ? `<span class="badge rose">受限</span> ${esc(s.blocked)}` : (s.last_error ? `<span class="badge rose">错误</span> ${esc(s.last_error)}` : esc(note))}</td>
      </tr>`;
    }).join('');
  }

  async function loadSources() {
    const d = await api('/api/intel/sources');
    const sm = d.summary || {};
    $('#sEnabled').textContent = sm.enabled != null ? sm.enabled : '—';
    $('#sOk').textContent = sm.ok != null ? sm.ok : '—';
    $('#sErr').textContent = (sm.errors || 0) + (sm.never_fetched ? ` / 未抓 ${sm.never_fetched}` : '');
    const last = d.last_crawl || {};
    $('#sLast').textContent = last.finished_at ? fmtDate(last.finished_at) : '—';
    $('#srcTable tbody').innerHTML = srcRows(d);
    const badge = $('#refreshState');
    if (d.refresh_status && d.refresh_status.running) { badge.textContent = '抓取中…'; badge.className = 'badge gold'; poll(); }
    else if (last.ok) { badge.textContent = `最近一轮：${last.due ? last.due.length + ' 源' : '无到期源'} · 新增 ${last.new || 0} · 更新 ${last.updated || 0} · 错误 ${last.errors || 0}`; badge.className = 'badge muted'; }
    else { badge.textContent = '空闲'; }
  }

  async function loadArchive() {
    const d = await api('/api/intel/archive');
    const dates = d.dates || [];
    $('#archInfo').textContent = `${dates.length} 天归档 · 目录 ${d.archive_dir || ''}`;
    if (!dates.length) { $('#archTable tbody').innerHTML = '<tr><td colspan="4" class="empty">尚无归档</td></tr>'; return; }
    $('#archTable tbody').innerHTML = dates.map((x) => `<tr><td class="num">${esc(x.date)}</td><td class="num">${esc(x.items)}</td><td class="num">${esc(fmtDate(x.updated_at))}</td><td class="mono">${esc(x.dir)}</td></tr>`).join('');
  }

  async function poll() {
    clearTimeout(pollTimer);
    try {
      const st = await api('/api/refresh/status');
      if (st.running) { pollTimer = setTimeout(poll, 1800); return; }
      if (!reloaded) { reloaded = true; await loadSources(); await loadArchive(); }
    } catch (e) { pollTimer = setTimeout(poll, 3000); }
  }

  document.addEventListener('DOMContentLoaded', async () => {
    renderApi();
    try { await loadSources(); } catch (e) { $('#srcTable tbody').innerHTML = `<tr><td colspan="10">加载失败：${esc(e.message)}</td></tr>`; }
    try { await loadArchive(); } catch (e) { $('#archTable tbody').innerHTML = `<tr><td colspan="4">加载失败：${esc(e.message)}</td></tr>`; }
    $('#btnRefresh').addEventListener('click', async () => {
      const btn = $('#btnRefresh'); btn.disabled = true;
      try {
        await api('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify({ force: false }) });
        toast('已开始刷新到期信源…'); reloaded = false; poll();
      } catch (e) {
        if (e.status === 403) toast('当前账号为只读，无法触发刷新', true);
        else if (e.status === 409) { toast('抓取进行中'); poll(); }
        else toast('刷新失败：' + e.message, true);
      } finally { btn.disabled = false; }
    });
  });
})();
