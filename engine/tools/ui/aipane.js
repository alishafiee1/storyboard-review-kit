import { api, esc, fail, toast } from './core.js';
/* «هوش مصنوعی» tab of the Tools dialog: per-job provider, model and own key (POST /api/ai/setjob). A key value is never shown. */
const TEXT_MODELS = ['google/gemini-2.5-flash-lite', 'google/gemini-3.1-flash-lite', 'openai/gpt-4o-mini'];
const IMAGE_MODELS = ['google/gemini-3.1-flash-lite-image', 'google/gemini-2.5-flash-image'];
const SRC = { '.env': 'کلید: فایل .env پروژه', env: 'کلید: متغیر محیطی' };
const SHARED = 'OPENROUTER_API_KEY';
const jobCard = (id, j, provs, own) => {
  if (id === 'voice')
    return `<div class="vcard" data-job="${ id }"><div class="pkrow vr"><b class="grow">${ esc(j.label) }<br><span class="muted">تنظیم صدا در پنجرهٔ صداها</span></b><button type="button" class="vpill o" data-help="tdAiVoice" data-ai="voice">باز کردن صداها</button></div></div>`;
  const list = id === 'image' ? IMAGE_MODELS : TEXT_MODELS;
  const opts = Object.keys(provs).map(k => `<option value="${ esc(k) }"${ k === j.provider ? ' selected' : '' }>${ esc(provs[k]) }</option>`).join('');
  return `<div class="vcard" data-job="${ id }"><div class="pkrow vr"><b class="grow">${ esc(j.label) }</b><span class="muted" data-keychip>${ esc(SRC[j.key_source] || 'کلید ندارد') }</span></div>
    <div class="pkrow vr"><select data-ai-prov data-help="tdAiProv" aria-label="سرویس">${ opts }</select>
    <input type="text" dir="ltr" data-ai-model data-help="tdAiModel" list="aiml-${ id }" value="${ esc(j.model) }" aria-label="مدل" autocomplete="off"><datalist id="aiml-${ id }">${ list.map(m => `<option value="${ esc(m) }">`).join('') }</datalist></div>
    <div class="pkrow vr"><label class="grow"><input type="checkbox" data-ai-own data-help="tdAiOwn"${ own ? ' checked' : '' }> کلید جدا</label></div>
    <div class="pkrow vr" data-ai-keyrow${ own ? '' : ' hidden' }><input type="password" dir="ltr" data-ai-key data-help="tdAiKey" autocomplete="off" aria-label="کلید"><button type="button" class="vpill" data-help="tdAiSave" data-ai="save">ذخیره</button></div>
    <div class="pkrow vr"><button type="button" class="vpill o" data-ai="test">امتحان کلید</button></div></div>`;
};
export function aiPane(p, openServices) {
  const OWN = new Set();
  let state = null;
  const say = t => {
    const s = p.querySelector('[data-aistat]');
    if (s)
      s.textContent = t;
  };
  const draw = () => {
    const ids = Object.keys(state.jobs);
    p.innerHTML = `<h3>هوش مصنوعی</h3><p>هر کار هوش مصنوعی سرویس، مدل و کلید خودش را دارد. کلید پیش‌فرض همان کلید OpenRouter پروژه است. ترتیب: اول فایل .env پروژه، بعد متغیر محیطی ویندوز.</p>
      ${ ids.map(id => jobCard(id, state.jobs[id], state.providers, OWN.has(id))).join('') }
      <p class="muted" role="status" data-aistat></p><p class="muted">خرج تا حالا: حدود $${ esc(Number(state.spend_usd || 0).toFixed(4)) }</p>`;
  };
  const card = id => p.querySelector(`[data-job="${ id }"]`);
  const paint = id => {
    const c = card(id), j = state.jobs[id];
    if (!c || !j)
      return;
    const chip = c.querySelector('[data-keychip]'), m = c.querySelector('[data-ai-model]');
    chip.textContent = SRC[j.key_source] || 'کلید ندارد';
    if (m && document.activeElement !== m)
      m.value = j.model;
    c.querySelector('[data-ai-keyrow]').hidden = !OWN.has(id);
    c.querySelector('[data-ai-own]').checked = OWN.has(id);
  };
  const save = async (body, msg) => {
    try {
      state = await api('/api/ai/setjob', body);
      paint(body.job);
      say(msg || 'ذخیره شد');
      return true;
    } catch (e) {
      fail(e);
      return false;
    }
  };
  api('/api/ai/config', {}).then(s => {
    state = s;
    Object.entries(s.jobs).forEach(([id, j]) => j.key_env !== SHARED && OWN.add(id));
    draw();
  }, fail);
  p.addEventListener('change', e => {
    const c = e.target.closest('[data-job]');
    if (!c)
      return;
    const job = c.dataset.job;
    if (e.target.matches('[data-ai-model]'))
    {
      const m = e.target.value.trim();
      if (!/^[\w.\-/:]{3,80}$/.test(m)) {
        e.target.value = state.jobs[job].model;
        say('نام مدل درست نیست');
      } else
        save({ job, model: m });
    }
    else if (e.target.matches('[data-ai-prov]'))
      save({ job, provider: e.target.value });
    else if (e.target.matches('[data-ai-own]')) {
      if (e.target.checked) {
        OWN.add(job);
        c.querySelector('[data-ai-keyrow]').hidden = false;
        c.querySelector('[data-ai-key]').focus();
      } else {
        save({ job, key: '', own_key: false }).then(ok => {
          if (ok)
            OWN.delete(job);
          paint(job);
        });
      }
    }
  });
  p.addEventListener('click', async e => {
    const b = e.target.closest('button[data-ai]');
    if (!b)
      return;
    if (b.dataset.ai === 'voice')
      return openServices();
    const c = b.closest('[data-job]'), inp = c.querySelector('[data-ai-key]'), key = inp.value;
    if (b.dataset.ai === 'test') {
      say('در حال امتحان…');
      try {
        const r = await api('/api/ai/testkey', { job: c.dataset.job });
        say(r.ok ? 'کلید درسته' : 'کلید مشکل دارد: ' + r.message);
      } catch (x) {
        fail(x);
      }
      return;
    }
    if (!key.trim())
      return toast('اول کلید را بنویس');
    OWN.add(c.dataset.job);
    if (await save({ job: c.dataset.job, key, own_key: true }, 'ذخیره شد'))
      inp.value = '';
  });
}
