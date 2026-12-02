import { S } from './state.js';
import { reload } from './panels.js';
import { redrawDialog } from './dialogs.js';
import { openFromV } from './editors.js';
/* Shared state and helpers: api calls, copy, auto-grow, the open-editor registry, dirty tracking. */
export const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
export const audio = new Audio(), SILENT = 3.2;
export const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;'
}[c]));
export function fmt(t) {
  t = esc(t);
  t = t.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/\*(.+?)\*/g, '<i>$1</i>');
  t = t.replace(/〔(واقعیت|فرضیه) \| (.*?)〕/g, (m, a, b) => `<span class="tag ${ a === 'واقعیت' ? 'fact' : 'hyp' }">${ a }<small>${ b }</small></span>`);
  return t.replace(/`(.+?)`/g, '<code>$1</code>');
}
export async function api(path, body) {
  const payload = body && typeof body === 'object' && !Array.isArray(body)
    ? { book: S.book || 'story', ...body }
    : body;
  const r = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok)
    throw new Error(j.error || 'خطا ' + r.status);
  return j;
}
export function runAsk(html, onOpen, valFn) {
  return new Promise(res => {
    const dlg = document.createElement('dialog');
    dlg.className = 'dlg ask';
    dlg.innerHTML = html;
    document.body.appendChild(dlg);
    let out = valFn ? null : false;
    dlg.addEventListener('close', () => {
      dlg.remove();
      res(out);
    });
    dlg.addEventListener('click', e => {
      if (e.target === dlg)
        dlg.close();
      const b = e.target.closest('[data-ask]');
      if (b) {
        if (b.dataset.ask === 'ok')
          out = valFn ? valFn(dlg) : true;
        dlg.close();
      }
      const ch = e.target.closest('[data-askchip]');
      if (ch) {
        const inp = dlg.querySelector('input');
        if (inp) {
          inp.value = ch.dataset.askchip;
          inp.focus();
        }
      }
    });
    dlg.addEventListener('keydown', e => {
      if (e.key === 'Enter' && e.target.tagName === 'INPUT' && !e.isComposing) {
        e.preventDefault();
        dlg.querySelector('[data-ask=ok]').click();
      }
    });
    dlg.showModal();
    if (onOpen)
      onOpen(dlg);
  });
}
export const askAlert = (msg, title = 'توجه', isHtml = false) => runAsk(`<h3>${ esc(title) }</h3><div class="askmsg" dir="rtl">${ isHtml ? msg : esc(msg) }</div><div class="dbar"><span class="sp"></span><button type="button" class="b pri" data-ask="ok">باشه</button></div>`, d => d.querySelector('[data-ask=ok]').focus());
export const askConfirm = (msg, okLabel = 'تأیید') => runAsk(`<p class="askmsg">${ esc(msg) }</p><div class="dbar"><span class="sp"></span><button type="button" class="quiet" data-ask="cancel">انصراف</button><button type="button" class="b pri" data-ask="ok">${ esc(okLabel) }</button></div>`, d => d.querySelector('[data-ask=ok]').focus());
export const askPrompt = (msg, def = '', {placeholder = '', chips = []} = {}) => runAsk(`<p class="askmsg">${ esc(msg) }</p><input type="text" value="${ esc(def) }" placeholder="${ esc(placeholder) }" autocomplete="off">${ chips.length ? `<div class="askchips">${ chips.map(c => `<button type="button" class="chip" data-askchip="${ esc(c) }">${ esc(c) }</button>`).join('') }</div>` : '' }<div class="dbar"><span class="sp"></span><button type="button" class="quiet" data-ask="cancel">انصراف</button><button type="button" class="b pri" data-ask="ok">ثبت</button></div>`, d => {
  const i = d.querySelector('input');
  i.focus();
  i.select();
}, d => d.querySelector('input').value);
export const askNewScene = () => runAsk(`<h3>صحنهٔ جدید</h3><div class="askrow"><label class="fld">عنوان صحنه<input type="text" data-ns="title" value="صحنهٔ جدید" maxlength="60" autocomplete="off"></label><label class="fld">تعداد تصویر<input type="number" data-ns="n" min="0" max="12" value="1"></label></div><div class="dbar"><span class="sp"></span><button type="button" class="quiet" data-ask="cancel">انصراف</button><button type="button" class="b pri" data-ask="ok">ساخت صحنه</button></div>`, d => {
  const i = d.querySelector('[data-ns=title]');
  i.focus();
  i.select();
}, d => ({
  title: d.querySelector('[data-ns=title]').value,
  images: Math.max(0, Math.min(12, +d.querySelector('[data-ns=n]').value || 0))
}));
/* ask title + image count, then create the scene: after = scene id, '' = end, first = before the first scene. Returns the new id or null */
export async function createSceneFlow(after, first) {
  const res = await askNewScene();
  if (!res)
    return null;
  const r = await api('/api/addscene', { after, ...first ? { first: true } : {}, title: res.title, images: res.images });
  return r.scene;
}
export const fail = e => askAlert(e.message || e, 'خطا');
/* Persian digits for numbers shown in the chrome (۴۵ / ۵۰) */
export const fa = n => String(n).replace(/\d/g, d => '۰۱۲۳۴۵۶۷۸۹'[d]);
/* a one-line note at the bottom of the page that goes away by itself */
let TOAST_T = 0;
export function toast(msg) {
  showToast(msg);
}
export function toastAct(msg, label, fn) {
  showToast(msg, label, fn);
}
function showToast(msg, label, fn) {
  const t = $('#toast');
  if (!t)
    return;
  t.textContent = msg + (label ? ' ' : '');
  if (label && fn) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'quiet';
    b.textContent = label;
    b.onclick = () => {
      t.hidden = true;
      fn();
    };
    t.append(b);
  }
  t.hidden = false;
  const md = document.querySelector('dialog#aiDlg[open]'); // the AI chat is modal (the page is inert): the toast lives inside it meanwhile
  const home = () => { if (t.parentNode !== document.body) document.body.append(t); };
  if (md) md.append(t); else home();
  clearTimeout(TOAST_T);
  TOAST_T = setTimeout(() => { t.hidden = true; home(); }, label ? 7000 : 2600);
}
export const voiceUrl = (v, lg, id, name) => (v && v.srcs && v.srcs[name]) || (name === 'default' ? `audio/${ lg }/${ id }.mp3` : /^[0-9a-f]{8}$/.test(name) ? `audio/${ lg }/${ id }_${ name }.mp3` : `audio/${ lg }/${ id }.${ name }.mp3`);
export const matchFilter = (m, v = S.filter) => !m ? false : v === 'all' || (v === 'missing' ? !m.src : v === 'none' ? !m.status : v === 'note' ? !!m.note : v === 'stale' ? m.stale : v === 'ok' ? !!m.src && m.status === 'ok' && !m.off : m.status === v);
const its = (b, f) => (b?.items || []).map(f);
export const SEARCH_FIELDS = [
  ['say', 'دیالوگ فارسی', ({ b }) => (b?.items || []).filter(i => i.k === 'say').map(i => i.fa)],
  ['en', 'ترجمهٔ انگلیسی', ({ b }) => its(b, i => i.en)],
  ['act', 'توضیح تصویر', ({ b }) => (b?.items || []).filter(i => i.k === 'act').map(i => i.fa)],
  ['ptitle', 'نام تصویر', ({m}) => [m?.title]],
  ['note', 'یادداشت', ({ m }) => [m?.note]],
  ['prompt', 'پرامپت تصویر', ({ m }) => [m?.prompt]],
  ['vprompt', 'پرامپت ویدیو', ({ m }) => [m?.vprompt]],
  ['fx', 'توصیهٔ ادیت', ({ m, sc }) => [m?.fx, sc?.fx]],
  ['sp', 'گوینده', ({ b }) => its(b, i => i.sp)],
  ['sctitle', 'عنوان صحنه', ({ sc }) => [sc?.title]],
  ['env', 'محیط صحنه', ({ sc }) => (sc?.env || []).map(e => typeof e === 'string' ? e : e?.text)],
  ['id', 'شناسه', ({ m }) => [m?.id]]
];
export const matchSearch = (t, q = S.q, field = '') => {
  const tk = (q || '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!tk.length)
    return true;
  const fs = SEARCH_FIELDS.filter(([k]) => !field || k === field).map(([, , g]) => g(t).filter(Boolean).map(x => String(x).toLowerCase()));
  return tk.every(w => fs.some(vs => vs.some(v => v.includes(w))));
};
export const searchRowsHtml = q => {
  if (!(q || '').trim())
    return '';
  const scOf = b => S.P.scenes.find(s => s.blocks.includes(b));
  const tg = S.BL.flatMap(b => (b.images.length ? b.images : [null]).map(m => ({ b, m, sc: scOf(b) })));
  const rows = [['', 'همه', tg.filter(t => matchSearch(t, q)).length]].concat(SEARCH_FIELDS.map(([k, t]) => [k, t, tg.filter(x => matchSearch(x, q, k)).length]).filter(r => r[2] > 0));
  return '<h4>نتیجهٔ جست‌وجو</h4>' + (rows[0][2] ? rows.map(([k, t, n]) => `<button type="button" class="opt${ (S.qf || '') === k ? ' sel' : '' }" data-qf="${ k }" aria-pressed="${ (S.qf || '') === k }"><span>${ t }</span><span class="c">${ fa(n) }</span></button>`).join('') : '<p class="muted">چیزی پیدا نشد</p>');
};
export const matchItem = (target, v = S.filter, q = S.q) => matchFilter(target.m, v) && matchSearch(target, q, S.qf);
/* How a line is addressed to the server: by its picture (index counted from the picture's own [IMG] line, so it survives moving the
   picture), or by the scene for lines above the first picture. `key` is the name of the number ('index', or 'after' when adding). */
export function lineRef(scene, ln, key = 'index') {
  const sc = S.P.scenes.find(s => s.id === scene);
  for (const b of sc ? sc.blocks : []) {
    const im = b.images[0];
    if (im && ln >= im.ln && ln < im.end)
      return {
        image: im.id,
        [key]: ln - im.ln
      };
  }
  return {
    scene,
    [key]: ln
  };
}
export const TT = () => S.P.tts || {
    default: '',
    catalog: []
  }, modelById = id => TT().catalog.find(m => m.id === id);
export const modelOpts = (sel, withDefault, hint) => (withDefault ? `<option value="">پیش‌فرض (${ esc(TT().default) })</option>` : '') + TT().catalog.map(m => `<option value="${ esc(m.id) }"${ m.id === sel ? ' selected' : '' }>${ esc(m.id) } · $${ esc(m.price) }/k${ m.voices.length ? '' : ' · بدون فهرست صدا' }${ hint ? hint(m) : '' }</option>`).join('') + (sel && !modelById(sel) ? `<option value="${ esc(sel) }" selected>${ esc(sel) } (توی فهرست نیست)</option>` : '');
export const voiceOpts = (model, sel) => {
  const m = modelById(model), vs = m ? m.voices : [];
  return vs.map(v => `<option value="${ esc(v.name) }"${ v.name === sel ? ' selected' : '' }>${ esc(v.name) }${ v.accent && v.accent !== '؟' ? ' · ' + esc(v.accent) : '' }</option>`).join('') + (sel && !vs.some(v => v.name === sel) ? `<option value="${ esc(sel) }" selected>${ vs.length ? '' : '' }${ esc(sel) }${ vs.length ? ' (توی این مدل نیست)' : '' }</option>` : '');
};
const smpAudio = new Audio();
export async function sample(model, voice, btn) {
  const t = btn.textContent;
  btn.disabled = true;
  btn.textContent = '…';
  audio.pause();
  try {
    const r = await api('/api/sample', {
      model,
      voice
    });
    smpAudio.src = r.url;
    await smpAudio.play();
  } catch (e) {
    fail(e);
  } finally {
    btn.disabled = false;
    btn.textContent = t;
  }
}
export function formatJobErrors(errors) {
  const seen = new Set();
  const unique = [];
  for (const e of errors) {
    const s = String(e || '').trim();
    if (s && !seen.has(s)) {
      seen.add(s);
      unique.push(s);
    }
  }
  const maxItems = 6;
  const shown = unique.slice(0, maxItems);
  const rem = unique.length - maxItems;
  const formatLine = err => {
    const m = err.match(/^([A-Za-z0-9_.-]+)\s*\(([^)]+)\):\s*(.+)$/);
    if (m) {
      const [, id, lang, rest] = m;
      const paren = rest.match(/^(.*?)\s*(\([^)]*[A-Za-z][^)]*\))$/);
      if (paren) {
        return `<div><bdi dir="ltr">${ esc(id) }</bdi> (${ esc(lang) }): ${ esc(paren[1]) } <bdi dir="auto">${ esc(paren[2]) }</bdi></div>`;
      }
      const colon = rest.match(/^(.*?:\s*)([A-Za-z0-9_ -]+)$/);
      if (colon) {
        return `<div><bdi dir="ltr">${ esc(id) }</bdi> (${ esc(lang) }): ${ esc(colon[1]) }<bdi dir="auto">${ esc(colon[2]) }</bdi></div>`;
      }
      return `<div><bdi dir="ltr">${ esc(id) }</bdi> (${ esc(lang) }): ${ esc(rest) }</div>`;
    }
    return `<div dir="auto"><bdi>${ esc(err) }</bdi></div>`;
  };
  let html = shown.map(formatLine).join('');
  if (rem > 0) {
    html += `<div>و ${ fa(rem) } مورد دیگر</div>`;
  }
  return html;
}

