import { $, api, esc, fa, fail, toast, toastAct, askConfirm } from './core.js';
import { reload } from './panels.js';
import { undo } from './drawer.js';
/* The reply of the AI inside the chat: the answer, the cost, the diff preview (green + / red -), the file moves with checkboxes,
   and «اعمال» / «رد». Nothing is written before the confirm. */
const DEST_FA = { music: 'موسیقی (audio/music)', sfx: 'افکت (audio/sfx)', videos: 'ویدیوها (videos/)', scenario: 'سناریو (تبدیل با هوش مصنوعی)', keep: 'همان‌جا بماند' };
const destFa = to => DEST_FA[to] || (String(to).startsWith('image:') ? 'تصویر ' + String(to).slice(6) : to);
export const diffHtml = diff => esc(diff).split('\n').map((l, i) => {
  const k = i < 2 && /^(\+\+\+|---)/.test(l) ? 'hd' : l[0] === '+' ? 'add' : l[0] === '-' ? 'del' : l.startsWith('@@') ? 'hunk' : '';
  return `<span class="aid ${ k }">${ l || ' ' }</span>`;
}).join('');
export function proposalEl(p, run) {
  const box = document.createElement('div');
  const cost = Number(p.cost_usd) || 0;
  const ch = p.changes || [], mv = p.moves || [];
  box.className = 'aim bot';
  box.innerHTML = `<div class="aitext" dir="auto">${ esc(p.answer_fa || '') }</div><small class="muted aicost">هزینه: حدود $${ cost.toFixed(4) }</small>`
    + (ch.length ? `<div class="aiprev"><b>پیش‌نمایش تغییر</b>${ ch.map(c => `<div class="aifile"><bdi dir="ltr">${ esc(c.path) }</bdi><pre dir="ltr" class="aidiff">${ diffHtml(c.diff || '') }</pre></div>`).join('') }</div>` : '')
    + (mv.length ? `<ul class="aimoves" data-help="aiMoves">${ mv.map((m, i) => `<li><label><input type="checkbox" data-aimv="${ i }"${ m.to === 'keep' ? '' : ' checked' }> <bdi dir="ltr">${ esc(m.file) }</bdi> ← ${ esc(destFa(m.to)) }</label><small class="muted">${ esc(m.why_fa || '') }</small></li>`).join('') }</ul>` : '')
    + (ch.length || mv.length ? `<div class="airow2"><button type="button" class="vpill" data-aiapply="1" data-help="aiApply">${ mv.length && !ch.length ? 'اعمال انتخاب‌شده‌ها' : 'اعمال' }</button><button type="button" class="vpill o" data-aidiscard="1" data-help="aiDiscard">رد</button></div>` : '');
  const done = msg => {
    box.querySelectorAll('button').forEach(b => b.disabled = true);
    box.querySelector('.airow2')?.insertAdjacentHTML('beforeend', `<small class="muted">${ esc(msg) }</small>`);
  };
  const lock = on => box.querySelectorAll('[data-aiapply],[data-aidiscard]').forEach(x => x.disabled = on);
  box.onclick = async e => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    if (b.dataset.aidiscard) {
      lock(true);
      try {
        await api('/api/ai/discard', { id: p.id });
        done('رد شد');
      } catch (er) {
        lock(false);
        fail(er);
      }
    } else if (b.dataset.aiapply) {
      const idx = [...box.querySelectorAll('[data-aimv]')].filter(c => c.checked).map(c => +c.dataset.aimv);
      if (!ch.length && !idx.length) return toast('چیزی انتخاب نشده');
      lock(true);
      const mvTxt = `${ idx.length === 1 ? '۱ فایل جابه‌جا شود؟' : fa(idx.length) + ' فایل جابه‌جا شوند؟' } (از inbox با «برگردان ارسال» برمی‌گردد)`;
      const what = ch.length ? 'این تغییر روی ' + ch.map(c => c.path).join('، ') + ' نوشته شود؟ با «برگردان» برمی‌گردد.' + (idx.length ? ' ' + mvTxt + ' (جابه‌جایی‌ها با «برگردان» برنمی‌گردند)' : '') : mvTxt;
      if (!await askConfirm(what, 'اعمال')) return lock(false);
      try {
        const r = await api('/api/ai/apply', mv.length ? { id: p.id, moves: idx } : { id: p.id });
        done('اعمال شد');
        await reload();
        const moved = `${ fa(r.moved || 0) } فایل جابه‌جا شد`;
        if (ch.length)
          toastAct('تغییر هوش مصنوعی اعمال شد' + (mv.length ? ' · ' + moved : ''), 'برگردان', () => undo());
        else
          toast(moved);
        for (const f of r.convert_next || []) {
          const nb = document.createElement('button');
          nb.type = 'button';
          nb.className = 'vpill o';
          nb.dataset.help = 'aiConvertNext';
          nb.innerHTML = `تبدیل با هوش مصنوعی: <bdi dir="ltr">${ esc(f) }</bdi>`;
          nb.onclick = () => { nb.disabled = true; run({ job: 'convert', inbox_file: f }, 'تبدیل ' + f); };
          box.append(nb);
        }
      } catch (er) {
        lock(false);
        fail(er);
      }
    }
  };
  return box;
}
