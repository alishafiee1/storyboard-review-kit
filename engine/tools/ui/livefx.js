import { api, esc, fa, fail } from './core.js';
import { S } from './state.js';
import { createLiveEffect } from './livefxdraw.js';
/* Card 057: transitions and effects of each picture, chosen from its menu and previewed live on the picture. */
const RENDER = new Set(['heat_haze', 'color_grade']);
const APPROX = new Set(['wipe', 'bubbles_up', 'dust', 'fire_sparks', 'fog', 'glow_pulse', 'leaves_fall', 'papers_fly', 'shimmer', 'smoke', 'wind_streaks', 'callout', 'checklist', 'numbered', 'title', 'blur_focus', 'film_grain']);
const EXACT = new Set(['kenburns', 'rotate_drift', 'shake', 'dissolve', 'dip_to_white', 'drawer', 'book_turn', 'photo_drop', 'vignette']);
export function previewKind(id) {
  if (RENDER.has(id) || !(APPROX.has(id) || EXACT.has(id))) return 'render';
  return APPROX.has(id) ? 'approx' : 'live';
}
const CSS = [
'.live-tags { display:flex; flex-wrap:wrap; gap:5px; align-items:center; margin-top:5px; }',
'.live-tags:empty { display:none; }',
'.live-tags button, .live-badge { font:inherit; font-size:12px; border:1px solid var(--line); border-radius:16px; padding:2px 10px; background:var(--paper-bright); color:var(--ink); }',
'.live-tags button { cursor:pointer; }',
'.live-tags button.tr { background:#dde3d6; border-color:#a9b79e; }',
'.live-render { background:#f3e4dc !important; border-color:#d7b3a4 !important; }',
'.live-play { position:absolute; right:12px; bottom:12px; z-index:8; background:#b5523a; color:#fff; border:1px solid #b5523a; border-radius:8px; padding:8px 14px; font:inherit; font-size:13px; cursor:pointer; }',
'.live-status { position:absolute; top:12px; right:12px; z-index:9; display:flex; flex-wrap:wrap; gap:5px; max-width:calc(100% - 70px); }',
'.live-overlay { position:absolute; inset:0; z-index:6; overflow:hidden; pointer-events:none; background:var(--paper-shade); perspective:1000px; }',
'.live-overlay > img, .live-overlay > video, .live-overlay > iframe, .live-overlay > canvas, .live-fill { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; border:0; }',
'.live-render-btn { position:absolute; left:12px; bottom:58px; z-index:9; background:var(--paper-bright); color:var(--ink); border:1px solid var(--ink); border-radius:6px; padding:5px 10px; font:inherit; font-size:12px; cursor:pointer; }',
'.live-overlay video { pointer-events:auto; background:#000; z-index:4; }',
'dialog.livedlg { width:min(520px,94vw); }',
'dialog.livedlg fieldset { border:1px solid var(--line); margin:12px 0; padding:12px; }',
'dialog.livedlg select { width:100%; padding:8px; margin:6px 0; }',
'dialog.livedlg .live-line { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:7px 0; border-bottom:1px solid var(--line); }',
'dialog.livedlg footer { display:flex; flex-wrap:wrap; gap:8px; margin-top:14px; }',
'dialog.livedlg input[type=number] { width:90px; }',
'dialog.livedlg.live-hidden { opacity:0; pointer-events:none; }'
].join('');
let DATA = {}, CAT = null, SEQ = 0, ACTIVE = null, DLG = null;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const smooth = p => p * p * (3 - 2 * p);
const clone = v => JSON.parse(JSON.stringify(v));
const model = id => S.BL.flatMap(b => b.images).find(m => m.id === id);
const figure = id => [...document.querySelectorAll('#list figure.shot')].find(f => f.dataset.id === id);
const entry = id => CAT?.effects.find(e => e.id === id);
const title = id => entry(id)?.title_fa || id;
const params = id => Object.fromEntries(Object.entries(entry(id)?.params || {}).map(([k, p]) => [k, p.default]));
const filled = e => ({ ...params(e.effect), ...(e.params || {}) });
const needsRender = (tr, effects) => [tr?.effect, ...effects.map(e => e.effect)].filter(id => id && previewKind(id) === 'render');
function style() {
  if (document.getElementById('livefx-style')) return;
  const s = document.createElement('style');
  s.id = 'livefx-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}
function node(tag, cls = '', text = '') {
  const n = document.createElement(tag);
  n.className = cls;
  if (text) n.textContent = text;
  return n;
}
function badge(id) {
  const k = previewKind(id);
  return node('span', 'live-badge' + (k === 'render' ? ' live-render' : ''), k === 'render' ? title(id) + ': نیاز به رندر' : k === 'approx' ? 'پیش‌نمایش زنده (تقریبی)' : 'پیش‌نمایش زنده');
}

export async function refreshLive() {
  const seq = ++SEQ;
  if (!S.P || S.book === 'refs') return;
  try {
    const [d, c] = await Promise.all([api('/api/fx/live', {}), CAT ? Promise.resolve(CAT) : api('/api/fx/catalog', {})]);
    if (seq !== SEQ || S.book === 'refs') return;
    DATA = d.shots || {};
    CAT = c;
    style();
    if (ACTIVE && (!ACTIVE.f.isConnected)) stop();
    document.querySelectorAll('#list figure.shot').forEach(paint);
  } catch (e) {
    console.warn('live preview:', e);
  }
}
function paint(f) {
  const id = f.dataset.id, d = DATA[id], m = model(id);
  const scene = f.closest('section[data-scene]')?.dataset.scene;
  if (!d || !m || !m.src || scene === 'scene-00' || S.book === 'refs') return;
  const frame = f.querySelector('.frame'), sc = d.scene || {};
  let tags = f.querySelector('.live-tags');
  if (!tags) {
    tags = node('div', 'live-tags');
    const acts = f.querySelector(':scope > .pacts');
    if (acts) acts.insertAdjacentElement('afterend', tags);
    else f.appendChild(tags);
  }
  const addTag = (text, cls = '') => {
    const b = node('button', cls, text);
    b.type = 'button';
    b.title = 'تغییر ترنزیشن و افکت این تصویر';
    b.onclick = () => openLiveFx(model(id));
    tags.appendChild(b);
  };
  tags.replaceChildren();
  if (d.transition) addTag('ترنزیشن: ' + title(d.transition.effect), 'tr');
  (sc.effects || []).forEach(e => addTag('افکت: ' + title(e.effect) + (previewKind(e.effect) === 'render' ? ' — نیاز به رندر' : ''), previewKind(e.effect) === 'render' ? 'live-render' : ''));
  if (d.problem) addTag('افکت‌ها خوانده نشدند', 'live-render');
  const has = !!(d.transition || (sc.effects || []).length);
  let play = frame.querySelector('.live-play');
  if (has && !play) {
    play = node('button', 'live-play', '▶ پخش روی همین تصویر');
    play.type = 'button';
    play.dataset.live = 'play';
    play.onclick = ev => {
      ev.stopPropagation();
      if (ACTIVE && ACTIVE.f === f) stop();
      else {
        const cur = DATA[id];
        if (cur) start(f, cur, cur.transition, cur.scene.effects || [], 'all');
      }
    };
    frame.appendChild(play);
  }
  if (!has && play && !(ACTIVE && ACTIVE.f === f)) play.remove();
  if (!ACTIVE || ACTIVE.f !== f) paintStatus(f, d.transition, sc.effects || []);
}
function paintStatus(f, tr, effects) {
  const frame = f.querySelector('.frame');
  frame.querySelectorAll('.live-status, .live-render-btn').forEach(n => n.remove());
  const need = [...new Set(needsRender(tr, effects))];
  if (!need.length) return;
  const st = node('div', 'live-status');
  need.forEach(id => st.appendChild(badge(id)));
  frame.appendChild(st);
  const b = node('button', 'live-render-btn', 'بررسی دقیق با رندر ۵۴۰');
  b.type = 'button';
  b.dataset.live = 'render';
  b.onclick = ev => { ev.stopPropagation(); renderExact(f); };
  frame.appendChild(b);
}

function stop() {
  if (!ACTIVE) return;
  const a = ACTIVE;
  ACTIVE = null;
  a.done = true;
  cancelAnimationFrame(a.raf);
  clearTimeout(a.timer);
  a.overlay.querySelectorAll('video').forEach(v => { try { v.pause(); v.removeAttribute('src'); v.load(); } catch (e) {} });
  a.overlay.remove();
  a.f.querySelector('.live-status.playing')?.remove();
  const b = a.f.querySelector('.live-play');
  if (b) b.textContent = '▶ پخش روی همین تصویر';
  if (a.f.isConnected) paint(a.f);
  if (a.after) a.after();
}
function begin(f, after) {
  stop();
  const frame = f.querySelector('.frame'), overlay = node('div', 'live-overlay');
  overlay.dataset.live = 'overlay';
  frame.appendChild(overlay);
  ACTIVE = { f, overlay, id: f.dataset.id, done: false, after };
  let b = frame.querySelector('.live-play');
  if (!b) {
    b = node('button', 'live-play');
    b.type = 'button';
    b.dataset.live = 'play';
    b.onclick = ev => { ev.stopPropagation(); stop(); };
    frame.appendChild(b);
  }
  b.textContent = '■ توقف';
  return ACTIVE;
}
function image(src, parent) {
  const im = node('img');
  im.alt = '';
  im.draggable = false;
  if (src) im.src = src;
  parent.appendChild(im);
  return im;
}
function rand(seed, i) {
  const x = Math.sin((i + 1) * 127.1 + (Number(seed) || 7) * 311.7) * 43758.5453;
  return x - Math.floor(x);
}
function coverCanvas(src, w, h) {
  return new Promise((ok, bad) => {
    const im = new Image();
    im.onload = () => {
      const c = document.createElement('canvas');
      c.width = w; c.height = h;
      const k = Math.max(w / im.naturalWidth, h / im.naturalHeight), sw = w / k, sh = h / k;
      c.getContext('2d').drawImage(im, (im.naturalWidth - sw) / 2, (im.naturalHeight - sh) / 2, sw, sh, 0, 0, w, h);
      ok(c.toDataURL('image/jpeg', .92));
    };
    im.onerror = () => bad(new Error('تصویر بار نشد'));
    im.src = src;
  });
}
async function book(a, prev, cur, p) {
  const iframe = node('iframe');
  iframe.tabIndex = -1;
  iframe.setAttribute('aria-hidden', 'true');
  iframe.style.zIndex = '3';
  iframe.style.visibility = 'hidden';
  const loaded = new Promise((ok, bad) => {
    iframe.onload = ok;
    iframe.onerror = () => bad(new Error('book page'));
    setTimeout(() => bad(new Error('book page timeout')), 5000);
  });
  iframe.src = '/api/fx/book/page.html';
  a.overlay.appendChild(iframe);
  await loaded;
  if (a.done) return null;
  const w = iframe.contentWindow;
  w.BT.init(480, 270);
  w.document.querySelector('canvas').style.cssText = 'width:100%;height:100%;';
  w.document.documentElement.style.cssText = w.document.body.style.cssText = 'width:100%;height:100%;margin:0;';
  const [x, y] = await Promise.all([coverCanvas(prev, 480, 270), coverCanvas(cur, 480, 270)]);
  if (a.done) return null;
  const draw = await w.BT.live(x, y, { dir: p.dir === 'ltr' ? -1 : 1, bend: p.bend ?? .5, shadow: p.shadow ?? .5 });
  return { iframe, draw };
}


async function start(f, d, tr, effects, mode = 'all', after = null) {
  const m = model(f.dataset.id);
  if (!m || !m.src) return;
  const a = begin(f, after);
  try {
    const prev = d.prev && model(d.prev);
    const cur = f.querySelector('.frame > img')?.src || m.src;
    const prevSrc = d.prev ? figure(d.prev)?.querySelector('.frame > img')?.src || prev?.src || '' : '';
    const transition = mode === 'effect' ? null : tr;
    const list = mode === 'transition' ? [] : effects;
    const need = [...new Set(needsRender(transition, list))];
    const liveEffects = list.filter(e => previewKind(e.effect) !== 'render');
    const liveTr = transition && previewKind(transition.effect) !== 'render' ? transition : null;
    const shown = node('div', 'live-status playing');
    const approx = [liveTr?.effect, ...liveEffects.map(e => e.effect)].some(id => id && previewKind(id) === 'approx');
    if (liveTr || liveEffects.length) shown.appendChild(node('span', 'live-badge', approx ? 'پیش‌نمایش زنده (تقریبی)' : 'پیش‌نمایش زنده'));
    need.forEach(id => shown.appendChild(badge(id)));
    f.querySelector('.live-status')?.remove();
    f.querySelector('.frame').appendChild(shown);
    if (!liveTr && !liveEffects.length) {
      stop();
      return;
    }
    const base = image(cur, a.overlay);
    let old = null, white = null, bt = null, bookFallback = false;
    if (liveTr && prevSrc) {
      old = image(prevSrc, a.overlay);
      old.style.zIndex = '1';
      if (liveTr.effect === 'dip_to_white') {
        white = node('div', 'live-fill'); white.style.background = '#fff'; white.style.zIndex = '3'; a.overlay.appendChild(white);
      }
      if (liveTr.effect === 'book_turn') {
        try { bt = await book(a, prevSrc, cur, filled(liveTr)); }
        catch (e) {
          a.overlay.querySelectorAll('iframe').forEach(n => n.remove());
          bookFallback = true;
          shown.replaceChildren(node('span', 'live-badge', 'ورق خوردن کتاب: پیش‌نمایش زنده (تقریبی)'), ...need.map(badge));
        }
        if (a.done) return;
      }
    }
    const made = liveEffects.map(e => createLiveEffect(a, e, filled, previewKind)).filter(Boolean);
    made.forEach(x => x.els.forEach(n => { n.style.zIndex = '4'; }));
    old?.style.setProperty('z-index', '2');
    const dur = Math.max(.5, Number(d.dur) || 4), speed = Number(d.scene?.speed) || 1;
    const td = liveTr && prevSrc ? Number(liveTr.dur) || .8 : 0;
    const total = mode === 'transition' ? Math.max(td + .3, .5) : dur;
    const t0 = performance.now();
    const tick = now => {
      if (a.done) return;
      if (!f.isConnected) { stop(); return; }
      const t = Math.max(0, (now - t0) / 1000 * speed);
      if (t >= total) { stop(); return; }
      let scale = 1, x = 0, y = 0, rot = 0;
      for (const ef of made) {
        const e = ef.e, p = ef.p, st = Number(e.start) || 0, en = e.end == null ? dur : Number(e.end);
        const on = t >= st && t <= en;
        ef.els.forEach(n => { n.style.visibility = on ? 'visible' : 'hidden'; });
        if (!on) continue;
        const u = t - st, q = clamp(u / Math.max(.001, en - st));
        if (ef.id === 'kenburns') {
          let k = q;
          if (p.ease && p.ease !== 'linear') k = smooth(q);
          scale *= p.zoom_from + (p.zoom_to - p.zoom_from) * k;
          x -= (p.pan_x || 0) * k * 100; y -= (p.pan_y || 0) * k * 100;
        } else if (ef.id === 'rotate_drift') {
          rot += p.angle * Math.sin(2 * Math.PI * u / p.period);
          scale *= 1 + p.angle * .03;
        } else if (ef.id === 'shake') {
          const v = u - p.delay;
          if (v >= 0 && v <= .6) {
            const env = Math.exp(-p.decay * v), w = 2 * Math.PI * p.frequency * v, ph = ((p.seed * 37) % 100) / 100 * 2 * Math.PI;
            rot += p.amount * env * Math.sin(w + ph);
            x += p.position * env * Math.sin(w + ph + 1.7) * 100;
            y += p.position * env * Math.sin(w * 1.3 + ph + 3.1) * 100;
          }
        }
        if (ef.draw) ef.draw(t, u, q);
      }
      base.style.transform = 'translate(' + x + '%,' + y + '%) rotate(' + rot + 'deg) scale(' + scale + ')';
      if (old) {
        const q = td ? clamp(t / td) : 1, id = liveTr.effect, p = filled(liveTr);
        old.style.display = q >= 1 ? 'none' : 'block';
        if (id === 'dissolve') {
          old.style.opacity = 1 - q;
        } else if (id === 'dip_to_white') {
          const h = p.hold || 0, lo = .5 - h / 2, hi = .5 + h / 2;
          old.style.display = q < .5 ? 'block' : 'none';
          white.style.opacity = q < lo ? q / lo : q > hi ? (1 - q) / (1 - hi) : 1;
          if (q >= 1) white.style.display = 'none';
        } else if (id === 'drawer') {
          const u = smooth(q);
          base.style.clipPath = 'inset(0 0 0 ' + (1 - u) * 100 + '%)';
          old.style.filter = 'brightness(' + (1 - .35 * u) + ')';
          old.style.transform = 'translateX(' + (-18 * u) + '%)';
          /* Reveal the incoming picture sliding from the right. */
          base.style.transform = 'translateX(' + (1 - u) * 100 + '%)';
          base.style.clipPath = 'none';
        } else if (id === 'wipe') {
          const edge = q * 110 - 5, rough = (p.roughness || 0) * 100;
          const pts = ['0% 0%'];
          for (let i = 0; i <= 12; i++) pts.push((edge + (rand(7, i) - .5) * rough * 2) + '% ' + (i / 12 * 100) + '%');
          pts.push('0% 100%');
          base.style.clipPath = q >= 1 ? 'none' : 'polygon(' + pts.join(',') + ')';
        } else if (id === 'book_turn') {
          if (bt) {
            bt.iframe.style.visibility = q < 1 ? 'visible' : 'hidden';
            if (q < 1) bt.draw(q);
          } else if (bookFallback) {
            const rtl = p.dir !== 'ltr';
            old.style.transformOrigin = rtl ? 'right center' : 'left center';
            old.style.transform = 'rotateY(' + (rtl ? -1 : 1) * smooth(q) * 120 + 'deg)';
          }
        }
        if (q >= 1) base.style.clipPath = 'none';
      }
      a.overlay.dataset.time = t.toFixed(2);
      a.raf = requestAnimationFrame(tick);
    };
    a.raf = requestAnimationFrame(tick);
  } catch (e) {
    if (ACTIVE === a) stop();
    fail(e);
  }
}

async function renderExact(f) {
  const id = f.dataset.id;
  const a = begin(f);
  const note = node('div', 'live-badge', 'در حال ساخت رندر ۵۴۰…');
  note.style.cssText = 'position:absolute;bottom:12px;left:12px;z-index:5';
  a.overlay.appendChild(note);
  a.overlay.style.background = 'transparent';
  try {
    for (let i = 0; i < 1200; i++) {
      if (a.done) return;
      const s = await api('/api/shot/play', { shot: id });
      if (a.done) return;
      if (s.state === 'running') {
        await new Promise(r => setTimeout(r, 500));
        continue;
      }
      if (s.state === 'failed') throw new Error(s.error || 'ساخت ناموفق بود');
      if (!s.url) throw new Error('رندر آماده نشد');
      note.remove();
      a.overlay.style.background = '#000';
      const v = node('video');
      v.src = s.url; v.controls = true; v.playsInline = true; v.autoplay = true;
      a.overlay.appendChild(v);
      v.onended = () => { if (ACTIVE === a) stop(); };
      v.play().catch(() => {});
      return;
    }
    throw new Error('ساخت رندر بیش از حد طول کشید');
  } catch (e) {
    if (ACTIVE === a) stop();
    fail(e);
  }
}

export async function openLiveFx(m) {
  if (!m || DLG) return;
  const id = m.id;
  try {
    DLG = true;
    await refreshLive();
    const d = DATA[id], f = figure(id);
    if (!d || !f) throw new Error('اطلاعات افکت این تصویر پیدا نشد');
    if (d.problem) throw new Error(d.problem);
    let tr = d.transition ? clone(d.transition) : null, trChanged = false;
    let effects = clone(d.scene.effects || []), fxChanged = false;
    const el = node('dialog', 'dlg livedlg');
    DLG = el;
    el.setAttribute('aria-label', 'ترنزیشن و افکت این تصویر');
    document.body.appendChild(el);
    const remove = () => { el.remove(); DLG = null; };
    el.addEventListener('close', () => { if (!el.open && !el.dataset.preview) remove(); });
    const validDur = () => {
      if (tr && (!(Number(tr.dur) >= .1) || !(Number(tr.dur) <= 3))) throw new Error('مدت ترنزیشن باید بین ۰٫۱ و ۳ ثانیه باشد');
    };
    const save = async () => {
      validDur();
      if (!trChanged && !fxChanged) return;
      const fresh = await api('/api/fx/get', { shot: id });
      if (fresh.problem) throw new Error(fresh.problem);
      const scene = clone(fresh.scene);
      if (trChanged) scene.transition_in = tr ? clone(tr) : 'none';
      if (fxChanged) {
        /* Keep edits to parameters made elsewhere; add or remove only the chosen effects. */
        scene.effects = scene.effects.filter(e => effects.some(x => x.id === e.id && x.effect === e.effect));
        effects.forEach(e => {
          if (!before.has(e.id)) {
            const n = clone(e);
            let k = 1;
            while (scene.effects.some(x => x.id === n.id)) n.id = 'e' + (++k);
            scene.effects.push(n);
          }
        });
      }
      await api('/api/fx/save', { shot: id, scene });
      await refreshLive();
    };
    const before = new Set((d.scene.effects || []).map(e => e.id));
    const preview = mode => {
      try {
        validDur();
        el.dataset.preview = '1';
        el.close();
        const restore = () => {
          delete el.dataset.preview;
          if (el.isConnected && !el.open) el.showModal();
        };
        start(f, d, tr, effects, mode, restore);
      } catch (e) { message(e.message || String(e)); }
    };
    const message = t => { const n = el.querySelector('[data-live-msg]'); if (n) n.textContent = t; };
    const badgeHtml = eid => {
      const k = previewKind(eid);
      return '<span class="live-badge' + (k === 'render' ? ' live-render' : '') + '">' + (k === 'render' ? 'نیاز به رندر (۵۴۰)' : k === 'approx' ? 'پیش‌نمایش زنده (تقریبی)' : 'پیش‌نمایش زنده') + '</span>';
    };
    const draw = () => {
      const transitions = CAT.effects.filter(e => e.category === 'transition');
      const available = CAT.effects.filter(e => e.category !== 'transition' && !effects.some(x => x.effect === e.id));
      el.innerHTML = '<h3>ترنزیشن و افکت این تصویر</h3><p class="muted">' + (m.title ? esc(m.title) + ' · ' : '') + '<bdi dir="ltr">' + esc(id) + '</bdi></p>' +
        '<fieldset><legend>ترنزیشن شروع تصویر</legend><select data-live-tr aria-label="ترنزیشن شروع تصویر"><option value="">بدون ترنزیشن</option>' +
        transitions.map(e => '<option value="' + esc(e.id) + '"' + (tr?.effect === e.id ? ' selected' : '') + '>' + esc(e.title_fa) + '</option>').join('') + '</select>' +
        (tr ? '<div class="live-line"><label>مدت (ثانیه) <input type="number" dir="ltr" data-live-dur min="0.1" max="3" step="0.1" value="' + esc(tr.dur) + '"></label><button type="button" class="quiet" data-live-preview="transition">پیش‌نمایش زنده</button></div>' : '') +
        (!d.prev ? '<p class="muted">این تصویر، تصویر قبلی ندارد.</p>' : '') + '</fieldset>' +
        '<fieldset><legend>افکت روی تصویر</legend>' +
        (effects.length ? effects.map((e, i) => '<div class="live-line"><span>' + esc(title(e.effect)) + '</span><span>' + badgeHtml(e.effect) + ' <button type="button" class="quiet" data-live-remove="' + i + '">حذف</button></span></div>').join('') : '<p class="muted">هنوز افکتی برای این تصویر انتخاب نشده است.</p>') +
        '<select data-live-add aria-label="افزودن افکت"><option value="">+ افزودن افکت</option>' +
        available.map(e => '<option value="' + esc(e.id) + '">' + esc(e.title_fa) + (previewKind(e.id) === 'render' ? ' — نیاز به رندر' : '') + '</option>').join('') + '</select></fieldset>' +
        '<p class="muted">پیش‌نمایش زنده همان لحظه روی تصویر پخش می‌شود. برای افکت‌هایی که نیاز به رندر دارند و بررسی دقیق، بعد از ذخیره رندر ۵۴۰ بسازید.</p>' +
        '<p class="muted" data-live-msg aria-live="polite"></p>' +
        '<footer><button type="button" class="stamp" data-live-save>ذخیره برای این تصویر</button><button type="button" class="outline" data-live-preview="all">پیش‌نمایش همه</button>' +
        (needsRender(tr, effects).length ? '<button type="button" class="outline" data-live-render>ذخیره و رندر ۵۴۰</button>' : '') +
        '<button type="button" class="outline" data-live-close>بستن</button></footer>';
      el.querySelector('[data-live-tr]').onchange = ev => {
        trChanged = true;
        tr = ev.target.value ? { effect: ev.target.value, dur: tr?.dur || .8 } : null;
        draw();
      };
      const dur = el.querySelector('[data-live-dur]');
      if (dur) dur.oninput = () => { tr.dur = dur.value === '' ? '' : Number(dur.value); trChanged = true; };
      el.querySelector('[data-live-add]').onchange = ev => {
        const e = entry(ev.target.value);
        if (!e) return;
        let k = 1;
        while (effects.some(x => x.id === 'e' + k) || before.has('e' + k)) k++;
        effects.push({ id: 'e' + k, effect: e.id, type: e.type, params: {}, start: 0, end: null });
        fxChanged = true;
        draw();
      };
      el.querySelectorAll('[data-live-remove]').forEach(b => {
        b.onclick = () => { effects.splice(+b.dataset.liveRemove, 1); fxChanged = true; draw(); };
      });
      el.querySelectorAll('[data-live-preview]').forEach(b => { b.onclick = () => preview(b.dataset.livePreview); });
      const doSave = async render => {
        const buttons = [...el.querySelectorAll('footer button')];
        buttons.forEach(b => { b.disabled = true; });
        try {
          await save();
          el.close();
          if (render) renderExact(figure(id) || f);
        } catch (e) {
          message(e.message || String(e));
          buttons.forEach(b => { b.disabled = false; });
        }
      };
      el.querySelector('[data-live-save]').onclick = () => doSave(false);
      const rb = el.querySelector('[data-live-render]');
      if (rb) rb.onclick = () => doSave(true);
      el.querySelector('[data-live-close]').onclick = () => el.close();
    };
    draw();
    el.showModal();
  } catch (e) {
    if (DLG === true || DLG instanceof HTMLElement) {
      if (DLG instanceof HTMLElement) DLG.remove();
      DLG = null;
    }
    fail(e);
  }
}

let hooked = false;
export function bootLive() {
  if (hooked) return;
  hooked = true;
  document.addEventListener('kit:fx-saved', () => refreshLive());
  document.addEventListener('click', ev => {
    const nav = ev.target.closest('#navPrev,#navNext');
    if (nav && ACTIVE) stop();
  });
}
