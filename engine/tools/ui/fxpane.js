import { $, api, esc } from './core.js';
import { curImg } from './player.js';
import { mountForm, endPick } from './fxparams.js';
/* Effects panel of the drawer (card 034): choose effects (fxparams.js), compile the picture on show and play the result.
   The still picture stays where it is; Play is added beside it. Play is hidden until the shot has a compiled output or a video in videos/clips. */
const SRC = d => (d.output && d.output.url) || (d.video ? '/' + d.video.split('/').map(encodeURIComponent).join('/') : '');
export function playVisible(d) {
  return !!(d && (d.output || d.video));
}
const LIBS = [
  ['ffmpeg', 'ffmpeg نصب نیست؛ بدون آن پیش‌نمایش ساخته نمی‌شود (winget install ffmpeg)'],
  ['pillow_numpy', 'Pillow و numpy نصب نیستند؛ بدون آن‌ها افکت‌ها اعمال نمی‌شوند (pip install pillow numpy)']
];
export async function buildFx() {
  endPick();
  const P = $('#pFx'), c = curImg();
  if (!c) {
    P.innerHTML = '<p class="muted">این بخش از متن به تصویری وصل نیست.</p>';
    return;
  }
  const shot = c.m.id;
  P.innerHTML = `<p class="muted"><bdi dir="ltr">${ esc(shot) }</bdi></p>
<p class="muted" data-testid="fx-stale" hidden>متن درخواست بعد از انتخاب افکت‌ها عوض شده؛ افکت‌ها را دوباره ببین</p>
<div data-testid="fx-notes"></div><div data-testid="fx-form"></div>
<label class="fld">نمای قبل و بعد (handles)<input type="number" min="0" max="5" value="2" data-testid="fx-handles"></label>
<div class="row"><button type="button" class="quiet" data-testid="fx-compile" data-help="fxcompile" style="min-height:40px">ساخت پیش‌نمایش این نما</button>
<button type="button" class="quiet" data-testid="fx-play" title="پخش پیش‌نمایش یا ویدیوی این نما" style="min-height:40px" hidden>پخش</button>
<button type="button" class="quiet" data-testid="fx-play-audio" data-help="fxplayaudio" style="min-height:40px">پخش با صدا</button>
<button type="button" class="quiet" data-testid="fx-apply-scene" data-help="fxapplyscene" style="min-height:40px">اعمال سبک روی همهٔ نماهای این صحنه</button>
<button type="button" class="quiet" data-testid="fx-pick-style" data-help="fxpickstyle" style="min-height:40px">انتخاب سبک ادیت</button></div>
<div data-testid="sound-box"></div>
<p class="muted" data-testid="fx-style-cur"></p>
<p class="muted" data-testid="fx-msg" aria-live="polite"></p>
<video data-testid="fx-player" controls playsinline hidden style="max-width:100%"></video>`;
  const q = s => P.querySelector(`[data-testid="${ s }"]`), msg = t => q('fx-msg').textContent = t;
  let d = null;
  const sync = (say = true) => {
    q('fx-play').hidden = !playVisible(d);
    q('fx-stale').hidden = !(d && d.stale);
    if (!say)
      return;
    if (d && d.output)
      msg('پیش‌نمایش آماده است' + (d.output.cached ? ' (از حافظه)' : ''));
    else if (d)
      msg('هنوز پیش‌نمایشی ساخته نشده');
  };
  try {
    const [g, cat] = await Promise.all([api('/api/fx/get', { shot }), api('/api/fx/catalog', {})]);
    d = g;
    const es = (cat.styles || []).find(s => s.id === cat.edit_style);
    q('fx-style-cur').textContent = es ? 'سبک ادیت پروژه: ' + es.title_fa : '';
    const notes = LIBS.filter(([k]) => !d.libs[k]).map(([, t]) => `<p class="muted" data-testid="fx-lib">${ t }</p>`);
    if (!d.libs.opencv)
      notes.push('<p class="muted">OpenCV نصب نیست؛ فقط یک یادداشت است و ساخت پیش‌نمایش بدون آن هم کار می‌کند.</p>');
    if (d.legacy)
      notes.push('<p class="muted">این نما افکت قدیمی (fx-layers.json) دارد و فقط خواندنی نشان داده می‌شود. <button type="button" class="quiet" data-testid="fx-convert" style="min-height:40px">تبدیل به scene.json</button></p>');
    if (d.problem)
      notes.push(`<p class="muted">${ esc(d.problem) }</p>`);
    q('fx-notes').innerHTML = notes.join('');
    mountForm(q('fx-form'), shot, d, cat, msg, () => api('/api/fx/get', { shot }).then(g2 => { d = g2; sync(false); }));
    const cv = q('fx-convert');
    if (cv)
      cv.onclick = async () => {
        try {
          await api('/api/fx/convert', { shot });
          buildFx();
        } catch (e) {
          msg(String(e.message || e));
        }
      };
  } catch (e) {
    msg(String(e.message || e));
  }
  sync();
  import('./soundpane.js').then(m => m.mountSound(q('sound-box'), shot));
  q('fx-apply-scene').onclick = async () => {
    try {
      const r = await api('/api/fx/apply_scene', { shot });
      msg(`${ r.filled.length } نما پر شد، ${ r.skipped.length } نما از قبل داشت و دست نخورد`);
      if (r.filled.includes(shot))
        buildFx();
    } catch (e) {
      msg(String(e.message || e));
    }
  };
  q('fx-pick-style').onclick = () => import('./toolsdlg.js').then(m => m.openToolsDialog('style'));
  q('fx-play').onclick = () => {
    const v = q('fx-player'), s = SRC(d);
    if (!s)
      return;
    v.src = s;
    v.hidden = false;
    v.play().catch(() => {});
  };
  q('fx-play-audio').onclick = async () => {
    msg('در حال ساخت نمای صدادار…');
    try {
      for (let i = 0; i < 1200; i++) {
        const s = await api('/api/shot/play', { shot });
        if (s.state === 'running') {
          await new Promise(r => setTimeout(r, 500));
          continue;
        }
        if (s.state === 'failed')
          return msg(s.error || 'ساخت ناموفق بود');
        const v = q('fx-player');
        v.src = s.url;
        v.hidden = false;
        msg('');
        return v.play().catch(() => {});
      }
    } catch (e) {
      msg(String(e.message || e));
    }
  };
  q('fx-compile').onclick = async () => {
    msg('در حال ساخت…');
    try {
      await api('/api/fx/compile', { shot, handles: +q('fx-handles').value || 0 });
      for (let i = 0; i < 600; i++) {
        const s = await api('/api/fx/status', { shot });
        if (s.state === 'running') {
          msg(`در حال ساخت… ${ s.done } / ${ s.total }`);
          await new Promise(r => setTimeout(r, 500));
          continue;
        }
        if (s.state === 'failed')
          return msg(s.error || 'ساخت ناموفق بود');
        d = await api('/api/fx/get', { shot });
        return sync();
      }
    } catch (e) {
      msg(String(e.message || e));
    }
  };
}
