import { $, api, askConfirm, esc, fa, fail, toast } from './core.js';
import { reload } from './panels.js';
import { S } from './state.js';
/* Named text backups of the story, references and prompts (no images, no audio). */
export function buildBackups() {
  const P = $('#pBackups'), b = S.P.backups || [];
  P.innerHTML = `<p class="muted">یک نسخه از متن داستان، رفرنس‌ها و پرامپت‌ها ذخیره می‌شود؛ عکس و صدا جزوش نیست.</p><div class="srow"><input type="text" id="bkName" placeholder="نام نسخه، مثلاً پیش از بازنویسی صحنهٔ ۳" maxlength="80"><button type="button" class="outline" data-bksave="1">ذخیرهٔ نسخه</button></div>` + (b.length ? b.map(x => `<div class="vrow2"><span class="vt">${ esc(x.name) } · <bdi dir="ltr" class="c">${ fa(esc((x.time || '').replace('T', ' '))) }</bdi> · ${ fa(x.files.length) } فایل</span><button type="button" class="quiet sm" data-bkrest="${ esc(x.id) }">بازگردانی</button></div>`).join('') : '<p class="muted">هنوز نسخه‌ای ذخیره نشده</p>');
}
export function boot_backups() {
  document.addEventListener('click', async e => {
    const s = e.target.closest('[data-bksave]'), r = e.target.closest('[data-bkrest]');
    if (!s && !r)
      return;
    try {
      if (s) {
        await api('/api/backup', { name: $('#bkName').value });
        await reload();
        toast('نسخه ذخیره شد');
      } else if (await askConfirm('متن‌های فعلی با این نسخه جایگزین شوند؟ (قبلش خودکار یک نسخه از وضع فعلی ذخیره می‌شود)')) {
        await api('/api/backuprestore', { id: r.dataset.bkrest });
        await reload();
        toast('نسخه بازگردانی شد');
      }
    } catch (err) {
      fail(err);
    }
  });
}
