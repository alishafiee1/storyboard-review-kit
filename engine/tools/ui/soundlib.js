import { api, esc, askConfirm } from './core.js';
import { matches } from './normsearch.js';
/* «کتابخانهٔ صدا» (card 035), under the «صدا» section of the effects drawer.
   Two lists: the whole library (kit defaults + the user's files) and the sounds this project uses. Add from the computer, delete the user's file, hide a default.
   Reads /api/sound/library, writes /api/sound/upload, /api/sound/remove, /api/sound/restore. */
const b64 = buf => {
  let s = '';
  const a = new Uint8Array(buf);
  for (let i = 0; i < a.length; i += 0x8000)
    s += String.fromCharCode.apply(null, a.subarray(i, i + 0x8000));
  return btoa(s);
};
export async function mountSoundLib(box, onChange) {
  let tab = 'library', showHidden = false, msg = '', query = '';
  const draw = async () => {
    let d;
    try {
      d = await api('/api/sound/library', {});
    } catch (e) {
      box.innerHTML = `<p class="muted">${ esc(e.message || e) }</p>`;
      return;
    }
    const list = tab === 'used' ? d.used : d.library;
    const row = (r, hid) => `<div class="row" data-testid="sound-lib-row" data-file="${ esc(r.file) }" data-kind="${ r.kind }" data-names="${ esc([r.title_fa, r.title_en, r.file, r.category_fa, r.category].join('|')) }">
<span>${ esc(r.title_fa) }</span><span class="muted">${ r.kind === 'music' ? 'موسیقی' : 'افکت' }${ r.category ? ' · ' + esc(r.category_fa || r.category) : '' } · ${ r.origin === 'engine' ? 'پیش‌فرض' : 'افزودهٔ شما' }</span>
${ r.used_by.length ? `<span class="muted">در: ${ r.used_by.map(esc).join('، ') }</span>` : '' }
<audio controls preload="none" src="${ esc(r.url) }" style="height:32px"></audio>
${ hid ? `<button type="button" class="quiet" data-restore="${ esc(r.id) }" style="min-height:40px">برگرداندن</button>`
  : `<button type="button" class="quiet" data-rm="${ esc(r.file) }" data-k="${ r.kind }" data-testid="sound-lib-remove" style="min-height:40px">${ r.origin === 'engine' ? 'پنهان' : 'حذف' }</button>` }</div>`;
    box.innerHTML = `<div data-testid="sound-lib"><h4>کتابخانهٔ صدا</h4>
<div class="row"><button type="button" class="quiet" data-tab="library" data-testid="sound-lib-tab-library" style="min-height:40px">کتابخانهٔ صدا</button>
<button type="button" class="quiet" data-tab="used" data-testid="sound-lib-tab-used" style="min-height:40px">صداهای این پروژه</button></div>
<input type="search" class="fxsearch" data-testid="sound-lib-search" placeholder="جست‌وجو در کتابخانهٔ صدا…" aria-label="جست‌وجو در کتابخانهٔ صدا" value="${ esc(query) }">
${ list.map(r => row(r, false)).join('') || '<p class="muted">صدایی نیست.</p>' }
<div class="row"><select class="fld" data-testid="sound-lib-kind"><option value="music">موسیقی</option><option value="sfx">افکت صوتی</option></select>
<button type="button" class="quiet" data-testid="sound-lib-add" style="min-height:40px">افزودن از سیستم</button>
<input type="file" accept=".mp3,.wav,.ogg,.m4a,audio/*" hidden data-testid="sound-lib-file">
<button type="button" class="quiet" data-testid="sound-lib-hidden" style="min-height:40px">${ showHidden ? 'بستن پنهان‌شده‌ها' : 'نمایش پنهان‌شده‌ها' }</button></div>
${ showHidden ? (d.hidden.map(r => row(r, true)).join('') || '<p class="muted">چیزی پنهان نیست.</p>') : '' }
<p class="muted" data-testid="sound-lib-msg" aria-live="polite">${ esc(msg) }</p></div>`;
    const q = s => box.querySelector(`[data-testid="${ s }"]`);
    const filt = () => box.querySelectorAll('[data-testid="sound-lib-row"]').forEach(r => r.hidden = !matches(query, r.dataset.names.split('|')));
    q('sound-lib-search').oninput = () => {
      query = q('sound-lib-search').value;
      filt();
    };
    filt();
    box.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => {
      tab = b.dataset.tab;
      msg = '';
      draw();
    });
    q('sound-lib-hidden').onclick = () => {
      showHidden = !showHidden;
      draw();
    };
    const inp = q('sound-lib-file');
    q('sound-lib-add').onclick = () => inp.click();
    inp.onchange = async () => {
      const f = inp.files && inp.files[0];
      if (!f)
        return;
      try {
        await api('/api/sound/upload', { kind: q('sound-lib-kind').value, name: f.name, data: b64(await f.arrayBuffer()) });
        msg = 'صدا اضافه شد';
        if (onChange)
          await onChange();
      } catch (e) {
        msg = e.message || String(e);
      }
      draw();
    };
    box.querySelectorAll('[data-rm]').forEach(b => b.onclick = async () => {
      const body = { kind: b.dataset.k, file: b.dataset.rm }, hide = b.textContent.trim() === 'پنهان';
      try {
        let r = await api('/api/sound/remove', body);
        if (!r.ok && r.used) {
          if (!await askConfirm(`این صدا در ${ r.used_by.join('، ') } استفاده شده. باز هم ${ hide ? 'پنهان' : 'حذف' } شود؟`))
            return;
          r = await api('/api/sound/remove', { ...body, confirm: true });
        }
        msg = hide ? 'صدا پنهان شد' : 'صدا حذف شد';
        if (onChange)
          await onChange();
      } catch (e) {
        msg = e.message || String(e);
      }
      draw();
    });
    box.querySelectorAll('[data-restore]').forEach(b => b.onclick = async () => {
      try {
        await api('/api/sound/restore', { id: b.dataset.restore });
        if (onChange)
          await onChange();
      } catch (e) {
        msg = e.message || String(e);
      }
      draw();
    });
  };
  await draw();
}
