import { S } from './state.js';
import {
  $,
  $$,
  SILENT,
  api,
  audio,
  fa,
  fail,
  pollJob,
  toast
} from './core.js';
import {
  defaultActive,
  render,
  setActive,
  stopLine,
  LA
} from './render.js';
import {
  filt,
  reload
} from './panels.js';
import { ic } from './icons.js';
import { createSoftScroll, reducedMotion } from './softscroll.js';
import { openVoicesDialog } from './voicesdlg.js';
import { isThumb } from './pictures.js';
import { startMode } from './gallery.js';
import { stepVersion } from './versions.js';
import {
  drawerOpen,
  drawerRefresh,
  filterLabel,
  openDrawer,
  redo,
  undo
} from './drawer.js';
/* The scrolling list of pictures: navigation, the top bar's numbers, the transport under the picture, auto-play, keyboard and start-up. */
export const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
export const spdFmt = v => fa(String(v).replace('.', '٫')) + '×';
export function setSpeed(v) {
  const s = Math.max(0.5, Math.min(2, Math.round(v * 100) / 100));
  S.speed = s;
  try {
    localStorage.setItem('speed', String(s));
  } catch (e) {}
  audio.playbackRate = s;
  if (LA)
    LA.playbackRate = s;
  speedUI();
  preTime(S.cur);
}
export function speedUI() {
  const txt = spdFmt(S.speed);
  $$('.spdl').forEach(el => el.textContent = txt);
  $$('[data-spd="dec"]').forEach(el => el.disabled = S.speed <= 0.5);
  $$('[data-spd="inc"]').forEach(el => el.disabled = S.speed >= 2);
}
/* ---------- which block is shown */
export const vis = () => S.BL.map((_, i) => i).filter(i => {
  const el = $('#b' + i);
  return el && !el.classList.contains('hide');
});
/* the picture on show (a block shared by several pictures: the one being played, else the first) */
export function curImg() {
  const b = S.BL[S.cur];
  if (!b || !b.images.length)
    return null;
  const fs = $$('#b' + S.cur + ' figure.shot'), f = fs.find(x => x.classList.contains('cur')) || fs[0];
  const m = f && b.images.find(x => x.id === f.dataset.id);
  return m ? {
    m,
    f
  } : null;
}
const mmss = t => `${ fa(Math.floor(t / 60)) }:${ fa(String(Math.floor(t % 60)).padStart(2, '0')) }`;
function setTime(t, total) {
  $('#ttime').textContent = `${ mmss(t) } / ${ mmss(total) }`;
  $('#tbar i').style.width = (total ? Math.min(100, t / total * 100) : 0) + '%';
}
export function playUI() {
  const on = S.playing;
  $('#play').classList.toggle('playing', on);
  $('#play').setAttribute('aria-label', on ? 'توقف پخش' : 'پخش خودکار');
  $('#play').title = (on ? 'توقف پخش' : 'پخش خودکار') + ' (Space)';
}
/* top bar: «۴۵ / ۵۰», the tick line, «approved», the icons that need a picture; footer: set aside */
export function chrome() {
  const v = vis(), p = v.indexOf(S.cur), n = v.length, c = curImg(), m = c && c.m;
  $('#pos').textContent = `${ fa(Math.max(0, p) + 1 - (n ? 0 : 1)) } / ${ fa(n) }`;
  const pr = $('#prog');
  pr.max = Math.max(0, n - 1);
  pr.value = Math.max(0, p);
  pr.style.setProperty('--p', (n > 1 ? Math.max(0, p) / (n - 1) * 100 : 100) + '%');
  const one = 190 / Math.max(1, n - 1), step = one < 5 ? one * 5 : one;
  pr.style.setProperty('--step', step.toFixed(2) + 'px');
  $('#navPrev').disabled = $('#prev').disabled = p <= 0;
  $('#navNext').disabled = $('#next').disabled = p < 0 || p >= n - 1;
  const isRedo = m && m.status === 'redo', isOk = m && m.status === 'ok';
  $('#apr').innerHTML = isRedo ? ic('redo') + 'نیاز به بازسازی' : isOk ? ic('check') + 'تأیید شده' : '';
  $('#apr').classList.toggle('show', !!(isRedo || isOk));
  $('#apr').classList.toggle('redo', !!isRedo);
  $$('.pacts button[id]').forEach(b => b.removeAttribute('id'));
  if (c && c.f) {
    const pacts = c.f.querySelector('.pacts');
    if (pacts) {
      pacts.querySelector('[data-pact="note"]')?.setAttribute('id', 'bNote');
      pacts.querySelector('[data-pact="prompt"]')?.setAttribute('id', 'bPrompt');
      pacts.querySelector('[data-pact="vprompt"]')?.setAttribute('id', 'bVprompt');
      pacts.querySelector('[data-pact="flag"]')?.setAttribute('id', 'bFlag');
      pacts.querySelector('[data-pact="redo"]')?.setAttribute('id', 'bRedo');
      pacts.querySelector('[data-pact="arch"]')?.setAttribute('id', 'bArch');
      pacts.querySelector('[data-pact="archlist"]')?.setAttribute('id', 'bArchList');
      pacts.querySelector('[data-pact="redo"]')?.classList.toggle('has', !!isRedo);
      pacts.querySelector('[data-pact="redo"]')?.setAttribute('aria-pressed', isRedo ? 'true' : 'false');
      pacts.querySelector('[data-pact="redo"]')?.setAttribute('title', isRedo ? 'برداشتن علامت «نیاز به بازسازی»' : 'علامت‌گذاری: نیاز به بازسازی');
      pacts.querySelector('[data-pact="arch"]')?.toggleAttribute('disabled', !(m && m.versions && m.versions.length));
      pacts.querySelector('[data-pact="archlist"]')?.classList.toggle('has', !!(m && m.archived && m.archived.length));
      pacts.querySelector('[data-pact="archlist"]')?.setAttribute('title', m && m.archived && m.archived.length ? `نسخه‌های بایگانی‌شده (${ m.archived.length } مورد): بازگردانی` : 'نسخه‌های بایگانی‌شده: هنوز چیزی توش نیست');
      pacts.querySelector('[data-pact="note"]')?.classList.toggle('has', !!(m && (m.note || m.fx)));
      pacts.querySelector('[data-pact="vprompt"]')?.classList.toggle('has', !!(m && m.vprompt));
      pacts.querySelector('[data-pact="prompt"]')?.classList.toggle('has', !!(m && m.stale));
    }
  }
  const fc = $('#fltChip'), activeFlt = S.filter !== 'all' || !!S.q;
  fc.hidden = !activeFlt;
  if (activeFlt)
    fc.textContent = (S.filter !== 'all' ? filterLabel(S.filter) : '') + (S.filter !== 'all' && S.q ? ' · ' : '') + (S.q ? `«${ S.q }»` : '') + ' ×';
  const a = $('#aside');
  a.disabled = !m;
  a.hidden = isThumb(m) && !m.off;
  a.innerHTML = ic('tray') + `<span>${ m && m.off ? 'برگردان' : 'کنار بگذار' }</span>`;
  const en = $('#showEN').checked;
  $('#lang').setAttribute('aria-pressed', en ? 'true' : 'false');
  $('#lang').classList.toggle('en', en);
  const b = S.BL[S.cur];
  const isRefs = S.book === 'refs';
  const hasSay = b && b.items && b.items.some(it => it.k === 'say');
  $('#foot').classList.toggle('no-say', isRefs && !hasSay);
  const bp = $('#bookPill');
  if (bp) {
    bp.classList.toggle('refs', isRefs);
    bp.setAttribute('aria-pressed', isRefs ? 'true' : 'false');
  }
  speedUI();
}
/* the list scrolls: a jump from a button moves the list to that page (smooth when near); while it moves, the scroll watcher stays quiet */
let SCROLLING = 0, FIRST = true;
let softScroll = null;
function scrollToBlock(el, tries = 0) {
  softScroll?.cancel();
  const list = $('#list');
  SCROLLING = Date.now() + 700;
  if (list && !list.clientHeight && tries < 25) {
    /* the list is still hidden (the gallery is closing): look again in a moment */
    setTimeout(() => S.cur === +el.id.slice(1) && scrollToBlock(el, tries + 1), 40);
    return;
  }
  if (!list || list.scrollHeight <= list.clientHeight)
    return;
  const lr = list.getBoundingClientRect(), top = el.getBoundingClientRect().top - lr.top + list.scrollTop;
  if (Math.abs(top - list.scrollTop) < 2)
    return;
  const near = !FIRST && Math.abs(top - list.scrollTop) < list.clientHeight * 3;
  FIRST = false;
  SCROLLING = Date.now() + (near ? 700 : 150);
  list.scrollTo({
    top,
    behavior: near && !reducedMotion() ? 'smooth' : 'auto'
  });
}
/* the page nearest the middle of the list is the one on show (a manual scroll) */
function onListScroll() {
  if (Date.now() < SCROLLING) {
    SCROLLING = Date.now() + 160;
    return;
  }
  if (S.playing)
    return;
  const list = $('#list'), lr = list.getBoundingClientRect(), mid = lr.top + lr.height * 0.4;
  let best = null, bd = 1e9;
  for (const i of vis()) {
    const r = $('#b' + i).getBoundingClientRect(), d = r.top <= mid && r.bottom >= mid ? 0 : Math.min(Math.abs(r.top - mid), Math.abs(r.bottom - mid));
    if (d < bd) {
      bd = d;
      best = i;
    }
  }
  if (best != null && best !== S.cur) {
    stopLine();
    show(best, null, true);
  }
}
export function show(i, keepJ, fromScroll) {
  const el = $('#b' + i);
  if (!el)
    return;
  S.cur = i;
  filt();
  $$('.blk.on').forEach(x => x.classList.remove('on'));
  $$('section.scn.cur').forEach(x => x.classList.remove('cur'));
  el.classList.add('on');
  el.closest('.scn').classList.add('cur');
  markImg(i, 0);
  const keep = keepJ != null && el.querySelectorAll('.it')[keepJ];
  if (keep)
    setActive(keep);
  else
    defaultActive(el);
  chrome();
  preTime(i);
  drawerRefresh();
  if (!fromScroll)
    scrollToBlock(el);
  if (!document.body.classList.contains('gal'))
    history.replaceState(null, '', '#' + (S.book === 'refs' ? 'refs/' : '') + el.dataset.bid);
}
/* the block of a picture / the block the page was showing (after a reload the numbers may have moved) */
export const blockOf = id => S.BL.findIndex(b => b.images.some(m => m.id === id));
export const blockByBid = bid => {
  const id = String(bid || '').replace(/^refs\//, '');
  return $$('.blk').findIndex(el => el.dataset.bid === id);
};
export function showNear(i) {
  const v = vis();
  if (!v.length)
    return;
  show(v.includes(i) ? i : v.find(x => x >= i) ?? v[v.length - 1]);
}
function markImg(i, f) {
  $$('figure.shot.cur').forEach(x => x.classList.remove('cur'));
  const a = $$('#b' + i + ' figure.shot');
  if (a.length > 1 && a[f])
    a[f].classList.add('cur');
}
const dcache = {};
function dur(src) {
  return new Promise(r => {
    if (dcache[src])
      return r(dcache[src]);
    const a = new Audio();
    a.preload = 'metadata';
    a.onloadedmetadata = () => r(dcache[src] = a.duration || 0);
    a.onerror = () => r(0);
    a.src = src;
  });
}
const lines = (b, lg) => b.items.filter(x => x.audio && x.audio[lg]);
/* the length of the lines of the block on show, in the language that would play */
async function preTime(i) {
  const lg = $('#showEN').checked ? 'en' : 'fa', b = S.BL[i];
  setTime(0, 0);
  if (!b)
    return;
  const ds = await Promise.all(lines(b, lg).map(x => dur(x.audio[lg])));
  const total = ds.reduce((a, c) => a + c, 0) || SILENT;
  if (S.cur === i && !S.playing)
    setTime(0, total / S.speed);
}
function wait(ms, t) {
  return new Promise(r => {
    let iv;
    const id = setTimeout(() => {
      clearInterval(iv);
      r();
    }, ms);
    iv = setInterval(() => {
      if (t !== S.token) {
        clearTimeout(id);
        clearInterval(iv);
        r();
      }
    }, 120);
  });
}
function playClip(src, t, cb) {
  stopLine();
  return new Promise(res => {
    let poll;
    const r = () => {
      clearInterval(poll);
      res();
    };
    audio.src = src;
    audio.playbackRate = S.speed;
    audio.ontimeupdate = () => {
      if (t === S.token)
        cb(audio.currentTime);
    };
    audio.onended = r;
    audio.onerror = r;
    poll = setInterval(() => {
      if (t !== S.token) {
        audio.pause();
        r();
      }
    }, 120);
    audio.play().catch(r);
  });
}
async function run(i, lgIn, fromJ) {
  const t = ++S.token;
  S.playing = true;
  playUI();
  const lg = lgIn || ($('#showEN').checked ? 'en' : 'fa');
  for (let n = i; n < S.BL.length && t === S.token; n++) {
    const b = S.BL[n];
    if ($('#b' + n).classList.contains('hide'))
      continue;
    show(n);
    const v = b.items.map((x, j) => [
      x,
      j
    ]).filter(([x, j]) => x.audio && x.audio[lg] && (n !== i || !fromJ || j >= fromJ));
    if (!v.length) {
      setTime(0, SILENT / S.speed);
      await wait(SILENT * 1000 / (S.speed || 1), t);
      continue;
    }
    const ds = await Promise.all(v.map(([x]) => dur(x.audio[lg])));
    const total = ds.reduce((a, b) => a + b, 0) || 1;
    let done = 0;
    for (let k = 0; k < v.length && t === S.token; k++) {
      const [it, j] = v[k];
      setActive($('#i' + n + '_' + j));
      S.START = {
        n,
        j,
        lg
      };
      await playClip(it.audio[lg], t, ct => {
        setTime((done + ct) / S.speed, total / S.speed);
        if (b.images.length > 1)
          markImg(n, Math.min(b.images.length - 1, Math.floor((done + ct) / total * b.images.length)));
      });
      done += ds[k];
      await wait(260, t);
    }
    await wait(380, t);
  }
  if (t === S.token) {
    S.playing = false;
    S.START = null;
    playUI();
  }
}
function stop() {
  stopLine();
  S.token++;
  audio.pause();
  S.playing = false;
  playUI();
}
export function go(i, start) {
  stop();
  S.START = null;
  show(i);
  if (start)
    run(i);
}
/* previous / next picture that the filter lets through */
function step(d) {
  const v = vis(), p = v.indexOf(S.cur), k = v[Math.max(0, Math.min(v.length - 1, p + d))];
  if (k != null && k !== S.cur)
    go(k, S.playing);
}
/* typed picture number («۱۱» or «11») → the block of that picture in the visible list; out of range → first / last; '' → null */
const toLatin = s => String(s).replace(/[۰-۹]/g, d => '۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d));
export function jumpIndex(raw, v) {
  const digits = toLatin(raw).replace(/\D/g, '');
  if (!digits || !v.length)
    return null;
  const k = Math.max(1, Math.min(v.length, parseInt(digits, 10)));
  return v[k - 1];
}
/* click the counter «۱۱ / ۱۱۶» → it becomes a box with the same look; Enter goes there, Esc or leaving the box puts the text back */
function editPos() {
  const pos = $('#pos');
  if (!pos || pos.dataset.editing || !vis().length)
    return;
  pos.dataset.editing = '1';
  const inp = document.createElement('input');
  inp.type = 'text';
  inp.inputMode = 'numeric';
  inp.id = 'posEdit';
  inp.setAttribute('aria-label', 'رفتن به شماره عکس');
  inp.value = pos.textContent.split('/')[0].trim();
  inp.style.width = pos.offsetWidth + 'px';
  pos.after(inp);
  pos.style.display = 'none';
  let closed = false;
  const close = () => {
    if (closed)
      return;
    closed = true;
    inp.remove();
    pos.style.display = '';
    delete pos.dataset.editing;
  };
  inp.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      e.preventDefault();
      close();
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const t = jumpIndex(inp.value, vis());
      close();
      if (t != null && t !== S.cur)
        go(t, S.playing);
    }
  });
  inp.addEventListener('blur', close);
  inp.focus();
  inp.select();
}
export function boot_player() {
  $('#pos').addEventListener('click', editPos);
  $('#pos').title = 'شماره را تایپ کنید و Enter بزنید';
  let tick = 0;
  softScroll = createSoftScroll({
    list: () => $('#list'),
    playing: () => S.playing,
    unlock: () => { SCROLLING = 0; },
    blocks: () => vis().map(i => ({ i, el: $('#b' + i) })),
    keyboard: () => !document.body.classList.contains('gal') && !drawerOpen(),
    settle: (target, top) => {
      if (!target) {
        onListScroll();
        return;
      }
      if (target.i !== S.cur) {
        stopLine();
        show(target.i, null, true);
      }
      if (Math.abs(target.top - top) >= 2) {
        SCROLLING = Date.now() + 700;
        $('#list').scrollTo({ top: target.top, behavior: reducedMotion() ? 'instant' : 'smooth' });
      }
    }
  });
  $('#list').addEventListener('scroll', () => {
    if (tick)
      return;
    tick = requestAnimationFrame(() => {
      tick = 0;
      onListScroll();
    });
  }, { passive: true });
  document.addEventListener('click', e => {
    const f = e.target.closest('[data-fwd]');
    if (f) {
      const a = f.dataset.fwd;
      if (a === 'play')
        $('#play').click();
      else {
        const act = a.replace(/^b/, '').toLowerCase();
        const target = document.querySelector(`.blk.on [data-pact="${ act }"]`) || document.getElementById(a);
        if (target)
          target.click();
      }
    }
  });
  $('#play').onclick = () => {
    stopLine();
    if (S.playing)
      stop();
    else if (S.START && S.BL[S.START.n])
      run(S.START.n, S.START.lg, S.START.j);
    else
      run(S.cur);
  };
  if ($('#jobPill'))
    $('#jobPill').onclick = () => openVoicesDialog('build');
  $('#prev').onclick = $('#navPrev').onclick = () => step(-1);
  $('#next').onclick = $('#navNext').onclick = () => step(1);
  $('#prog').oninput = e => {
    const k = vis()[+e.target.value];
    if (k != null)
      go(k, S.playing);
  };
  $('#lang').onclick = () => {
    $('#showEN').checked = !$('#showEN').checked;
    try {
      localStorage.setItem('showEN', $('#showEN').checked ? '1' : '0');
    } catch (e) {}
    S.START = null;
    reload(true);
  };
  try {
    const saved = parseFloat(localStorage.getItem('speed'));
    if (SPEEDS.includes(saved))
      S.speed = saved;
  } catch (e) {}
  audio.playbackRate = S.speed;
  speedUI();
  $('#foot').addEventListener('click', e => {
    const btn = e.target.closest('[data-spd]');
    if (!btn)
      return;
    const act = btn.dataset.spd;
    if (act === 'dec') {
      if (S.speed > 0.5)
        setSpeed(S.speed - 0.25);
    } else if (act === 'inc') {
      if (S.speed < 2)
        setSpeed(S.speed + 0.25);
    } else if (act === 'reset') {
      setSpeed(1);
    }
  });
  $('#tbar').onclick = e => {
    if (!S.playing || !isFinite(audio.duration) || audio.duration <= 0)
      return;
    const r = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    audio.currentTime = ratio * audio.duration;
  };
  /* the slider must not keep the keyboard: otherwise ← → ↑ ↓ move it instead of going to the next picture / version */
  $('#prog').addEventListener('pointerup', () => setTimeout(() => $('#prog').blur(), 0));
  $('#prog').addEventListener('keydown', e => {
    if (/^(Arrow|Page)|^(Home|End)$/.test(e.key)) {
      e.preventDefault();
      e.target.blur();
    }
  });
  $('#bUndo').onclick = () => undo(false);
  $('#bRedoEdit').onclick = () => redo(false);
  $('#fltChip').onclick = () => {
    S.filter = 'all';
    S.q = '';
    S.qf = '';
    if ($('#q'))
      $('#q').value = '';
    if ($('#gq'))
      $('#gq').value = '';
    filt(true);
    drawerRefresh();
  };
  /* Ctrl+Z = undo the last structural change (code KeyZ, so it also works on the Persian keyboard); inside a text box it stays the browser's own text undo */
  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || !(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.code !== 'KeyZ')
      return;
    const t = e.target;
    if ([
        'SELECT',
        'TEXTAREA',
        'INPUT'
      ].includes(t.tagName) || t.isContentEditable || document.querySelector('dialog[open]'))
      return;
    e.preventDefault();
    undo(false);
  });
  /* Ctrl+Shift+Z or Ctrl+Y = redo, with the same guards */
  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || !(e.ctrlKey || e.metaKey) || e.altKey || !(e.code === 'KeyZ' && e.shiftKey || e.code === 'KeyY' && !e.shiftKey))
      return;
    const t = e.target;
    if ([
        'SELECT',
        'TEXTAREA',
        'INPUT'
      ].includes(t.tagName) || t.isContentEditable || document.querySelector('dialog[open]'))
      return;
    e.preventDefault();
    redo(false);
  });
  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey)
      return;
    const tag = e.target.tagName;
    if ([
        'SELECT',
        'TEXTAREA',
        'INPUT'
      ].includes(tag) && e.target.id !== 'prog' || e.target.isContentEditable)
      return;
    if (document.querySelector('dialog[open]') || document.body.classList.contains('gal') || drawerOpen() || document.querySelector('.pop.menu:not([hidden])'))
      return;
    if (e.code === 'Space' && tag !== 'BUTTON') {
      e.preventDefault();
      $('#play').click();
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault();
      step(e.key === 'ArrowLeft' ? -1 : 1);
    } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault();
      stepVersion(e.key === 'ArrowUp' ? -1 : 1);
    }
  });
  const bp = $('#bookPill');
  if (bp) {
    bp.addEventListener('click', () => {
      const next = S.book === 'refs' ? 'story' : 'refs';
      const isGal = document.body.classList.contains('gal');
      location.hash = next === 'refs' ? (isGal ? 'refs/gallery' : 'refs') : (isGal ? 'gallery' : '');
    });
  }
  /* a link like review.html#IMG045 (or a change of the address) shows that picture */
  window.addEventListener('hashchange', async () => {
    const raw = decodeURIComponent(location.hash.slice(1));
    const isRefs = raw.startsWith('refs/') || raw === 'refs';
    const newBook = isRefs ? 'refs' : 'story';
    if (newBook !== S.book) {
      S.book = newBook;
      const p = $('#bookPill');
      if (p) {
        p.classList.toggle('refs', isRefs);
        p.setAttribute('aria-pressed', isRefs ? 'true' : 'false');
      }
      await reload();
      startMode(location.hash);
      const at = blockByBid(raw);
      show(at >= 0 ? at : 0);
      return;
    }
    const at = blockByBid(raw);
    if (at >= 0 && at !== S.cur)
      go(at, S.playing);
  });
  (async () => {
    const raw0 = decodeURIComponent(location.hash.slice(1));
    if (raw0.startsWith('refs/') || raw0 === 'refs')
      S.book = 'refs';
    const p = $('#bookPill');
    if (p) {
      p.classList.toggle('refs', S.book === 'refs');
      p.setAttribute('aria-pressed', S.book === 'refs' ? 'true' : 'false');
    }
    try {
      const r = await fetch(`/api/project?book=${ S.book || 'story' }`);
      if (!r.ok)
        throw 0;
      S.P = await r.json();
      document.title = (S.P.name || '') + ' · بازبینی';
      setInterval(() => fetch('/api/ping').catch(() => {
      }), 5000);
      fetch('/api/ping').catch(() => {
      });
    } catch (e) {
      $('#list').innerHTML = '<div class="msg">این صفحه باید از سرور باز بشه. فایل <b>click-for-review.bat</b> کنار همین فایل رو دابل‌کلیک کن.</div>';
      return;
    }
    render();
    const at = blockByBid(decodeURIComponent(location.hash.slice(1)));
    startMode(location.hash);
    show(at >= 0 ? at : 0);
    if (S.P.tts && S.P.tts.job.state === 'running')
      pollJob();
  })();
}
