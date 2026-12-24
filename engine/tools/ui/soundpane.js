import { api, esc } from './core.js';
import { mountSoundLib } from './soundlib.js';
/* «صدا» section of the effects drawer (card 031): the music playing on this shot (range + track) and the shot's sound effects.
   Everything the user saves here is marked manual. Reads /api/sound/get, writes /api/sound/save. */
const opts = (list, cur) => (list.includes(cur) || !cur ? list : [cur, ...list]).map(f => `<option value="${ esc(f) }"${ f === cur ? ' selected' : '' }>${ esc(f) }</option>`).join('');
export async function mountSound(box, shot) {
  box.innerHTML = '<p class="muted">در حال خواندن صدا…</p>';
  let d;
  try {
    d = await api('/api/sound/get', { shot });
  } catch (e) {
    box.innerHTML = `<p class="muted">${ esc(e.message || e) }</p>`;
    return;
  }
  const ids = d.shots;
  const shotOpts = (cur, blank) => (blank ? [`<option value=""${ cur ? '' : ' selected' }>${ blank }</option>`] : []).concat(ids.map(i => `<option value="${ i }"${ i === cur ? ' selected' : '' }>${ i }</option>`)).join('');
  let rows = d.sfx || d.text_sfx.map(r => ({ ...r }));
  let fromText = d.sfx === null && rows.length > 0;
  const rowHtml = (r, i) => `<div class="row" data-testid="sound-sfx-row" data-i="${ i }">
<select class="fld" data-k="file" data-testid="sound-sfx-file"${ fromText ? ' disabled' : '' }>${ opts(d.sfx_files, r.file) }</select>
<label class="fld">ثانیه<input type="number" min="0" step="0.1" value="${ r.at }" data-k="at" data-testid="sound-sfx-at" style="width:5em"${ fromText ? ' disabled' : '' }></label>
<label class="fld">بلندی dB<input type="number" step="1" value="${ r.gain_db || 0 }" data-k="gain_db" data-testid="sound-sfx-gain" style="width:5em"${ fromText ? ' disabled' : '' }></label>
${ r.manual ? '<span class="muted" data-testid="sound-manual">دستی</span>' : '' }
${ fromText ? '' : `<button type="button" class="quiet" data-del="${ i }" data-testid="sound-sfx-del" style="min-height:40px">حذف</button>` }</div>`;
  const draw = () => {
    fromText = d.sfx === null && rows.length > 0;
    box.innerHTML = `<h4>صدا</h4>${ d.present ? '' : '<p class="muted" data-testid="sound-none">هنوز طرح صدا برای این پروژه نیست؛ با اولین ذخیره ساخته می‌شود.</p>' }
<div data-testid="sound-music"><p class="muted">موسیقی این نما ${ d.music.manual ? '<span data-testid="sound-manual">(دستی)</span>' : '' }</p>
<div class="row"><select class="fld" data-testid="sound-music-track">${ opts(d.music_files, d.music.track) }</select>
<label class="fld">از نما<select data-testid="sound-music-from">${ shotOpts(d.music.from_shot || shot) }</select></label>
<label class="fld">تا نما (خالی = تا آخر)<select data-testid="sound-music-to">${ shotOpts(d.music.to_shot, 'تا آخر فیلم') }</select></label></div></div>
<p class="muted">افکت‌های صوتی این نما${ fromText ? ' (الان از متن «صدا:» می‌آیند)' : '' }</p>
<div data-testid="sound-sfx">${ rows.map(rowHtml).join('') }</div>
<div class="row">${ fromText ? '<button type="button" class="quiet" data-testid="sound-sfx-convert" style="min-height:40px">تبدیل به فهرست</button>' : '<button type="button" class="quiet" data-testid="sound-sfx-add" style="min-height:40px">افزودن افکت</button>' }
<button type="button" class="quiet" data-testid="sound-save" data-help="soundsave" style="min-height:40px">ذخیرهٔ صدا</button></div>
<p class="muted" data-testid="sound-msg" aria-live="polite"></p>
<div data-testid="sound-lib-host"></div>`;
    mountSoundLib(box.querySelector('[data-testid="sound-lib-host"]'),async () => {
      const n = await api('/api/sound/get', { shot });
      d.music_files = n.music_files;
      d.sfx_files = n.sfx_files;
    });
    const q = s => box.querySelector(`[data-testid="${ s }"]`), msg = t => q('sound-msg').textContent = t;
    const read = () => rows = [...box.querySelectorAll('[data-testid="sound-sfx-row"]')].map(el => {
      const g = k => el.querySelector(`[data-k="${ k }"]`).value;
      return { file: g('file'), at: Number(g('at')), gain_db: Number(g('gain_db') || 0), ...(rows[+el.dataset.i] && rows[+el.dataset.i].loop ? { loop: true } : {}) };
    });
    const add = q('sound-sfx-add');
    if (add)
      add.onclick = () => {
        read();
        rows.push({ file: d.sfx_files[0] || '', at: 0, gain_db: 0 });
        d.sfx = rows;
        draw();
      };
    const conv = q('sound-sfx-convert');
    if (conv)
      conv.onclick = async () => {
        try {
          d = await api('/api/sound/save', { shot, sfx: rows.filter(r => r.file) });
          rows = d.sfx || [];
          draw();
          box.querySelector('[data-testid="sound-msg"]').textContent = 'افکت‌ها به فهرست نما تبدیل شد';
        } catch (e) {
          msg(e.message || String(e));
        }
      };
    box.querySelectorAll('[data-del]').forEach(b => b.onclick = () => {
      read();
      rows.splice(+b.dataset.del, 1);
      d.sfx = rows;
      draw();
    });
    q('sound-save').onclick = async () => {
      if (!fromText)
        read();
      const body = { shot, ...(d.sfx === null ? {} : { sfx: rows.filter(r => r.file) }), music: { track: q('sound-music-track').value, from_shot: q('sound-music-from').value, to_shot: q('sound-music-to').value } };
      if (!body.music.track)
        delete body.music;
      try {
        d = await api('/api/sound/save', body);
        rows = d.sfx || d.text_sfx.map(r => ({ ...r }));
        draw();
        box.querySelector('[data-testid="sound-msg"]').textContent = 'صدا ذخیره شد';
      } catch (e) {
        msg(e.message || String(e));
      }
    };
  };
  draw();
}
