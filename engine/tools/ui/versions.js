import {
  $,
  $$,
  api,
  esc,
  askConfirm,
  createSceneFlow,
  askPrompt,
  copyText,
  fa,
  fail,
  lineRef,
  toast,
  toastAct,
  voiceUrl
} from './core.js';
import { ic } from './icons.js';
import {
  filt,
  reload
} from './panels.js';
import { S } from './state.js';
import {
  moveTarget,
  stopLine,
  vmetaHtml,
  pointTags,
  pointName
} from './render.js';
import {
  blockOf,
  chrome,
  curImg,
  show
} from './player.js';
import { openPicker } from './gallery.js';
import { openSceneDialog } from './dialogs.js';
import { blockOfImg, isEmptySlot, isThumb, pickPicture } from './pictures.js';
import { openSoundTiming } from './soundtiming.js';
import { openLiveFx } from './livefx.js';
/* Picture versions, the image «⋯» menu, scene management and voice variants. Everything is written to story.txt; no file is renamed or deleted. */
/* ---------- where we are */
const sceneId = () => $('#b' + S.cur).closest('section[data-scene]').dataset.scene;
const sceneObj = sid => S.P.scenes.find(x => x.id === sid);
export const goImage = id => {
  const i = blockOf(id);
  if (i >= 0)
    show(i);
};
const goScene = sid => {
  const el = document.querySelector(`section[data-scene="${ sid }"] .blk`);
  if (el)
    show(+el.id.slice(1));
};
/* ---------- versions: the one you stop on is the chosen (approved) one */
function paint(f, m) {
  const v = m.versions[m.vi], im = f.querySelector('img');
  if (v) {
    m.src = v.src;
    if (im)
      im.src = v.src;
  }
  f.dataset.m = m.status;
  f.querySelector('.vmeta').innerHTML = vmetaHtml(m);
  filt();
  chrome();
}
export async function pickVersion(f, m, ni) {
  const vid = m.versions[ni].id;
  await api('/api/image', {
    id: m.id,
    pick: vid
  });
  m.vi = ni;
  m.picked = vid;
  m.status = 'ok';
  paint(f, m);
}
async function browse(d) {
  const c = curImg();
  if (!c || c.m.versions.length < 2)
    return;
  const n = c.m.versions.length;
  try {
    await pickVersion(c.f, c.m, (c.m.vi + d + n) % n);
  } catch (e) {
    fail(e);
  }
}
export const stepVersion = d => browse(d);
export async function archiveShown(m) {
  if (!m) {
    const c = curImg();
    m = c && c.m;
  }
  if (!m || !m.versions[m.vi])
    return;
  const id = m.id, name = m.versions[m.vi].name;
  await api('/api/archive', {
    kind: 'image',
    id,
    name
  });
  await reload();
  toastAct('رفت توی آرشیو', 'بازگردانی', async () => {
    try {
      await api('/api/restore', {
        kind: 'image',
        id,
        name
      });
      await reload();
      await showRestored(id, name);
    } catch (e) {
      fail(e);
    }
  });
}
/* a brought-back version is shown at once (and, as always, the version you stop on is the chosen one); before, the old pick stayed on screen and it looked as if nothing came back */
export async function showRestored(id, name) {
  const m = S.BL.flatMap(b => b.images).find(x => x.id === id), f = document.querySelector(`figure.shot[data-id="${ id }"]`);
  if (!m || !f)
    return;
  const i = m.versions.findIndex(v => v.name === name || (v.files || []).some(x => x.split('/').pop() === name));
  if (i >= 0)
    await pickVersion(f, m, i);
}
/* ---------- the archive of the shown picture: a grid like the gallery picker; a click opens one with ‹ › and «bring back» */
export function openArchive(id) {
  if (!id) {
    const c = curImg();
    id = c && c.m.id;
  }
  if (!id)
    return;
  const dlg = document.createElement('dialog');
  let at = -1;
  const list = () => (curImgById(id) || { archived: [] }).archived;
  const draw = () => {
    const a = list();
    if (at >= a.length)
      at = a.length - 1;
    if (!a.length) {
      dlg.innerHTML = `<h3>نسخه‌های بایگانی‌شدهٔ <bdi dir="ltr">${ id }</bdi></h3><p class="muted">هنوز نسخه‌ای از این تصویر بایگانی نشده. با دکمهٔ «آرشیو» زیر تصویر، نسخهٔ جاری می‌ره اینجا و هیچ فایلی پاک نمی‌شه.</p><div class="btns"><button type="button" class="outline" data-ar="close">بستن</button></div>`;
      return;
    }
    if (at < 0) {
      dlg.innerHTML = `<h3>آرشیو <bdi dir="ltr">${ id }</bdi> <small class="muted">${ fa(a.length) } مورد</small></h3><div class="agrid">${ a.map((x, i) => `<button type="button" class="atile" data-ar="open" data-i="${ i }" aria-label="نسخهٔ آرشیو ${ fa(i + 1) }"><img src="${ esc(x.src) }" alt="" loading="lazy"></button>`).join('') }</div><p class="muted">روی یکی کلیک کن تا بزرگ ببینیش و برش‌گردونی.</p><div class="btns"><button type="button" class="outline" data-ar="close">بستن</button></div>`;
      return;
    }
    const x = a[at];
    dlg.innerHTML = `<h3>آرشیو <bdi dir="ltr">${ id }</bdi> <small class="muted">${ fa(at + 1) } / ${ fa(a.length) }</small></h3><div class="aview">${ a.length > 1 ? `<button type="button" class="va l" data-ar="step" data-d="-1" aria-label="قبلی">${ ic('chevL') }</button><button type="button" class="va r" data-ar="step" data-d="1" aria-label="بعدی">${ ic('chevR') }</button>` : '' }<img src="${ esc(x.src) }" alt=""></div><p class="muted"><bdi dir="ltr">${ esc(x.name) }</bdi></p><div class="btns"><button type="button" class="quiet" data-ar="list">برگشت به فهرست</button><button type="button" class="outline" data-ar="restore">بازگردانی به نسخه‌ها</button></div>`;
  };
  dlg.className = 'dlg archdlg';
  document.body.appendChild(dlg);
  dlg.addEventListener('close', () => dlg.remove());
  dlg.addEventListener('click', async e => {
    const b = e.target.closest('[data-ar]');
    if (!b)
      return;
    const k = b.dataset.ar, a = list();
    if (k === 'close')
      dlg.close();
    else if (k === 'open') {
      at = +b.dataset.i;
      draw();
    } else if (k === 'list') {
      at = -1;
      draw();
    } else if (k === 'step') {
      at = (at + +b.dataset.d + a.length) % a.length;
      draw();
    } else if (k === 'restore' && a[at]) {
      try {
        await api('/api/restore', {
          kind: 'image',
          id,
          name: a[at].name
        });
        await reload();
        await showRestored(id, a[at].name);
        at = -1;
        draw();
        toast('برگشت به نسخه‌ها و نشونش داده شد');
      } catch (er) {
        fail(er);
      }
    }
  });
  draw();
  dlg.showModal();
}
const curImgById = id => S.BL.flatMap(b => b.images).find(x => x.id === id);
/* ---------- the image and scene «⋯» popovers */
export function closeMenus() {
  document.querySelectorAll('.pop.menu:not([hidden])').forEach(p => {
    p.hidden = true;
    p.previousElementSibling?.setAttribute('aria-expanded', 'false');
  });
}
const item = (attr, text, extra = '', icon = '') => `<button type="button" role="menuitem" ${ attr } ${ extra }>${ icon ? ic(icon) : '' }<span>${ text }</span></button>`;
const TOGAL = item('data-togal="1" data-help="togal"', 'جابه‌جایی و افزودن در گالری', 'title="جابه‌جایی صحنه و تصویر، و افزودن تصویر یا صحنه، در گالری انجام می‌شود"', 'grid');
export function moreHtml(m, sc) {
  if (!m) {
    const c = curImg();
    m = c && c.m;
  }
  if (!sc)
    sc = sceneObj(sceneId());
  if (!m || !sc)
    return '';
  const sid = sc.id, out = [];
  out.push(m.title ? `<div class="mhead">${ esc(m.title) } (<bdi dir="ltr">${ esc(m.id) }</bdi>)</div>` : `<div class="mhead">تصویر <bdi dir="ltr">${ esc(m.id) }</bdi></div>`);
  out.push(item('data-ititle="1"', 'نام تصویر…', '', 'pencil'));
  out.push(item('data-itag="1"', 'گذاشتن نشانه', m.src ? 'title="نشانه‌ای روی جایی که کلیک راست کردی می‌گذارد؛ اسم کوتاه و یک جمله‌ی اختیاری"' : 'disabled', ''));
  if (sid !== 'scene-00' && S.book !== 'refs')
    out.push(item('data-isound="1"', 'افکت‌های صوتی این تصویر', '', ''));
  const tags = pointTags(m);
  if (tags.length && m.src) {
    const shown = [...document.querySelectorAll('figure.shot')].some(f => f.dataset.id === m.id && f.querySelector('.frame.tags-shown'));
    out.push(item('data-itagshow="1"', shown ? 'پنهان کردن نشانه‌ها' : 'نمایش نشانه‌ها', '', ''));
  }
  if (tags.length === 1)
    out.push(item('data-itagdel="0"', 'حذف نشانه', '', ''));
  else
    tags.forEach((v, i) => out.push(item('data-itagdel="' + i + '"', 'حذف نشانهٔ ' + fa(i + 1) + ' — ' + esc(pointName(v)), '', '')));
  if (sid !== 'scene-00') {
    out.push(TOGAL);
    out.push(item('data-iassign="1"', 'انتخاب از تصاویر', '', 'image'));
    const first = sc.blocks.flatMap(b => b.images)[0]?.id === m.id;
    if (!first)
      out.push(item('data-isc="1"', 'شروع صحنهٔ جدید از اینجا', '', 'list'));
  }
  out.push(item('data-icopyp="1"', 'کپی پرامپت تصویر', m.prompt ? '' : 'disabled', 'image'));
  out.push(item('data-icopyid="1"', 'کپی شناسه (<bdi dir="ltr">' + esc(m.id) + '</bdi>)', '', 'copy'));
  if (sid !== 'scene-00' && S.book !== 'refs' && m.src)
    out.push(item('data-ilive="1"', 'ترنزیشن و افکت این تصویر', '', 'play'));
  const thumb = isThumb(m);
  if (!thumb)
    out.push(item('data-ipa="1"', 'آرشیو کامل تصویر', 'title="تصویر با دیالوگ‌هایش از صفحه برداشته می‌شود؛ از منو ← آرشیو تصویرها برمی‌گردد"', 'archive'));
  if (!thumb || m.off)
    out.push(isEmptySlot(m, blockOfImg(m)) ? item('data-idel="1"', 'حذف جای خالی', 'title="این جای خالی کامل حذف می‌شود"', 'close') : item('data-ioff="1"', m.off ? 'برگردان تصویر' : 'کنار بگذار', 'title="فایلش پاک نمی‌شه"', 'tray'));
  return out.join('');
}
export function sceneMenuHtml(sc, inGallery) {
  if (!sc)
    sc = sceneObj(sceneId());
  if (!sc)
    return '';
  const sid = sc.id, out = [];
  out.push('<div class="mhead">این صحنه</div>');
  out.push(item(`data-help="scenelabel" data-sedit="${ sid }"`, 'ویرایش عنوان، محیط و ادیت', '', 'pencil'));
  if (sid !== 'scene-00') {
    if (inGallery) {
      out.push(item('data-smv="-1"', 'یک صحنه بالاتر', '', 'up'));
      out.push(item('data-smv="1"', 'یک صحنه پایین‌تر', '', 'down'));
      out.push(item(`data-help="addimg" data-addimg="${ sid }"`, 'تصویر جدید در انتهای صحنه', '', 'plus'));
      out.push(item(`data-help="addscene" data-addscene="${ sid }"`, 'صحنهٔ جدید بعد از این', '', 'list'));
    } else
      out.push(TOGAL);
    const vis = S.P.scenes.filter(s => !s.off);
    const idx = vis.indexOf(sc);
    const prev = idx > 0 ? vis[idx - 1] : null;
    if (prev && prev.id !== 'scene-00')
      out.push(item(`data-help="imerge" data-imerge="${ sid }"`, 'ادغام با صحنهٔ قبل', 'title="عنوان این صحنه برداشته می‌شه و تصویرهاش می‌رن توی صحنهٔ قبل"', 'undo'));
    out.push(item(`data-help="soff" data-soff="${ sid }"`, 'کنار گذاشتن این صحنه', 'title="متن و فایل‌ها پاک نمی‌شن"', 'tray'));
  }
  return out.join('');
}
export function lineMoveTarget(sid, ln, step) {
  const sc = S.P.scenes.find(s => s.id === sid);
  if (!sc) return null;
  const block = sc.blocks.find(b => b.items.some(it => it.ln === ln));
  if (!block) return null;
  const k = block.items.findIndex(it => it.ln === ln), items = block.items;
  if (step < 0) {
    if (k > 0) return { before: lineRef(sc.id, items[k - 1].ln) };
    const bi = S.BL.indexOf(block), pb = bi > 0 ? S.BL[bi - 1] : null, pim = pb?.images[0];
    if (pim && pim.id !== 'IMG000') {
      const psc = S.P.scenes.find(s => s.blocks.includes(pb));
      return pb.items.length ? { after: lineRef(psc.id, pb.items[pb.items.length - 1].ln) } : { to_image: pim.id };
    }
    return null;
  }
  if (step > 0) {
    if (k < items.length - 1) return { after: lineRef(sc.id, items[k + 1].ln) };
    const bi = S.BL.indexOf(block), nb = bi < S.BL.length - 1 ? S.BL[bi + 1] : null, nim = nb?.images[0];
    if (nim) {
      const nsc = S.P.scenes.find(s => s.blocks.includes(nb));
      return nb.items.length ? { before: lineRef(nsc.id, nb.items[0].ln) } : { to_image: nim.id };
    }
    return null;
  }
  return null;
}
export function lineMenuHtml(sc, ln) {
  const up = lineMoveTarget(sc.id, ln, -1), dn = lineMoveTarget(sc.id, ln, 1), out = ['<div class="mhead">جابه‌جایی این خط</div>'];
  if (up) out.push(item(`data-lmv="-1" data-ln="${ ln }"`, 'یک خط بالاتر', '', 'up'));
  if (dn) out.push(item(`data-lmv="1" data-ln="${ ln }"`, 'یک خط پایین‌تر', '', 'down'));
  out.push(item(`data-lpic="1" data-ln="${ ln }"`, 'انتقال به تصویر…', '', 'image'));
  return out.join('');
}
const run = async fn => {
  try {
    await fn();
  } catch (e) {
    fail(e);
  }
};
async function onItem(b) {
  const fig = b.closest('figure.shot');
  const scEl = b.closest('section[data-scene]');
  const sid = b.dataset.addimg || b.dataset.addscene || b.dataset.soff || b.dataset.imerge || b.dataset.sedit || scEl?.dataset.scene || b.closest('.gsec')?.dataset.scene || sceneId();
  const d = b.dataset;
  const m = (fig ? S.BL.flatMap(x => x.images).find(x => x.id === fig.dataset.id) : null) || curImg()?.m;
  if (d.sedit)
    return openSceneDialog(d.sedit);
  if (d.lmv) {
    const ln = +d.ln;
    return run(async () => {
      const tgt = lineMoveTarget(sid, ln, +d.lmv);
      if (tgt) {
        await api('/api/moveline', { ...lineRef(sid, ln), ...tgt });
        await reload();
      }
    });
  }
  if (d.lpic) {
    const ln = +d.ln;
    return run(async () => {
      const chosen = await pickPicture('انتقال این خط به کدام تصویر؟', lineRef(sid, ln).image);
      if (chosen) {
        await api('/api/moveline', { ...lineRef(sid, ln), to_image: chosen });
        await reload();
      }
    });
  }
  if (d.ititle)
    return run(async () => {
      const t = await askPrompt('نام این تصویر؟ (خالی = بدون نام)', m.title || '');
      if (t === null || t === undefined)
        return;
      await api('/api/image', { id: m.id, title: t });
      await reload();
    });
  if (d.isound)
    return Promise.resolve().then(() => openSoundTiming(m)).catch(fail);
  if (d.ilive)
    return openLiveFx(m);
  if (d.itag)
    return run(async () => {
      const p = S.tagPos;
      if (!p || p.id !== m.id)
        throw new Error('روی تصویر راست‌کلیک کن و نشانه را از همان منو بگذار');
      const name = await askPrompt('اسم کوتاه نشانه؟', '');
      if (!name || !name.trim())
        return;
      const text = await askPrompt('یک جمله دربارهٔ این نقطه؟ (خالی = بدون جمله)', '');
      if (text === null)
        return;
      await api('/api/pointtag', { id: m.id, x: p.x, y: p.y, name: name.trim(), text: text.trim(), add: true });
      await reload();
    });
  if (d.itagshow) {
    const owner = fig || [...document.querySelectorAll('figure.shot')].find(f => f.dataset.id === m.id);
    owner?.querySelector('.frame')?.classList.toggle('tags-shown');
    return;
  }
  if (d.itagdel !== undefined)
    return run(async () => {
      const index = +d.itagdel;
      await api('/api/pointtag', { id: m.id, clear: true, index, old: pointTags(m)[index] });
      await reload();
    });
  if (d.iassign)
    return openPicker({ after: m.id }, true, m.id);
  if (d.isc)
    return run(async () => {
      const title = await askPrompt('عنوان صحنهٔ جدید که از این تصویر شروع می‌شه؟', 'صحنهٔ جدید');
      if (title === null)
        return;
      await api('/api/scenemark', {
        op: 'insert',
        before: m.id,
        title
      });
      await reload();
    });
  if (d.imerge)
    return run(async () => {
      const sc = sceneObj(sid), info = sc && (sc.env.length || sc.fx || sc.model);
      if (!(await askConfirm('این صحنه با صحنهٔ قبلش ادغام بشه؟\nعنوان این صحنه برداشته می‌شه و تصویرهاش می‌رن توی صحنهٔ قبل' + (info ? '؛ محیط و ادیتِ صحنه هم حذف می‌شه' : '') + '.\nبا «برگردان» می‌شه برگشت.', 'ادغام')))
        return;
      await api('/api/scenemark', {
        op: 'remove',
        scene: sc.id,
        force: !!info
      });
      await reload();
    });
  if (d.ioff !== undefined)
    return run(async () => {
      await api('/api/image', {
        id: m.id,
        off: !m.off
      });
      await reload();
    });
  if (d.iredo !== undefined)
    return run(async () => {
      await api('/api/image', {
        id: m.id,
        status: m.status === 'redo' ? '' : 'redo'
      });
      await reload();
    });
  if (d.iarch)
    return run(() => archiveShown(m));
  if (d.icopyp || d.icopyid) {
    await copyText(d.icopyp ? (m.prompt ? (await api('/api/promptstylecopy', { id: m.id, text: m.prompt })).text : m.prompt) : m.id);
    return toast(d.icopyp ? 'پرامپت کپی شد' : 'شناسه کپی شد');
  }
  if (d.irest)
    return openArchive(m?.id);
  if (d.smv)
    return run(async () => {
      await api('/api/scenemove', {
        scene: sid,
        step: +d.smv
      });
      await reload();
    });
  if (d.soff !== undefined)
    return run(async () => {
      if (!(await askConfirm('این صحنه کنار گذاشته بشه؟\nمتن، عکس‌ها و صداهاش پاک نمی‌شن؛ فقط از ترتیب نهایی بیرون می‌ره و هوش مصنوعی نادیده‌اش می‌گیره.', 'کنار بگذار')))
        return;
      await api('/api/sceneoff', {
        scene: sid,
        off: true
      });
      await reload();
    });
  if (d.addimg && S.book === 'refs')
    return openPicker({ scene: d.addimg }, true);
  if (d.addimg)
    return run(async () => {
      const r = await api('/api/addimage', { scene: d.addimg });
      await reload();
      goImage(r.id);
    });
  if (d.addscene)
    return run(async () => {
      const sc = await createSceneFlow(d.addscene);
      if (!sc)
        return;
      await reload();
      goScene(sc);
    });
}
export function boot_versions() {
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-vn]');
    if (b)
      browse(+b.dataset.vn);
    const pact = e.target.closest('[data-pact]');
    if (pact) {
      const k = pact.dataset.pact;
      const fig = pact.closest('figure.shot');
      const m = fig ? S.BL.flatMap(x => x.images).find(x => x.id === fig.dataset.id) : null;
      if (k === 'arch')
        run(() => archiveShown(m));
      else if (k === 'archlist')
        openArchive(m?.id);
      else if (k === 'redo')
        run(async () => {
          if (!m)
            return;
          await api('/api/image', {
            id: m.id,
            status: m.status === 'redo' ? '' : 'redo'
          });
          await reload();
        });
      else if (k === 'more') {
        S.tagPos = null;  // a plain ⋯ click: an old right-click spot must not place the point
        const scEl = pact.closest('section[data-scene]');
        const sc = S.P.scenes.find(s => s.id === scEl?.dataset.scene);
        const pop = pact.nextElementSibling;
        const wasHidden = pop.hidden;
        closeMenus();
        if (wasHidden && m && sc) {
          pop.innerHTML = moreHtml(m, sc);
          pop.hidden = false;
          pact.setAttribute('aria-expanded', 'true');
          pop.style.maxHeight = '';
          pop.style.overflowY = '';
          const barEl = document.querySelector('#bar');
          const limit = (barEl ? barEl.getBoundingClientRect().bottom : 0) + 8;
          if (pop.getBoundingClientRect().top < limit) {
            pop.style.maxHeight = Math.max(80, pact.getBoundingClientRect().top - 6 - limit) + 'px';
            pop.style.overflowY = 'auto';
          }
        }
      }
    }
    const sm = e.target.closest('[data-smore]');
    if (sm) {
      const sc = S.P.scenes.find(s => s.id === sm.dataset.smore);
      const pop = sm.nextElementSibling;
      const wasHidden = pop.hidden;
      closeMenus();
      if (wasHidden && sc) {
        pop.innerHTML = sceneMenuHtml(sc, !!sm.closest('#gallery'));
        pop.hidden = false;
        sm.setAttribute('aria-expanded', 'true');
      }
    }
    const lgrip = e.target.closest('[data-lgrip]');
    if (lgrip) {
      const scEl = lgrip.closest('section[data-scene]');
      const sc = S.P.scenes.find(s => s.id === scEl?.dataset.scene);
      const pop = lgrip.nextElementSibling;
      const wasHidden = pop.hidden;
      closeMenus();
      if (wasHidden && sc) {
        pop.innerHTML = lineMenuHtml(sc, +lgrip.dataset.lgrip);
        pop.hidden = false;
        lgrip.setAttribute('aria-expanded', 'true');
      }
    }
    const mi = e.target.closest('.pop.menu [role=menuitem]');
    if (mi) {
      closeMenus();
      onItem(mi);
    }
    const o = e.target.closest('[data-ioff], .ph [data-iassign]');
    if (o && !o.closest('.pop.menu'))
      onItem(o);
  });
  document.addEventListener('pointerdown', e => {
    if (!e.target.closest('.mw'))
      closeMenus();
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      const open = document.querySelector('.pop.menu:not([hidden])');
      if (open) {
        const btn = open.previousElementSibling;
        closeMenus();
        btn?.focus();
      }
    }
  });
  /* the small ‹۱/۲› next to a voice button: next voice of that line; the one you stop on becomes the chosen (final) voice */
  document.addEventListener('click', async e => {
    const b = e.target.closest('.vv');
    if (!b)
      return;
    const lg = b.dataset.vv, iid = b.dataset.iid, it = S.BL.flatMap(x => x.items).find(x => x.id === iid);
    if (!it)
      return;
    const v = it.audio_v[lg], i = (v.names.indexOf(v.chosen) + 1) % v.names.length, name = v.names[i];
    try {
      await api('/api/voicepick', {
        scene: b.dataset.sc,
        id: iid,
        lang: lg,
        variant: name
      });
    } catch (err) {
      return fail(err);
    }
    v.chosen = name;
    const base = voiceUrl(v, lg, iid, name);
    const url = base + '?v=' + Date.now();
    it.audio[lg] = url;
    const play = b.parentElement.querySelector(`.ab[data-lg="${ lg }"]`);
    play.dataset.src = url;
    b.textContent = `‹${ fa(i + 1) }/${ fa(v.names.length) }›`;
    b.title = `${ lg === 'fa' ? 'صدای فارسی' : 'English voice' }: ${ name } · کلیک = صدای بعدی (همونی که آخر می‌ذاری، صدای نهایی می‌شه)`;
    stopLine();
    play.click();
  });
  let DRAG_LINE = null;
  document.addEventListener('dragstart', e => {
    const grip = e.target.closest('.lt-b.grip');
    if (!grip) return;
    const it = grip.closest('.it');
    const scEl = grip.closest('section[data-scene]');
    if (!it || !scEl) return;
    DRAG_LINE = { scene: scEl.dataset.scene, ln: +grip.dataset.lgrip, el: it };
    e.dataTransfer.setData('text/plain', JSON.stringify({ scene: DRAG_LINE.scene, ln: DRAG_LINE.ln }));
    e.dataTransfer.effectAllowed = 'move';
    it.classList.add('dragging');
  });
  document.addEventListener('dragend', () => {
    if (DRAG_LINE) {
      DRAG_LINE.el?.classList.remove('dragging');
      DRAG_LINE = null;
    }
    $$('.drag-over, .drag-before, .drag-after').forEach(el => el.classList.remove('drag-over', 'drag-before', 'drag-after'));
  });
  document.addEventListener('dragover', e => {
    if (!DRAG_LINE) return;
    const it = e.target.closest('.it');
    const shot = e.target.closest('.blk figure.shot');
    if (it && it !== DRAG_LINE.el) {
      e.preventDefault();
      e.dataTransfer.dropEffect = 'move';
      const rect = it.getBoundingClientRect();
      const isBefore = (e.clientY - rect.top) < rect.height / 2;
      it.classList.toggle('drag-before', isBefore);
      it.classList.toggle('drag-after', !isBefore);
      return;
    }
    if (shot) {
      e.preventDefault();
      e.dataTransfer.dropEffect = 'move';
      shot.classList.add('drag-over');
      return;
    }
  });
  document.addEventListener('dragleave', e => {
    const it = e.target.closest('.it');
    if (it && !it.contains(e.relatedTarget)) {
      it.classList.remove('drag-before', 'drag-after');
    }
    const shot = e.target.closest('.blk figure.shot');
    if (shot && !shot.contains(e.relatedTarget)) {
      shot.classList.remove('drag-over');
    }
  });
  document.addEventListener('drop', async e => {
    if (!DRAG_LINE) return;
    const src = DRAG_LINE;
    const it = e.target.closest('.it');
    const shot = e.target.closest('.blk figure.shot');
    $$('.drag-over, .drag-before, .drag-after').forEach(el => el.classList.remove('drag-over', 'drag-before', 'drag-after'));
    if (it && it !== src.el) {
      e.preventDefault();
      const scEl = it.closest('section[data-scene]');
      const targetLn = +it.dataset.ln;
      const rect = it.getBoundingClientRect();
      const isBefore = (e.clientY - rect.top) < rect.height / 2;
      try {
        await api('/api/moveline', {
          ...lineRef(src.scene, src.ln),
          [isBefore ? 'before' : 'after']: lineRef(scEl.dataset.scene, targetLn)
        });
        await reload();
      } catch (err) {
        fail(err);
      }
      return;
    }
    if (shot) {
      e.preventDefault();
      const targetImg = shot.dataset.id;
      try {
        await api('/api/moveline', {
          ...lineRef(src.scene, src.ln),
          to_image: targetImg
        });
        await reload();
      } catch (err) {
        fail(err);
      }
      return;
    }
  });
}
