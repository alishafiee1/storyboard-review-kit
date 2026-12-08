import { S } from './state.js';
import {
  $,
  $$,
  TT,
  api,
  askAlert,
  askConfirm,
  audio,
  esc,
  fa,
  fail,
  matchFilter,
  matchSearch,
  modelById,
  modelOpts,
  pollJob,
  sample,
  voiceOpts
} from './core.js';
import {
  bindSpeakerVoiceControls,
  confirmEstimate,
  renderVoiceProblems,
  speakerVoiceControl
} from './voicecheck.js';
import {
  render,
  toneKnown,
  unknownTones
} from './render.js';
import {
  blockByBid,
  chrome,
  show,
  showNear
} from './player.js';
import { closeDrawer } from './drawer.js';
import {
  openComposer,
  openEditor,
  openSayEditor
} from './editors.js';
import { redrawPrompt } from './prompts.js';
import { redrawVoicesDialog } from './voicesdlg.js';
import { galleryFilter } from './gallery.js';
/* Speaker/voice datalists and list warnings (the voices dialog itself is voicesdlg.js), tone/label lists, lightbox, filter and reload(). */
export function speakersTab() {
  const used = {};
  S.P.scenes.forEach(s => s.blocks.forEach(b => b.items.forEach(i => {
    if (i.k === 'say')
      used[i.sp] = (used[i.sp] || 0) + 1;
  })));
  const known = new Set((S.P.speakers || []).map(s => s.name)), unknown = Object.keys(used).filter(n => !known.has(n));
  $('#spkl').innerHTML = (S.P.speakers || []).map(s => `<option value="${ esc(s.name) }">`).join('');
  $('#voicel').innerHTML = (S.P.voices || []).map(v => `<option value="${ v }">`).join('');
  redrawVoicesDialog();
  const ut = unknownTones();
  $$('#list .msg.tonewarn').forEach(x => x.remove());
  if (ut.size)
    $('#list').insertAdjacentHTML('afterbegin', `<div class="msg tonewarn">لحن ناشناخته (توی voices/voice-config.json نیست و برچسبی نمی‌فرسته): ${ [...ut].map(([t, n]) => esc(t) + ' (' + n + ')').join('، ') }</div>`);
  if (unknown.length && !$('#list .msg.spkwarn'))
    $('#list').insertAdjacentHTML('afterbegin', `<div class="msg spkwarn">گوینده‌ای که توی فهرست نیست: ${ unknown.map(esc).join('، ') } — منو ← «صداها و گوینده‌ها» رو ببین.</div>`);
}
export function toneList() {
  $('#tonel').innerHTML = (S.P.tts.tones || []).map(t => `<option value="${ esc(t.fa) }">`).join('');
}
export function labelList() {
  const L = new Set(['گگ']);
  S.P.scenes.forEach(s => s.blocks.forEach(b => b.items.forEach(i => {
    if (i.label)
      L.add(i.label);
  })));
  $('#lbll').innerHTML = [...L].map(l => `<option value="${ esc(l) }">`).join('');
}
/* the big picture / video sits in the browser's top layer, so it also shows above an open dialog (the prompt card) */
function openLb() {
  const lb = $('#lb');
  lb.classList.remove('hide');
  if (lb.showPopover && !lb.matches(':popover-open'))
    lb.showPopover();
}
export function lightbox(src, name) {
  $('#lb video').pause();
  $('#lb video').classList.add('hide');
  $('#lb img').classList.remove('hide');
  $('#lb img').src = src;
  $('#lb div').textContent = name;
  openLb();
}
export function playVideo(src, name) {
  audio.pause();
  const v = $('#lb video');
  $('#lb img').classList.add('hide');
  v.classList.remove('hide');
  v.src = src;
  $('#lb div').textContent = name;
  openLb();
  v.play().catch(() => {
  });
}
function closeLb() {
  $('#lb video').pause();
  $('#lb').classList.add('hide');
  if ($('#lb').matches(':popover-open'))
    $('#lb').hidePopover();
}
/* the filter and the search box decide which blocks can be reached; the block on show is kept until you move on, so choosing a version
   under a filter does not make the picture vanish under your hands (`force` = the filter itself just changed) */
