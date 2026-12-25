/* 经纬 • 共享阅读界面。只读取本站的公开信源列表，保留各站原生业务逻辑。 */
(() => {
  'use strict';
  const root = document.documentElement;
  if (!root.dataset.suite) return;
  const key = 'jingwei.reading.theme';
  const query = new URL(location.href);
  const valid = s => s === 'dark' || s === 'light';
  let theme = 'light';
  try {
    const given = query.searchParams.get('jw-mode');
    if (valid(given)) {
      theme = given;
      query.searchParams.delete('jw-mode');
      history.replaceState(history.state, '', query);
      localStorage.setItem(key, theme);
    } else if (valid(localStorage.getItem(key))) theme = localStorage.getItem(key);
  } catch (_) { /* Private windows and standalone receivers can disable storage. */ }
  root.dataset.theme = theme;
  const $ = (selector, parent = document) => parent.querySelector(selector);
  const all = (selector, parent = document) => [...parent.querySelectorAll(selector)];
  const platform = root.dataset.suite;
  const insert = (parent, tag, css, text) => {
    const element = document.createElement(tag);
    if (css) element.className = css;
    if (text != null) element.textContent = String(text);
    parent.append(element);
    return element;
  };
  const fmt = n => Number(n).toLocaleString('zh-CN');
  const local = ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname);
  const offline = location.protocol === 'file:';
  const gatewayDomains = new Set(['news','event','books','oss','trpg','acg'].map(k => k+'.example.com'));
  const clock = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'long',day:'numeric',weekday:'long'});
  const short = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
  function applyTheme(mode) {
    theme = mode;
    root.dataset.theme = theme;
    const dark = mode === 'dark', btn = $('#jw-theme');
    if (!btn) return;
    btn.setAttribute('aria-pressed', String(dark));
    btn.title = btn.ariaLabel = dark ? '切换到浅色' : '切换到深色';
    $('span',btn).textContent = dark ? '浅色' : '深色';
    const meta = $('meta[name="theme-color"]');
    if (meta) meta.content = dark ? '#191d20' : '#faf9f6';
    all('.suite-sites a').forEach(a => {
      const url = new URL(a.dataset.public);
      if (local) {
        url.protocol = 'http:';
        url.hostname = location.hostname;
        url.port = a.dataset.port;
      }
      url.searchParams.set('jw-mode',mode);
      a.href = url.href;
    });
    window.dispatchEvent(new CustomEvent('jw-theme', {detail:mode}));
  }
  function installGateway() {
    const host = $('#wr-site-tabs'), apps = $('#jw-apps');
    if (!host || !apps) return;
    /* Reuse gateway-provided nodes and permission checks, never reconstruct restricted links. */
    all('a[href]',host).forEach(a => {
      try {
        if (gatewayDomains.has(new URL(a.href).hostname)) a.classList.add('jw-duplicate');
      } catch (_) {}
    });
    all('details',host).forEach(d => {
      const links = all('a,button',d);
      if (links.length) {
        links.forEach(a => d.before(a));
        d.hidden = true;
      }
    });
    $('.jw-pop',apps).append(host);
    apps.hidden = false;
  }
  function wireNavigation() {
    const line = $('.suite-header');
    if (!line) return;
    installGateway();
    const today = () => { const e = $('#jw-date'); e.textContent = clock.format(new Date()).replace('星期',' 星期'); };
    today();
    document.addEventListener('visibilitychange', () => { if (!document.hidden) today(); });
    const menus = all('details.jw-drop');
    const close = except => menus.forEach(d=>{if(d !== except) d.open=false;});
    for (const d of menus) {
      d.addEventListener('toggle',()=>{if(d.open) close(d);});
      d.addEventListener('focusout',e=>{if(e.relatedTarget && !d.contains(e.relatedTarget))d.open=false;});
    }
    document.addEventListener('click',e=>{if(!e.target.closest('.jw-drop') || e.target.closest('a,button'))close();});
    document.addEventListener('keydown',e=>{
      if(e.key==='Escape') {
        const opened=menus.find(d=>d.open);
        if (opened) { close(); $('summary',opened).focus(); }
      }
    });
    $('#jw-theme').addEventListener('click',()=>{
      applyTheme(theme === 'dark'?'light':'dark');
      try { localStorage.setItem(key,theme); } catch (_) {}
    });
    window.addEventListener('storage',e=>{if(e.key===key && valid(e.newValue))applyTheme(e.newValue);});
    applyTheme(theme);
    const views = $('.suite-nav #viewTabs');
    if (views) {
      const update=()=>all('button[data-view]',views).forEach(e=>{
        if(e.classList.contains('active'))e.setAttribute('aria-current','page');
        else e.removeAttribute('aria-current');
      });
      new MutationObserver(update).observe(views,{subtree:true,attributes:true,attributeFilter:['class']});
      update();
    }
    const translate = $('.jw-actions .jw-translate');
    if(translate) {
      const reflect = () => {
        const pressed = translate.getAttribute('aria-pressed');
        const on = pressed == null ? translate.matches('.active,.is-on,.on,.toggle-on') || /[开啟]$/.test(translate.textContent.trim()) : pressed === 'true';
        translate.dataset.on = String(on);
        translate.setAttribute('aria-label','自动翻译，当前'+(on?'已开':'已关'));
      };
      new MutationObserver(reflect).observe(translate,{attributes:true,childList:true,attributeFilter:['aria-pressed','class']});
      reflect();
    }
    const search = $('.jw-search input');
    if(search && !search.getAttribute('aria-label'))search.setAttribute('aria-label',search.placeholder || '搜索本站');
    if(offline) {
      for (const e of all('.suite-nav a[href^="/"]')) e.href='https://news.example.com'+e.getAttribute('href');
      const brand = $('.jw-home');
      if(brand)brand.href='https://news.example.com/';
    }
  }
  function wireDialog(dialog, button, open) {
    if (!dialog || !button) return;
    const closer = $('.jw-close',dialog);
    button.addEventListener('click',()=>{
      open();
      if (!dialog.open) {
        dialog.showModal();
        root.classList.add('jw-locked');
        button.setAttribute('aria-expanded','true');
      }
    });
    closer.addEventListener('click',()=>dialog.close());
    dialog.addEventListener('close',()=>{
      root.classList.remove('jw-locked');
      button.setAttribute('aria-expanded','false');
      if (button.isConnected)button.focus({preventScroll:true});
    });
    dialog.addEventListener('click', e => {
      if (e.target!==dialog) return;
      const b=dialog.getBoundingClientRect();
      if (e.clientX < b.left || e.clientX>b.right || e.clientY<b.top || e.clientY>b.bottom) dialog.close();
    });
    dialog.addEventListener('keydown',e=>{ if(e.key==='Escape'||e.key==='/')e.stopPropagation(); });
  }
  function wireFilters() {
    const pane = $('.jw-filters'), popup = $('#jw-filters');
    if (!pane || !popup) return;
    const marker = document.createComment('filters');
    pane.before(marker);
    const restore=()=>{ if (popup.contains(pane)) marker.after(pane); };
    popup.addEventListener('close',restore);
    const wide = matchMedia('(min-width: 981px)');
    wide.addEventListener('change',()=>{if(wide.matches && popup.open){popup.close();restore();}});
    wireDialog(popup,$('#jw-filter-open'),()=>{$('.jw-filter-body',popup).append(pane);});
    $('.jw-filter-done',popup).addEventListener('click',()=>popup.close());
  }
  const feeds={
    news:['/api/feeds','feeds','last_count','最近返回'],
    event:['/api/sources','items','signal_count','关联线索'],
    acg:['/api/sources','sources','total_articles','已收录'],
    oss:['/api/sources','sources','total_items','累计收录'],
    books:['/api/sources','sources','total_count','已收录'],
    trpg:['/api/intel/sources','sources','total_seen','累计发现']
  };
  function statusOf(s) {
    const enabled=![false,0,'0'].includes(s.enabled);
    const raw=String(s.last_status??'').toLowerCase();
    const at=s.last_fetch_at||s.last_sync_at||s.fetched_at;
    if(!enabled)return ['off','停用'];
    if(/^(fetching|running|pending)$/.test(raw))return ['wait','采集中'];
    if(/^(304|not_modified|unchanged)$/.test(raw))return ['ok','无变更'];
    if(/^(empty|no_items)$/.test(raw))return ['alert','无返回'];
    if(/^(ok|success|200|2\d\d)$/.test(raw) || (platform==='trpg' && Boolean(s.ok)))return ['ok','正常'];
    if(/^(429|rate_limited)$/.test(raw)|| /\b429\b/.test(s.last_error||''))return ['alert','限流'];
    if (!at && !s.last_error) return ['wait','待采集'];
    return ['alert','需复查'];
  }
  function sourceDialog() {
    const popup=$('#jw-health'), trigger=$('#jw-health-open');
    if (!popup || !trigger || !feeds[platform]) return;
    const input=$('#jw-find'), options=$('#jw-select'), list=$('#jw-results'), note=$('#jw-summary');
    const [path, prop, count, label]=feeds[platform];
    const changes=JSON.parse(popup.dataset.changes);
    let rows=[], request=null;
    const queryResults=()=>{
      const q=input.value.trim().toLocaleLowerCase();
      const show=rows.filter(s=>{
        switch(options.value) {
          case 'alert':if(s.state!=='alert')return false;break;
          case 'added':if(s.change!=='新增')return false;break;
          case 'other':if(!s.change || s.change==='新增')return false;break;
          case 'off':if(s.state!=='off')return false;break;
          case 'wait':if(s.state!=='wait')return false;break;
        }
        return s.key.includes(q);
      });
      list.replaceChildren();
      $('#jw-count').textContent=fmt(show.length)+' 个结果';
      if (!show.length) {
        insert(list,'p','jw-blank','没有匹配的信源。试试其他名称，或选择全部。');
        return;
      }
      const part=document.createDocumentFragment();
      for (const s of show) {
        const li=insert(part,'li','jw-source'), body=insert(li,'div','jw-info'), head=insert(body,'div','jw-name');
        let url;
        try { url=new URL(s.homepage||s.home); } catch (_) {}
        if(url && ['https:','http:'].includes(url.protocol) && !url.username && !url.password) {
          const link=insert(head,'a','',s.name||s.id);
          link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';link.title='打开信源主页';
        } else insert(head,'b','',s.name||s.id);
        if(s.change)insert(head,'span','jw-change',s.change);
        const at=new Date(s.last_fetch_at||s.last_sync_at||s.fetched_at||'');
        const info=insert(body,'small','',[
          s.country_label||s.region||s.country||s.zone,
          s.language_label||s.lang||s.language,
          s.kind==='telegram'?'Telegram':s.group_label||s.desk_label,
          Number.isFinite(+at)?'采集 '+short.format(at):'尚未采集',
          s[count]!=null?label+' '+fmt(s[count]):''
        ].filter(Boolean).join(' · '));
        if(Number.isFinite(+at))info.title=at.toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})+'（北京时间）';
        if (s.state==='alert') {
          let why=String(s.last_error||'').match(/\b(40[01349]|410|429|50[0-4])\b/);
          const hint=why?'HTTP '+why[0]:/timeout|timed out|超时/i.test(s.last_error||'')?'连接超时':/SSL|TLS|certificate/i.test(s.last_error||'')?'加密连接失败':'';
          if(hint)insert(body,'small','jw-warn',hint);
        }
        insert(li,'strong','jw-state jw-'+s.state,s.caption);
      }
      list.append(part);
    };
    const refresh=async()=>{
      if(request)request.abort();
      const controller=new AbortController();
      request=controller;
      const timer=setTimeout(()=>controller.abort(),45000);
      note.textContent='正在读取本站最近一次采集状态…';
      list.replaceChildren();
      $('#jw-count').textContent='';
      options.disabled=input.disabled=true;
      try{
        const res=await fetch(path,{signal:controller.signal,cache:'no-store',credentials:'same-origin'});
        if(!res.ok)throw new Error();
        const data=await res.json();
        if(!Array.isArray(data[prop]))throw new Error();
        if(request!==controller)return;
        const order={alert:0,wait:1,ok:2,off:3};
        rows=data[prop].filter(s=>s.kind!=='discord'||s.enabled).map(s=>{
          const [state,caption]=statusOf(s), change=changes[String(s.id).toLowerCase()]||'';
          return {...s,state,caption,change,key:[s.name,s.publisher,s.id,s.country_label,s.country,s.group_label,s.desk_label,s.kind,s.language_label,s.lang,s.language,s.home,s.homepage].filter(Boolean).join(' ').toLocaleLowerCase()};
        }).sort((a,b)=>order[a.state]-order[b.state]||Number(b.change==='新增')-Number(a.change==='新增')||String(a.name).localeCompare(String(b.name),'zh-CN'));
        const n=status=>rows.filter(r=>r.state===status).length;
        note.textContent='共 '+fmt(rows.length)+' 个 · 启用 '+fmt(rows.length-n('off'))+' · 异常 '+n('alert')+' · 待采集或进行中 '+n('wait');
        for(const o of options.options){
          if(o.value==='added')o.textContent='本次新增（'+rows.filter(r=>r.change==='新增').length+'）';
        }
        options.disabled=input.disabled=false;
        queryResults();
      } catch (_) {
        if (request!==controller)return;
        note.textContent='暂时无法读取信源。请检查本站连接或登录状态，再点「重读」。';
      } finally {
        clearTimeout(timer);
        if (request===controller)request=null;
      }
    };
    input.addEventListener('input',queryResults);
    options.addEventListener('change',queryResults);
    $('#jw-reload').addEventListener('click',refresh);
    popup.addEventListener('close',()=>{ if(request)request.abort();request=null; });
    wireDialog(popup,trigger,()=>{input.value='';options.value='';refresh();});
  }
  function setupTables() {
    for (const table of all('table.jw-status-table')) {
      const columns = all('thead th',table).map(th=>th.textContent.trim());
      const query = table.classList.contains('jw-sources-table') ? $('#jw-table-q') : null;
      const apply = () => {
        const needle = (query?.value||'').trim().toLocaleLowerCase();
        let matches=0, total=0;
        for (const row of table.tBodies[0].rows) {
          const cells=[...row.cells];
          if(cells.length<2)continue;
          ++total;
          cells.forEach((cell,i)=>{
            cell.dataset.label=columns[i] || '';
            cell.classList.toggle('jw-no-value', !cell.textContent.trim() && !cell.querySelector('svg,button,i'));
          });
          const keep=!needle || row.textContent.toLocaleLowerCase().includes(needle);
          row.hidden=!keep;
          if(keep)++matches;
        }
        if(query)$('#jw-matched').textContent=total ? (needle?'匹配 '+matches+' / '+total:'共 '+total+' 个信源'):'';
      };
      if (query)query.addEventListener('input', apply);
      if(table.tBodies[0]) {
        new MutationObserver(apply).observe(table.tBodies[0],{childList:true,subtree:true});
        apply();
      }
    }
  }
  function ready() {
    setupTables();
    wireNavigation();
    wireFilters();
    sourceDialog();
  }
  if (document.readyState==='loading')document.addEventListener('DOMContentLoaded',ready,{once:true});
  else ready();
})();

