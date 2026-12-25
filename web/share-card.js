/* Generic share-card modal for intel sites (no dependencies, Canvas 2D).
 * Usage: ShareCard.open({ site, accent, badge, title, original, summary, source, time, tags, url, note })
 */
(function () {
  'use strict';
  if (window.ShareCard) return;
  const W = 1080, H = 1440;
  let modal = null, current = null, lastCanvas = null;

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function roundRect(ctx, x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }
  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ''); } catch (e) { return ''; }
  }
  function fmtTime(v) {
    if (!v) return '';
    const d = new Date(v);
    if (isNaN(d.getTime())) return String(v).slice(0, 16);
    const p = n => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
  }
  function hexToRgba(hex, a) {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex || '');
    if (!m) return `rgba(90,180,255,${a})`;
    return `rgba(${parseInt(m[1], 16)},${parseInt(m[2], 16)},${parseInt(m[3], 16)},${a})`;
  }

  // Cards follow the current page. All data stays in the original canvas/export flow.
  function drawCard(data) {
    const canvas=document.createElement('canvas');
    canvas.width=W;canvas.height=H;
    const ctx=canvas.getContext('2d');
    const vars=getComputedStyle(document.documentElement);
    const color=(token,fallback)=>vars.getPropertyValue('--jw-'+token).trim()||fallback;
    const ink=color('ink','#1c2325'), body=color('body','#343d40'), muted=color('muted','#60696e');
    const paper=color('bg','#faf9f6'), red=color('red','#a83125'), rule=color('bold','#a8aeac');
    const sans='"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif';
    const serif='Georgia,"Noto Serif SC","Songti SC",serif';
    const left=74, right=W-left, width=right-left;
    const norm=t=>String(t??'').replace(/\s+/g,' ').trim();
    ctx.textBaseline='top';
    function font(size,weight=400,face=sans){ctx.font=weight+' '+size+'px '+face;}
    function ellipsis(line,force=false,w=width) {
      const chars=Array.from(norm(line));
      if(!force && ctx.measureText(line).width<=w)return line;
      while(chars.length && ctx.measureText(chars.join('')+'…').width>w)chars.pop();
      return chars.join('').trimEnd()+'…';
    }
    function lines(text,limit) {
      const words=norm(text).match(/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]|(?:(?![\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}])[\p{L}\p{M}\p{N}'’_-])+|\s+|./gu)||[];
      let out=[],line='';
      for(let word of words) {
        if(!line && !word.trim())continue;
        if(ctx.measureText(line+word).width>width && line) {
          out.push(line.trim());line='';
          if(out.length===limit) {out[limit-1]=ellipsis(out[limit-1],true);return out;}
          word=word.trimStart();
        }
        if(ctx.measureText(word).width<=width)line+=word;
        else for(const ch of word){
          if(ctx.measureText(line+ch).width>width) {
            out.push(line);line='';
            if(out.length===limit){out[limit-1]=ellipsis(out[limit-1],true);return out;}
          }
          line+=ch;
        }
      }
      if(line.trim())out.push(line.trim());
      return out;
    }
    const block=(text,top,maxLines,step,fg)=>{
      ctx.fillStyle=fg;
      for(const ln of lines(text,maxLines)){ctx.fillText(ln,left,top);top+=step;}
      return top;
    };
    const label=(text,x,y,fg,maxWidth=width)=>{
      ctx.fillStyle=fg;ctx.fillText(ellipsis(norm(text),false,maxWidth),x,y);
    };
    ctx.fillStyle=paper;ctx.fillRect(0,0,W,H);
    ctx.fillStyle=color('mark','#b03a2b');ctx.fillRect(left,66,65,65);
    ctx.strokeStyle='#fff';ctx.lineWidth=2.7;
    const cx=left+32.5,cy=98.5;
    for(const rx of [22,9.5]){ctx.beginPath();ctx.ellipse(cx,cy,rx,22,0,0,Math.PI*2);ctx.stroke();}
    ctx.beginPath();
    for(const delta of [-11,0,11]){const dx=delta===0?22:19;ctx.moveTo(cx-dx,cy+delta);ctx.quadraticCurveTo(cx,cy+delta*.42,cx+dx,cy+delta);}
    ctx.stroke();
    font(54,850,serif);label('经纬',left+83,66,ink);
    const site=norm(data.site).replace(/^经纬\s*[·|｜]?\s*/,'').split(/\s*·\s*/)[0].replace(/\s*(?:EVENT TRACKER|INTEL|NEWS)$/i,'').replace(/^跑团资料汇总站$/,'跑团资料').replace(/^开源安全脉冲$/,'开源安全');
    font(32,650);label(site||'快讯',left+230,82,ink,width-504);
    font(23,500);ctx.textAlign='right';label(fmtTime(data.time),right,92,muted,265);ctx.textAlign='left';
    ctx.fillStyle=ink;ctx.fillRect(left,174,width,3);
    const badge=norm(data.badge);
    let y=228;
    if(badge){font(28,650);label(badge,left,y,red);y+=64;}
    const title=norm(data.title)||'未命名报道';
    const original=norm(data.original),detail=norm(data.summary);
    const unique=detail && detail!==title && detail!==original;
    const hasOrig=original && original!==title;
    font(unique?58:67,760,serif);
    y=block(title,y,unique?5:(hasOrig?6:8),unique?85:98,ink)+19;
    if(hasOrig){font(29);y=block(original,y,2,49,muted)+24;}
    if(unique) {
      ctx.fillStyle=red;ctx.fillRect(left,y+12,65,5);
      y+=54;
      font(35,400);
      const n=Math.floor((H-315-y)/58);
      if(n>0)y=block(detail,y,Math.min(n,11),58,body);
    }
    const tags=[...new Set((Array.isArray(data.tags)?data.tags:[]).map(norm).filter(Boolean))].slice(0,5);
    if(tags.length){font(26,500);label(tags.map(x=>'#'+x).join('   '),left,H-285,red);}
    ctx.fillStyle=rule;ctx.fillRect(left,H-218,width,2);
    const source=norm(data.source)||site;
    font(29,600);label(source,left,H-185,ink,570);
    font(23,500);ctx.textAlign='right';label(hostOf(data.url),right,H-179,muted,330);ctx.textAlign='left';
    font(23);label(String(data.url||'').slice(0,210),left,H-131,muted);
    font(22);label(data.note||'译文与摘要仅供参考，请以原文为准。',left,H-83,muted);
    return canvas;
  }

  function ensureModal() {
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'sc-share-modal';
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.style.cssText = 'position:fixed;inset:0;z-index:99999;display:none;align-items:center;justify-content:center;padding:18px;background:rgba(3,7,14,.78);backdrop-filter:blur(8px);font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;';
    modal.innerHTML = `
      <div style="width:min(560px,96vw);max-height:94vh;display:flex;flex-direction:column;background:#101a2b;border:1px solid rgba(255,255,255,.16);border-radius:18px;box-shadow:0 30px 90px rgba(0,0,0,.65);overflow:hidden;color:#e9eef8;">
        <div style="display:flex;align-items:center;gap:10px;padding:12px 16px;border-bottom:1px solid rgba(255,255,255,.1);">
          <strong style="font-size:15px;">分享卡片</strong>
          <span id="sc-share-status" style="font-size:12px;color:#8fa3be;margin-left:4px;"></span>
          <button type="button" id="sc-share-close" aria-label="关闭" style="margin-left:auto;width:32px;height:32px;border-radius:50%;border:1px solid rgba(255,255,255,.18);background:transparent;color:#cbd6e8;font-size:18px;cursor:pointer;">×</button>
        </div>
        <div style="padding:14px 16px;overflow:auto;display:flex;justify-content:center;background:#0a111e;">
          <canvas id="sc-share-canvas" width="${W}" height="${H}" style="width:auto;max-width:100%;height:auto;max-height:64vh;border-radius:12px;box-shadow:0 12px 34px rgba(0,0,0,.5);"></canvas>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;padding:12px 16px;border-top:1px solid rgba(255,255,255,.1);justify-content:flex-end;">
          <button type="button" id="sc-share-copy" style="height:36px;padding:0 14px;border-radius:9px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#e9eef8;cursor:pointer;font-size:13px;">复制文字</button>
          <button type="button" id="sc-share-native" style="height:36px;padding:0 14px;border-radius:9px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#e9eef8;cursor:pointer;font-size:13px;display:none;">系统分享</button>
          <button type="button" id="sc-share-download" style="height:36px;padding:0 18px;border-radius:9px;border:0;background:#3b82f6;color:#fff;font-weight:600;cursor:pointer;font-size:13px;">下载 PNG</button>
        </div>
      </div>`;
    document.body.appendChild(modal);
    modal.addEventListener('click', e => { if (e.target === modal) close(); });
    modal.querySelector('#sc-share-close').addEventListener('click', close);
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && modal && modal.style.display !== 'none') close(); });
    modal.querySelector('#sc-share-download').addEventListener('click', downloadPng);
    modal.querySelector('#sc-share-copy').addEventListener('click', copyText);
    modal.querySelector('#sc-share-native').addEventListener('click', nativeShare);
    return modal;
  }

  function status(msg, isErr) {
    const el = modal && modal.querySelector('#sc-share-status');
    if (!el) return;
    el.textContent = msg || '';
    el.style.color = isErr ? '#fca5a5' : '#8fa3be';
  }
  function safeName(s) {
    return String(s || 'card').replace(/[\\/:*?"<>|\r\n]+/g, ' ').trim().slice(0, 42).replace(/\s+/g, '_') || 'card';
  }
  function downloadPng() {
    if (!lastCanvas) return;
    lastCanvas.toBlob(blob => {
      if (!blob) { status('导出失败', true); return; }
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = safeName((current && current.site) + '-' + (current && current.title)) + '.png';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
      status('已生成 PNG');
    }, 'image/png');
  }
  function shareText() {
    if (!current) return '';
    const lines = [];
    if (current.title) lines.push(current.title);
    if (current.summary && current.summary !== current.title) lines.push(current.summary);
    if (current.source || current.time) lines.push([current.source, fmtTime(current.time)].filter(Boolean).join(' · '));
    if (current.url) lines.push(current.url);
    lines.push('—— ' + (current.site || '情报卡片'));
    return lines.join('\n');
  }
  function copyText() {
    const text = shareText();
    const done = ok => status(ok ? '已复制文字' : '复制失败，请手动复制', !ok);
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(() => done(true)).catch(() => fallbackCopy(text, done));
    } else fallbackCopy(text, done);
  }
  function fallbackCopy(text, done) {
    try {
      const ta = document.createElement('textarea');
      ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      const ok = document.execCommand('copy'); ta.remove(); done(ok);
    } catch (e) { done(false); }
  }
  function nativeShare() {
    if (!lastCanvas || !navigator.canShare) return;
    lastCanvas.toBlob(blob => {
      if (!blob) return;
      const file = new File([blob], safeName(current && current.title) + '.png', { type: 'image/png' });
      if (!navigator.canShare({ files: [file] })) { status('当前浏览器不支持文件分享', true); return; }
      navigator.share({ files: [file], title: (current && current.title) || '情报卡片', text: shareText() })
        .then(() => status('已调用系统分享')).catch(err => { if (err && err.name !== 'AbortError') status('分享取消或失败', true); });
    }, 'image/png');
  }
  function close() { if (modal) modal.style.display = 'none'; }

  function open(data) {
    current = Object.assign({ site: '情报卡片', accent: '#4da3ff' }, data || {});
    ensureModal();
    modal.style.display = 'flex';
    status('正在生成卡片…');
    try {
      const canvas = drawCard(current);
      lastCanvas = canvas;
      const preview = modal.querySelector('#sc-share-canvas');
      const ctx = preview.getContext('2d');
      ctx.clearRect(0, 0, W, H);
      ctx.drawImage(canvas, 0, 0);
      const nativeBtn = modal.querySelector('#sc-share-native');
      nativeBtn.style.display = (navigator.canShare && navigator.share) ? '' : 'none';
      status('');
    } catch (e) {
      status('卡片生成失败：' + (e && e.message ? e.message : e), true);
    }
  }

  window.ShareCard = { open, close };
})();
