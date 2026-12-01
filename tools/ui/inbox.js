import { S } from './state.js';
import { $, $$, api, esc, fa, fail, toast, toastAct } from './core.js';
import { ic } from './icons.js';
import { lightbox, reload } from './panels.js';
import { pickFrom, pickScene } from './pictures.js';
/* The inbox/ file manager inside the drawer: list (image, audio, video), preview / inline player, «بفرست به…», bulk send, undo. */
const KINDS = ['image', 'audio', 'video'];
const DEST = { music: 'audio/music', sfx: 'audio/sfx', videos: 'videos/' };
export function inboxHtml(list, sz) {
  const ok = list.filter(f => KINDS.includes(f.kind)), hid = list.length - ok.length;
  if (!list.length)
    return '';
  const row = f => {
    const th = f.kind === 'image' ? `<img class="thumb" loading="lazy" src="${ esc(f.src) }" alt="" style="height:40px;width:40px;object-fit:cover">` : `<span class="inbic" style="width:40px;text-align:center">${ ic(f.kind === 'audio' ? 'speaker' : 'film') }</span>`;
    return `<li data-name="${ esc(f.name) }" data-kind="${ f.kind }" style="display:flex;flex-wrap:wrap;align-items:center;gap:8px"><input type="checkbox" data-help="inboxpick" data-ipick="1" aria-label="انتخاب"><button type="button" class="quiet" data-help="inboxprev" data-iprev="1" style="display:flex;align-items:center;gap:8px">${ th }<bdi dir="ltr" style="max-width:14em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${ esc(f.name) }</bdi></button><small>${ sz(f.size) }</small><button type="button" class="outline sm" data-help="inboxsend" data-isend="1">بفرست به…</button></li>`;
  };
  return `<h4>inbox/ (${ fa(ok.length) })</h4><div class="srow" id="inbulk" hidden><button type="button" class="outline sm" data-help="inboxbulk" data-ibulk="1">بفرست انتخاب‌ها به…</button></div><ul data-inbox="1">${ ok.map(row).join('') }</ul>${ hid ? `<p class="muted">${ fa(hid) } فایل دیگر نشان داده نشد</p>` : '' }`;
}
const item = (v, q, html) => ({ v, q, html: `<span>${ html }</span>` });
async function send(names, to) {
  try {
    const r = await api('/api/inboxsend', { files: names, to });
    toastAct(`${ fa(r.moved) } فایل به ${ DEST[to] } فرستاده شد`, 'برگردان', undo);
    await reload();
  } catch (e) {
    fail(e);
  }
}
async function undo() {
  try {
    const r = await api('/api/inboxundo', {});
    toast(r.skipped.length ? `${ fa(r.restored) } برگشت؛ ${ fa(r.skipped.length) } فایل برنگشت (جایش پر یا گم شده)` : `${ fa(r.restored) } فایل برگشت`);
    await reload();
  } catch (e) {
    fail(e);
  }
}
async function assign(names, body) {
  let n = 0;
  try {
    for (const f of names) {
      await api('/api/assign', { file: 'inbox/' + f, ...body });
      n++;
    }
    toastAct(`${ fa(n) } تصویر گذاشته شد`, 'برگردان', () => $('#bUndo').click());
  } catch (e) {
    fail(e);
  }
  await reload();
}
async function toScene(names) {
  const sc = await pickScene('به کدام صحنه؟');
  if (sc)
    await assign(names, { scene: sc });
}
async function pickEmpty() {
  const items = S.P.scenes.filter(sc => sc.id !== 'scene-00' && !sc.off).flatMap(sc => sc.blocks.flatMap(b => b.images.filter(m => !m.src).map(m => item(m.id, `${ m.id } ${ sc.title || '' }`, `<bdi dir="ltr">${ esc(m.id) }</bdi> · ${ esc(sc.title || sc.id) }`))));
  return pickFrom('کدام جای خالی؟', items);
}
async function sendMenu(f) {
  const sfx = f.size < 1048576;
  if (f.kind === 'image') {
    const c = await pickFrom('بفرست به…', [item('slot', 'جای خالی', 'یک جای خالی…'), item('scene', 'صحنه', 'به صحنهٔ…')]);
    if (c === 'scene')
      return toScene([f.name]);
    const id = c === 'slot' && await pickEmpty();
    if (id)
      await assign([f.name], { id });
  } else {
    const opts = f.kind === 'audio' ? [['music', 'audio/music'], ['sfx', 'audio/sfx']] : [['videos', 'videos/']];
    if (f.kind === 'audio' && sfx)
      opts.reverse();
    const c = await pickFrom('بفرست به…', opts.map(([v, t]) => item(v, t, `<bdi dir="ltr">${ t }</bdi>`)));
    if (c)
      await send([f.name], c);
  }
}
async function bulk(files) {
  const by = k => files.filter(f => f.kind === k).map(f => f.name);
  const imgs = by('image'), aud = files.filter(f => f.kind === 'audio'), vid = by('video');
  if (imgs.length) {
    const sc = await pickScene('تصویرها به کدام صحنه؟');
    if (!sc)
      return;
    await assign(imgs, { scene: sc });
  }
  if (aud.length) {
    const to = !imgs.length && !vid.length ? await pickFrom('صداها به…', [['music', 'audio/music'], ['sfx', 'audio/sfx']].map(([v, t]) => item(v, t, `<bdi dir="ltr">${ t }</bdi>`))) : (aud.every(f => f.size < 1048576) ? 'sfx' : 'music');
    if (to)
      await send(aud.map(f => f.name), to);
  }
  if (vid.length)
    await send(vid, 'videos');
}
export function bindInbox(root) {
  const find = li => (S.P.inbox || []).find(f => f.name === li.dataset.name);
  const ticked = () => $$('[data-ipick]:checked', root).map(c => find(c.closest('li'))).filter(Boolean);
  root.onchange = e => {
    if (e.target.matches('[data-ipick]'))
      $('#inbulk', root).hidden = !ticked().length;
  };
  root.onclick = e => {
    const li = e.target.closest('li[data-name]');
    if (e.target.closest('[data-ibulk]'))
      return bulk(ticked());
    if (!li)
      return;
    const f = find(li);
    if (e.target.closest('[data-isend]'))
      return sendMenu(f);
    if (!e.target.closest('[data-iprev]'))
      return;
    if (f.kind === 'image')
      return lightbox(f.src, f.name);
    const old = $('.inplayer', root);
    if (old) {
      const same = old.parentNode === li;
      old.remove();
      if (same)
        return;
    }
    const m = document.createElement(f.kind === 'audio' ? 'audio' : 'video');
    m.className = 'inplayer';
    m.controls = true;
    m.autoplay = true;
    m.src = f.src;
    m.style.cssText = 'width:100%;max-height:220px';
    li.append(m);
  };
}
