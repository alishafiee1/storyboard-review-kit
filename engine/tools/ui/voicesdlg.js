import { S } from './state.js';
import { TT, api, askAlert, askConfirm, esc, fa, fail, modelById, modelOpts, pollJob, playUrl, sample } from './core.js';
import { bindSpeakerVoiceControls, confirmEstimate, renderVoiceProblems, speakerVoiceControl } from './voicecheck.js';
import { toneKnown, unknownTones } from './render.js';
import { keySrc, keysClick, voiceHtml } from './keys.js';
import { reload } from './panels.js';
/* «صداها و گوینده‌ها»: a modal RTL dialog with four tabs (speakers, tones, service and key, build voices). Replaces the old drawer panel. */
const TABS = [['spk', 'گوینده‌ها', 'vdTabSpk'], ['tone', 'لحن‌ها', 'vdTabTone'], ['key', 'سرویس و کلید', 'vdTabKey'], ['build', 'ساخت صدا', 'vdTabBuild']];
let EL = null, TAB = 'spk', SET = null;
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const getJ = async u => (await fetch(u)).json();
const sayLines = sc => sc.blocks.flatMap(b => b.items).filter(i => i.k === 'say');
const isStale = i => !!(i.vstale && i.vstale.length);
const run = fn => async (...a) => {
  try {
    await fn(...a);
  } catch (e) {
    fail(e);
  }
};
function spkPane(ctx) {
  const { dm, haveVoices, used } = ctx, tones = S.P.tts.tones || [];
  const known = new Set((S.P.speakers || []).map(s => s.name)), unknown = Object.keys(used).filter(n => !known.has(n));
  const card = (s, i) => `<div class="vcard"><div class="pkrow vr"><input type="color" value="${ s.color }" data-sc="${ i }" aria-label="رنگ" data-help="vdColor"><b class="grow">${ esc(s.name) }</b><span class="vbadge">${ fa(used[s.name] || 0) } خط</span></div>
    <div class="pkrow vr">${ speakerVoiceControl(s, i, dm, haveVoices) }</div>
    <div class="pkrow vr"><select data-st="${ i }" aria-label="لحن پیش‌فرض" data-help="vdDefTone"><option value="">لحن پیش‌فرض: بدون لحن</option>${ tones.map(t => `<option value="${ esc(t.fa) }"${ t.fa === s.tone ? ' selected' : '' }>لحن پیش‌فرض: ${ esc(t.fa) }</option>`).join('') }${ s.tone && !tones.some(t => t.fa === s.tone) ? `<option value="${ esc(s.tone) }" selected>لحن پیش‌فرض: ${ esc(s.tone) } (تعریف نشده)</option>` : '' }</select></div>
    ${ toneKnown(s.tone) ? '' : `<div class="vwarn">لحن «${ esc(s.tone) }» تعریف نشده و برچسبی نمی‌فرسته. <button type="button" class="quiet" data-help="addtone" data-addtone="${ esc(s.tone) }">افزودن به لحن‌ها</button></div>` }</div>`;
  return `<h3>گوینده‌ها</h3>${ renderVoiceProblems(S.P.voice_problems || (S.P.tts && S.P.tts.voice_problems) || []) }
    ${ (S.P.speakers || []).map(card).join('') }
    ${ unknown.map(n => `<div class="vwarn">گوینده‌ی «${ esc(n) }» توی فهرست نیست (${ fa(used[n]) } خط). <button type="button" class="quiet" data-addspk="${ esc(n) }">افزودن با رنگ و صدای خودکار</button></div>`).join('') }
    <div class="pkrow vr"><input type="text" id="vdNew" maxlength="40" placeholder="نام گویندهٔ تازه" aria-label="نام گویندهٔ تازه"><button type="button" class="vpill" data-help="vdAddSpk" data-newspk="1">+ گویندهٔ تازه</button></div>
    <p class="muted">عوض‌کردن صدا، صدای آن گوینده را «کهنه» می‌کند.</p>`;
}
function tonePane(ctx) {
  const { dm, haveVoices, toneVoice } = ctx, tones = S.P.tts.tones || [], ut = unknownTones();
  const row = tn => {
    const m = (tn.tests || {})[dm] || '', st = m === 'good' ? '<span class="vok">کار می‌کند</span>' : m === 'bad' ? '<span class="vbad">کار نمی‌کند</span>' : '<span class="muted">تست نشده</span>';
    const can = tn.tag && haveVoices && toneVoice;
    return `<div class="vcard"><div class="pkrow vr"><b class="grow">${ esc(tn.fa) }</b>${ tn.tag ? `<bdi class="vtg" dir="ltr">${ esc(tn.tag) }</bdi>${ st }` : '<span class="muted">بدون برچسب</span>' }
      ${ can ? `<button type="button" class="vpill o" data-tsmp="${ esc(tn.id) }">▶ نمونه</button><button type="button" class="quiet" data-tmark="${ esc(tn.id) }:good">کار می‌کند</button><button type="button" class="quiet" data-tmark="${ esc(tn.id) }:bad">کار نمی‌کند</button>` : '' }<button type="button" class="quiet" data-tdel="${ esc(tn.id) }">حذف</button></div></div>`;
  };
  return `<h3>لحن‌ها</h3><p class="muted">لحن یک برچسب انگلیسی به مدل می‌فرستد (مثل <bdi dir="ltr">[whispers]</bdi>) و فقط بعضی مدل‌ها آن را می‌فهمند. نشانهٔ «کار می‌کند» برای مدل <bdi dir="ltr">${ esc(dm) }</bdi> است.</p>
    ${ tones.map(row).join('') || '<p class="muted">هنوز لحنی نیست.</p>' }
    <div class="pkrow vr"><b>افزودن لحن</b><input id="tnfa" type="text" maxlength="30" placeholder="اسم فارسی، مثلاً غمگین" aria-label="اسم لحن"><input id="tntag" type="text" dir="ltr" maxlength="32" placeholder="[sad]  (خالی = بدون برچسب)" aria-label="برچسب انگلیسی" spellcheck="false"><button type="button" class="vpill" data-help="vdAddTone" data-tadd="1">افزودن</button></div>
    ${ ut.size ? `<p class="muted">لحن‌های بدون تعریف توی متن: ${ [...ut.keys()].map(esc).join('، ') }</p>` : '' }`;
}
function keyPane(ctx) {
  const t = TT(), upd = t.updated ? new Date(t.updated * 1000).toLocaleDateString('fa-IR') : 'هنوز ساخته نشده';
  const key = SET ? voiceHtml(SET, keySrc(SET), 'd') : '<p class="muted">تنظیمات خونده نشد.</p>';
  return `<h3>سرویس و کلید</h3><div class="vcard">${ key }</div>
    <div class="vcard"><b>مدل پیش‌فرض</b><div class="pkrow vr"><select class="grow" data-dm="1" aria-label="مدل پیش‌فرض">${ modelOpts(ctx.dm, false) }</select></div></div>
    <div class="vcard"><div class="pkrow vr"><span class="grow"><b>فهرست صداها</b><br><span class="muted">آخرین به‌روزرسانی: ${ upd }</span></span><button type="button" class="vpill o" data-help="vrefresh" data-vrf="1" ${ t.has_key ? '' : 'disabled' }>رفرش لیست صداها</button></div><small class="muted" data-vmsg role="status"></small></div>`;
}
function buildPane() {
  const sc = S.P.scenes.filter(s => !s.off), all = sc.flatMap(sayLines), stale = all.filter(isStale).length;
  const rows = sc.map(s => {
    const L = sayLines(s), st = L.filter(isStale).length, pct = L.length ? Math.round(100 * (L.length - st) / L.length) : 100;
    return `<div class="pkrow vr"><b class="vsn" title="${ esc(s.title || s.id) }">${ esc(s.title || s.id) }</b>${ st ? `<span class="vbadge">${ fa(st) } کهنه</span>` : '' }<div class="vbar" role="progressbar" aria-valuenow="${ pct }" aria-valuemin="0" aria-valuemax="100"><b style="width:${ pct }%"></b></div><span class="muted vjob" data-job="${ esc(s.id) }">${ st ? fa(pct) + '٪' : 'به‌روز' }</span><button type="button" class="vpill o" data-help="vdBuildScene" data-bscene="${ esc(s.id) }" ${ L.length ? '' : 'disabled' }>ساخت</button></div>`;
  }).join('');
  return `<h3>ساخت صدا</h3><div class="vsum"><div class="vcard"><div class="vbig">${ fa(stale) } خط</div>صدای کهنه<div class="muted" data-est>…</div></div>
    <div class="vcard"><div class="vbig">${ fa(all.length - stale) } خط</div>صدای به‌روز<div class="muted">از ${ fa(all.length) } خط</div></div>
    <div class="vcard vctr"><button type="button" class="vpill" data-help="vdBuildAll" data-ball="1">ساخت همه</button><div class="muted" data-job="" role="status"></div></div></div>
    <h3>به تفکیک صحنه</h3><div class="vcard">${ rows || '<p class="muted">صحنه‌ای نیست.</p>' }</div>
    <p class="muted">تیک‌خورده‌ها از نوار انتخاب بالای صفحه صداگذاری می‌شوند.</p>`;
}
function draw() {
  if (!EL)
    return;
  const t = TT(), dm = t.default, dmod = modelById(dm), haveVoices = !!(dmod && dmod.voices.length), used = {};
  S.P.scenes.forEach(s => sayLines(s).forEach(i => used[i.sp] = (used[i.sp] || 0) + 1));
  const toneVoice = ((S.P.speakers || []).find(sp => haveVoices && dmod.voices.some(v => v.name === sp.voice)) || {}).voice || (haveVoices ? dmod.voices[0].name : '');
  const ctx = { dm, haveVoices, used, toneVoice }, panes = { spk: spkPane, tone: tonePane, key: keyPane, build: buildPane };
  EL.innerHTML = `<div class="vhead"><h2 id="vdTitle">صداها و گوینده‌ها</h2><span class="muted">${ esc((S.P.name) || '') }</span></div>
    <div class="vbody"><nav class="vtabs" aria-label="بخش‌ها">${ TABS.map(([k, l, h]) => `<button type="button" data-vtab="${ k }" data-help="${ h }" class="${ k === TAB ? 'on' : '' }" aria-pressed="${ k === TAB }">${ l }</button>`).join('') }</nav>
    ${ TABS.map(([k]) => `<section class="vpane" data-pane="${ k }" ${ k === TAB ? '' : 'hidden' }>${ panes[k](ctx) }</section>`).join('') }</div>
    <div class="vfoot"><span class="muted">؟ تغییر مدل یا صدا، صدای خط‌های مربوط را کهنه می‌کند.</span><button type="button" class="vpill o" data-help="vdClose" data-vclose="1">بستن</button></div>`;
  bindSpeakerVoiceControls(EL, run(async (idx, voice) => {
    await api('/api/speaker', { name: S.P.speakers[+idx].name, voice });
    await reload();
  }));
  if (TAB === 'build')
    estimate();
}
async function estimate() {
  try {
    const e = await api('/api/tts/estimate', {}), n = $('[data-est]', EL);
    if (n)
      n.textContent = e.cost_usd != null ? `حدود $${ e.cost_usd }` : 'قیمت نامعلوم';
  } catch (e) {
  }
}
function setTab(k) {
  TAB = k;
  $$('[data-vtab]', EL).forEach(b => {
    b.classList.toggle('on', b.dataset.vtab === k);
    b.setAttribute('aria-pressed', b.dataset.vtab === k);
  });
  $$('.vpane', EL).forEach(p => p.hidden = p.dataset.pane !== k);
  if (k === 'build') {
    estimate();
    pollJob();
  }
}
async function loadSettings() {
  try {
    SET = await getJ('/api/settings');
  } catch (e) {
    SET = null;
  }
}
async function onClick(e) {
  const b = e.target.closest('button');
  if (!b || !EL.contains(b))
    return;
  const d = b.dataset, dm = TT().default, tones = S.P.tts.tones || [];
  if (d.vtab)
    return setTab(d.vtab);
  if (d.vclose)
    return EL.close();
  if (d.sset) {
    await keysClick(d.sset);
    if (d.sset === 'test' || d.sset === 'key')
      await loadSettings();
    return;
  }
  await run(async () => {
    if (d.addtone !== undefined) {
      setTab('tone');
      $('#tnfa', EL).value = d.addtone;
      $('#tntag', EL).focus();
    } else if (d.newspk) {
      const n = $('#vdNew', EL).value.trim();
      if (!n)
        return $('#vdNew', EL).focus();
      await api('/api/speaker', { name: n });
      await reload();
    } else if (d.addspk) {
      await api('/api/speaker', { name: d.addspk });
      await reload();
    } else if (d.tadd) {
      await api('/api/tone', { op: 'add', fa: $('#tnfa', EL).value.trim(), tag: $('#tntag', EL).value.trim() });
      await reload();
    } else if (d.tdel) {
      if (!(await askConfirm('این لحن از فهرست حذف بشه؟ توی متن‌ها دست نمی‌خوره، فقط برچسبش دیگه فرستاده نمی‌شه.', 'حذف')))
        return;
      await api('/api/tone', { op: 'remove', id: d.tdel });
      await reload();
    } else if (d.tmark) {
      const [id, result] = d.tmark.split(':'), cur = (tones.find(x => x.id === id) || {}).tests || {};
      await api('/api/voicetest', { model: dm, tone: id, result: cur[dm] === result ? '' : result });
      await reload();
    } else if (d.tsmp) {
      const txt = b.textContent, v = ((S.P.speakers || []).find(sp => (modelById(dm) || { voices: [] }).voices.some(x => x.name === sp.voice)) || {}).voice || ((modelById(dm) || { voices: [{}] }).voices[0] || {}).name;
      b.disabled = true;
      b.textContent = '…';
      try {
        const r = await api('/api/tonesample', { model: dm, voice: v, tone: d.tsmp });
        await new Audio(r.url).play();
      } finally {
        b.disabled = false;
        b.textContent = txt;
      }
    } else if (d.smp !== undefined) {
      const s = S.P.speakers[+d.smp], sel = $(`select[data-sv-sel="${ d.smp }"]`, EL), inp = $(`input[data-sv="${ d.smp }"]`, EL);
      sample(dm, sel && sel.value !== '__other__' ? sel.value : inp && inp.value ? inp.value.trim() : s.voice, b);
    } else if (d.smpgo !== undefined || d.smpls !== undefined) {
      const i = d.smpgo !== undefined ? d.smpgo : d.smpls, s = S.P.speakers[+i], sel = $(`select[data-sv-sel="${ i }"]`, EL), inp = $(`input[data-sv="${ i }"]`, EL);
      const voice = sel && sel.value !== '__other__' ? sel.value : inp && inp.value ? inp.value.trim() : s.voice;
      if (d.smpgo !== undefined) {
        sample(dm, voice, b, { lang: $(`select[data-smp-lang="${ i }"]`, EL).value, text: $(`input[data-smp-text="${ i }"]`, EL).value });
      } else {
        const box = $(`[data-smp-list="${ i }"]`, EL);
        try {
          const r = await api('/api/sample/list', { model: dm, voice });
          box.innerHTML = r.samples.length ? r.samples.map((x, n) => `<div style="display:flex;gap:6px;align-items:center"><span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${ esc(x.text) }</span><span>${ x.lang === 'en' ? 'انگلیسی' : 'فارسی' }</span><button type="button" class="outline" data-smpplay="${ esc(x.url) }">پخش</button></div>`).join('') : 'نمونهٔ قبلی نیست';
          box.hidden = false;
        } catch (e) {
          fail(e);
        }
      }
    } else if (d.smpplay) {
      playUrl(d.smpplay).catch(fail);
    } else if (d.vrf) {
      b.disabled = true;
      const m = $('[data-vmsg]', EL);
      m.textContent = '…';
      try {
        const r = await api('/api/voices/refresh', {});
        m.textContent = r.ok ? r.message : '';
        if (!r.ok) {
          askAlert(r.message);
          b.disabled = false;
        } else
          await reload();
      } catch (er) {
        b.disabled = false;
        m.textContent = '';
        throw er;
      }
    } else if (d.ball || d.bscene) {
      b.disabled = true;
      try {
        const req = d.bscene ? { scene: d.bscene } : {};
        if (!(await confirmEstimate({ ...req, actionLabel: d.bscene ? 'ساخت' : 'ساخت همه' })))
          return;
        await api('/api/regen', req);
        pollJob();
      } finally {
        b.disabled = false;
      }
    }
  })();
}
async function onChange(e) {
  const c = e.target;
  await run(async () => {
    if (c.dataset.sc !== undefined) {
      await api('/api/speaker', { name: S.P.speakers[+c.dataset.sc].name, color: c.value });
      await reload();
    } else if (c.dataset.st !== undefined) {
      await api('/api/speaker', { name: S.P.speakers[+c.dataset.st].name, tone: c.value.trim() });
      await reload();
    } else if (c.dataset.dm) {
      try {
        await api('/api/ttsmodel', { model: c.value });
      } finally {
        await reload();
      }
    }
  })();
}
export async function openVoicesDialog(tab) {
  if (tab)
    TAB = tab;
  $$('dialog.dlg:not(.ask)[open]').forEach(d => d.close());
  if (EL && EL.open) {
    setTab(TAB);
    return;
  }
  await loadSettings();
  const el = document.createElement('dialog');
  el.className = 'vdlg';
  el.setAttribute('role', 'dialog');
  el.setAttribute('aria-labelledby', 'vdTitle');
  el.dir = 'rtl';
  document.body.appendChild(el);
  EL = el;
  el.addEventListener('close', () => {
    if (EL === el)
      EL = null;
    el.remove();
  });
  el.addEventListener('click', e => {
    const r = el.getBoundingClientRect();
    if (e.target === el && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) {
      const ev = new Event('cancel', { cancelable: true });
      el.dispatchEvent(ev);
      if (!ev.defaultPrevented)
        el.close();
    } else
      onClick(e);
  });
  el.addEventListener('change', onChange);
  draw();
  el.showModal();
  if (TAB === 'build')
    pollJob();
}
/* called after every reload() (from speakersTab): redraws the open dialog and keeps the tab */
export async function redrawVoicesDialog() {
  if (!EL || !EL.open)
    return;
  await loadSettings();
  if (!EL || !EL.open)
    return;
  const y = $('.vpane:not([hidden])', EL);
  const top = y ? y.scrollTop : 0;
  draw();
  const n = $('.vpane:not([hidden])', EL);
  if (n)
    n.scrollTop = top;
}
export function boot_voicesdlg() {
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && EL && EL.open && !document.querySelector('dialog.ask[open]')) {
      e.preventDefault();
      EL.close();
    }
  });
}
