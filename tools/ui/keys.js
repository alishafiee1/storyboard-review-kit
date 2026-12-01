import { $, api, esc, fail, toast } from './core.js';
import { reload } from './panels.js';
/* «سرویس‌ها و کلیدها» drawer panel (#pKeys): the voice key (OpenRouter) and the image providers (key per provider, default provider).
   The speakers panel keeps only a compact status line (#spkKeys) with a button that opens this panel. */
const getJ = async u => (await fetch(u)).json();
export async function buildSpkLine() {
  const P = $('#spkKeys');
  if (!P)
    return;
  try {
    const s = await getJ('/api/settings');
    P.innerHTML = `<div class="srow"><span class="st"><b>OpenRouter</b><small class="muted">کلید سرویس صدا</small></span><span class="tag${ s.key_set ? ' ok' : '' }">${ s.key_set ? 'تنظیم شده' : 'تنظیم نشده' }</span><button type="button" class="outline" data-panel="keys" data-help="gokeys">کلید صدا…</button></div>`;
  } catch (e) {
    P.innerHTML = '';
  }
}
export async function buildKeys() {
  const P = $('#pKeys');
  if (!P || (P.querySelector('#skey') && P.querySelector('#skey').value) || P.querySelector('.svckey input:not([hidden])') && [...P.querySelectorAll('.svckey input')].some(i => i.value))
    return;
  let s, pv;
  try {
    [s, pv] = await Promise.all([getJ('/api/settings'), getJ('/api/imagegen/providers')]);
  } catch (e) {
    P.innerHTML = '<p class="muted">تنظیمات خونده نشد.</p>';
    return;
  }
  const src = { env: 'از متغیر محیطی ویندوز (کلیدی که اینجا ذخیره کنی جلوتر است)', '.env': 'از فایل .env پروژه' }[s.key_source] || '';
  const imgRows = pv.providers.map(p => `<div class="svc"><div class="srow"><span class="st"><b>${ esc(p.label) }</b><small class="muted">${ esc(p.note || '') }</small></span><span class="tag${ p.ready ? ' ok' : '' }">${ p.ready ? 'آماده' : 'آماده نیست' }</span>${ p.key_env ? `<button type="button" class="outline" data-help="svcopen" data-sset="svcopen:${ esc(p.name) }">کلید…</button>` : '' }</div>${ p.key_env ? `<div class="svckey" id="svcbox-${ esc(p.name) }" hidden><input type="password" dir="ltr" autocomplete="off" spellcheck="false" aria-label="کلید ${ esc(p.label) }" placeholder="${ esc(p.key_env) }"><div class="srow"><button type="button" class="outline" data-help="svckey" data-sset="svckey:${ esc(p.name) }">ذخیره</button><button type="button" class="quiet" data-help="svcclose" data-sset="svcclose:${ esc(p.name) }">انصراف</button></div></div>` : '' }</div>`).join('');
  P.innerHTML = `<h4>صدا</h4>
    ${ voiceHtml(s, src) }
    <h4>تصویر</h4>
    ${ imgRows }
    <label class="srow"><span class="st"><b>سرویس پیش‌فرض تصویر</b></span><select id="simgdef" aria-label="سرویس پیش‌فرض تصویر">${ pv.providers.map(p => `<option value="${ esc(p.name) }"${ p.name === pv.default ? ' selected' : '' }>${ esc(p.label) }</option>`).join('') }</select></label>
    <p class="muted">کلیدها فقط توی فایل <bdi dir="ltr">.env</bdi> کنار پروژه ذخیره می‌شن (توی گیت نمی‌رن) و دوباره نشون داده نمی‌شن.</p>`;
  $('#simgdef').onchange = e => keysClick('imgdef:' + e.target.value);
}
function voiceHtml(s, src) {
  return `<div class="svc">
      <div class="srow"><span class="st"><b>OpenRouter</b><small class="muted">ساخت صدا${ s.key_set ? ' · ' + esc(src) : '' }</small></span><span class="tag${ s.key_set ? ' ok' : '' }" id="skst" role="status">${ s.key_set ? 'تنظیم شده' : 'تنظیم نشده' }</span>${ s.key_set ? '<button type="button" class="quiet" data-sset="test">تست کلید</button><span class="muted" id="sktr" role="status"></span>' : '' }<button type="button" class="outline" data-sset="keyopen">${ s.key_set ? 'تغییر' : 'افزودن کلید' }</button></div>
      <div id="skeybox" hidden>
        <input id="skey" type="password" dir="ltr" autocomplete="off" spellcheck="false" placeholder="sk-or-v1-…" aria-label="کلید API">
        <div class="srow"><button type="button" class="outline" data-sset="key">ذخیره</button><button type="button" class="quiet" data-sset="keyclose">انصراف</button><a class="muted" href="https://openrouter.ai/keys" target="_blank" rel="noopener">گرفتن کلید</a></div>
      </div>
    </div>`;
}
export async function keysClick(act) {
  try {
    const [a, svc] = act.split(':');
    const box = svc && $('#svcbox-' + svc);
    if (a === 'svcopen' || a === 'svcclose') {
      box.hidden = a === 'svcclose';
      if (a === 'svcclose')
        box.querySelector('input').value = '';
      else
        box.querySelector('input').focus();
    } else if (a === 'svckey') {
      const k = box.querySelector('input').value.trim();
      if (!k)
        return toast('اول کلید رو بنویس');
      await api('/api/settings', { key: k, service: svc });
      box.querySelector('input').value = '';
      toast('کلید ذخیره شد');
      await buildKeys();
    } else if (a === 'imgdef') {
      await api('/api/settings', { image_provider: svc });
      toast('سرویس پیش‌فرض تصویر ذخیره شد');
    } else if (act === 'keyopen') {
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
