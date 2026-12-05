import { api, esc } from './core.js';
/* The effects form of the pane (card 034): project style, the checklist of effects grouped by category (Baked / Live badge, parameter inputs with min/max hints),
   Save and Suggest with AI. Suggest fills the form only; nothing is written until Save. Every control has an ASCII data-testid. */
const BADGE = { baked: 'پخته', live: 'زنده' };
const num = v => (Number.isFinite(+v) ? +v : 0);
function paramHtml(eid, name, p, val) {
  const lab = esc(p.label_fa || name), tip = p.type === 'choice' ? '' : ` title="${ p.min }..${ p.max }"`;
  if (p.type === 'choice')
    return `<label class="fld">${ lab }<select data-p="${ eid }.${ name }">${ p.choices.map(c => `<option${ c === val ? ' selected' : '' }>${ esc(c) }</option>`).join('') }</select></label>`;
  if (p.type === 'bool')
    return `<label class="fld"><input type="checkbox" data-p="${ eid }.${ name }"${ val ? ' checked' : '' }> ${ lab }</label>`;
  return `<label class="fld">${ lab } <small class="muted" dir="ltr">${ p.min }..${ p.max }</small><input type="number" data-p="${ eid }.${ name }" min="${ p.min }" max="${ p.max }" step="${ p.type === 'int' ? 1 : 'any' }" value="${ val }"${ tip }></label>`;
}
export function formHtml(cat, scene) {
  const on = Object.fromEntries((scene.effects || []).map(e => [e.effect, e.params || {}]));
  if (scene.transition_out)
    on[scene.transition_out.effect] = scene.transition_out.params || {};
  const groups = cat.categories.map(c => `<fieldset><legend>${ esc(c.title_fa) }</legend>` + cat.effects.filter(e => e.category === c.id).map(e => {
    const vals = on[e.id], inner = Object.entries(e.params).map(([n, p]) => paramHtml(e.id, n, p, vals && n in vals ? vals[n] : p.default)).join('');
    return `<div class="fxrow"><label><input type="checkbox" data-eff="${ e.id }" data-kind="${ e.category === 'transition' ? 'tr' : 'fx' }"${ vals ? ' checked' : '' }> ${ esc(e.title_fa) } <span class="badge ${ e.type }">${ BADGE[e.type] }</span></label><div class="fxpar"${ vals ? '' : ' hidden' }>${ inner }</div></div>`;
  }).join('') + '</fieldset>').join('');
  const styles = `<label class="fld">سبک پروژه<select data-testid="fx-style"><option value="">—</option>${ cat.styles.map(s => `<option value="${ esc(s.id) }">${ esc(s.title_fa) }</option>`).join('') }</select></label>`;
  return `${ styles }<div data-testid="fx-list">${ groups }</div>
<p class="muted" data-testid="fx-empty"${ (scene.effects || []).length || scene.transition_out ? ' hidden' : '' }>هنوز افکتی برای این نما انتخاب نشده.</p>
<div class="row"><button type="button" class="quiet" data-testid="fx-save" data-help="fxsave" style="min-height:40px">ذخیره</button><button type="button" class="quiet" data-testid="fx-suggest" data-help="fxsuggest" style="min-height:40px">پیشنهاد هوش مصنوعی</button></div>`;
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
      params[n] = p.type === 'choice' ? inp.value : p.type === 'bool' ? inp.checked : num(inp.value);
      if (p.type !== 'choice' && p.type !== 'bool' && (params[n] < p.min || params[n] > p.max)) {
        inp.classList.add('bad');
        bad = bad || `${ e.title_fa }: «${ p.label_fa || n }» باید بین ${ p.min } و ${ p.max } باشد`;
      }
    });
    if (e.category === 'transition')
      tr = { effect: e.id, dur: old.transition_out ? old.transition_out.dur : 0.8, params };
    else
      effects.push({ id: 'e' + (effects.length + 1), effect: e.id, type: e.type, params, start: 0, end: null });
  });
  return bad ? { error: bad } : { scene: { ...old, effects, transition_out: tr } };
}
export function mountForm(host, shot, d, cat, msg, onSaved) {
  host.innerHTML = formHtml(cat, d.scene);
  const q = s => host.querySelector(`[data-testid="${ s }"]`);
  q('fx-style').value = d.style || '';
  q('fx-style').onchange = async () => {
    try {
      await api('/api/fx/style', { style: q('fx-style').value });
    } catch (e) {
      msg(String(e.message || e));
    }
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
      mountForm(host, shot, { ...d, scene: s.scene }, cat, msg, onSaved);
      msg('پیشنهاد در فرم آمد؛ تا «ذخیره» را نزنی چیزی نوشته نمی‌شود');
    } catch (e) {
      msg(String(e.message || e));
    }
  };
}
