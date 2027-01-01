import { api, esc } from './core.js';
import { ic } from './icons.js';
import { curImg } from './player.js';
import { matches } from './normsearch.js';
/* The effects form of the pane (card 034): project style, the checklist of effects grouped by category (Baked / Live badge, parameter inputs with min/max hints),
   Save and Suggest with AI. Suggest fills the form only; nothing is written until Save. Every control has an ASCII data-testid. */
const BADGE = { baked: 'پخته', live: 'زنده' };
const num = v => (Number.isFinite(+v) ? +v : 0);
/* text effects (callout / numbered / title): `items` = one line per label «متن | x | y» (x, y = 0..1 on the picture; an optional 4th part = where the label box goes),
   `position` = a preset name («وسط پایین», bottom-center...) or «x, y»; both are turned back into the scene.json values by readForm */
export function itemsToText(items) {
  return (items || []).map(i => [i.text, i.x, i.y].concat(i.at === undefined ? [] : [Array.isArray(i.at) ? i.at.join(',') : i.at]).join(' | ')).join('\n');
}
export function textToItems(txt) {
  const out = [];
  for (const [n, raw] of txt.split('\n').entries()) {
    if (!raw.trim())
      continue;
    const a = raw.split('|').map(x => x.trim()), x = Number(a[1]), y = Number(a[2]);
    if (a.length < 3 || !a[0] || !Number.isFinite(x) || !Number.isFinite(y) || x < 0 || x > 1 || y < 0 || y > 1)
      return { error: `خط ${ n + 1 }: باید «متن | x | y» باشد و x و y بین ۰ و ۱` };
    out.push(a[3] ? { text: a[0], x, y, at: positionValue(a[3]) } : { text: a[0], x, y });
  }
  return { items: out };
}
export function positionText(v) {
  return Array.isArray(v) ? v.join(', ') : String(v);
}
export function positionValue(txt) {
  const m = txt.trim().match(/^(-?[\d.]+)\s*[,،]\s*(-?[\d.]+)$/);
  return m ? [Number(m[1]), Number(m[2])] : txt.trim();
}
/* click point -> 0..1 on the picture box, clamped, 2 decimals (card 15) */
export function pickXY(cx, cy, rect) {
  const f = (v, o, s) => Math.round(Math.min(1, Math.max(0, s ? (v - o) / s : 0)) * 100) / 100;
  return { x: f(cx, rect.left, rect.width), y: f(cy, rect.top, rect.height) };
}
const isNumP = p => !!p && p.type !== 'choice' && p.type !== 'bool' && p.type !== 'text' && p.type !== 'position' && p.type !== 'items';
let stopPick = null;
export function endPick(removeDot = true) {
  if (stopPick)
    stopPick();
  stopPick = null;
  if (removeDot)
    document.querySelectorAll('.fxdot').forEach(d => d.remove());
}
function paramHtml(eid, name, p, val) {
  const lab = esc(p.label_fa || name), tip = p.type === 'choice' ? '' : ` title="${ p.min }..${ p.max }"`;
  if (p.type === 'text')
    return `<label class="fld">${ lab }<input type="text" data-p="${ eid }.${ name }" maxlength="${ p.max_len || 120 }" value="${ esc(val) }"></label>`;
  if (p.type === 'position')
    return `<label class="fld">${ lab } <small class="muted">مثل «وسط پایین» یا 0.5, 0.9</small><input type="text" data-p="${ eid }.${ name }" value="${ esc(positionText(val)) }"></label>`;
  if (p.type === 'items')
    return `<label class="fld">${ lab } <small class="muted">هر خط یک برچسب: متن | x | y (۰ تا ۱)</small><textarea rows="4" data-p="${ eid }.${ name }">${ esc(itemsToText(val)) }</textarea></label>`;
  if (p.type === 'choice')
    return `<label class="fld">${ lab }<select data-p="${ eid }.${ name }">${ p.choices.map(c => `<option${ c === val ? ' selected' : '' }>${ esc(c) }</option>`).join('') }</select></label>`;
  if (p.type === 'bool')
    return `<label class="fld"><input type="checkbox" data-p="${ eid }.${ name }"${ val ? ' checked' : '' }> ${ lab }</label>`;
  return `<label class="fld">${ lab } <small class="muted" dir="ltr">${ p.min }..${ p.max }</small><input type="number" data-p="${ eid }.${ name }" min="${ p.min }" max="${ p.max }" step="${ p.type === 'int' ? 1 : 'any' }" value="${ val }"${ tip }></label>`;
}
export function formHtml(cat, scene, cutIn) {
  const on = Object.fromEntries((scene.effects || []).map(e => [e.effect, e.params || {}]));
  const tin = cutIn !== undefined ? cutIn : (scene.transition_in && scene.transition_in !== 'none' ? scene.transition_in : null);
  if (tin)
    on[tin.effect] = tin.params || {};
  const groups = cat.categories.map(c => `<fieldset><legend>${ esc(c.title_fa) }</legend>` + cat.effects.filter(e => e.category === c.id).map(e => {
    const vals = on[e.id], inner = Object.entries(e.params).map(([n, p]) => paramHtml(e.id, n, p, vals && n in vals ? vals[n] : p.default)).join('');
    return `<div class="fxrow" data-names="${ esc([e.title_fa, e.title_en, e.id].join('|')) }"><label><input type="checkbox" data-eff="${ e.id }" data-kind="${ e.category === 'transition' ? 'tr' : 'fx' }"${ vals ? ' checked' : '' }> ${ esc(e.title_fa) } <span class="badge ${ e.type }">${ BADGE[e.type] }</span></label><div class="fxpar"${ vals ? '' : ' hidden' }>${ inner }${ isNumP(e.params.x) && isNumP(e.params.y) ? `<button type="button" class="quiet" data-testid="fx-pick-${ e.id }" data-help="fxpick" style="min-height:40px">${ ic('target') } انتخاب جا روی تصویر</button>` : '' }</div></div>`;
  }).join('') + '</fieldset>').join('');
  const styles = `<label class="fld">سبک پروژه<select data-testid="fx-style"><option value="">—</option>${ cat.styles.map(s => `<option value="${ esc(s.id) }">${ esc(s.title_fa) }</option>`).join('') }</select></label>`;
  const hold = `<label class="fld" data-help="fxhold">مکث بعد از آخرین متن (ثانیه) <small class="muted" dir="ltr">0..8 / auto</small><input type="text" data-testid="fx-hold" inputmode="decimal" value="${ esc(scene.hold_s === 'auto' ? 'auto' : scene.hold_s || 0) }"></label>`;
  const trDur = `<label class="fld" data-testid="fx-tr-in" data-help="fxtrin">ترنزیشن شروع این نما: مدت (ثانیه) <small class="muted" dir="ltr">0.1..3</small><input type="number" data-testid="fx-tr-in-dur" min="0.1" max="3" step="any" value="${ tin ? tin.dur : 0.8 }"></label>`;
  const search = '<input type="search" class="fxsearch" data-testid="fx-search" placeholder="جست‌وجو در افکت‌ها و ترنزیشن‌ها…" aria-label="جست‌وجو در افکت‌ها و ترنزیشن‌ها">';
  return `${ styles }${ hold }${ trDur }${ search }<p class="muted" data-testid="fx-search-empty" hidden>چیزی پیدا نشد</p><div data-testid="fx-list">${ groups }</div>
<p class="muted" data-testid="fx-empty"${ (scene.effects || []).length || tin ? ' hidden' : '' }>هنوز افکتی برای این نما انتخاب نشده.</p>
<div class="row"><button type="button" class="quiet" data-testid="fx-save" data-help="fxsave" style="min-height:40px">ذخیره</button><button type="button" class="quiet" data-testid="fx-suggest" data-help="fxsuggest" style="min-height:40px">پیشنهاد هوش مصنوعی</button></div>`;
}
function trDur(host, old) {
  const i = host.querySelector('[data-testid="fx-tr-in-dur"]'), v = i ? Number(i.value) : NaN;
  return v >= 0.1 && v <= 3 ? v : old.transition_in && old.transition_in.dur ? old.transition_in.dur : 0.8;
}
/* the form -> a scene (checked rows only); returns {scene} or {error} (a value outside its min/max is refused here, next to the input) */
export function readForm(host, cat, old) {
  const byId = Object.fromEntries(cat.effects.map(e => [e.id, e])), effects = [];
  let tr = null, bad = null;
  host.querySelectorAll('[data-eff]:checked').forEach(cb => {
    const e = byId[cb.dataset.eff], params = {};
    host.querySelectorAll(`[data-p^="${ e.id }."]`).forEach(inp => {
      const n = inp.dataset.p.slice(e.id.length + 1), p = e.params[n];
      inp.classList.remove('bad');
      if (p.type === 'text' || p.type === 'position' || p.type === 'items') {
        if (p.type === 'items') {
          const r = textToItems(inp.value);
          if (r.error) {
            inp.classList.add('bad');
            bad = bad || `${ e.title_fa }: ${ r.error }`;
          }
          params[n] = r.items || [];
        } else {
          params[n] = p.type === 'position' ? positionValue(inp.value) : inp.value;
        }
        return;
      }
      params[n] = p.type === 'choice' ? inp.value : p.type === 'bool' ? inp.checked : num(inp.value);
      if (p.type !== 'choice' && p.type !== 'bool' && (params[n] < p.min || params[n] > p.max)) {
        inp.classList.add('bad');
        bad = bad || `${ e.title_fa }: «${ p.label_fa || n }» باید بین ${ p.min } و ${ p.max } باشد`;
      }
    });
    if (e.category === 'transition')
      tr = { effect: e.id, dur: trDur(host, old), params };
    else
      effects.push({ id: 'e' + (effects.length + 1), effect: e.id, type: e.type, params, start: 0, end: null });
  });
  const hi = host.querySelector('[data-testid="fx-hold"]');
  let hold = 0;
  if (hi) {
    const raw = hi.value.trim().toLowerCase().replace(',', '.');
    hold = raw === 'auto' ? 'auto' : raw === '' ? 0 : Number(raw);
    hi.classList.remove('bad');
    if (hold !== 'auto' && !(hold >= 0 && hold <= 8)) {
      hi.classList.add('bad');
      bad = bad || 'مکث بعد از آخرین متن باید عددی بین ۰ و ۸ یا auto باشد';
    }
  }
  return bad ? { error: bad } : { scene: { ...old, hold_s: hold, effects, transition_in: tr || 'none' } };
}
export function mountForm(host, shot, d, cat, msg, onSaved) {
  endPick();
  host.innerHTML = formHtml(cat, d.scene, d.cut_in === undefined ? undefined : d.cut_in);
  const q = s => host.querySelector(`[data-testid="${ s }"]`);
  q('fx-search').oninput = () => {
    let any = false;
    host.querySelectorAll('.fxrow').forEach(r => {
      const show = matches(q('fx-search').value, r.dataset.names.split('|')) || !!r.querySelector('[data-eff]:checked');
      r.hidden = !show;
      any = any || show;
    });
    host.querySelectorAll('[data-testid="fx-list"] fieldset').forEach(f => f.hidden = !f.querySelector('.fxrow:not([hidden])'));
    q('fx-search-empty').hidden = any;
  };
  q('fx-style').value = d.style || '';
  q('fx-style').onchange = async () => {
    try {
      await api('/api/fx/style', { style: q('fx-style').value });
    } catch (e) {
      msg(String(e.message || e));
    }
  };
  host.onclick = ev => {
    const b = ev.target.closest('[data-testid^="fx-pick-"]'), c = curImg();
    if (!b || !c)
      return;
    const id = b.dataset.testid.slice(8), f = c.f;
    endPick(false);
    f.classList.add('fxpicking');
    f.style.cursor = 'crosshair';
    const onKey = e => { if (e.key === 'Escape') endPick(false); };
    const onPick = e => {
      const r = pickXY(e.clientX, e.clientY, f.getBoundingClientRect());
      e.preventDefault();
      e.stopPropagation();
      for (const n of ['x', 'y']) {
        const inp = host.querySelector(`[data-p="${ id }.${ n }"]`);
        if (inp) {
          inp.value = r[n];
          inp.dispatchEvent(new Event('input', { bubbles: true }));
          inp.dispatchEvent(new Event('change', { bubbles: true }));
        }
      }
      f.querySelectorAll('.fxdot').forEach(x => x.remove());
      const dot = document.createElement('span');
      dot.className = 'fxdot';
      dot.style.cssText = `position:absolute;left:${ r.x * 100 }%;top:${ r.y * 100 }%;width:12px;height:12px;margin:-6px 0 0 -6px;border-radius:50%;background:var(--accent);pointer-events:none`;
      if (getComputedStyle(f).position === 'static')
        f.style.position = 'relative';
      f.appendChild(dot);
      endPick(false);
    };
    f.addEventListener('click', onPick, true);
    document.addEventListener('keydown', onKey);
    stopPick = () => {
      f.removeEventListener('click', onPick, true);
      document.removeEventListener('keydown', onKey);
      f.classList.remove('fxpicking');
      f.style.cursor = '';
    };
  };
  host.onchange = ev => {
    const cb = ev.target.closest('[data-eff]');
    if (!cb)
      return;
    cb.closest('.fxrow').querySelector('.fxpar').hidden = !cb.checked;
    if (cb.checked && cb.dataset.kind === 'tr')  // one transition between two shots
      host.querySelectorAll('[data-kind=tr]:checked').forEach(o => { if (o !== cb) { o.checked = false; o.closest('.fxrow').querySelector('.fxpar').hidden = true; } });
    q('fx-empty').hidden = !!host.querySelector('[data-eff]:checked');
  };
  q('fx-save').onclick = async () => {
    const r = readForm(host, cat, d.scene);
    if (r.error)
      return msg(r.error);
    try {
      const s = await api('/api/fx/save', { shot, scene: r.scene });
      d.scene = s.scene;
      document.dispatchEvent(new Event('kit:fx-saved'));
      msg('ذخیره شد');
      onSaved && onSaved();
    } catch (e) {
      msg(String(e.message || e));
    }
  };
  q('fx-suggest').onclick = async () => {
    msg('در حال پرسیدن از هوش مصنوعی…');
    try {
      const s = await api('/api/fx/suggest', { shot });
      const ti = s.scene && s.scene.transition_in;
      const cutIn = ti && typeof ti === 'object' ? ti : ti === 'none' ? null : d.cut_in;
      mountForm(host, shot, { ...d, scene: s.scene, cut_in: cutIn }, cat, msg, onSaved);
      msg('پیشنهاد در فرم آمد؛ تا «ذخیره» را نزنی چیزی نوشته نمی‌شود');
    } catch (e) {
      msg(String(e.message || e));
    }
  };
}