/* TRPG Hub 公共工具（无依赖，原生 JS） */
(function () {
  'use strict';
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function fmtSize(n) {
    n = Number(n) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    if (n < 1024 * 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + ' MB';
    return (n / 1024 / 1024 / 1024).toFixed(2) + ' GB';
  }

  function fmtDate(s) {
    if (!s) return '—';
    const d = new Date(s);
    if (isNaN(d.getTime())) return String(s).slice(0, 16).replace('T', ' ');
    const p = (x) => String(x).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  function fmtDay(s) {
    if (!s) return '—';
    return String(s).slice(0, 10);
  }

  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ''); } catch (e) { return ''; }
  }

  async function api(path, opts) {
    const res = await fetch(path, Object.assign({ headers: { 'Accept': 'application/json' } }, opts || {}));
    let data = null;
    try { data = await res.json(); } catch (e) { data = { ok: false, error: 'invalid json' }; }
    if (!res.ok) {
      const err = new Error((data && (data.error || data.detail)) || ('HTTP ' + res.status));
      err.status = res.status; err.data = data;
      throw err;
    }
    return data;
  }

  function debounce(fn, ms) {
    let t = null;
    return function () {
      const args = arguments, ctx = this;
      clearTimeout(t);
      t = setTimeout(() => fn.apply(ctx, args), ms || 250);
    };
  }

  function qs(name) {
    return new URLSearchParams(location.search).get(name);
  }

  function toast(msg, isErr) {
    let el = $('#toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.className = 'toast show' + (isErr ? ' err' : '');
    clearTimeout(el._t);
    el._t = setTimeout(() => { el.className = 'toast'; }, 2600);
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement('textarea');
        ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
      }
      toast('已复制：' + (text.length > 48 ? text.slice(0, 48) + '…' : text));
    } catch (e) {
      toast('复制失败：' + e.message, true);
    }
  }

  function initNav() {
    const page = document.body.dataset.page || '';
    $$('.nav a[data-nav]').forEach((a) => {
      if (a.dataset.nav === page) a.classList.add('active');
    });
  }

  document.addEventListener('DOMContentLoaded', initNav);

  window.TH = { $, $$, esc, fmtSize, fmtDate, fmtDay, hostOf, api, debounce, qs, toast, copyText };
})();
