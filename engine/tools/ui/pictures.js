import { $, fa, api, askConfirm, runAsk, esc, fail, toast, toastAct } from './core.js';
import { undo } from './drawer.js';
import { reload } from './panels.js';
import { S } from './state.js';
import { sceneNo } from './render.js';
/* Deleting an empty picture slot (no picture, versions, prompt or lines): the marker leaves story.txt; Ctrl+Z brings it back. */
export const isEmptySlot = (m, b) => !!m && !m.src && !(m.versions && m.versions.length) && !m.prompt && !m.off && !(m.archived && m.archived.length) && !!b && b.images.length === 1 && !b.items.length;
export const isThumb = m => !!m && S.P.scenes.some(sc => sc.id === 'scene-00' && sc.blocks.some(b => b.images.includes(m)));
export const blockOfImg = m => S.BL.find(b => b.images.includes(m));
let CTXIV = 0;
const openMenu = f => {
  const b = f && f.querySelector('[data-pact="more"]'), m = f && f.querySelector('.pop.menu');
  if (b && (!m || m.hidden))
    b.click();
};
export function boot_pictures() {
  document.addEventListener('contextmenu', e => {
    const fr = e.target.closest?.('figure.shot .frame');
    if (fr) {
      e.preventDefault();
      const r = fr.getBoundingClientRect(), fig = fr.closest('figure.shot');
      // where the right click landed on the picture (0..1 of the frame): the «گذاشتن نشانه» menu item places the point here
      const pos = { id: fig?.dataset.id, x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) };
      // set after the menu opens: opening it runs the ⋯ handler, which clears S.tagPos for a plain ⋯ click
      openMenu(fig);
      S.tagPos = pos;
      return;
    }
    const t = e.target.closest?.('#ggrid .tile[data-id]');
    if (!t || e.pointerType === 'touch' || e.sourceCapabilities?.firesTouchEvents)  // a long-press on a phone is for dragging, not this menu
      return;
    e.preventDefault();
    const id = t.dataset.id;
    location.hash = S.book === 'refs' ? 'refs/' + id : id;
    let n = 0;
    clearInterval(CTXIV);
    const iv = CTXIV = setInterval(() => {
      const f = document.querySelector(`.blk.on figure.shot[data-id="${ id }"]`);
      if (f || ++n > 40) {
        clearInterval(iv);
        openMenu(f);
      }
    }, 50);
  });
  document.addEventListener('click', async e => {
    const tg = e.target.closest('[data-togal]');
    if (tg) {
      const id = tg.closest('figure.shot')?.dataset.id;
      location.hash = S.book === 'refs' ? 'refs/gallery' : 'gallery';
      if (id)
        setTimeout(() => document.querySelector(`#gallery [data-id="${ id }"]`)?.scrollIntoView({ block: 'center' }), 150);
      return;
    }
    const pa = e.target.closest('[data-ipa]');
    if (pa) {
      const id = pa.closest('figure.shot')?.dataset.id;
      if (!id || !(await askConfirm('تصویر با همهٔ دیالوگ‌هایش به آرشیو برود؟', 'آرشیو')))
        return;
      try {
        await api('/api/picarchive', { id });
        await reload();
        toastAct('به آرشیو رفت', 'برگردان', () => undo());
      } catch (err) {
        fail(err);
      }
      return;
    }
    const pu = e.target.closest('[data-punarch]');
    if (pu) {
      try {
        await api('/api/picrestore', { id: pu.dataset.punarch });
        await reload();
        location.hash = pu.dataset.punarch;
        toast('از آرشیو برگشت');
      } catch (err) {
        fail(err);
      }
      return;
    }
    const t = e.target.closest('[data-idel]');
    if (!t)
      return;
    const id = t.closest('figure.shot')?.dataset.id;
    if (!id || !(await askConfirm('این جای خالی حذف شود؟', 'حذف')))
      return;
    try {
      await api('/api/delslot', { id });
      await reload();
      toast('جای خالی حذف شد');
    } catch (err) {
      fail(err);
    }
  });
}
export function buildPicArchive() {
  const a = S.P.parchive || [];
  $('#pPArch').innerHTML = a.length ? a.map(x => `<div class="vrow2">${ x.src ? `<img class="thumb" src="${ esc(x.src) }" alt="">` : '<span class="thumb"></span>' }<span class="vt">${ x.title ? esc(x.title) + ' · ' : '' }<bdi dir="ltr">${ esc(x.id) }</bdi> · <bdi dir="ltr">${ esc(x.scene) }</bdi></span><button type="button" class="quiet sm" data-punarch="${ esc(x.id) }">بیرون آوردن از آرشیو</button></div>`).join('') : '<p class="muted">تصویری در آرشیو نیست</p>';
}
/* a searchable list dialog: items [{v, html, q}]; returns the chosen v or null */
export function pickFrom(title, items, cls = '') {
  const rows = items.map(x => `<button type="button" class="quiet pkrow ${ cls }" data-ask="ok" data-pick="${ esc(x.v) }" data-q="${ esc(x.q.toLowerCase()) }">${ x.html }</button>`).join('');
  return runAsk(`<h3>${ esc(title) }</h3><input type="search" class="pksearch" placeholder="جست‌وجو" autocomplete="off"><div class="pklist" style="max-height:55vh;overflow:auto;display:flex;flex-wrap:wrap;gap:6px">${ rows || '<p class="muted">موردی نیست</p>' }</div><div class="dbar"><span class="sp"></span><button type="button" class="quiet" data-ask="cancel">انصراف</button></div>`, d => {
    const inp = d.querySelector('.pksearch');
    inp.focus();
    inp.addEventListener('input', () => {
      const ts = inp.value.toLowerCase().split(/\s+/).filter(Boolean);
      d.querySelectorAll('.pkrow').forEach(b => {
        b.hidden = !ts.every(t => b.dataset.q.includes(t));
      });
    });
    d.querySelector('.pklist').addEventListener('click', e => {
      const b = e.target.closest('[data-pick]');
      if (b)
        d.dataset.v = b.dataset.pick;
    });
  }, d => d.dataset.v || null);
}
/* choose ANY picture of the book (not scene-00, not excludeId) */
export function pickPicture(title, excludeId) {
  const items = S.P.scenes.filter(sc => sc.id !== 'scene-00' && !sc.off).flatMap(sc => sc.blocks.flatMap(b => b.images.filter(m => m.id !== excludeId).map(m => ({
    v: m.id,
    q: `${ m.id } ${ m.title || '' } ${ sc.title || '' } ${ sc.id }`,
    html: `${ m.src ? `<img class="thumb" src="${ esc(m.src) }" alt="" style="height:48px">` : '' }<span>${ m.title ? esc(m.title) + ' · ' : '' }<bdi dir="ltr">${ esc(m.id) }</bdi> · ${ fa(sceneNo(sc)) }</span>`
  }))));
  return pickFrom(title, items);
}
/* choose a scene: number + title */
export const pickScene = title => pickFrom(title, S.P.scenes.filter(sc => sc.id !== 'scene-00' && !sc.off).map(sc => ({
  v: sc.id,
  q: `${ sc.id } ${ sc.title || '' }`,
  html: `<span>${ esc(sc.id.replace(/\D+/g, '') || sc.id) } · ${ esc(sc.title || '') }</span>`
})));
