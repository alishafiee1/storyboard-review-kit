import { ic } from './icons.js';
/* The top bar «بیشتر» menu: when the header is too narrow, controls move (the real elements, one by one, in this order) into a popup menu
   and come back to their original place when there is room again. A comment node marks each original place. */
const ORDER = ['aiBtn', 'updBtn', 'bRedoEdit', 'lang', 'bookPill', 'gFilter', 'gSearch', 'galBtn'];
export function boot_topmore() {
  const bar = document.getElementById('bar'), be = bar && bar.querySelector('.be');
  if (!be) return;
  const btn = document.createElement('button');
  btn.id = 'moreBtn';
  btn.className = 'ib';
  btn.type = 'button';
  btn.hidden = true;
  btn.setAttribute('aria-label', 'بیشتر');
  btn.setAttribute('aria-haspopup', 'menu');
  btn.setAttribute('aria-expanded', 'false');
  btn.dataset.help = 'moreBtn';
  btn.title = 'بیشتر';
  btn.innerHTML = ic('dots');
  const menu = document.createElement('div');
  menu.id = 'moreMenu';
  menu.className = 'pop menu';
  menu.setAttribute('role', 'menu');
  menu.hidden = true;
  const wrap = document.createElement('span');   // .mw: the global «close ⋯ menus on pointerdown» ignores presses inside it
  wrap.className = 'mw';
  wrap.append(menu);
  be.append(btn, wrap);
  new MutationObserver(() => btn.setAttribute('aria-expanded', String(!menu.hidden))).observe(menu, { attributes: true, attributeFilter: ['hidden'] });
  const marks = {};   // id -> placeholder node at the original place
  const rows = {};    // id -> row in the menu
  const title = document.getElementById('title');
  // overflow towards the start side of an RTL bar is not counted in scrollWidth, so also compare the boxes: .be and the title must stay inside the bar and apart
  const R = e => e.getBoundingClientRect();
  const fits = () => {
    if (bar.scrollWidth > bar.clientWidth + 1) return false;
    const bb = R(bar), eb = R(be);
    if (eb.left < bb.left - 1 || eb.right > bb.right + 1) return false;
    if (title && title.offsetParent) {
      const tb = R(title);
      if (title.scrollWidth > title.clientWidth + 1) return false;   // the title is cut with an ellipsis: first make room by moving controls
      if (!(tb.left >= bb.left - 1 && tb.right <= bb.right + 1 && (tb.right <= eb.left + 1 || tb.left >= eb.right - 1))) return false;
    }
    return !blocksOverlap();
  };
  // the visible header blocks (title block, progress, prev/next, each real child of .be) must not intersect each other
  function blocksOverlap() {
    const list = [bar.querySelector('.bs'), document.getElementById('gstat'), document.getElementById('nav'), ...[...be.children].filter(e => !e.classList.contains('mw'))]
      .filter(e => e && getComputedStyle(e).visibility !== 'hidden').map(R).filter(r => r.width > 0 && r.height > 0);
    for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
      const a = list[i], b = list[j];
      if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) return true;
    }
    return false;
  }
  const isOpen = () => !menu.hidden;
  function close(back) {
    if (!isOpen()) return;
    menu.hidden = true;
    btn.setAttribute('aria-expanded', 'false');
    if (back) btn.focus();
  }
  function moveIn(id) {
    const el = document.getElementById(id);
    if (!el || rows[id]) return;
    const mark = document.createComment('more:' + id);
    el.replaceWith(mark);
    marks[id] = mark;
    const row = document.createElement('div');
    row.className = 'mrow';
    row.dataset.for = id;
    const label = document.createElement('span');
    label.className = 'mlabel';
    label.textContent = el.getAttribute('aria-label') || el.title || id;
    label.addEventListener('click', () => el.click());
    row.append(el, label);
    menu.append(row);
    rows[id] = row;
  }
  function moveOut(id) {
    const row = rows[id], el = document.getElementById(id);
    if (!row) return;
    marks[id].replaceWith(el);
    row.remove();
    delete rows[id];
    delete marks[id];
  }
  const moved = () => ORDER.filter(id => rows[id]);
  function syncUi() {
    const any = moved().length > 0;
    btn.hidden = !any;
    if (!any) close(false);
    for (const id of moved()) {
      const el = document.getElementById(id);
      rows[id].hidden = getComputedStyle(el).display === 'none';
    }
  }
  let busy = false, queued = 0;
  function fit() {
    busy = true;
    moved().forEach(moveOut);
    document.body.classList.remove('gstat-hide');
    btn.hidden = true;
    if (!fits()) {
      btn.hidden = false;
      for (const id of ORDER) {
        if (fits()) break;
        const el = document.getElementById(id);
        if (!el || getComputedStyle(el).display === 'none') continue;
        moveIn(id);
      }
      if (blocksOverlap()) document.body.classList.add('gstat-hide');   // still colliding (very long title): drop the progress block, it is shown elsewhere too
    }
    syncUi();
    if (moved().length && !moved().some(id => !rows[id].hidden)) btn.hidden = true;
    busy = false;
  }
  function schedule() {
    if (busy || queued) return;
    queued = requestAnimationFrame(() => { queued = 0; fit(); });
  }
  btn.addEventListener('click', e => {
    e.stopPropagation();
    if (isOpen()) return close(true);
    syncUi();
    const r = bar.getBoundingClientRect();
    menu.style.top = Math.round(r.bottom + 4) + 'px';
    menu.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
  });
  menu.addEventListener('click', e => { if (e.target.closest('.mrow')) setTimeout(() => close(true), 0); });
  document.addEventListener('click', e => { if (isOpen() && !menu.contains(e.target) && e.target !== btn && !btn.contains(e.target)) close(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && isOpen()) { e.stopPropagation(); close(true); } }, true);
  new ResizeObserver(schedule).observe(bar);
  const mo = new MutationObserver(schedule);
  const selbar = document.getElementById('selbar');
  if (selbar) mo.observe(selbar, { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true });
  mo.observe(document.body, { attributes: true, attributeFilter: ['class'] });
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'data-theme'] });
  if (title) mo.observe(title, { childList: true, characterData: true, subtree: true });
  for (const id of ['jobPill', 'fltChip', 'gq', 'updBtn']) {
    const el = document.getElementById(id);
    if (el) mo.observe(el, { attributes: true, attributeFilter: ['hidden'], childList: true, characterData: true, subtree: true });
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(schedule);
  window.addEventListener('resize', schedule);
  schedule();
}
