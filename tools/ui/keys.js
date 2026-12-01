import { $, api, esc, fail, toast } from './core.js';
import { reload } from './panels.js';
/* Voice-service key (OpenRouter): lives at the top of the speakers/voice panel, outside what speakersTab() rewrites. */
export async function buildKeys() {
  const P = $('#spkKeys');
  if (!P || (P.querySelector('#skey') && P.querySelector('#skey').value))
    return;
  let s;
  try {
    s = await (await fetch('/api/settings')).json();
  } catch (e) {
    P.innerHTML = '<p class="muted">تنظیمات خونده نشد.</p>';
    return;
  }
  const src = { env: 'از متغیر محیطی ویندوز (کلیدی که اینجا ذخیره کنی جلوتر است)', '.env': 'از فایل .env پروژه' }[s.key_source] || '';
  P.innerHTML = `<h4>کلید سرویس صدا</h4>
    <div class="svc">
      <div class="srow"><span class="st"><b>OpenRouter</b><small class="muted">ساخت صدا${ s.key_set ? ' · ' + esc(src) : '' }</small></span><span class="tag${ s.key_set ? ' ok' : '' }" id="skst" role="status">${ s.key_set ? 'تنظیم شده' : 'تنظیم نشده' }</span>${ s.key_set ? '<button type="button" class="quiet" data-sset="test">تست کلید</button><span class="muted" id="sktr" role="status"></span>' : '' }<button type="button" class="outline" data-sset="keyopen">${ s.key_set ? 'تغییر' : 'افزودن کلید' }</button></div>
      <div id="skeybox" hidden>
        <input id="skey" type="password" dir="ltr" autocomplete="off" spellcheck="false" placeholder="sk-or-v1-…" aria-label="کلید API">
        <div class="srow"><button type="button" class="outline" data-sset="key">ذخیره</button><button type="button" class="quiet" data-sset="keyclose">انصراف</button><a class="muted" href="https://openrouter.ai/keys" target="_blank" rel="noopener">گرفتن کلید</a></div>
      </div>
    </div>
    <p class="muted">کلید فقط توی فایل <bdi dir="ltr">.env</bdi> کنار پروژه ذخیره می‌شه (توی گیت نمی‌ره) و دوباره نشون داده نمی‌شه.</p>`;
}
export async function keysClick(act) {
  try {
    if (act === 'keyopen') {
      $('#skeybox').hidden = false;
      $('#skey').focus();
    } else if (act === 'keyclose') {
      $('#skey').value = '';
      $('#skeybox').hidden = true;
    } else if (act === 'key') {
      const k = $('#skey').value.trim();
      if (!k)
        return toast('اول کلید رو بنویس');
      const r = await api('/api/settings', { key: k });
      $('#skey').value = '';
      toast('کلید ذخیره شد' + (r.note ? ' · ' + r.note : ''));
      await buildKeys();
      await reload();  // the voice list's «refresh» button and warning depend on whether a key is set
    } else if (act === 'test') {
      const st = $('#sktr');
      st.textContent = 'در حال تست…';
      const r = await api('/api/settings/testkey', {});
      st.textContent = (r.ok ? 'درسته: ' : 'ناموفق: ') + r.message;
    }
  } catch (e) {
    fail(e);
  }
}
