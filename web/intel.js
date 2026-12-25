/* 外部情报流 */
(function () {
  'use strict';
  const { $, $$, esc, fmtDate, fmtDay, hostOf, api, debounce, toast } = window.TH;
  const PAGE = 60;
  const TR_KEY = 'trpg:autoTranslate';
  const state = {
    offset: 0, limit: PAGE, total: 0, loaded: [], sourceNames: {}, polling: null,
    autoTranslate: (function () { try { return localStorage.getItem(TR_KEY) !== '0'; } catch (e) { return true; } })(),
  };
  const trCache = new Map();
  const trInflight = new Map();
  const trQueue = [];
  let trActive = 0;
  let trObserver = null;
  const CAT_CLASS = {
    '中文模组': 'gold', '新品上架': 'teal', '独立/免费': 'green', '行业新闻': 'muted',
    '捆绑包/折扣': 'purple', '开源素材/工具': 'blue', '众筹': 'rose',
  };

  function fillSelects(stats, sources) {
    const srcSel = $('#iSource');
    Object.keys(stats.intel.by_source || {}).forEach((id) => {
      const opt = document.createElement('option');
      opt.value = id; opt.textContent = `${(sources[id] && sources[id].name) || id}（${stats.intel.by_source[id]}）`;
      srcSel.appendChild(opt);
    });
    const catSel = $('#iCategory');
    Object.keys(stats.intel.by_category || {}).forEach((c) => {
      const opt = document.createElement('option');
      const key = c || '未分类';
      opt.value = c; opt.textContent = `${key}（${stats.intel.by_category[c]}）`;
      catSel.appendChild(opt);
    });
  }

  function itemHtml(it) {
    const cls = CAT_CLASS[it.category] || 'muted';
    const when = it.published_at;
    const tags = (it.tags || []).slice(0, 6).map((t) => `<span class="tag">${esc(t)}</span>`).join('');
    const key = it.uid || it.url || '';
    return `<div class="item" data-tr-key="${esc(key)}" data-lang="${esc(it.lang || '')}">
      <div class="main">
        <div class="title"><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a></div>
        <div class="tr-line tr-title" data-tr-kind="title" hidden></div>
        <div class="badges" style="margin-top:5px">
          <span class="badge ${cls}">${esc(it.category || '情报')}</span>
          <span class="badge muted">${esc(it.source_name || it.source)}</span>
          ${it.is_free ? '<span class="badge green">免费 / 开源 / PWYW</span>' : ''}
          ${it.price ? `<span class="badge gold">${esc(it.price)}</span>` : ''}
          <span class="badge muted">${esc(hostOf(it.url))}</span>
        </div>
        ${it.summary ? `<div class="summary">${esc(it.summary)}</div><div class="tr-line tr-summary" data-tr-kind="summary" hidden></div>` : ''}
        <div class="tr-bg" data-bg-panel="${esc(key)}" hidden></div>
        <div style="margin-top:5px">${tags}</div>
        <div class="path">${it.author ? '作者/发布：' + esc(it.author) + ' · ' : ''}${when ? '发布于 ' + esc(fmtDay(when)) + ' · ' : ''}收录于 ${esc(fmtDay(it.first_seen))}</div>
      </div>
      <div class="side">
        <a class="btn small" href="${esc(it.url)}" target="_blank" rel="noopener">阅读原文 ↗</a>
        <button class="btn small js-bg" type="button" data-bg-id="${esc(key)}" title="用本机 Ollama 生成背景介绍">背景介绍</button>
        <button class="btn small js-share" type="button" data-share-id="${esc(key)}" title="生成分享卡片">分享卡片</button>
      </div>
    </div>`;
  }

  // ------------------------------------------------------------------ 自动中译（本机 Ollama，默认开启）
  function shouldTranslate(text, lang) {
    const s = String(text || '').trim();
    if (s.length < 2) return false;
    if (String(lang || '').toLowerCase().startsWith('zh')) return false;
    if (/[\u3040-\u30ff\uac00-\ud7af]/.test(s)) return true;
    const cjk = (s.match(/[\u3400-\u9fff]/g) || []).length;
    const latin = (s.match(/[A-Za-z]/g) || []).length;
    if (cjk > 0 && cjk >= latin * 0.8 && latin < 6) return false;
    return latin >= 2;
  }

  function trApplyUI() {
    const btn = $('#autoTrBtn');
    if (!btn) return;
    btn.classList.toggle('active', state.autoTranslate);
    btn.setAttribute('aria-pressed', String(state.autoTranslate));
    btn.textContent = state.autoTranslate ? '自动中译 · 开' : '自动中译 · 关';
  }

  function getTranslation(text) {
    if (trCache.has(text)) return Promise.resolve(trCache.get(text));
    if (trInflight.has(text)) return trInflight.get(text);
    const p = new Promise((resolve, reject) => {
      trQueue.push({ text, resolve, reject });
      pumpTr();
    });
    trInflight.set(text, p);
    p.then((v) => { if (v) trCache.set(text, v); }).catch(() => {}).finally(() => trInflight.delete(text));
    return p;
  }

  function pumpTr() {
    while (trActive < 2 && trQueue.length) {
      const job = trQueue.shift();
      trActive++;
      api('/api/translate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
        body: JSON.stringify({ text: job.text.slice(0, 1500), target: 'zh-CN' }),
      }).then((res) => job.resolve((res && res.translated) || ''))
        .catch((err) => job.reject(err))
        .finally(() => { trActive--; pumpTr(); });
    }
  }

  function fillTr(el, kind, text) {
    const line = el.querySelector(`.tr-line[data-tr-kind="${kind}"]`);
    if (!line) return;
    if (!state.autoTranslate) { line.hidden = true; return; }
    line.hidden = false;
    line.textContent = '中译中…';
    getTranslation(text).then((tr) => {
      if (!state.autoTranslate || !line.isConnected) return;
      if (!tr || tr.trim() === text.trim()) { line.hidden = true; return; }
      line.textContent = '中译：' + tr;
    }).catch(() => {
      if (line.isConnected) line.hidden = true;
    });
  }

  function translateItem(el) {
    if (!state.autoTranslate || !el || !el.isConnected) return;
    const lang = el.dataset.lang || '';
    const titleEl = el.querySelector('.title a');
    const sumEl = el.querySelector('.summary');
    const title = titleEl ? titleEl.textContent.trim() : '';
    if (title && shouldTranslate(title, lang)) fillTr(el, 'title', title);
    const summary = sumEl ? sumEl.textContent.trim() : '';
    if (summary && shouldTranslate(summary, lang)) fillTr(el, 'summary', summary);
  }

  function observeTr(root) {
    if (!state.autoTranslate) return;
    const items = $$('.item', root || document).filter((el) => el.querySelector('[data-tr-kind]'));
    if (!('IntersectionObserver' in window)) { items.forEach(translateItem); return; }
    if (!trObserver) {
      trObserver = new IntersectionObserver((entries) => {
        entries.forEach((en) => {
          if (en.isIntersecting) {
            trObserver.unobserve(en.target);
            translateItem(en.target);
          }
        });
      }, { rootMargin: '300px 0px' });
    }
    items.forEach((el) => {
      if (el.dataset.trSeen === '1') return;
      el.dataset.trSeen = '1';
      trObserver.observe(el);
    });
  }

  function teardownTr() {
    if (trObserver) { trObserver.disconnect(); trObserver = null; }
    document.querySelectorAll('.item').forEach((el) => { delete el.dataset.trSeen; });
    document.querySelectorAll('.tr-line').forEach((el) => { el.hidden = true; });
  }

  function toggleTr() {
    state.autoTranslate = !state.autoTranslate;
    try { localStorage.setItem(TR_KEY, state.autoTranslate ? '1' : '0'); } catch (e) {}
    trApplyUI();
    if (state.autoTranslate) observeTr(document); else teardownTr();
  }

  function queryParams() {
    const p = {
      q: $('#iQ').value.trim(), source: $('#iSource').value, category: $('#iCategory').value,
      order: $('#iOrder').value, limit: state.limit, offset: state.offset,
    };
    if ($('#iFree').checked) p.free = '1';
    const h = parseInt($('#iWindow').value, 10) || 0;
    if (h > 0) p.since = new Date(Date.now() - h * 3600 * 1000).toISOString();
    return p;
  }

  async function loadIntel(reset) {
    if (reset) { state.offset = 0; state.loaded = []; }
    const p = queryParams();
    const qs = new URLSearchParams();
    Object.keys(p).forEach((k) => { if (p[k] !== '' && p[k] != null) qs.set(k, p[k]); });
    const box = $('#intelList');
    if (reset) box.innerHTML = '<div class="loading">加载中…</div>';
    try {
      const res = await api('/api/intel?' + qs.toString());
      if (reset) state.loaded = res.items || []; else state.loaded = state.loaded.concat(res.items || []);
      state.total = res.counts ? res.counts.filtered : 0;
      if (!state.loaded.length) {
        box.innerHTML = '<div class="empty">没有匹配的情报。可放宽时间窗 / 清除筛选，或稍后刷新信源。</div>';
      } else {
        box.innerHTML = state.loaded.map(itemHtml).join('');
        observeTr(box);
      }
      $('#intelPagerInfo').textContent = `已显示 ${state.loaded.length} / 命中 ${state.total} 条（库内共 ${res.counts ? res.counts.total : '—'} 条）`;
      $('#intelMore').style.display = state.loaded.length < state.total ? '' : 'none';
      $('#intelUpdated').textContent = '服务端生成：' + fmtDate(res.generated_at);
    } catch (e) {
      box.innerHTML = `<div class="empty">加载失败：${esc(e.message)}</div>`;
    }
  }

  function openShareCard(btn) {
    if (!window.ShareCard) { toast('分享卡片脚本未加载', true); return; }
    const key = btn && btn.dataset.shareId;
    const it = state.loaded.find((x) => (x.uid || x.url || '') === key);
    if (!it) { toast('未找到该情报数据', true); return; }
    const host = btn.closest('.item');
    const trTitleEl = host && host.querySelector('.tr-line[data-tr-kind="title"]:not([hidden])');
    const trSumEl = host && host.querySelector('.tr-line[data-tr-kind="summary"]:not([hidden])');
    const zhTitle = trTitleEl && trTitleEl.textContent.startsWith('中译：') ? trTitleEl.textContent.slice(3).trim() : '';
    const zhSum = trSumEl && trSumEl.textContent.startsWith('中译：') ? trSumEl.textContent.slice(3).trim() : '';
    window.ShareCard.open({
      site: '跑团资料汇总站 · TRPG Hub', stamp: 'TRPG INTELLIGENCE · SHARE', accent: '#e6b45c',
      badge: [it.category, it.source_name || it.source].filter(Boolean).join(' · '),
      title: zhTitle || it.title || '', original: (zhTitle && zhTitle !== it.title) ? it.title : '',
      summary: zhSum || it.summary || '', source: it.source_name || it.source || '',
      time: it.published_at || '', tags: it.tags || [], url: it.url || '',
      note: '自动翻译 / 摘要仅供参考，请以原文与规则书为准',
    });
  }

  function toggleBg(btn) {
    const key = btn && btn.dataset.bgId;
    const item = btn && btn.closest('.item');
    const panel = item && item.querySelector('.tr-bg');
    if (!key || !panel) return;
    if (panel.dataset.loaded === '1') {
      panel.hidden = !panel.hidden;
      btn.textContent = panel.hidden ? '背景介绍' : '收起背景';
      return;
    }
    if (btn.dataset.loading === '1') return;
    btn.dataset.loading = '1';
    btn.textContent = '生成中…';
    panel.hidden = false;
    panel.innerHTML = '<span class="bg-loading">正在用本机 Ollama 生成背景介绍…</span>';
    api('/api/background?id=' + encodeURIComponent(key)).then((res) => {
      if (res && res.ok && res.background) {
        panel.dataset.loaded = '1';
        panel.innerHTML = '<span class="bg-label">背景介绍</span>' + esc(res.background);
        btn.textContent = '收起背景';
      } else {
        panel.innerHTML = '<span class="bg-error">背景介绍生成失败：' + esc((res && res.error) || '未知错误') + '</span>';
        btn.textContent = '重试背景';
      }
    }).catch((e) => {
      panel.innerHTML = '<span class="bg-error">背景介绍生成失败：' + esc((e && e.message) || '网络错误') + '</span>';
      btn.textContent = '重试背景';
    }).finally(() => { btn.dataset.loading = '0'; });
  }

  async function loadArchive() {
    try {
      const d = await api('/api/intel/archive');
      const tbody = $('#archTable tbody');
      const dates = d.dates || [];
      $('#archCount').textContent = `${dates.length} 天归档`;
      if (!dates.length) {
        tbody.innerHTML = '<tr><td colspan="4" class="empty">尚无归档（等待首轮抓取）</td></tr>';
        return;
      }
      tbody.innerHTML = dates.map((x) => `<tr><td class="num">${esc(x.date)}</td><td class="num">${esc(x.items)}</td><td class="num">${esc(fmtDate(x.updated_at))}</td><td class="mono">${esc(x.dir)}</td></tr>`).join('');
    } catch (e) {
      $('#archTable tbody').innerHTML = `<tr><td colspan="4">归档读取失败：${esc(e.message)}</td></tr>`;
    }
  }

  async function pollRefresh() {
    clearTimeout(state.polling);
    try {
      const st = await api('/api/refresh/status');
      const badge = $('#refreshState');
      if (st.running) {
        badge.textContent = '抓取中…';
        badge.className = 'badge gold';
        state.polling = setTimeout(pollRefresh, 1800);
      } else {
        const last = st.last || {};
        badge.textContent = last.ok ? `最近完成 ${fmtDate(last.finished_at)} · 新增 ${last.new || 0}` : '空闲';
        badge.className = 'badge muted';
        if (last.ok && !state._reloaded) {
          state._reloaded = true;
          await initMeta();
          await loadIntel(true);
          await loadArchive();
        }
      }
    } catch (e) {
      state.polling = setTimeout(pollRefresh, 3000);
    }
  }

  async function onRefresh() {
    const btn = $('#btnRefresh');
    btn.disabled = true;
    try {
      const r = await api('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify({ force: true }) });
      toast(r.started ? '已开始刷新全部启用信源…' : '已提交');
      state._reloaded = false;
      pollRefresh();
    } catch (e) {
      if (e.status === 403) toast('当前账号为只读，无法触发刷新（管理员或本机可操作）', true);
      else if (e.status === 409) { toast('抓取正在进行中，请稍候'); pollRefresh(); }
      else toast('刷新失败：' + e.message, true);
    } finally {
      btn.disabled = false;
    }
  }

  async function initMeta() {
    const [healthR, statsR, srcR] = await Promise.allSettled([api('/api/health'), api('/api/stats'), api('/api/intel/sources')]);
    if (statsR.status === 'fulfilled') {
      const stats = statsR.value;
      const srcMap = {};
      if (srcR.status === 'fulfilled') (srcR.value.sources || []).forEach((s) => { srcMap[s.id] = s; });
      // 只在首次填充下拉，避免重复追加
      if (!state._filled) {
        $('#iSource').innerHTML = '<option value="">全部来源</option>';
        $('#iCategory').innerHTML = '<option value="">全部类别</option>';
        fillSelects(stats, srcMap);
        state._filled = true;
      }
      $('#iTotal').textContent = stats.intel.total;
      $('#iFreeCount').textContent = stats.intel.free;
      $('#iSources').textContent = `${stats.intel.sources_ok}/${stats.intel.sources_enabled}`;
    }
    if (healthR.status === 'fulfilled') {
      const d = healthR.value;
      $('#iArchive').textContent = d.intel.last_archive_date || '—';
      if (d.intel.last_crawl_at) $('#intelUpdated').textContent = '最近抓取：' + fmtDate(d.intel.last_crawl_at);
    }
    if (srcR.status === 'fulfilled') {
      const st = srcR.value.refresh_status || {};
      if (st.running) { $('#refreshState').textContent = '抓取中…'; $('#refreshState').className = 'badge gold'; pollRefresh(); }
      else if (st.last) {
        $('#refreshState').textContent = st.last.ok ? `最近完成 ${fmtDate(st.last.finished_at)} · 新增 ${st.last.new || 0}` : '上次抓取异常';
        $('#refreshState').className = 'badge muted';
      } else {
        $('#refreshState').textContent = '空闲';
      }
    }
  }

  document.addEventListener('DOMContentLoaded', async () => {
    const deb = debounce(() => loadIntel(true), 280);
    $('#iQ').addEventListener('input', deb);
    ['#iSource', '#iCategory', '#iWindow', '#iOrder', '#iFree'].forEach((id) => $(id).addEventListener('change', () => loadIntel(true)));
    $('#iReset').addEventListener('click', () => {
      $('#iQ').value = ''; $('#iSource').value = ''; $('#iCategory').value = ''; $('#iWindow').value = '0';
      $('#iOrder').value = 'published'; $('#iFree').checked = false; loadIntel(true);
    });
    $('#intelMore').addEventListener('click', () => { state.offset = state.loaded.length; loadIntel(false); });
    $('#intelList').addEventListener('click', (ev) => {
      const sh = ev.target.closest('.js-share');
      if (sh) { ev.preventDefault(); openShareCard(sh); return; }
      const bg = ev.target.closest('.js-bg');
      if (bg) { ev.preventDefault(); toggleBg(bg); }
    });
    $('#btnRefresh').addEventListener('click', onRefresh);
    const trBtn = $('#autoTrBtn');
    if (trBtn) trBtn.addEventListener('click', toggleTr);
    trApplyUI();
    await initMeta();
    await loadIntel(true);
    await loadArchive();
  });
})();
