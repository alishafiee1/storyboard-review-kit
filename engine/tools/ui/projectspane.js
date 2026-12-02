import { api, askConfirm, esc } from './core.js';
/* «پروژه‌ها» tab of the Tools dialog: current project, recent list, open by path, new project. Backend: /api/projects*. */
const SHOW = (p, t) => { p.querySelector('#tdProjMsg').textContent = t || ''; };
async function openProject(p, path, btn) {
  const old = btn.textContent;
  btn.disabled = true;
  btn.textContent = 'در حال باز کردن…';
  SHOW(p, '');
  try {
    const r = await api('/api/projects/open', { path });
    if (r.same)
      SHOW(p, 'همین پروژه باز است');
    else {
      // the server start takes a moment, so a browser may block the new tab: then the link below opens it
      const w = window.open(r.url, '_blank');
      if (w) w.opener = null;
      const m = p.querySelector('#tdProjMsg');
      m.innerHTML = `${ w ? 'پروژه در زبانهٔ تازه باز شد' : 'مرورگر زبانهٔ تازه را بست' }: <a href="${ esc(r.url) }" target="_blank" rel="noopener" dir="ltr">${ esc(r.url) }</a>`;
    }
  } catch (e) {
    SHOW(p, e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = old;
  }
}
const row = i => `<div class="vcard"${ i.exists ? '' : ' style="opacity:.55"' }><div class="pkrow vr"><b class="grow">${ esc(i.name) }${ i.current ? ' <span class="muted">(همین)</span>' : '' }${ i.exists ? '' : ' <span class="muted">(پیدا نشد)</span>' }<br><code dir="ltr" class="muted" style="overflow-wrap:anywhere">${ esc(i.path) }</code></b>`
  + `${ i.exists && !i.current ? `<button type="button" class="vpill" data-help="tdProjOpen" data-pj="open" data-path="${ esc(i.path) }">باز کن</button>` : '' }<button type="button" class="vpill o" data-help="tdProjForget" data-pj="forget" data-path="${ esc(i.path) }">حذف از فهرست</button></div></div>`;
async function refresh(p) {
  const box = p.querySelector('#tdProjList');
  try {
    const res = await fetch('/api/projects'), r = await res.json();
    if (!res.ok || !Array.isArray(r.items))
      throw new Error(r.error || 'فهرست خوانده نشد');
    p.querySelector('[data-cur]').innerHTML = `<b>${ esc((r.current || '').split(/[\\/]/).filter(Boolean).pop() || '') }</b><br><code dir="ltr">${ esc(r.current || '') }</code>`;
    box.innerHTML = r.items.length ? r.items.map(row).join('') : '<p class="muted">هنوز پروژه‌ای در فهرست نیست</p>';
  } catch (e) {
    box.innerHTML = `<p class="muted">${ esc(e.message || 'فهرست خوانده نشد') }</p>`;
  }
}
export function projectsPane(p) {
  p.innerHTML = `<h3>پروژه‌ها</h3><h4>پروژهٔ فعلی</h4><div class="vcard" data-cur></div>
    <h4>پروژه‌های اخیر</h4><div id="tdProjList"><p class="muted">…</p></div>
    <h4>باز کردن پروژه از مسیر دلخواه</h4><div class="pkrow vr"><input type="text" id="tdProjOpenPath" class="grow" dir="ltr" placeholder="D:\\projects\\my-film" aria-label="مسیر پروژه"><button type="button" class="vpill" id="tdProjOpenBtn" data-help="tdProjOpenBtn" data-pj="openpath">باز کن</button></div>
    <h4>پروژهٔ تازه</h4><div class="pkrow vr"><input type="text" id="tdProjParent" class="grow" dir="ltr" placeholder="D:\\projects" aria-label="پوشهٔ مادر"><input type="text" id="tdProjName" class="grow" placeholder="نام پروژه" aria-label="نام پروژه"><button type="button" class="vpill" id="tdProjNewBtn" data-help="tdProjNewBtn" data-pj="new">بساز</button></div>
    <p class="muted" id="tdProjMsg" role="status"></p>`;
  refresh(p);
  p.addEventListener('click', async e => {
    const b = e.target.closest('[data-pj]');
    if (!b)
      return;
    const k = b.dataset.pj;
    if (k === 'open')
      await openProject(p, b.dataset.path, b);
    else if (k === 'openpath') {
      const v = p.querySelector('#tdProjOpenPath').value.trim();
      if (!v)
        return SHOW(p, 'مسیر پروژه را بنویس');
      await openProject(p, v, b);
    } else if (k === 'forget') {
      try {
        await api('/api/projects/forget', { path: b.dataset.path });
        await refresh(p);
      } catch (er) {
        SHOW(p, er.message);
      }
    } else if (k === 'new') {
      const parent = p.querySelector('#tdProjParent').value.trim(), name = p.querySelector('#tdProjName').value.trim();
      if (!parent || !name)
        return SHOW(p, 'پوشهٔ مادر و نام پروژه را بنویس');
      b.disabled = true;
      SHOW(p, '');
      try {
        const r = await api('/api/projects/new', { parent, name });
        await refresh(p);
        if (await askConfirm('پروژه ساخته شد. بازش کنم؟'))
          await openProject(p, r.path, p.querySelector('#tdProjOpenBtn'));
        else
          SHOW(p, 'پروژه ساخته شد: ' + r.path);
      } catch (er) {
        SHOW(p, er.message);
      } finally {
        b.disabled = false;
      }
    }
  });
}
