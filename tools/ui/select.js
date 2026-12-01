import { S } from './state.js';
import { $, $$, api, askConfirm, copyText, fa, fail, pollJob, toast, toastAct } from './core.js';
import { ic } from './icons.js';
import { undo } from './drawer.js';
import { reload } from './panels.js';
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
    bar.innerHTML = `<button type="button" class="ib" data-sel="copy" data-help="selcopy" aria-label="کپی پرامپت انتخاب‌ها" title="کپی پرامپت انتخاب‌ها">${ ic('copy') }</button><button type="button" class="ib" data-sel="arch" data-help="selarch" aria-label="آرشیو انتخاب‌ها" title="آرشیو انتخاب‌ها">${ ic('archive') }</button><button type="button" class="ib" data-sel="voice" data-help="selvoice" aria-label="ساخت صدای انتخاب‌ها" title="ساخت صدای انتخاب‌ها">${ ic('speaker') }</button><button type="button" class="ib" data-sel="clear" data-help="selclear" aria-label="لغو انتخاب" title="لغو انتخاب">${ ic('close') }</button><span class="selcount" id="selcount" role="status"></span>`;
  const c = $('#selcount');
  if (c)
    c.textContent = `${ fa(sel.size) } انتخاب‌شده`;
}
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
    } else if (k === 'voice') {
      const { lines } = await api('/api/regen', { images: list, count_only: true });
      if (!lines) {
        toast('همهٔ صداهای این تصویرها به‌روزه');
        return;
      }
      if (!(await askConfirm(`ساخت صدای ${ fa(lines) } خط؟ (هزینه دارد)`, 'ساخت صدا')))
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
