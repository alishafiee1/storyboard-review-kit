import { S } from './state.js';
import { openFlowPanel } from './flow_panel.js';
import { $, $$, api, askConfirm, copyText, fa, fail, pollJob, toast, toastAct } from './core.js';
import { ic } from './icons.js';
import { openDrawer, undo } from './drawer.js';
import { reload } from './panels.js';
import { pickScene } from './pictures.js';
/* The one selection of pictures, shared by the storyboard cards and the gallery tiles: a Set of image ids, the round check button on every card,
   and the selection bar in the top header (copy prompts, archive, make voice, clear). The scene-00 thumbnail can never be selected. */
/* a small choice step when more than one image service is ready: a select inside our confirm dialog */
async function chooseProvider(list, cur) {
  const d = document.createElement('dialog');
  d.className = 'dlg ask';
  d.dir = 'rtl';
  d.innerHTML = `<p class="askmsg">با کدام سرویس بسازم؟</p><select data-pv>${ list.map(x => `<option value="${ x.name }"${ x.name === cur.name ? ' selected' : '' }>${ x.label }</option>`).join('') }</select><div class="dbar"><span class="sp"></span><button type="button" class="b pri" data-pvok>ادامه</button><button type="button" class="b" data-pvno>بی‌خیال</button></div>`;
  document.body.appendChild(d);
  d.showModal();
  const name = await new Promise(res => {
    d.querySelector('[data-pvok]').onclick = () => res(d.querySelector('[data-pv]').value);
    d.querySelector('[data-pvno]').onclick = () => res('');
    d.addEventListener('cancel', () => res(''));
  });
  d.close();
  d.remove();
  return list.find(x => x.name === name);
}
/* OpenRouter makes pictures in the background: look every 2 s (at most 10 minutes), then say where they are */
async function waitImages(total, name) {
  let seen = false, idle = 0, last = -1;
  for (let i = 0; i < 300; i++) {
    await new Promise(r => setTimeout(r, 2000));
    const st = await (await fetch('/api/imagegen/status?provider=' + name)).json();
    const made = (st.files || []).length;
    if (st.state === 'error') {
      fail(new Error((made ? `${ fa(made) } تصویر ساخته شد، بقیه خطا داد: ` : '') + (st.error || 'ساخت تصویر نشد')));
      return;
    }
    if (st.state === 'done') {
      toastAct(`${ fa(made || total) } تصویر تازه در inbox است`, 'باز کردن inbox', () => openDrawer('inbox'));
      return;
    }
    if (st.state === 'running') {
      seen = true;
      idle = 0;
      if (st.done !== last) {
        last = st.done;
        toast(`تصویر ${ fa(Math.min((st.done || 0) + 1, st.total || total)) } از ${ fa(st.total || total) }`);
      }
    } else if (seen || ++idle >= 3) {
      toast('وضعیت ساخت معلوم نیست');
      return;
    }
  }
  toast('ساخت تصویر خیلی طول کشید؛ بعداً inbox را ببین');
}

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
    bar.innerHTML = `<button type="button" class="ib" data-sel="copy" data-help="selcopy" aria-label="کپی پرامپت انتخاب‌ها" title="کپی پرامپت انتخاب‌ها">${ ic('copy') }</button><button type="button" class="ib" data-sel="arch" data-help="selarch" aria-label="آرشیو انتخاب‌ها" title="آرشیو انتخاب‌ها">${ ic('archive') }</button><button type="button" class="ib" data-sel="voice" data-help="selvoice" aria-label="ساخت صدای انتخاب‌ها" title="ساخت صدای انتخاب‌ها">${ ic('speaker') }</button><button type="button" class="ib" data-sel="img" data-help="selimg" aria-label="دوباره ساختن تصویر انتخاب‌ها" title="دوباره ساختن تصویر انتخاب‌ها">${ ic('regen') }</button><button type="button" class="ib" data-sel="scene" data-help="selscene" aria-label="بردن انتخاب‌ها به صحنه" title="بردن انتخاب‌ها به صحنه">${ ic('moveto') }</button><button type="button" class="ib" data-sel="redo" data-help="selredo" aria-label="علامت بازسازی" title="علامت بازسازی">${ ic('redo') }</button><button type="button" class="ib" data-sel="clear" data-help="selclear" aria-label="لغو انتخاب" title="لغو انتخاب">${ ic('close') }</button><span class="selcount" id="selcount" role="status"></span>`;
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
        if (!c.count) {
          toast('پرامپت ندارد: ' + c.missing_prompt.join('، '));
          return;
        }
      }
      const pv = await (await fetch('/api/imagegen/providers')).json();
      const ready = pv.providers.filter(x => x.ready && x.name !== 'mock');
      let p = pv.providers.find(x => x.name === pv.default) || pv.providers[0];
      if (ready.length && !ready.includes(p))
        p = ready[0];
      if (ready.length > 1) {
        p = await chooseProvider(ready, p);
        if (!p)
          return;
      }
      const c2 = await api('/api/imagegen/start', { ids: list, count_only: true, provider: p.name });
      const usd = Number(c2.est_usd);
      const cost = p.name === 'flow' ? 'هزینه: با حساب Flow' : (c2.est_usd == null || !isFinite(usd) || p.name === 'mock') ? 'هزینه: نامعلوم' : `هزینهٔ تقریبی: حدود \u2068${ fa(usd.toFixed(2)) }\u2069 دلار`;
      const miss = c.missing_prompt.length ? `\n${ fa(c.missing_prompt.length) } تصویر پرامپت ندارد و ساخته نمی‌شود: ${ c.missing_prompt.join('، ') }` : '';
      if (!(await askConfirm(`دوباره ساختن ${ fa(c.count) } تصویر با ${ p.label }؟ ${ cost }${ miss }`, 'بساز')))
        return;
      const r = await api('/api/imagegen/start', { ids: list, provider: p.name });
      toast(`ساخت ${ fa(r.count) } تصویر شروع شد`);
      if (r.provider === 'flow')
        openFlowPanel();
      else
        await waitImages(r.count, p.name);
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
    /* Ctrl/Cmd+A in the gallery ticks every tile the search leaves visible (not while typing, not under a dialog) */
    if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.code === 'KeyA' && document.body.classList.contains('gal') && !document.querySelector('dialog[open]') && !e.target.closest?.('input, textarea, select, [contenteditable]')) {
      e.preventDefault();
      $$('#ggrid .tile[data-id]').filter(t => !t.closest('[hidden]')).forEach(t => add(t.dataset.id));
      fire();
    }
  });
  mark();
}
