/* 外部资源导航 */
(function () {
  'use strict';
  const { $, $$, esc, fmtDay, hostOf, api } = window.TH;
  const state = { cats: [], links: [], cat: 'all', q: '', onlyOk: false };

  function statusBadge(l) {
    if (l.ok) {
      return `<span class="badge green" title="${esc(l.checked_at || '')}">● 可达 ${esc(l.status_code)} · ${l.via === 'proxy' ? '代理' : '直连'}</span>`;
    }
    const code = l.status_code ? `HTTP ${l.status_code}` : '超时/连接失败';
    return `<span class="badge rose" title="${esc(l.probe_error || '')} · ${esc(l.checked_at || '')}">自动探测受限（${esc(code)}）</span>`;
  }

  function cardHtml(l) {
    const tags = (l.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('');
    return `<article class="card">
      <div class="row" style="justify-content:space-between;align-items:flex-start;gap:8px">
        <h3><a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.name)} ↗</a></h3>
        <span class="badge muted">${esc(l.lang || '—')}</span>
      </div>
      <p>${esc(l.desc || '')}</p>
      <div class="meta">${esc(hostOf(l.url))} · ${esc(l.url)}</div>
      <div style="margin-top:6px">${tags}</div>
      <div class="actions" style="align-items:center;justify-content:space-between">
        <a class="btn small" href="${esc(l.url)}" target="_blank" rel="noopener">打开站点 ↗</a>
        <span>${statusBadge(l)}</span>
      </div>
    </article>`;
  }

  function render() {
    const root = $('#linksRoot');
    const q = state.q.toLowerCase();
    const hit = state.links.filter((l) => {
      if (state.cat !== 'all' && l.category !== state.cat) return false;
      if (state.onlyOk && !l.ok) return false;
      if (!q) return true;
      const hay = `${l.name} ${l.desc} ${l.url} ${(l.tags || []).join(' ')}`.toLowerCase();
      return q.split(/\s+/).every((t) => hay.includes(t));
    });
    $('#linkCount').textContent = `显示 ${hit.length} / ${state.links.length}`;
    if (!hit.length) { root.innerHTML = '<div class="empty">没有匹配的资源。</div>'; return; }
    if (state.cat !== 'all') {
      root.innerHTML = `<div class="grid links" style="margin-top:14px">${hit.map(cardHtml).join('')}</div>`;
      return;
    }
    root.innerHTML = state.cats.map((c) => {
      const list = hit.filter((l) => l.category === c.id);
      if (!list.length) return '';
      return `<div style="margin-top:18px">
        <h3 style="font-size:16px;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap">${esc(c.name)} <span class="badge muted">${list.length}</span> <span style="font-size:12px;color:var(--muted);font-weight:400">${esc(c.desc || '')}</span></h3>
        <div class="grid links" style="margin-top:10px">${list.map(cardHtml).join('')}</div>
      </div>`;
    }).join('');
  }

  function renderChips() {
    const box = $('#catChips');
    const total = state.links.length;
    box.innerHTML = [`<button class="chip${state.cat === 'all' ? ' active' : ''}" data-c="all">全部（${total}）</button>`]
      .concat(state.cats.map((c) => {
        const n = state.links.filter((l) => l.category === c.id).length;
        return `<button class="chip${state.cat === c.id ? ' active' : ''}" data-c="${esc(c.id)}">${esc(c.name)}（${n}）</button>`;
      })).join('');
    $$('#catChips .chip').forEach((b) => b.addEventListener('click', () => { state.cat = b.dataset.c; renderChips(); render(); }));
  }

  document.addEventListener('DOMContentLoaded', async () => {
    try {
      const d = await api('/api/links');
      state.cats = d.categories || [];
      state.links = d.links || [];
      $('#lTotal').textContent = d.count;
      $('#lOk').textContent = d.ok_count;
      $('#lFail').textContent = d.count - d.ok_count;
      $('#lCats').textContent = state.cats.length;
      const stamps = state.links.map((l) => l.checked_at).filter(Boolean).sort();
      $('#checkedAt').textContent = stamps.length ? '最近探测：' + stamps[stamps.length - 1].replace('T', ' ').slice(0, 19) : '';
      renderChips();
      render();
    } catch (e) {
      $('#linksRoot').innerHTML = `<div class="empty">加载失败：${esc(e.message)}</div>`;
    }
    $('#lQ').addEventListener('input', (e) => { state.q = e.target.value.trim(); render(); });
    $('#lOnlyOk').addEventListener('change', (e) => { state.onlyOk = e.target.checked; render(); });
    $('#lReset').addEventListener('click', () => { state.q = ''; state.onlyOk = false; state.cat = 'all'; $('#lQ').value = ''; $('#lOnlyOk').checked = false; renderChips(); render(); });
  });
})();
