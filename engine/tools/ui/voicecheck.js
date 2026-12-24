/* Voice checking, speaker dropdown with custom fallback, pre-flight cost estimation and warnings. */
import { S } from './state.js';
import {
  $,
  $$,
  TT,
  api,
  askConfirm,
  esc,
  fa,
  modelById
} from './core.js';

export function renderVoiceProblems(problems) {
  if (!problems || !problems.length)
    return '';
  return problems.map(p => {
    const lineCount = p.lines != null ? ` (${ fa(p.lines) } خط)` : '';
    return `<div class="vwarn err"><b>گوینده «${ esc(p.speaker) }»:</b> ${ esc(p.message) }${ lineCount }</div>`;
  }).join('');
}

export function speakerVoiceControl(s, i, dm, haveVoices) {
  if (!haveVoices) {
    return `<input type="text" list="voicel" value="${ esc(s.voice) }" placeholder="صدا (مثلاً george)" data-sv="${ i }" aria-label="صدا">`;
  }
  const m = modelById(dm), vs = m ? m.voices || [] : [];
  const inList = vs.some(v => v.name === s.voice);
  const opts = vs.map(v => `<option value="${ esc(v.name) }"${ v.name === s.voice ? ' selected' : '' }>${ esc(v.name) }${ v.accent && v.accent !== '؟' ? ' · ' + esc(v.accent) : '' }</option>`).join('') +
    (s.voice && !inList ? `<option value="${ esc(s.voice) }" selected>${ esc(s.voice) } (خارج از فهرست)</option>` : '') +
    `<option value="__other__">دیگر…</option>`;

  return `<div class="vsel-wrap" style="display:flex;flex-direction:column;width:100%;gap:4px">
    <div style="display:flex;gap:6px;align-items:center;width:100%">
      <select data-sv-sel="${ i }" aria-label="صدا" style="flex:1">${ opts }</select>
      <button type="button" class="outline" data-smp="${ i }">نمونه</button>
    </div>
    <input type="text" list="voicel" value="${ esc(s.voice) }" placeholder="صدا (مثلاً george)" data-sv="${ i }" aria-label="صدا" style="display:none;width:100%">
    <details class="smp-box"><summary>نمونهٔ دلخواه</summary>
      <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
        <select data-smp-lang="${ i }" aria-label="زبان نمونه"><option value="fa">فارسی</option><option value="en">انگلیسی</option></select>
        <input type="text" data-smp-text="${ i }" placeholder="متن دلخواه؛ خالی یعنی جملهٔ پیش‌فرض" aria-label="متن نمونه" style="flex:1;min-width:140px">
        <button type="button" class="outline" data-smpgo="${ i }">بساز و پخش</button>
        <button type="button" class="outline" data-smpls="${ i }">نمونه‌های قبلی</button>
      </div>
      <div data-smp-list="${ i }" hidden></div>
    </details>
  </div>`;
}

export function bindSpeakerVoiceControls(container, onSaveVoice) {
  const root = container || document;
  root.querySelectorAll('select[data-sv-sel]').forEach(sel => {
    sel.onchange = () => {
      const idx = sel.dataset.svSel;
      const wrap = sel.closest('.vsel-wrap');
      const inp = wrap ? wrap.querySelector(`input[data-sv="${ idx }"]`) : null;
      if (sel.value === '__other__') {
        if (inp) {
          inp.style.display = 'block';
          inp.focus();
        }
      } else {
        if (inp)
          inp.style.display = 'none';
        onSaveVoice(idx, sel.value);
      }
    };
  });
  root.querySelectorAll('input[data-sv]').forEach(inp => {
    inp.onchange = () => {
      onSaveVoice(inp.dataset.sv, inp.value.trim());
    };
  });
}

export function getLineVoiceWarning(model, speakerName) {
  const spk = (S.P.speakers || []).find(s => s.name === speakerName);
  const voice = spk && spk.voice ? spk.voice : 'george';
  const m = modelById(model);
  if (m && m.voices && m.voices.length > 0) {
    if (!m.voices.some(v => v.name === voice)) {
      return `مدل ${ model } صدای «${ voice }» رو نداره؛ صدای گوینده رو عوض کن`;
    }
  }
  return '';
}

export async function confirmEstimate(params = {}) {
  const req = {};
  if (params.scene) req.scene = params.scene;
  if (params.image) req.image = params.image;
  if (params.id) req.id = params.id;
  if (params.langs) req.langs = params.langs;
  if (params.model) req.model = params.model;

  const est = await api('/api/tts/estimate', req);
  const models = (est.by_model || []).map(m => m.model);
  const modelStr = models.length === 1 ? `(مدل ${ models[0] })` : models.length > 1 ? `(مدل‌های ${ models.join('، ') })` : '';
  const costStr = (est.cost_usd != null) ? `حدود $${ est.cost_usd }` : 'قیمت نامعلوم';
  let msg = `${ fa(est.lines) } خط، ${ fa(est.chars) } حرف، ${ costStr } ${ modelStr }`.trim();
  if (est.problems > 0) {
    msg += `\n${ fa(est.problems) } خط به دلیل مشکل صدا نادیده گرفته می‌شود.`;
  }
  return await askConfirm(msg, params.actionLabel || 'تأیید');
}
