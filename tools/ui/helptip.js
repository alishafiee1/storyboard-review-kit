import { HELP } from './help_texts.js';

export const HELP_SELECTOR = 'button, [role=button], [data-drag], [data-help]';
export const HELP_SKIP = '.srow, .opt, .chip, .pktile, .pkrow, .uit, #ggrid .tile[data-id], .it';
const ACTIONS = ['pact', 'gbulk', 'ex', 'panel', 'sset', 'spd', 'add', 'smv', 'fwd', 'gbatch', 'ioff', 'ipa', 'iarch', 'irest', 'icopyp', 'icopyid', 'ititle', 'iassign', 'idel', 'isc', 'lpic', 'smore', 'drag'];
const FLAGS = ['gbatch', 'ioff', 'ipa', 'iarch', 'irest', 'icopyp', 'icopyid', 'ititle', 'iassign', 'idel', 'isc', 'lpic', 'smore', 'drag'];
const NO_LONG = '[data-drag], .grip, .ghandle, .gshandle, figure.shot .frame, #ggrid .tile';

export function helpKey(el) {
  if (el.dataset.help) return el.dataset.help;
  if (el.id) return el.id;
  for (const a of ACTIONS) {
    if (el.hasAttribute('data-' + a)) return FLAGS.includes(a) ? a : a + ':' + el.getAttribute('data-' + a);
  }
  return null;
}

export function boot_helptip() {
  let tip = null, cur = null, showT = 0, hideT = 0, lpT = 0, swallow = null, sx = 0, sy = 0;

  const target = (n) => {
  const el = n && n.closest && n.closest(HELP_SELECTOR);
    const k = el && helpKey(el);
    if (el && !k && el.closest(HELP_SKIP)) return null;
    return k && HELP[k] ? el : null;
  };
  const arm = (el) => { if (el.title) { el.dataset.title = el.title; el.removeAttribute('title'); } };
  const disarm = (el) => { if (el && el.dataset.title) { el.title = el.dataset.title; delete el.dataset.title; } };
  const hide = () => {
    clearTimeout(showT); clearTimeout(hideT);
    if (tip) { tip.remove(); tip = null; }
    disarm(cur); cur = null;
  };
  const show = (el) => {
    const k = helpKey(el), H = HELP[k];
    if (!H) return;
    if (tip) { tip.remove(); tip = null; }
    if (cur && cur !== el) disarm(cur);
    cur = el; arm(el);
    tip = document.createElement('div');
    tip.id = 'helpTip'; tip.setAttribute('role', 'tooltip'); tip.dir = 'rtl';
    const t = document.createElement('span'); t.textContent = H.short;
    const b = document.createElement('button'); b.type = 'button'; b.dataset.helpmore = k; b.textContent = 'توضیح بیشتر';
    tip.append(t, b);
    document.body.appendChild(tip);
    const r = el.getBoundingClientRect(), w = tip.offsetWidth, hh = tip.offsetHeight, vw = innerWidth, vh = innerHeight;
    let y = r.bottom + 6;
    if (y + hh > vh - 4) y = Math.max(4, r.top - hh - 6);
    const x = Math.min(Math.max(4, r.left + r.width / 2 - w / 2), vw - w - 4);
    tip.style.left = x + 'px'; tip.style.top = y + 'px';
    tip.addEventListener('pointerenter', () => clearTimeout(hideT));
    tip.addEventListener('pointerleave', () => { hideT = setTimeout(hide, 250); });
    b.addEventListener('click', () => { const key = b.dataset.helpmore; hide(); openMore(key); });
  };
  const openMore = (k) => {
    const H = HELP[k];
    document.querySelectorAll('dialog.helpdlg').forEach(d => d.remove());
    const d = document.createElement('dialog');
    d.className = 'dlg helpdlg'; d.dir = 'rtl';
    const h3 = document.createElement('h3'); h3.textContent = H.short; d.appendChild(h3);
    [['برای چه ساخته شده', 'purpose'], ['چطور استفاده کنم', 'how'], ['چه فایده‌ای دارد', 'benefits']].forEach(([t, f]) => {
      const s = document.createElement('section'), hd = document.createElement('b'), p = document.createElement('p');
      hd.textContent = t; p.textContent = H.long[f]; s.append(hd, p); d.appendChild(s);
    });
    const c = document.createElement('button'); c.type = 'button'; c.textContent = 'بستن';
    c.addEventListener('click', () => d.close());
    d.appendChild(c);
    d.addEventListener('close', () => d.remove());
    document.body.appendChild(d);
    d.showModal();
  };

  document.addEventListener('pointerover', (e) => {
    if (e.pointerType !== 'mouse') return;
    if (tip && tip.contains(e.target)) return;
    const el = target(e.target);
    if (!el || el === cur) { if (el) clearTimeout(hideT); return; }
    clearTimeout(showT); clearTimeout(hideT);
    if (cur) hide();
    cur = el;
    showT = setTimeout(() => show(el), 700);
  });
  document.addEventListener('pointerout', (e) => {
    if (e.pointerType !== 'mouse' || !cur) return;
    const to = e.relatedTarget;
    if (to && (cur.contains(to) || (tip && tip.contains(to)))) return;
    clearTimeout(showT); clearTimeout(hideT);
    hideT = setTimeout(hide, 250);
  });

  const cancelLp = () => clearTimeout(lpT);
  document.addEventListener('pointerdown', (e) => {
    if (e.pointerType !== 'touch') return;
    cancelLp();
    if (tip && !tip.hidden && !tip.contains(e.target)) hide();  // a tap elsewhere closes a touch tip
    const el = target(e.target);
    if (!el || e.target.closest(NO_LONG)) return;
    sx = e.clientX; sy = e.clientY;
    lpT = setTimeout(() => { hide(); show(el); swallow = el; }, 600);
  }, true);
  document.addEventListener('pointermove', (e) => {
    if (e.pointerType === 'touch' && Math.hypot(e.clientX - sx, e.clientY - sy) > 8) cancelLp();
  }, true);
  document.addEventListener('pointerup', (e) => {
    if (e.pointerType !== 'touch') return;
    cancelLp();
    if (swallow) setTimeout(() => { swallow = null; }, 400);  // only the click that ends this long-press is swallowed
  }, true);
  document.addEventListener('pointercancel', cancelLp, true);
  document.addEventListener('scroll', cancelLp, true);
  document.addEventListener('click', (e) => {
    if (!swallow) return;
    const s = swallow; swallow = null;
    if (s.contains(e.target)) { e.preventDefault(); e.stopPropagation(); }
  }, true);
  document.addEventListener('contextmenu', (e) => {
    if (swallow || lpT) { if (e.target.closest && target(e.target)) e.preventDefault(); }
  }, true);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hide(); }, true);
  document.addEventListener('pointerdown', (e) => {
    if ((tip || cur) && !(tip && tip.contains(e.target)) && e.pointerType !== 'touch') hide();
  });
}
