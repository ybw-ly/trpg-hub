/* 首页：本地资料门户 */
(function () {
  'use strict';
  const { $, $$, esc, fmtSize, fmtDate, api, debounce } = window.TH;
  const PAGE = 60;
  const state = { offset: 0, total: 0, limit: PAGE, params: {}, entryGroup: '全部', entries: [], groups: [] };

  function fillSelect(id, values) {
    const el = $(id);
    if (!el) return;
    Object.keys(values || {}).forEach((k) => {
      if (!k) return;
      const opt = document.createElement('option');
      opt.value = k; opt.textContent = `${k}（${values[k]}）`;
      el.appendChild(opt);
    });
  }

  function renderStats(health, stats) {
    const loc = (stats && stats.local) || {};
    const intel = (health && health.intel) || {};
    $('#sLocal').textContent = loc.items != null ? loc.items : (health.local && health.local.items) || '—';
    $('#sEntries').textContent = loc.entries != null ? loc.entries : (health.local && health.local.entries) || '—';
    $('#sLantern').textContent = (health.local && health.local.lantern_units) || 0;
    $('#sNotes').textContent = (health.local && health.local.notes) || 0;
    $('#sIntel').textContent = intel.items != null ? intel.items : '—';
    $('#sSources').textContent = intel.sources_enabled ? `${intel.sources_ok}/${intel.sources_enabled}` : '—';
    $('#libGenerated').textContent = '索引：' + fmtDate(health.local && health.local.generated_at);
    fillSelect('#fSource', loc.by_source ? Object.fromEntries(Object.keys(loc.by_source).map((k) => [k, loc.by_source[k].count])) : {});
    fillSelect('#fSystem', loc.by_system);
    fillSelect('#fType', loc.by_type);
    fillSelect('#fLang', loc.by_lang);
    fillSelect('#fExt', loc.by_ext);
  }

  function renderEntries() {
    const grid = $('#entryGrid');
    const list = state.entries.filter((e) => state.entryGroup === '全部' || (e.group || '').includes(state.entryGroup));
    if (!list.length) { grid.innerHTML = '<div class="empty">该分组暂无入口</div>'; return; }
    grid.innerHTML = list.map((e) => `
      <article class="card entry-card">
        <div class="group">${esc(e.group || '入口')}</div>
        <h3>${esc(e.title)}</h3>
        <div class="badges" style="margin-top:6px">
          <span class="badge gold">${esc(e.system || '—')}</span>
          <span class="badge teal">${esc(e.badge || '入口')}</span>
          <span class="badge muted">仅本机</span>
        </div>
        <p>${esc(e.desc || '')}</p>
        <div class="actions">
          <a class="btn primary small" href="${esc(e.url)}" target="_blank" rel="noopener">打开 ↗</a>
          <button class="btn ghost small" data-copy="${esc(e.rel)}">复制相对路径</button>
        </div>
      </article>`).join('');
    $$('[data-copy]', grid).forEach((b) => b.addEventListener('click', () => window.TH.copyText(b.dataset.copy)));
  }

  function renderLantern(lantern) {
    const box = $('#lanternUnits');
    const hint = $('#lanternHint');
    if (!lantern || !lantern.ok) {
      hint.textContent = '未检测到本机 LanternTable 平台（' + ((lantern && lantern.error) || '未监听') + '）。启动平台后重跑 scripts\\scan_local.py 可刷新列表。';
      box.innerHTML = '';
      return;
    }
    hint.innerHTML = `已读取 <b>${lantern.count}</b> 个团（端口 ${lantern.port}，${esc(fmtDate(lantern.checked_at))} 检查）。平台入口为 <code>http://127.0.0.1:${lantern.port}/entry</code>（仅本机可打开；公网不可用）。`;
    const link = $('#lanternLink');
    if (link) link.href = lantern.entry_url || `http://127.0.0.1:${lantern.port}/entry`;
    const units = lantern.units || [];
    const shown = state.lanternAll ? units : units.slice(0, 16);
    let html = shown.map((u) => `<span class="unit-chip${u.open ? ' open' : ''}" title="${esc(u.id)}\n${esc(u.system || '')}">${esc(u.name)}${u.open ? ' · 开放' : ''}</span>`).join('');
    if (units.length > 16) {
      html += `<button class="chip" id="lanternMore">${state.lanternAll ? '收起' : `展开全部 ${units.length} 个团`}</button>`;
    }
    box.innerHTML = html;
    const more = $('#lanternMore');
    if (more) more.addEventListener('click', () => { state.lanternAll = !state.lanternAll; renderLantern(lantern); });
  }

  function renderNotes(notes) {
    const box = $('#notesGrid');
    if (!notes || !notes.length) { box.innerHTML = '<div class="empty">未找到织跑团笔记</div>'; return; }
    box.innerHTML = notes.map((n) => `
      <article class="card">
        <h3><a href="${esc(n.url || 'http://127.0.0.1:5179/')}" target="_blank" rel="noopener">${esc(n.title)}</a></h3>
        <div class="badges" style="margin-top:5px">
          <span class="badge purple">${esc(n.group || '织')}</span>
          <span class="badge muted">${esc(fmtSize(n.size))}</span>
          <span class="badge muted">${esc(fmtDate(n.mtime))}</span>
        </div>
        <div class="meta">${esc(n.rel || '')}</div>
        <p>在织（本机 5179）中打开查看画布。</p>
      </article>`).join('');
  }

  function renderTools(tools) {
    const box = $('#toolsGrid');
    if (!tools || !tools.length) { box.innerHTML = '<div class="empty">暂无工具</div>'; return; }
    box.innerHTML = tools.map((t) => {
      const isUrl = /^https?:\/\//.test(t.url || '');
      return `<article class="card">
        <h3>${esc(t.name)}</h3>
        <p>${esc(t.desc || '')}</p>
        <div class="meta">${esc(t.url || '')}</div>
        <div class="actions">${isUrl ? `<a class="btn ghost small" href="${esc(t.url)}" target="_blank" rel="noopener">打开 ↗</a>` : '<span class="badge muted">文件系统路径</span>'}</div>
      </article>`;
    }).join('');
  }

  function libParams() {
    return {
      q: $('#fQ').value.trim(), source: $('#fSource').value, system: $('#fSystem').value,
      type: $('#fType').value, lang: $('#fLang').value, ext: $('#fExt').value,
      sort: $('#fSort').value, limit: state.limit, offset: state.offset,
    };
  }

  function renderLib(res) {
    const box = $('#libList');
    if (!res.items || !res.items.length) {
      box.innerHTML = '<div class="empty">没有匹配的资料。试试减少筛选条件或换关键词。</div>';
    } else {
      box.innerHTML = res.items.map((it) => `
        <div class="item">
          <div class="main">
            <div class="title"><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a></div>
            <div class="badges" style="margin-top:5px">
              <span class="badge gold">${esc(it.system)}</span>
              <span class="badge teal">${esc(it.type)}</span>
              <span class="badge muted">${esc(it.lang)}</span>
              <span class="badge muted">${esc(it.ext || '无扩展名')}</span>
            </div>
            <div class="path">${esc(it.source)} / ${esc(it.rel)}</div>
          </div>
          <div class="side">
            <span class="mono" style="color:var(--muted)">${esc(fmtSize(it.size))}</span>
            <span class="mono" style="color:var(--dim);font-size:11px">${esc(fmtDate(it.mtime))}</span>
            <a class="btn small" href="${esc(it.url)}" target="_blank" rel="noopener">打开 / 下载</a>
          </div>
        </div>`).join('');
    }
    $('#libCount').textContent = `命中 ${res.total} 条`;
    const pages = Math.max(1, Math.ceil(res.total / state.limit));
    const cur = Math.floor(state.offset / state.limit) + 1;
    $('#pgInfo').textContent = `第 ${cur} / ${pages} 页 · 每页 ${state.limit}`;
    $('#pgPrev').disabled = state.offset <= 0;
    $('#pgNext').disabled = state.offset + state.limit >= res.total;
  }

  async function loadLib() {
    const p = libParams();
    const qs = new URLSearchParams();
    Object.keys(p).forEach((k) => { if (p[k] !== '' && p[k] != null) qs.set(k, p[k]); });
    try {
      const res = await api('/api/local?' + qs.toString());
      state.total = res.total;
      renderLib(res);
    } catch (e) {
      $('#libList').innerHTML = `<div class="empty">加载失败：${esc(e.message)}</div>`;
    }
  }

  async function init() {
    const [health, stats, entries] = await Promise.allSettled([api('/api/health'), api('/api/stats'), api('/api/entries')]);
    if (health.status === 'fulfilled' && stats.status === 'fulfilled') {
      renderStats(stats.value, stats.value);
    } else if (health.status === 'fulfilled') {
      renderStats(health.value, null);
    }
    if (health.status === 'fulfilled') {
      $('#sIntel').textContent = health.value.intel.items;
      $('#sSources').textContent = health.value.intel.sources_enabled ? `${health.value.intel.sources_ok}/${health.value.intel.sources_enabled}` : '—';
    }
    if (entries.status === 'fulfilled') {
      const d = entries.value;
      state.entries = d.entries || [];
      $('#entriesCount').textContent = `${state.entries.length} 个入口`;
      const groups = ['全部'];
      state.entries.forEach((e) => {
        const g = (e.group || '').split('/')[0].trim().split(' ')[0];
        const key = e.group && e.group.includes('母舰') ? '母舰' : (e.group && e.group.includes('匕首') ? '匕首之心' : (e.group && e.group.includes('DND') ? 'DND 长战役' : (e.group && e.group.includes('资料库') ? '资料库' : '其他')));
        if (!groups.includes(key)) groups.push(key);
        e._chip = key;
      });
      state.groups = groups;
      const chips = $('#entryGroups');
      chips.innerHTML = groups.map((g) => `<button class="chip${g === '全部' ? ' active' : ''}" data-g="${esc(g)}">${esc(g)}</button>`).join('');
      $$('#entryGroups .chip').forEach((c) => c.addEventListener('click', () => {
        state.entryGroup = c.dataset.g;
        $$('#entryGroups .chip').forEach((x) => x.classList.toggle('active', x === c));
        const list = state.entries.filter((e) => state.entryGroup === '全部' || e._chip === state.entryGroup);
        const grid = $('#entryGrid');
        if (!list.length) grid.innerHTML = '<div class="empty">该分组暂无入口</div>';
        else grid.innerHTML = renderEntriesInner(list);
        $$('[data-copy]', grid).forEach((b) => b.addEventListener('click', () => window.TH.copyText(b.dataset.copy)));
      }));
      renderEntries();
      renderLantern(d.lantern);
      renderNotes(d.notes);
      renderTools(d.tools);
    } else {
      $('#entryGrid').innerHTML = `<div class="empty">入口加载失败：${esc(entries.reason && entries.reason.message)}</div>`;
    }
    await loadLib();
  }

  function renderEntriesInner(list) {
    return list.map((e) => `
      <article class="card entry-card">
        <div class="group">${esc(e.group || '入口')}</div>
        <h3>${esc(e.title)}</h3>
        <div class="badges" style="margin-top:6px">
          <span class="badge gold">${esc(e.system || '—')}</span>
          <span class="badge teal">${esc(e.badge || '入口')}</span>
          <span class="badge muted">仅本机</span>
        </div>
        <p>${esc(e.desc || '')}</p>
        <div class="actions">
          <a class="btn primary small" href="${esc(e.url)}" target="_blank" rel="noopener">打开 ↗</a>
          <button class="btn ghost small" data-copy="${esc(e.rel)}">复制相对路径</button>
        </div>
      </article>`).join('');
  }

  document.addEventListener('DOMContentLoaded', () => {
    const deb = debounce(() => { state.offset = 0; loadLib(); }, 260);
    $('#fQ').addEventListener('input', deb);
    ['#fSource', '#fSystem', '#fType', '#fLang', '#fExt', '#fSort'].forEach((id) => $(id).addEventListener('change', () => { state.offset = 0; loadLib(); }));
    $('#fReset').addEventListener('click', () => {
      ['#fQ', '#fSource', '#fSystem', '#fType', '#fLang', '#fExt'].forEach((id) => { $(id).value = ''; });
      $('#fSort').value = 'relevance'; state.offset = 0; loadLib();
    });
    $('#pgPrev').addEventListener('click', () => { state.offset = Math.max(0, state.offset - state.limit); loadLib(); window.scrollTo({ top: $('#libList').offsetTop - 80, behavior: 'smooth' }); });
    $('#pgNext').addEventListener('click', () => { state.offset += state.limit; loadLib(); window.scrollTo({ top: $('#libList').offsetTop - 80, behavior: 'smooth' }); });
    init();
  });
})();
