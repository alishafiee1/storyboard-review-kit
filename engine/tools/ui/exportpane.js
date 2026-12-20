import { api, esc, fa, fail } from './core.js';
import { S } from './state.js';
/* ---- export for the editor: Premiere XML, subtitles, and one zip with the chosen pictures and voices. Works inside any root element. */
/* busy flag and last messages live at module level so closing/reopening the dialog keeps them */
let busy = false;
let CLIPS = false;
try {
  CLIPS = localStorage.getItem('srk.export.clips') === '1';
} catch (e) {
}
const SRT = { fa: true, en: true };
try {
  for (const k of ['fa', 'en'])
    SRT[k] = localStorage.getItem('srk.export.srt.' + k) !== '0';
} catch (e) {
}
const MSG = { px: '', sub: '', zip: '' };
export function buildExport(root) {
  const isRefs = S.book === 'refs';
  const notice = isRefs ? `<p class="muted" style="color:var(--accent,#b55a42);margin-bottom:12px">توجه: ابزارهای خروجی فقط از روی داستان اصلی (story.txt) ساخته می‌شوند.</p>` : '';
  root.innerHTML = notice + `<h4>تایم‌لاین پریمیر (XML)</h4>
    <p class="muted">خروجی ساده با مسیر نسبی در پوشهٔ <bdi dir="ltr">premiere/</bdi> از روی ترتیب داستان و نسخه‌های تأییدشده.</p>
    <div class="srow act"><button type="button" class="outline" data-ex="px-fa">ساخت XML فارسی</button><button type="button" class="outline" data-ex="px-en">ساخت XML انگلیسی</button><button type="button" class="quiet" data-ex="pchk">بررسی فایل‌های XML</button></div>
    <p data-r="px" class="muted" role="status"></p>
    <h4>زیرنویس (SRT)</h4>
    <div class="srow" data-help="srtticks"><label><input type="checkbox" data-testid="srt-fa"> <span>فارسی</span></label> <label><input type="checkbox" data-testid="srt-en"> <span>انگلیسی</span></label></div>
    <div class="srow"><span class="st"><small class="muted">فایل‌های <bdi dir="ltr">subtitles/fa.srt</bdi> و <bdi dir="ltr">en.srt</bdi></small></span><button type="button" class="outline" data-ex="subs">ساخت زیرنویس</button></div>
    <p data-r="sub" class="muted" role="status"></p>
    <h4>زیپ برای ادیتور</h4>
    <p class="muted">یه زیپ کنار پوشهٔ پروژه ساخته می‌شه شامل صفحهٔ بازبینی، سناریو، فقط عکس و صدای <b>انتخاب‌شده</b> و بستهٔ پریمیر.</p>
    <label class="srow"><input type="checkbox" data-r="clips"> <span>کلیپ‌های ویدیویی (<bdi dir="ltr">videos/clips</bdi>) هم باشه</span></label>
    <div class="srow"><button type="button" class="outline" data-ex="go">ساخت زیپ</button></div>
    <p data-r="zip" class="muted" role="status"></p>`;
  CUR = root;
  const cb = root.querySelector('[data-r="clips"]');
  cb.checked = CLIPS;
  cb.addEventListener('change', () => {
    CLIPS = cb.checked;
    try {
      localStorage.setItem('srk.export.clips', CLIPS ? '1' : '0');
    } catch (e) {
    }
  });
  for (const k of ['fa', 'en']) {
    const c = root.querySelector(`[data-testid="srt-${ k }"]`);
    c.checked = SRT[k];
    c.addEventListener('change', () => {
      SRT[k] = c.checked;
      try {
        localStorage.setItem('srk.export.srt.' + k, c.checked ? '1' : '0');
      } catch (e) {
      }
      paint();
    });
  }
  paint();
  root.addEventListener('click', e => {
    const b = e.target.closest('button[data-ex]');
    if (b && root.contains(b))
      exportAct(root, b.dataset.ex, b);
  });
}
let CUR = null;
function paint() {
  if (!CUR || !CUR.isConnected)
    return;
  for (const k of Object.keys(MSG)) {
    const el = CUR.querySelector(`[data-r="${ k }"]`);
    if (el)
      el.innerHTML = MSG[k];
  }
  CUR.querySelectorAll('button[data-ex]').forEach(b => b.disabled = busy || b.dataset.ex === 'subs' && !SRT.fa && !SRT.en);
}
function say(k, html) {
  MSG[k] = html;
  paint();
}
async function exportAct(root, act, btn) {
  if (busy)
    return;
  busy = true;
  paint();
  try {
    if (act === 'go') {
      say('zip', 'در حال ساخت زیپ… ممکنه چند دقیقه طول بکشه؛ صفحه رو نبند.');
      const r = await api('/api/pack', { clips: !!(root.querySelector('[data-r="clips"]') || {}).checked });
      say('zip', `آماده شد: <bdi dir="ltr">${ esc(r.path) }</bdi><br>${ fa(r.files) } فایل · ${ fa(r.mb) } مگابایت${ r.package ? ' · بستهٔ پریمیر: <bdi dir="ltr">' + esc(r.package) + '</bdi>' : ' · بستهٔ پریمیر پیدا نشد' }${ r.missing.length ? '<br>هشدار: ' + r.missing.map(esc).join('، ') : '' }`);
    } else if (act === 'subs') {
      say('sub', 'در حال ساخت زیرنویس…');
      const r = await api('/api/subtitles', { langs: ['fa', 'en'].filter(k => SRT[k]) });
      say('sub', esc(r.message || 'ساخته شد'));
    } else if (act === 'px-fa' || act === 'px-en') {
      say('px', 'در حال ساخت XML…');
      const r = await api('/api/premiere/export', { lang: act.slice(3) });
      say('px', `ساخته شد: <bdi dir="ltr">${ esc(r.path) }</bdi>${ r.warnings.length ? '<br>هشدار: ' + r.warnings.slice(0, 5).map(esc).join('، ') : '' }`);
    } else if (act === 'pchk') {
      say('px', 'در حال بررسی…');
      const r = await api('/api/premiere/check', {});
      say('px', r.xmls.length ? r.xmls.map(x => `<bdi dir="ltr">${ esc(x.name) }</bdi>: ${ fa(x.total) } فایل${ x.missing ? ` · <b style="color:var(--accent)">${ fa(x.missing) } گمشده</b>` : ' · سالم' }${ x.absolute ? ` · ${ fa(x.absolute) } مسیر مطلق` : '' }`).join('<br>') : 'فایل XML پریمیر پیدا نشد.');
    }
  } catch (e) {
    MSG[act === 'go' ? 'zip' : act === 'subs' ? 'sub' : 'px'] = '';
    fail(e);
  } finally {
    busy = false;
    paint();
  }
}
