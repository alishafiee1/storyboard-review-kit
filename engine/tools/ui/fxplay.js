import { $, api, esc } from './core.js';
import { curImg } from './player.js';
/* Effects panel of the drawer (card 034): compile the picture on show and play the result.
   The still picture stays where it is; Play is added beside it. Play is hidden until the shot has a compiled output or a video in videos/clips. */
const SRC = d => (d.output && d.output.url) || (d.video ? '/' + d.video.split('/').map(encodeURIComponent).join('/') : '');
export function playVisible(d) {
  return !!(d && (d.output || d.video));
}
export async function buildFx() {
  const P = $('#pFx'), c = curImg();
  if (!c) {
    P.innerHTML = '<p class="muted">این بخش از متن به تصویری وصل نیست.</p>';
    return;
  }
  const shot = c.m.id;
  P.innerHTML = `<p class="muted"><bdi dir="ltr">${ esc(shot) }</bdi></p>
<label class="fld">نما قبل و بعد (handles)<input type="number" min="0" max="5" value="2" data-testid="fx-handles"></label>
<div class="row"><button type="button" class="quiet" data-testid="fx-compile" style="min-height:40px">ساخت پیش‌نمایش این نما</button>
<button type="button" class="quiet" data-testid="fx-play" style="min-height:40px" hidden>پخش</button></div>
<p class="muted" data-testid="fx-msg" aria-live="polite"></p>
<video data-testid="fx-player" controls playsinline hidden style="max-width:100%"></video>`;
  const q = s => P.querySelector(`[data-testid="${ s }"]`), msg = t => q('fx-msg').textContent = t;
  let d = null;
  const sync = () => {
    q('fx-play').hidden = !playVisible(d);
    if (d && d.output)
      msg('پیش‌نمایش آماده است' + (d.output.cached ? ' (از حافظه)' : ''));
  };
  try {
    d = await api('/api/fx/get', { shot });
  } catch (e) {
    msg(String(e.message || e));
  }
  sync();
  q('fx-play').onclick = () => {
    const v = q('fx-player'), s = SRC(d);
    if (!s)
      return;
    v.src = s;
    v.hidden = false;
    v.play().catch(() => {});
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
