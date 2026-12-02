import { S } from './state.js';
import { $, api, esc, fail } from './core.js';
import { sel } from './select.js';
import { curImg } from './player.js';
import { proposalEl } from './aipreview.js';
/* The AI chat dialog (header button #aiBtn): a message list, a box, job chips. Every reply may carry a preview (see aipreview.js). */
const JOBS = [['ask', 'پرسش'], ['convert', 'تبدیل سناریو'], ['translate', 'ترجمهٔ صحنه'], ['translate_all', 'ترجمهٔ همه'], ['review', 'بررسی تصویر'], ['place', 'چیدن inbox']];
const HELP_KEY = { ask: 'aiJobAsk', convert: 'aiJobConvert', translate: 'aiJobTranslate', translate_all: 'aiJobTranslateAll', review: 'aiJobReview', place: 'aiJobPlace' };
const PH = { ask: 'سؤالت را دربارهٔ همین پروژه بنویس…', convert: 'متن سناریو را اینجا بچسبان…' };
const PH_NONE = 'لازم نیست چیزی بنویسی؛ «بفرست» را بزن';
const EMPTY = 'اینجا می‌شود از هوش مصنوعی سؤال پرسید، سناریو را به قالب پروژه تبدیل کرد، صحنه‌ها را ترجمه کرد، تصویر را بررسی کرد یا فایل‌های inbox را چید. یکی از دکمه‌های پایین را انتخاب کن.';
const NEED_TEXT = { ask: 'سؤال را بنویسید', convert: 'متن سناریو را بنویسید' };
let DLG = null;
function sceneId() {
  const el = document.getElementById('b' + S.cur);
  const s = el && el.closest('section[data-scene]');
  return s ? s.dataset.scene : null;
}
function lineNow() {
  const a = document.activeElement;
  return a && a.matches && a.matches('textarea[data-key],input[data-key]') && a.value.trim() ? a.value.trim() : null;
}
export function context(line = lineNow()) {
  const ci = typeof curImg === 'function' ? curImg() : null;
  const cur = ci && ci.m && ci.m.id;
  return {
    view: $('#gallery') && !$('#gallery').hidden ? 'gallery' : 'story',
    book: S.book,
    lang: $('#showEN').checked ? 'en' : 'fa',
    scene: sceneId(),
    line,
    images: sel.size ? [...sel] : (cur ? [cur] : []),
    tab: 'chat'
  };
}
const short = t => t.length > 40 ? t.slice(0, 40) + '…' : t;
const ctxLine = c => [`صفحه: ${ c.view === 'gallery' ? 'گالری' : S.book === 'refs' ? 'رفرنس‌ها' : 'داستان' }`, c.scene ? `صحنه: ${ c.scene }` : '', c.images.length ? `تصویر: ${ c.images.join('، ') }` : '', c.line ? `خط: ${ short(c.line) }` : '', `زبان: ${ c.lang === 'en' ? 'انگلیسی' : 'فارسی' }`].filter(Boolean).join(' · ');
function build() {
  const el = document.createElement('dialog');
  el.className = 'vdlg aidlg';
  el.id = 'aiDlg';
  el.dir = 'rtl';
  el.setAttribute('aria-labelledby', 'aiDlgTitle');
  el.innerHTML = `<div class="vhead"><h2 id="aiDlgTitle">هوش مصنوعی</h2></div>
    <div class="aibody"><div class="aimsgs" id="aiMsgs" aria-live="polite"><p class="muted aiempty">${ EMPTY }</p></div>
    <div class="aijobs" role="group" aria-label="نوع کار">${ JOBS.map(([k, t]) => `<button type="button" class="vpill o" data-aijob="${ k }" aria-pressed="false" data-help="${ HELP_KEY[k] }">${ t }</button>`).join('') }</div>
    <p class="aictx muted" id="aiCtx"></p>
    <div class="airow"><textarea id="aiText" rows="3" aria-label="پیام" placeholder="بنویسید… (Ctrl+Enter برای فرستادن)"></textarea><button type="button" class="vpill" id="aiSend" data-help="aiSend">بفرست</button></div></div>
    <div class="vfoot"><span class="muted" id="aiBusy"></span><button type="button" class="vpill o" data-vclose="1" data-help="vdClose">بستن</button></div>`;
  return el;
}
export function openAiChat({ job, payload } = {}) {
  if (!DLG || !DLG.el.open) {
    const el = build(), prev = document.activeElement;
    const st = { el, mode: 'ask', busy: false, line: lineNow() };
    DLG = st;
    const msgs = $('#aiMsgs', el);
    st.add = (cls, node) => {
      const d = typeof node === 'string' ? Object.assign(document.createElement('div'), { className: 'aim ' + cls, innerHTML: `<div class="aitext" dir="auto">${ esc(node) }</div>` }) : node;
      const mm = el.querySelector('#aiMsgs');
      const em = mm.querySelector('.aiempty');
      if (em) em.remove();
      mm.append(d);
      d.scrollIntoView && d.scrollIntoView({ block: 'nearest' });
    };
    const refresh = () => {
      el.querySelector('#aiText').placeholder = (PH[st.mode] || PH_NONE) + ' (Ctrl+Enter)';
      el.querySelector('#aiCtx').textContent = ctxLine(context(st.line));
      el.querySelectorAll('[data-aijob]').forEach(b => {
        b.setAttribute('aria-pressed', String(b.dataset.aijob === st.mode));
        b.classList.toggle('on', b.dataset.aijob === st.mode);
      });
    };
    st.setMode = m => { st.mode = m; refresh(); };
    st.run = async (body, label) => {
      if (st.busy) return;
      st.busy = true;
      el.querySelector('#aiSend').disabled = true;
      el.querySelector('#aiBusy').textContent = 'در حال فکر کردن…';
      st.add('me', label);
      try {
        const p = await api('/api/ai/run', body);
        st.add('bot', proposalEl(p, st.run));
      } catch (e) {
        fail(e);
      }
      st.busy = false;
      el.querySelector('#aiSend').disabled = false;
      el.querySelector('#aiBusy').textContent = '';
    };
    st.send = () => {
      const ta = el.querySelector('#aiText'), text = ta.value.trim(), c = context(st.line), m = st.mode;
      if (NEED_TEXT[m] && !text) { el.querySelector('#aiBusy').textContent = NEED_TEXT[m] + '؛ بعد «بفرست» را بزن'; return; }
      el.querySelector('#aiBusy').textContent = '';
      let body, label = text;
      if (m === 'ask') body = { job: 'ask', question: text, context: c };
      else if (m === 'convert') body = { job: 'convert', text };
      else if (m === 'translate') {
        if (!c.scene) return fail('صحنه‌ای انتخاب نشده');
        body = { job: 'translate', scene: c.scene };
        label = 'ترجمهٔ صحنه ' + c.scene;
      } else if (m === 'translate_all') { body = { job: 'translate' }; label = 'ترجمهٔ همه'; }
      else if (m === 'review') {
        if (!c.images.length) return fail('تصویری انتخاب نشده');
        body = { job: 'review', id: c.images[0] };
        label = 'بررسی تصویر ' + c.images[0];
      } else { body = { job: 'place' }; label = 'چیدن فایل‌های inbox'; }
      ta.value = '';
      st.run(body, label);
    };
    el.addEventListener('click', e => {
      const r = el.getBoundingClientRect();
      if (e.target === el && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) return el.close();
      const b = e.target.closest('button');
      if (!b || !el.contains(b)) return;
      if (b.dataset.vclose) el.close();
      else if (b.dataset.aijob) st.setMode(b.dataset.aijob);
      else if (b.id === 'aiSend') st.send();
    });
    el.addEventListener('keydown', e => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && e.target.id === 'aiText') { e.preventDefault(); st.send(); }
    });
    el.addEventListener('close', () => {
      if (DLG === st) DLG = null;
      const tt = el.querySelector('#toast');
      if (tt) document.body.append(tt);
      el.remove();
      if (document.querySelector('dialog[open]')) return;
      const vis = n => n && n.isConnected && n.getClientRects().length > 0;
      const back = vis(prev) ? prev : vis($('#moreBtn')) ? $('#moreBtn') : $('#aiBtn');
      if (back && back.focus) back.focus();
    });
    document.querySelectorAll('dialog.dlg:not(.ask)[open]').forEach(d => d.close());
    document.body.appendChild(el);
    refresh();
    el.showModal();
    el.querySelector('#aiText').focus();
  }
  const st = DLG;
  if (job) {
    st.setMode(job === 'convert' || job === 'place' ? job : st.mode);
    st.run({ job, ...(payload || {}) }, job === 'place' ? 'چیدن فایل‌های inbox' : 'تبدیل ' + ((payload && payload.inbox_file) || 'سناریو'));
  }
  return st;
}
export function boot_aichat() {
  const b = $('#aiBtn');
  if (b) b.addEventListener('click', () => openAiChat());
}
