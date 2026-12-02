import { esc } from './core.js';
/* A small shared modal with tabs, same markup/classes as the voices dialog (dialog.vdlg).
   openTabDialog({id, title, tabs:[{id, label, help, render(paneEl)}], tab, onClick}) -> {el, setTab, close}; one dialog per id. */
const OPEN = {};
export function openTabDialog({ id, title, tabs, tab, onClick }) {
  const old = OPEN[id];
  if (old && old.el.open) {
    old.setTab(tab || old.tab());
    return old;
  }
  const prev = document.activeElement;
  let cur = tab && tabs.some(t => t.id === tab) ? tab : tabs[0].id;
  const el = document.createElement('dialog');
  el.className = 'vdlg';
  el.id = id;
  el.dir = 'rtl';
  el.setAttribute('role', 'dialog');
  el.setAttribute('aria-labelledby', id + 'Title');
  el.innerHTML = `<div class="vhead"><h2 id="${ id }Title">${ esc(title) }</h2></div>
    <div class="vbody"><nav class="vtabs" role="tablist" aria-label="بخش‌ها">${ tabs.map(t => `<button type="button" role="tab" id="${ id }-t-${ t.id }" data-vtab="${ t.id }"${ t.help ? ` data-help="${ t.help }"` : '' }>${ esc(t.label) }</button>`).join('') }</nav>
    ${ tabs.map(t => `<section class="vpane" role="tabpanel" data-pane="${ t.id }" aria-labelledby="${ id }-t-${ t.id }" hidden></section>`).join('') }</div>
    <div class="vfoot"><span></span><button type="button" class="vpill o" data-help="vdClose" data-vclose="1">بستن</button></div>`;
  const rendered = new Set();
  const setTab = k => {
    cur = k;
    el.querySelectorAll('[data-vtab]').forEach(b => {
      const on = b.dataset.vtab === k;
      b.classList.toggle('on', on);
      b.setAttribute('aria-selected', String(on));
      b.tabIndex = on ? 0 : -1;
      if (on && b.scrollIntoView)
        b.scrollIntoView({ inline: 'nearest', block: 'nearest' });
    });
    el.querySelectorAll('.vpane').forEach(p => p.hidden = p.dataset.pane !== k);
    if (!rendered.has(k)) {
      rendered.add(k);
      tabs.find(t => t.id === k).render(el.querySelector(`.vpane[data-pane="${ k }"]`));
    }
  };
  el.querySelector('[role=tablist]').addEventListener('keydown', e => {
    const bs = [...el.querySelectorAll('[data-vtab]')];
    const i = bs.findIndex(b => b.dataset.vtab === cur);
    const j = { ArrowLeft: i + 1, ArrowRight: i - 1, Home: 0, End: bs.length - 1 }[e.key];
    if (j === undefined)
      return;
    e.preventDefault();
    const b = bs[Math.max(0, Math.min(bs.length - 1, j))];
    setTab(b.dataset.vtab);
    b.focus();
  });
  const close = () => el.open && el.close();
  const api = { el, setTab, close, tab: () => cur };
  OPEN[id] = api;
  el.addEventListener('close', () => {
    if (OPEN[id] === api)
      delete OPEN[id];
    el.remove();
    if (prev && prev.isConnected && prev.focus && !document.querySelector('dialog[open]'))
      prev.focus();
  });
  el.addEventListener('click', e => {
    const r = el.getBoundingClientRect();
    if (e.target === el && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom))
      return close();
    const b = e.target.closest('button');
    if (!b || !el.contains(b))
      return;
    if (b.dataset.vtab)
      return setTab(b.dataset.vtab);
    if (b.dataset.vclose)
      return close();
    if (onClick)
      onClick(e, b, api);
  });
  document.querySelectorAll('dialog.dlg:not(.ask)[open]').forEach(d => d.close());
  document.body.appendChild(el);
  setTab(cur);
  el.showModal();
  return api;
}