let FILTERING = false;
const matches = (b, m, q) => matchSearch({ b, m, sc: S.P.scenes.find(s => s.blocks.includes(b)) }, q, S.qf);
export function filt(force) {
  if (FILTERING)
    return;
  FILTERING = true;
  const v = S.filter, q = S.q.trim().toLowerCase();
  const all = S.BL.flatMap(b => b.images);
  $$('figure.shot').forEach(f => {
    const m = all.find(x => x.id === f.dataset.id);
    f.classList.toggle('hide', !matchFilter(m, v));
  });
  S.BL.forEach((b, i) => {
    const hide = (v !== 'all' && !(b.images.length && $$('#b' + i + ' figure.shot:not(.hide)').length)) || !b.images.some(m => matches(b, m, q)) && !(!b.images.length && matches(b, null, q));
    $('#b' + i).classList.toggle('hide', hide && (force || i !== S.cur));
  });
  FILTERING = false;
  galleryFilter();
  if (force && $('#b' + S.cur) && $('#b' + S.cur).classList.contains('hide'))
    showNear(S.cur);
  else if (S.BL.length)
    chrome();
}
export async function reload(localOnly) {
  const here = $('#b' + S.cur), abid = here && here.dataset.bid, was = S.cur, actJ = here ? [...here.querySelectorAll('.it')].findIndex(x => x.classList.contains('cur')) : -1, fields = () => $$('textarea[data-key],input[data-key]'), drafts = fields().filter(t => t.value !== t.dataset.orig).map(t => [
      t.dataset.key,
      t.value
    ]);
  const open = $$('[data-key^="panel:"]:not(.hide)').map(e => e.dataset.key);
  if (localOnly !== true)
    S.P = await (await fetch('/api/project?book=' + (S.book || 'story'))).json();
  render();
  const at = blockByBid(abid);
  if (at >= 0 && !$('#b' + at).classList.contains('hide'))
    show(at, actJ >= 0 ? actJ : undefined);
  else
    showNear(at >= 0 ? at : Math.min(was, S.BL.length - 1));
  S.RELOADS++;
  open.forEach(k => {
    const e = document.querySelector(`[data-key="${ k }"]`);
    if (e)
      e.classList.remove('hide');
  });
  drafts.forEach(([k, v]) => {
    let t = document.querySelector(`[data-key="${ k }"]`);
    if (!t && k.startsWith('line:')) {
      const [, scene, ln, key, op] = k.split(':');
      const sec = document.querySelector(`section[data-scene="${ scene }"]`);
      const host = op === 'add_en' ? sec && [...sec.querySelectorAll(`[data-aden="${ ln }"]`)].map(b => b.parentElement)[0] : sec && [...sec.querySelectorAll('.v')].find(x => x.dataset.ln === ln && x.dataset.k === key);
      if (host)
        t = openEditor(host, {
          scene,
          ln: +ln,
          key,
          old: op === 'add_en' ? '' : host.dataset.old,
          op
        });
    }
    if (!t && /^say[ntx]+:/.test(k)) {
      const [, scene, ln] = k.split(':');
      const host = [...document.querySelectorAll(`section[data-scene="${ scene }"] .v`)].find(x => x.dataset.ln === ln && x.dataset.k === 'speaker');
      if (host) {
        openSayEditor(host.closest('.it'), {
          scene,
          ln: +ln
        });
        t = document.querySelector(`[data-key="${ k }"]`);
      }
    }
    if (!t && (k.startsWith('add:') || k.startsWith('addname:') || k.startsWith('addlabel:') || k.startsWith('addtone:'))) {
      const [, scene, after, kind] = k.split(':');
      const sc3 = document.querySelector(`section[data-scene="${ scene }"]`), bar = sc3 && (sc3.querySelector(`.addbar[data-after="${ after }"]`) || [...sc3.querySelectorAll('.v')].filter(x => x.dataset.ln === after).map(x => x.closest('.it'))[0]);
      if (bar) {
        const c = openComposer(bar, {
          scene,
          after: +after,
          kind
        });
        t = k.startsWith('add:') ? c && c.ta : k.startsWith('addname:') ? c && c.nm : k.startsWith('addtone:') ? c && c.tn : c && c.lb;
      }
    }
    if (t) {
      const hb = t.closest('.nbox,.pr');
      if (hb)
        hb.matches('dialog') ? hb.open || hb.showModal() : hb.classList.remove('hide');
      t.value = v;
      t.dispatchEvent(new Event('input'));
    }
  });
  redrawPrompt();
}
export function boot_panels() {
  $('#lb').onclick = closeLb;
  $('#lb video').onclick = e => e.stopPropagation();
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !$('#lb').classList.contains('hide')) {
      closeLb();
      e.preventDefault();
    }
  });
}
