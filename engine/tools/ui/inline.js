import {
  api,
  askAlert,
  askConfirm,
  fail,
  lineRef,
  onLeave
} from './core.js';
import {
  SPK
} from './render.js';
import { reload } from './panels.js';
import { S } from './state.js';
import { askDelete } from './editors.js';
/* In-place editing: the reading element itself becomes editable (same font, size, colour, padding) - only a caret appears. */
const ONE = ['speaker', 'tone', 'label'];
const txt = v => v.innerText.replace(/\n$/, '');
const caret = (v, all) => {
  const r = document.createRange(), s = getSelection();
  r.selectNodeContents(v);
  if (!all)
    r.collapse(false);
  s.removeAllRanges();
  s.addRange(r);
};
const words = k => k === 'speaker' ? (S.P.speakers || []).map(s => s.name) : k === 'tone' ? ((S.P.tts || {}).tones || []).map(t => t.fa) : [];
/* a light suggestion list under the element (speaker and tone) */
function suggest(v, k) {
  let box = null, act = -1, list = [];
  const hide = () => {
    if (box)
      box.remove();
    box = null;
    act = -1;
  };
  const accept = w => {
    v.textContent = w;
    caret(v);
    hide();
    v.dispatchEvent(new Event('input'));
  };
  const show = () => {
    const t = txt(v).trim();
    list = words(k).filter(w => t && w !== t && w.includes(t)).sort((a, b) => b.startsWith(t) - a.startsWith(t)).slice(0, 6);
    hide();
    if (!list.length)
      return;
    const r = v.getBoundingClientRect();
    box = document.createElement('div');
    box.className = 'sugg';
    box.dir = 'rtl';
    box.style.cssText = `top:${ r.bottom + scrollY + 2 }px;right:${ document.documentElement.clientWidth - r.right - scrollX }px`;
    list.forEach(w => {
      const o = document.createElement('div');
      o.textContent = w;
      o.onmousedown = e => {
        e.preventDefault();
        accept(w);
      };
      box.append(o);
    });
    document.body.append(box);
  };
  const gen = v._gen;  // listeners of an earlier edit of the same node do nothing
  v.addEventListener('input', () => v._gen === gen && show());
  v.addEventListener('keydown', e => {
    if (v._gen !== gen || e.isComposing || !box && e.key !== 'Tab')
      return;
    const t = txt(v);
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      act = (act + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length;
      [...box.children].forEach((o, i) => o.classList.toggle('on', i === act));
    } else if (e.key === 'Enter' && act >= 0 && !e.isComposing) {
      e.preventDefault();
      e.stopImmediatePropagation();
      accept(list[act]);
    } else if (e.key === 'Tab' && t.trim()) {
      const m = act >= 0 ? list[act] : words(k).find(n => n.startsWith(t) && n !== t);
      if (m) {
        e.preventDefault();
        accept(m);
      }
    }
  }, true);
  v.addEventListener('blur', () => v._gen === gen && hide());
  return hide;
}
export function openInline(v) {
  if (v.isContentEditable)
    return;
  const k = v.dataset.k, sec = v.closest('section[data-scene]'), scene = sec.dataset.scene, ln = +v.dataset.ln;
  const it = v.closest('.it'), SAY = ['speaker', 'tone', 'say'].includes(k);
  const nmEl = it && it.querySelector('.nm'), tnEl = it && it.querySelector('.tn'), txEl = it && it.querySelector('.fa .v');
  if (SAY && !txEl) {
    askAlert('برای ویرایش دیالوگ، زبان «فا» باید روشن باشد (دکمهٔ فا/EN بالای صفحه).');
    return;
  }
  const old = v.dataset.old, html = v.innerHTML, start = k === 'tone' && !old ? v.dataset.def || '' : old;
  const O = SAY && {
    name: nmEl.dataset.old,
    tone: tnEl.dataset.old,
    text: txEl.dataset.old
  };
  const gen = v._gen = (v._gen || 0) + 1, live = () => v._gen === gen && v.isContentEditable;  // reopening the node must not wake the old listeners
  let saving = false;
  v.textContent = start;
  v.contentEditable = 'plaintext-only';
  if (v.contentEditable !== 'plaintext-only')
    v.contentEditable = 'true';
  v.spellcheck = false;
  v.classList.add('editing');
  v.dataset.key = `inl:${ scene }:${ ln }:${ k }`;
  v.dataset.orig = start;
  v.focus();
  caret(v, ONE.includes(k));
  const hide = k === 'speaker' || k === 'tone' ? suggest(v, k) : () => {};
  const done = restore => {
    hide();
    v.contentEditable = 'false';
    v.removeAttribute('contenteditable');
    v.classList.remove('editing');
    delete v.dataset.key;
    delete v.dataset.orig;
    if (restore)
      v.innerHTML = html;
    getSelection().removeAllRanges();
  };
  const plain = s => {
    s = ONE.includes(k) ? s.replace(/\s*\n\s*/g, ' ') : s;
    document.execCommand('insertText', false, s);
  };
  v.addEventListener('paste', e => {
    if (!live())
      return;
    e.preventDefault();
    plain(e.clipboardData.getData('text/plain'));
  });
  v.addEventListener('drop', e => {
    if (!live())
      return;
    e.preventDefault();
    plain(e.dataTransfer ? e.dataTransfer.getData('text/plain') : '');
  });
  const save = async () => {
    if (!live() || saving)
      return;
    saving = true;
    const val = txt(v), nv = ONE.includes(k) ? val.trim() : val;
    v._keep = true;
    try {
      if (SAY) {
        const N = {
          name: k === 'speaker' ? nv : O.name,
          tone: k === 'tone' ? nv : O.tone,
          text: k === 'say' ? val : O.text
        };
        if (!N.text.trim()) {
          if (await askDelete(scene, ln, 'say', O.text, txEl.dataset.hasen === '1'))
            return;
          return;
        }
        if (!N.name)
          return askAlert('اسم گوینده را بنویس.');
        if (k === 'speaker' && N.name !== O.name && !SPK()[N.name] && !(await askConfirm(`گویندهٔ جدید «${ N.name }» ساخته بشه؟ رنگ و صدای خودش رو می‌گیره.`, 'بساز')))
          return;
        await api('/api/line', {
          ...lineRef(scene, ln),
          op: 'say',
          old: O,
          new: N
        });
      } else {
        const op = k === 'label' ? 'label' : 'edit';
        if (op === 'edit' && !val.trim()) {
          if (k === 'env')
            return askAlert('محیط حذف‌شدنی نیست؛ متن جدید بنویس.');
          await askDelete(scene, ln, k, old, v.dataset.hasen === '1');
          return;
        }
        await api('/api/line', {
          ...lineRef(scene, ln),
          old,
          new: nv,
          op
        });
      }
      v.dataset.orig = val;
      await reload();
    } catch (e) {
      fail(e);
    } finally {
      v._keep = false;
      saving = false;
    }
  };
  v.addEventListener('keydown', e => {
    if (!live() || e.isComposing)
      return;
    if (e.key === 'Escape') {
      e.preventDefault();
      done(true);
    } else if (e.key === 'Enter' && !e.isComposing && (!e.shiftKey || ONE.includes(k))) {
      e.preventDefault();
      save();
    }
  });
  onLeave(v, async () => {
    if (!live() || saving)
      return;
    if (txt(v) === start || !txt(v).trim())
      done(true);
    else
      await save();
  });
  return v;
}