let JOBT = null;
export function pollJob() {
  if (JOBT)
    return;
  const jp = $('#jobPill');
  const syncPill = j => {
    if (!jp)
      return;
    const on = j.state === 'running';
    jp.hidden = !on;
    if (on)
      jp.textContent = j.total ? `صدا: ${ fa(j.done) }/${ fa(j.total) }…` : 'در حال ساخت صدا…';
  };
  const tick = async () => {
    try {
      const j = await (await fetch('/api/job')).json();
      syncPill(j);
      document.querySelectorAll('[data-job]').forEach(x => x.textContent = x.dataset.job === j.scene && j.state === 'running' ? `${ fa(j.done) }/${ fa(j.total) } خط ساخته شد…` : '');
      if (j.state !== 'running') {
        clearInterval(JOBT);
        JOBT = null;
        await reload();
        if (typeof redrawDialog === 'function')
          redrawDialog();
        if (j.errors && j.errors.length)
          askAlert(formatJobErrors(j.errors), 'بعضی خط‌ها ساخته نشدن', true);
        if (j.warnings && j.warnings.length) {
          const uniqueWarns = Array.from(new Set(j.warnings.map(w => String(w || '').trim()).filter(Boolean)));
          if (uniqueWarns.length)
            askAlert(uniqueWarns.slice(0, 6).join('\n'), 'هشدار');
        }
      }
    } catch (e) {
    }
  };
  tick();
  JOBT = setInterval(tick, 2000);
}
/* copy text to the clipboard (a plain textarea when the browser does not allow the clipboard API); resolves when done */
export function copyText(t) {
  const fb = () => {
    const a = document.createElement('textarea');
    a.value = t;
    document.body.appendChild(a);
    a.select();
    document.execCommand('copy');
    a.remove();
  };
  return navigator.clipboard ? navigator.clipboard.writeText(t).catch(fb) : Promise.resolve(fb());
}
export function copy(t, btn) {
  copyText(t).then(() => {
    const o = btn.innerHTML;
    btn.textContent = 'کپی شد';
    setTimeout(() => btn.innerHTML = o, 1500);
  });
}
export const grow = ta => {
  ta.style.height = 'auto';
  ta.style.height = ta.scrollHeight + 4 + 'px';
};
export const autoGrow = ta => {
  ta.addEventListener('input', () => grow(ta));
  requestAnimationFrame(() => grow(ta));
};
const EDITORS = new Set();
export function onLeave(w, fn) {
  let busy = false;
  const run = async () => {
    if (busy || !w.isConnected)
      return;
    busy = true;
    try {
      await fn();
    } finally {
      busy = false;
    }
  };
  EDITORS.add({
    w,
    run
  });
  w.addEventListener('focusout', () => setTimeout(() => {
    if (w._keep || w.contains(document.activeElement) || !document.hasFocus())
      return;
    run();
  }, 0));
}
/* dirty tracking: every editable textarea has data-key + data-orig; its save button is green while they differ */
export function track(ta, btn) {
  const f = () => {
    const d = ta.value !== ta.dataset.orig;
    btn.classList.toggle('dirty', d);
    ta.classList.toggle('dirty', d);
  };
  ta.addEventListener('input', f);
  f();
}
const anyDirty = () => $$('textarea[data-key],input[data-key]').some(t => t.value !== t.dataset.orig) || $$('[contenteditable][data-key]').some(t => t.innerText !== t.dataset.orig);
export function boot_core() {
  /* a click anywhere outside an open editor commits it (saves a change, otherwise just closes). Works even when the browser does not report focus changes. */
  document.addEventListener('pointerdown', async e => {
    const t = e.target, inner = t.closest && t.closest('.v'), bar = t.closest && t.closest('.addbar button');
    const pend = inner ? {
      type: 'v',
      scene: inner.closest('section[data-scene]').dataset.scene,
      ln: inner.dataset.ln,
      k: inner.dataset.k
    } : bar ? {
      type: 'a',
      scene: bar.closest('section[data-scene]').dataset.scene,
      after: bar.parentElement.dataset.after,
      kind: bar.dataset.add
    } : null;
    const r0 = S.RELOADS;
    let ran = false;
    for (const x of [...EDITORS]) {
      if (!x.w.isConnected) {
        EDITORS.delete(x);
        continue;
      }
      if (x.w._keep || x.w.contains(t))
        continue;
      ran = true;
      await x.run();
    }
    /* the note / edit-advice popover: a click outside saves what changed and closes it */
    document.querySelectorAll('.nbox:not(.hide)').forEach(nb => {
      if (nb.contains(t) || t.closest && (t.closest('#bNote') || t.closest('[data-pact="note"]')))
        return;
      nb.querySelectorAll('textarea').forEach(x => {
        if (x.value !== x.dataset.orig && x._save)
          x._save();
      });
      nb.classList.add('hide');
      nb.closest('figure.shot')?.querySelector('[data-pact="note"]')?.classList.remove('open');
      $('#bNote')?.classList.remove('open');
    });
    if (ran && S.RELOADS !== r0 && pend) {
      const sec = document.querySelector(`section[data-scene="${ pend.scene }"]`);
      if (!sec)
        return;
      if (pend.type === 'v') {
        const v = [...sec.querySelectorAll('.v')].find(x => x.dataset.ln === pend.ln && x.dataset.k === pend.k);
        if (v)
          openFromV(v);
      } else {
        const bt = sec.querySelector(`.addbar[data-after="${ pend.after }"] button[data-add="${ pend.kind }"]`);
        if (bt)
          bt.click();
      }
    }
  }, true);
  window.addEventListener('beforeunload', e => {
    if (anyDirty()) {
      e.preventDefault();
      e.returnValue = '';
    }
  });
}
