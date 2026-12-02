import { api, askConfirm, esc, fail, toast } from './core.js';
/* «نیاز به به‌روزرسانی»: the status of the kit (top bar badge + the update tab) and the one-click update with an automatic restart. */
let ST = null, updating = false;
const subs = new Set();
const sleep = ms => new Promise(r => setTimeout(r, ms));
export const updateStatus = () => ST;
export const isUpdating = () => updating;
/* the tools dialog pane asks to be told when the status changes; returns the stop function */
export function onUpdateStatus(fn) {
  subs.add(fn);
  return () => subs.delete(fn);
}
function paint() {
  const b = document.getElementById('updBtn');
  if (b)
    b.hidden = !(ST && ST.newer);
  subs.forEach(fn => {
    try {
      fn(ST);
    } catch (e) {
      subs.delete(fn);
    }
  });
}
export async function loadUpdateStatus(fresh) {
  try {
    const r = await fetch('/api/update/status' + (fresh ? '?fresh=1' : ''));
    if (!r.ok)
      return null;
    ST = await r.json();
  } catch (e) {
    return null;
  }
  paint();
  return ST;
}
const pid = async () => {
  try {
    const r = await fetch('/api/whoami', { cache: 'no-store' });
    return r.ok ? (await r.json()).pid : null;
  } catch (e) {
    return null;
  }
};
function progress(text) {
  let d = document.getElementById('updProg');
  if (!d) {
    d = document.createElement('dialog');
    d.id = 'updProg';
    d.className = 'dlg ask';
    d.setAttribute('role', 'status');
    d.innerHTML = '<p class="askmsg" data-upt></p><div class="upbar" aria-hidden="true"><i></i></div>';
    d.addEventListener('cancel', e => e.preventDefault());
    document.body.appendChild(d);
    d.showModal();
  }
  d.querySelector('[data-upt]').textContent = text;
}
const endProgress = () => {
  const d = document.getElementById('updProg');
  if (d) {
    d.close();
    d.remove();
  }
};
const tail = o => String(o || '').trim().split('\n').slice(-8).join('\n');
async function waitBack(old) {
  let down = false;
  for (let i = 0; i < 60; i++) {
    await sleep(1000);
    const p = await pid();
    if (p === null) {
      down = true;
      continue;
    }
    /* a fast restart can fall between polls; if the first pid was unknown, any later answer counts */
    if (down || (old !== null && p !== old) || old === null)
      return true;
  }
  return false;
}
export async function runUpdate() {
  if (updating)
    return;
  const st = ST || await loadUpdateStatus() || {};
  const ok = await askConfirm(`نسخهٔ ${ st.latest || '؟' } آماده است (نصب‌شده: ${ st.installed || '؟' }). به‌روز بشود؟ پنل بعد از به‌روزرسانی خودش دوباره بالا می‌آید.`, 'به‌روزرسانی');
  if (!ok)
    return;
  updating = true;
  progress('در حال دریافت و نصب نسخهٔ تازه…');
  try {
    const old = await pid();
    const r = await api('/api/update', { apply: true });
    if (!r.ok) {
      endProgress();
      updating = false;
      await fail(`به‌روزرسانی انجام نشد.\n${ tail(r.output) }`);
      return;
    }
    if (!r.restart) {
      endProgress();
      updating = false;
      toast('نسخه به‌روز است');
      loadUpdateStatus(true);
      return;
    }
    progress('در حال راه‌اندازی دوباره…');
    if (await waitBack(old)) {
      location.reload();
      return;
    }
    endProgress();
    updating = false;
    await fail('سرور دوباره بالا نیامد؛ پنجرهٔ سرور را ببند و click-for-review.bat را بزن');
  } catch (e) {
    endProgress();
    updating = false;
    await fail(`به‌روزرسانی انجام نشد.\n${ e.message || e }`);
  }
}
/* the «ابزارها» > به‌روزرسانی tab */
export async function updatePane(p) {
  const st = await loadUpdateStatus();
  const draw = s => {
    if (!p.isConnected)
      return;
    const ver = s && s.installed, latest = s && s.latest;
    const state = !s || !latest ? '<span class="muted">نامشخص</span>' : s.newer ? '<span class="updbadge">نیاز به به‌روزرسانی</span>' : '<span>به‌روز است</span>';
    p.innerHTML = `<h3>به‌روزرسانی</h3>
      <p>نسخهٔ نصب‌شده: ${ ver ? `<bdi dir="ltr" data-ver>${ esc(ver) }</bdi>` : '<span class="muted">خوانده نشد</span>' }</p>
      <p>آخرین نسخه: ${ latest ? `<bdi dir="ltr" data-latest>${ esc(latest) }</bdi>` : '<span data-latest>نامشخص (آفلاین؟)</span>' }</p>
      <p data-upstate role="status">${ state }</p>
      <div class="pkrow vr"><button type="button" class="vpill o" data-help="tdCheck" data-t="check">بررسی نسخهٔ تازه</button><button type="button" class="vpill${ s && s.newer ? ' pri' : '' }" data-help="tdUpdate" data-t="update">به‌روزرسانی</button></div>`;
  };
  draw(st || ST);
  const stop = onUpdateStatus(s => p.isConnected ? draw(s) : stop());
}
export async function onUpdateClick(b) {
  if (b.dataset.t === 'check') {
    b.disabled = true;
    const s = await loadUpdateStatus(true);
    b.disabled = false;
    if (!s)
      toast('بررسی نسخه انجام نشد (آفلاین؟)');
  } else
    await runUpdate();
}
export function boot_updater() {
  const b = document.getElementById('updBtn');
  if (b)
    b.addEventListener('click', runUpdate);
  setTimeout(loadUpdateStatus, 0);
  setInterval(loadUpdateStatus, 6 * 3600 * 1000);
}
