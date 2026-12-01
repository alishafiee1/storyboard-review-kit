import { S } from './state.js';
import { openFlowPanel } from './flow_panel.js';
import { $, $$, api, askConfirm, copyText, fa, fail, pollJob, toast, toastAct } from './core.js';
import { ic } from './icons.js';
import { undo } from './drawer.js';
import { reload } from './panels.js';
import { pickScene } from './pictures.js';
/* The one selection of pictures, shared by the storyboard cards and the gallery tiles: a Set of image ids, the round check button on every card,
   and the selection bar in the top header (copy prompts, archive, make voice, clear). The scene-00 thumbnail can never be selected. */
export const sel = new Set();
const subs = [];
export const isThumbId = id => S.book === 'story' && !!S.P && S.P.scenes.some(sc => sc.id === 'scene-00' && sc.blocks.some(b => b.images.some(m => m.id === id)));
export const onChange = fn => subs.push(fn);
const fire = () => {
  mark();
  subs.forEach(f => f());
};
export function add(id) {
  if (!isThumbId(id))
    sel.add(id);
}
export function toggle(id) {
  if (sel.has(id))
    sel.delete(id);
  else
    add(id);
  fire();
}
export function clear() {
  sel.clear();
  fire();
}
/* drop ids that no longer exist (after a reload) */
export function prune(ids) {
  const n = sel.size;
  [...sel].forEach(i => ids.has(i) || sel.delete(i));
  if (sel.size !== n)
    fire();
}
export const refresh = () => fire();
/* every picture id of the open book, in file order */
export const allIds = () => (S.P?.scenes || []).flatMap(sc => sc.blocks.flatMap(b => b.images.map(m => m.id)));
export const selCls = id => sel.has(id) ? ' psel' : '';
export const checkBtn = id => isThumbId(id) ? '' : `<button class="pcheck" type="button" data-help="pcheck" data-pcheck="${ id }" aria-pressed="${ sel.has(id) }" aria-label="انتخاب ${ id }" title="انتخاب">${ ic('check') }</button>`;
function mark() {
  $$('figure.shot[data-id]').forEach(f => f.classList.toggle('psel', sel.has(f.dataset.id)));
  $$('#ggrid .tile[data-id]').forEach(t => t.classList.toggle('sel', sel.has(t.dataset.id)));
  $$('.pcheck').forEach(b => b.setAttribute('aria-pressed', sel.has(b.dataset.pcheck)));
  const bar = $('#selbar');
  if (!bar)
    return;
  bar.hidden = !sel.size;
  if (sel.size && !bar.firstChild)
    bar.innerHTML = `<button type="button" class="ib" data-sel="copy" data-help="selcopy" aria-label="کپی پرامپت انتخاب‌ها" title="کپی پرامپت انتخاب‌ها">${ ic('copy') }</button><button type="button" class="ib" data-sel="arch" data-help="selarch" aria-label="آرشیو انتخاب‌ها" title="آرشیو انتخاب‌ها">${ ic('archive') }</button><button type="button" class="ib" data-sel="voice" data-help="selvoice" aria-label="ساخت صدای انتخاب‌ها" title="ساخت صدای انتخاب‌ها">${ ic('speaker') }</button><button type="button" class="ib" data-sel="img" data-help="selimg" aria-label="ساخت تصویر انتخاب‌ها" title="ساخت تصویر انتخاب‌ها">${ ic('image') }</button><button type="button" class="ib" data-sel="scene" data-help="selscene" aria-label="بردن انتخاب‌ها به صحنه" title="بردن انتخاب‌ها به صحنه">${ ic('moveto') }</button><button type="button" class="ib" data-sel="redo" data-help="selredo" aria-label="علامت بازسازی" title="علامت بازسازی">${ ic('redo') }</button><button type="button" class="ib" data-sel="clear" data-help="selclear" aria-label="لغو انتخاب" title="لغو انتخاب">${ ic('close') }</button><span class="selcount" id="selcount" role="status"></span>`;
  const rb = bar.querySelector('[data-sel="redo"]');
  if (rb) {
    const l = allRedo() ? 'لغو علامت بازسازی' : 'علامت بازسازی';
    rb.setAttribute('aria-label', l);
    rb.title = l;
  }
  const c = $('#selcount');
  if (c)
    c.textContent = `${ fa(sel.size) } انتخاب‌شده`;
}
const allRedo = () => {
  const m = (S.P?.scenes || []).flatMap(sc => sc.blocks.flatMap(b => b.images)).filter(x => sel.has(x.id));
  return m.length > 0 && m.every(x => x.status === 'redo');
};
const ids = () => allIds().filter(i => sel.has(i));
async function act(k) {
  const list = ids();
  try {
    if (k === 'clear')
      return clear();
    if (k === 'copy') {
      const j = await api('/api/promptcopy', { ids: list });
      if (!j.text) {
        toast('پرامپتی برای کپی نیست');
        return;
      }
      await copyText(j.text);
      toast(`${ fa(j.ids.length) } پرامپت کپی شد`);
    } else if (k === 'arch') {
      if (!(await askConfirm(`${ fa(list.length) } تصویر با دیالوگ‌هایشان به آرشیو بروند؟`, 'آرشیو')))
        return;
      await api('/api/picarchive', { ids: list });
      sel.clear();
      await reload();
      fire();
      toastAct('به آرشیو رفت', 'برگردان', () => undo());
    } else if (k === 'scene') {
      const to = await pickScene('بردن به کدام صحنه؟');
      if (!to)
        return;
      await api('/api/move', { ids: list, to_end_of_scene: to });
      sel.clear();
      await reload();
      fire();
      toastAct('به صحنه برد', 'برگردان', () => undo());
    } else if (k === 'redo') {
      await api('/api/imagebulk', { ids: list, status: allRedo() ? '' : 'redo' });
      sel.clear();
      await reload();
      fire();
      toast('تغییر گروهی انجام شد');
    } else if (k === 'img') {
      const c = await api('/api/imagegen/start', { ids: list, count_only: true });
      if (c.missing_prompt.length) {
        toast('پرامپت ندارد: ' + c.missing_prompt.join('، '));
        if (!c.count)
          return;
      }
      const pv = await (await fetch('/api/imagegen/providers')).json();
      const p = pv.providers.find(x => x.name === pv.default) || pv.providers[0];
      if (!(await askConfirm(`ساخت ${ fa(c.count) } تصویر با ${ p.label }؟`, 'ساخت تصویر')))
        return;
      const r = await api('/api/imagegen/start', { ids: list, provider: p.name });
      toast(`ساخت ${ fa(r.count) } تصویر شروع شد`);
      if (r.provider === 'flow')
        openFlowPanel();
      else {
        const st = await (await fetch('/api/imagegen/status')).json();
        toast('وضعیت: ' + (st.state || ''));
      }
    } else if (k === 'voice') {
      const { lines } = await api('/api/regen', { images: list, count_only: true });
      if (!lines) {
        toast('همهٔ صداهای این تصویرها به‌روزه');
        return;
      }
      let cost = '';
      try {  // the same estimate the line's voice dialog shows: characters and dollars
        const est = await api('/api/tts/estimate', { images: list });
        cost = ` · ${ fa(est.chars) } حرف · ${ est.cost_usd != null ? 'حدود $' + est.cost_usd : 'قیمت نامعلوم' }` + (est.problems ? `\n${ fa(est.problems) } خط به‌خاطر مشکل صدا ساخته نمی‌شود.` : '');
      } catch (e) {}
      if (!(await askConfirm(`ساخت صدای ${ fa(lines) } خط؟ (هزینه دارد)${ cost }`, 'ساخت صدا')))
        return;
      await api('/api/regen', { images: list });
      pollJob();
    }
  } catch (e) {
    fail(e);
  }
}
export function boot_select() {
  document.addEventListener('click', e => {
    const c = e.target.closest('.pcheck');
    if (c) {
      e.preventDefault();
      e.stopPropagation();
      toggle(c.dataset.pcheck);
      return;
    }
    const b = e.target.closest('#selbar [data-sel]');
    if (b) {
      act(b.dataset.sel);
      return;
    }
    const f = (e.ctrlKey || e.metaKey) && !e.target.closest('button, a, input') && e.target.closest('figure.shot .frame');
    if (f) {
      e.preventDefault();
      e.stopPropagation();
      toggle(f.closest('figure.shot').dataset.id);
    }
  }, true);
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && sel.size && !document.querySelector('dialog[open]') && !e.target.closest?.('input, textarea'))
      clear();
  });
  mark();
}
