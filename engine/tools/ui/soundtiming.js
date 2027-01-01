
import { api, esc, fa, fail } from './core.js';
import { clamp, sec, drawLanes, shownDuration, autoDuration, snapTime, sfxLen, dialogueSpan } from './soundlanes.js';
import { stopPlay, playShot, audition } from './soundplay.js';

const STYLE = '\ndialog.sndt { width:min(1120px,96vw); max-height:94vh; }\ndialog.sndt .sndhead { display:flex; justify-content:space-between; align-items:flex-start; gap:16px; }\ndialog.sndt .sndhead img { margin-left:42px; width:180px; aspect-ratio:16/9; object-fit:cover; border:1px solid var(--line); }\ndialog.sndt { position:relative; }\ndialog.sndt .sndx { position:absolute; top:8px; left:8px; z-index:2; }\ndialog.sndt .sndbar, dialog.sndt .snddur, dialog.sndt .sndadd, dialog.sndt .sndinsp { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-top:10px; }\ndialog.sndt .sndscroll { overflow:auto; border:1px solid var(--line); background:var(--paper); margin-top:8px; }\ndialog.sndt .sndtl { position:relative; direction:ltr; min-width:100%; }\ndialog.sndt .sndlane { position:relative; height:46px; border-top:1px solid var(--line); }\ndialog.sndt .sndlane.ruler { height:26px; }\ndialog.sndt .sndname { position:absolute; right:0; top:4px; z-index:3; background:var(--paper); padding:2px 6px; font-size:12px; direction:rtl; pointer-events:none; }\ndialog.sndt .sndname button { pointer-events:auto; }\ndialog.sndt .sndtick { position:absolute; top:0; bottom:0; border-left:1px solid var(--line); color:var(--ink-muted); font-size:11px; padding-top:2px; }\ndialog.sndt .sndblk { position:absolute; top:6px; height:34px; border:1px solid #a9b79e; background:#dde3d6; border-radius:7px; overflow:hidden; cursor:grab; font-size:12px; touch-action:none; }\ndialog.sndt .sndblk.voice { background:#e7e1d2; border-color:#c9bda3; }\ndialog.sndt .sndblk.alt { background:#f3e4dc; border-color:#d7b3a4; }\ndialog.sndt .sndblk.sel { outline:2px solid #b5523a; }\ndialog.sndt .sndblk canvas { position:absolute; inset:0; width:100%; height:100%; opacity:.7; pointer-events:none; }\ndialog.sndt .sndblk span { position:relative; z-index:1; padding:0 8px; white-space:nowrap; }\ndialog.sndt .sndfade { position:absolute; top:0; width:8px; height:100%; cursor:ew-resize; z-index:2; background:rgba(0,0,0,.08); }\ndialog.sndt .sndfade.in { left:0; } dialog.sndt .sndfade.out { right:0; }\ndialog.sndt .sndplayhead { position:absolute; top:0; bottom:0; width:2px; background:#b5523a; pointer-events:none; z-index:4; }\ndialog.sndt .sndend { position:absolute; top:0; bottom:0; width:8px; margin-left:-4px; background:#3d6b4f; cursor:ew-resize; z-index:5; touch-action:none; }\ndialog.sndt .sndtl, dialog.sndt .sndtl *, dialog.sndt.snd-dragging, dialog.sndt.snd-dragging *:not(input) { -webkit-user-select:none; user-select:none; }\ndialog.sndt input, dialog.sndt textarea, dialog.sndt select { -webkit-user-select:text; user-select:text; }\ndialog.sndt .sndlib { max-height:140px; overflow:auto; border:1px solid var(--line); margin-top:6px; }\ndialog.sndt .sndlib div { display:flex; gap:8px; align-items:center; padding:4px 8px; border-top:1px solid var(--line); }\ndialog.sndt footer { display:flex; gap:8px; align-items:center; margin-top:12px; }\ndialog.sndt .sp { flex:1; }\ndialog.sndt label { display:flex; gap:4px; align-items:center; }\n';

let OPEN = null;

function snapshot(st) {
  return JSON.stringify({ sfx: st.sfx, voice_timing: st.voice_timing, shot_dur: st.shot_dur, dur_from: st.dur_from, mute: st.mute });
}
function pushUndo(st) {
  st.undo.push(snapshot(st));
  if (st.undo.length > 30) st.undo.shift();
}
function restore(st, raw) {
  const o = JSON.parse(raw);
  st.sfx = o.sfx; st.voice_timing = o.voice_timing; st.shot_dur = o.shot_dur; st.dur_from = o.dur_from; st.mute = o.mute;
}

function fileData(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1] || "");
    r.onerror = reject;
    r.readAsDataURL(file);
  });
}

function selected(st) {
  if (st.sel === "fa" || st.sel === "en") {
    const vt = st.voice_timing[st.sel] || (st.voice_timing[st.sel] = { at: 0, gain_db: 0, fade_in: 0, fade_out: 0 });
    const sp = dialogueSpan(st.voices[st.sel], Number(vt.at) || 0);
    return { kind: "voice", lang: st.sel, at: Number(vt.at) || 0, len: sp ? sp.len : 0, gain: Number(vt.gain_db) || 0, fade_in: Number(vt.fade_in) || 0, fade_out: Number(vt.fade_out) || 0, row: vt };
  }
  if (st.sel && st.sel.startsWith("sfx:")) {
    const r = st.sfx[+st.sel.slice(4)];
    if (!r) return null;
    return { kind: "sfx", i: +st.sel.slice(4), at: r.at, len: sfxLen(r, st.lengths), gain: r.gain_db, fade_in: Number(r.fade_in) || 0, fade_out: Number(r.fade_out) || 0, row: r };
  }
  return null;
}

function inspector(st) {
  const s = selected(st);
  const box = st.el.querySelector("[data-insp]");
  if (!s) { box.innerHTML = "<span class=\"muted\">یک صدا را روی خط زمان انتخاب کن.</span>"; return; }
  box.innerHTML = "<b>" + (s.kind === "voice" ? (s.lang === "fa" ? "دیالوگ فارسی" : "دیالوگ انگلیسی") : esc(s.row.file)) + "</b>"
    + "<label>شروع <input type=\"number\" step=\"0.1\" min=\"0\" data-start value=\"" + s.at + "\"></label>"
    + "<label>تأخیر <button type=\"button\" class=\"outline\" data-nudge=\"-0.1\">−</button><button type=\"button\" class=\"outline\" data-nudge=\"0.1\">+</button></label>"
    + "<span>طول " + sec(s.len) + " ثانیه</span>"
    + "<label>بلندی <input type=\"range\" min=\"-24\" max=\"12\" step=\"1\" data-gain value=\"" + s.gain + "\"> " + fa(String(s.gain)) + " dB</label>"
    + "<label>محو ورود <input type=\"number\" step=\"0.1\" min=\"0\" max=\"10\" data-fin value=\"" + s.fade_in + "\"></label>"
    + "<label>محو خروج <input type=\"number\" step=\"0.1\" min=\"0\" max=\"10\" data-fout value=\"" + s.fade_out + "\"></label>"
    + (s.kind === "voice" ? "<button type=\"button\" class=\"outline\" data-replace>جایگزینی فایل دیالوگ</button><input type=\"file\" accept=\"audio/*\" data-voicefile hidden>" : "<button type=\"button\" class=\"outline\" data-del>حذف</button>");
}

function library(st) {
  const q = (st.el.querySelector("[data-q]").value || "").trim().toLowerCase();
  const rows = st.lib.filter(r => !q || (r.file + " " + (r.title_fa || "")).toLowerCase().includes(q));
  st.el.querySelector("[data-lib]").innerHTML = rows.map(r =>
    "<div><span dir=\"auto\">" + esc(r.title_fa || r.file) + "</span><span class=\"sp\"></span>"
    + "<button type=\"button\" class=\"outline\" data-aud=\"" + esc(r.url) + "\">شنیدن</button>"
    + "<button type=\"button\" class=\"outline\" data-use=\"" + esc(r.file) + "\">افزودن</button></div>"
  ).join("") || "<div class=\"muted\">صدایی پیدا نشد.</div>";
}

function refresh(st) {
  drawLanes(st);
  inspector(st);
  const dur = shownDuration(st);
  st.el.querySelector("[data-dur]").value = dur.toFixed(1);
  st.el.querySelector("[data-durlab]").textContent = sec(dur) + " ثانیه";
  const mode = st.shot_dur != null ? "manual" : (st.dur_from && st.dur_from !== "latest" ? "pick" : "auto");
  st.el.querySelectorAll("[name=durmode]").forEach(r => { r.checked = r.value === mode; });
}

export async function openSoundTiming(m) {
  if (!m || OPEN) return;
  const shot = m.id;
  let d;
  try { d = await api("/api/sound/get", { shot }); }
  catch (e) { fail(e); return; }
  let lib = [];
  try { lib = ((await api("/api/sound/library", {})).library || []).filter(r => r.kind === "sfx"); } catch (e) { lib = []; }
  const el = document.createElement("dialog");
  el.className = "dlg sndt";
  el.dir = "rtl";
  el.innerHTML = "<style>" + STYLE + "</style>"
    + "<button type=\"button\" class=\"outline sndx\" data-close aria-label=\"بستن\">×</button>"
    + "<header class=\"sndhead\"><div><h3>صداهای این تصویر</h3><p class=\"sub\"></p></div>" + (m.src ? "<img src=\"" + esc(m.src) + "\" alt=\"\">" : "") + "</header>"
    + "<div class=\"snddur\"><label><input type=\"radio\" name=\"durmode\" value=\"auto\"> خودکار: پایان آخرین صدا</label>"
    + "<label><input type=\"radio\" name=\"durmode\" value=\"pick\"> بر اساس یکی از صداها</label>"
    + "<select data-from><option value=\"fa\">دیالوگ فارسی</option><option value=\"en\">دیالوگ انگلیسی</option></select>"
    + "<label>طول تصویر <input type=\"number\" step=\"0.1\" min=\"0.2\" data-dur></label><span data-durlab></span>"
    + "<button type=\"button\" class=\"outline\" data-durstep=\"-0.5\">−</button><button type=\"button\" class=\"outline\" data-durstep=\"0.5\">+</button>"
    + "<button type=\"button\" class=\"outline\" data-auto>بازگشت به طول خودکار</button></div>"
    + "<div class=\"sndbar\"><button type=\"button\" class=\"stamp\" data-play>پخش نما با این صداها</button>"
    + "<label>زبان پیش‌نمایش <select data-preview><option value=\"fa\">فارسی</option><option value=\"en\">انگلیسی</option><option value=\"both\">هر دو</option></select></label>"
    + "<label><input type=\"checkbox\" data-snap checked> چسبیدن به شروع و پایان صداها</label>"
    + "<button type=\"button\" class=\"outline\" data-zoom=\"-\">−</button><span>بزرگنمایی</span><button type=\"button\" class=\"outline\" data-zoom=\"+\">+</button></div>"
    + "<div class=\"sndscroll\"><div class=\"sndtl\" data-tl></div></div>"
    + "<div class=\"sndinsp\" data-insp></div>"
    + "<div class=\"sndadd\"><input type=\"search\" data-q placeholder=\"جستجو در کتابخانه صدا\"><button type=\"button\" class=\"outline\" data-upload>آوردن فایل از رایانه</button><input type=\"file\" accept=\"audio/*\" data-upfile hidden><span class=\"muted\">فایل در audio/sfx کپی می‌شود</span></div>"
    + "<div class=\"sndlib\" data-lib></div>"
    + "<p class=\"muted\" data-msg aria-live=\"polite\"></p>"
    + "<footer><button type=\"button\" class=\"outline\" data-undo>برگرداندن آخرین تغییر</button><span class=\"sp\"></span><button type=\"button\" class=\"outline\" data-close>انصراف</button><button type=\"button\" class=\"stamp\" data-save>ذخیره</button></footer>";
  el.querySelector(".sub").textContent = (m.title ? m.title + " · " : "") + shot;
  document.body.appendChild(el);
  const pack = r => ({ file: r.file, at: Number(r.at) || 0, gain_db: Number(r.gain_db || 0), loop: !!r.loop, fade_in: Number(r.fade_in) || 0, fade_out: Number(r.fade_out) || 0, lane: r.lane === 2 ? 2 : 1, mute: !!r.mute });
  const st = {
    el, tl: el.querySelector("[data-tl]"), shot, d, lib, urls: d.urls || {}, lengths: d.lengths || {},
    voices: d.voices || { fa: [], en: [] }, voice_timing: Object.assign({ fa: { at: 0 }, en: { at: 0 } }, d.voice_timing || {}),
    sfx: (d.sfx || d.text_sfx || []).map(pack), shot_dur: d.shot_dur ?? null, dur_from: d.dur_from || "latest",
    baseDur: Number(d.dur) || 3, zoom: 90, snap: true, preview: "fa", mute: {}, solo: "", sel: "", undo: [], waves: {}, head: 0, playing: false, timers: [], audios: []
  };
  st.sfx.forEach((r, i) => { if (!r.lane) r.lane = (i % 2) + 1; });
  const from = el.querySelector("[data-from]");
  st.sfx.forEach((r, i) => { from.insertAdjacentHTML("beforeend", "<option value=\"sfx:" + i + "\">" + esc(r.file) + "</option>"); });
  if (st.dur_from) from.value = st.dur_from;
  OPEN = st;
  const msg = t => { el.querySelector("[data-msg]").textContent = t; };
  const redraw = () => refresh(st);
  library(st);
  redraw();

  const timeAt = ev => {
    const r = { left: st.tl.getBoundingClientRect().left, width: st.tl.offsetWidth || st.tl.getBoundingClientRect().width };
    const span = Math.max(shownDuration(st), autoDuration(st).latest, 0.5);
    return clamp(((ev.clientX - r.left) / r.width) * span, 0, span + 30);
  };

  st.tl.addEventListener("pointerdown", e => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    const end = e.target.closest("[data-end]");
    const fade = e.target.closest("[data-fade]");
    const blk = e.target.closest("[data-key]");
    if (!end && !blk) return;
    e.preventDefault();
    window.getSelection()?.removeAllRanges();
    pushUndo(st);
    const pointer = e.pointerId;
    el.classList.add("snd-dragging");
    st.tl.setPointerCapture(pointer);
    const key = blk ? blk.dataset.key : "";
    if (key) st.sel = key;
    const origin = timeAt(e);
    const start0 = key && key.startsWith("sfx:") ? st.sfx[+key.slice(4)].at : (key ? Number(st.voice_timing[key]?.at) || 0 : 0);
    const move = ev => {
      if (ev.pointerId !== pointer) return;
      const t = timeAt(ev);
      if (end) { st.shot_dur = Math.round(Math.max(0.2, t) * 10) / 10; drawLanes(st); return; }
      if (fade && key) {
        const s = selected(st);
        if (!s) return;
        const edge = fade.dataset.fade;
        if (s.kind === "sfx") {
          if (edge === "in") s.row.fade_in = Math.round(clamp(t - s.row.at, 0, s.len) * 10) / 10;
          else s.row.fade_out = Math.round(clamp(s.row.at + s.len - t, 0, s.len) * 10) / 10;
        } else {
          const sp = dialogueSpan(st.voices[key], Number(s.row.at) || 0);
          if (edge === "in") s.row.fade_in = Math.round(clamp(t - (sp ? sp.start : 0), 0, s.len) * 10) / 10;
          else s.row.fade_out = Math.round(clamp((sp ? sp.end : 0) - t, 0, s.len) * 10) / 10;
        }
        drawLanes(st); return;
      }
      let next = snapTime(st, start0 + (t - origin), key);
      next = Math.round(Math.max(0, next) * 10) / 10;
      if (key.startsWith("sfx:")) st.sfx[+key.slice(4)].at = next;
      else st.voice_timing[key].at = next;
      drawLanes(st);
    };
    const up = ev => {
      if (ev && ev.pointerId !== pointer) return;
      st.tl.removeEventListener("pointermove", move);
      st.tl.removeEventListener("pointerup", up);
      st.tl.removeEventListener("pointercancel", up);
      el.classList.remove("snd-dragging");
      if (st.tl.hasPointerCapture(pointer)) st.tl.releasePointerCapture(pointer);
      redraw();
    };
    st.tl.addEventListener("pointermove", move);
    st.tl.addEventListener("pointerup", up);
    st.tl.addEventListener("pointercancel", up);
  });
  st.tl.addEventListener("selectstart", e => e.preventDefault());
  st.tl.addEventListener("dragstart", e => e.preventDefault());

  el.addEventListener("click", async e => {
    const mute = e.target.closest("[data-mute]");
    if (mute) { pushUndo(st); st.mute[mute.dataset.mute] = !st.mute[mute.dataset.mute]; redraw(); return; }
    const solo = e.target.closest("[data-solo]");
    if (solo) { st.solo = st.solo === solo.dataset.solo ? "" : solo.dataset.solo; redraw(); return; }
    const nudge = e.target.closest("[data-nudge]");
    if (nudge) {
      const s = selected(st); if (!s) return;
      pushUndo(st);
      const v = Math.round(Math.max(0, s.at + Number(nudge.dataset.nudge)) * 10) / 10;
      if (s.kind === "sfx") s.row.at = v; else s.row.at = v;
      redraw(); return;
    }
    const step = e.target.closest("[data-durstep]");
    if (step) { pushUndo(st); st.shot_dur = Math.round(Math.max(0.2, shownDuration(st) + Number(step.dataset.durstep)) * 10) / 10; redraw(); return; }
    if (e.target.closest("[data-auto]")) { pushUndo(st); st.shot_dur = null; st.dur_from = "latest"; redraw(); return; }
    const zoom = e.target.closest("[data-zoom]");
    if (zoom) { st.zoom = clamp(st.zoom + (zoom.dataset.zoom === "+" ? 30 : -30), 30, 300); redraw(); return; }
    if (e.target.closest("[data-undo]")) { const prev = st.undo.pop(); if (prev) restore(st, prev); redraw(); return; }
    const aud = e.target.closest("[data-aud]");
    if (aud) { audition(aud.dataset.aud); return; }
    const use = e.target.closest("[data-use]");
    if (use) {
      pushUndo(st);
      const lane = st.sfx.filter(r => r.lane === 1).length <= st.sfx.filter(r => r.lane === 2).length ? 1 : 2;
      st.sfx.push({ file: use.dataset.use, at: 0, gain_db: 0, loop: false, fade_in: 0, fade_out: 0, lane, mute: false });
      st.urls[use.dataset.use] = st.urls[use.dataset.use] || (st.lib.find(r => r.file === use.dataset.use) || {}).url;
      redraw(); return;
    }
    if (e.target.closest("[data-del]")) {
      const s = selected(st); if (!s || s.kind !== "sfx") return;
      pushUndo(st); st.sfx.splice(s.i, 1); st.sel = ""; redraw(); return;
    }
    if (e.target.closest("[data-replace]")) { el.querySelector("[data-voicefile]").click(); return; }
    if (e.target.closest("[data-upload]")) { el.querySelector("[data-upfile]").click(); return; }
    if (e.target.closest("[data-play]")) { playShot(st); return; }
  });

  el.addEventListener("change", async e => {
    if (e.target.matches("[data-q]")) { library(st); return; }
    if (e.target.matches("[data-snap]")) { st.snap = e.target.checked; return; }
    if (e.target.matches("[data-preview]")) { st.preview = e.target.value; return; }
    if (e.target.matches("[name=durmode]")) {
      pushUndo(st);
      if (e.target.value === "auto") { st.shot_dur = null; st.dur_from = "latest"; }
      if (e.target.value === "pick") { st.shot_dur = null; st.dur_from = from.value; }
      if (e.target.value === "manual") st.shot_dur = shownDuration(st);
      redraw(); return;
    }
    if (e.target.matches("[data-from]")) { pushUndo(st); st.shot_dur = null; st.dur_from = from.value; redraw(); return; }
    if (e.target.matches("[data-dur]")) { pushUndo(st); st.shot_dur = Math.max(0.2, Number(e.target.value) || 0.2); redraw(); return; }
    const s = selected(st);
    if (s && e.target.matches("[data-start]")) { pushUndo(st); s.row.at = Math.max(0, Number(e.target.value) || 0); redraw(); return; }
    if (s && e.target.matches("[data-fin]")) { pushUndo(st); s.row.fade_in = Math.max(0, Number(e.target.value) || 0); redraw(); return; }
    if (s && e.target.matches("[data-fout]")) { pushUndo(st); s.row.fade_out = Math.max(0, Number(e.target.value) || 0); redraw(); return; }
    if (e.target.matches("[data-upfile]") && e.target.files[0]) {
      const f = e.target.files[0];
      try {
        const up = await api("/api/sound/upload", { kind: "sfx", name: f.name, data: await fileData(f) });
        pushUndo(st);
        const lane = st.sfx.filter(r => (r.lane || 1) === 1).length <= st.sfx.filter(r => r.lane === 2).length ? 1 : 2;
        st.sfx.push({ file: up.file, at: 0, gain_db: 0, loop: false, fade_in: 0, fade_out: 0, lane, mute: false });
        st.urls[up.file] = "/audio/sfx/" + up.file;
        msg("فایل در audio/sfx کپی شد");
        redraw();
      } catch (err) { msg(err.message || String(err)); }
      return;
    }
    if (e.target.matches("[data-voicefile]") && e.target.files[0]) {
      const s = selected(st);
      if (!s || s.kind !== "voice") return;
      const line = (st.voices[s.lang][0] || {}).id;
      if (!line) { msg("برای این زبان فایل دیالوگ نیست"); return; }
      try {
        d = await api("/api/sound/replace_voice", { shot, lang: s.lang, line, name: e.target.files[0].name, data: await fileData(e.target.files[0]) });
        st.voices = d.voices || st.voices;
        st.lengths = d.lengths || st.lengths;
        msg("فایل دیالوگ عوض شد");
        redraw();
      } catch (err) { msg(err.message || String(err)); }
    }
  });
  el.addEventListener("input", e => {
    if (e.target.matches("[data-q]")) library(st);
    const s = selected(st);
    if (s && e.target.matches("[data-gain]")) { s.row.gain_db = Number(e.target.value) || 0; }
  });

  el.querySelector("[data-save]").onclick = async () => {
    try {
      const sfx = st.sfx.filter(r => r.file).map(r => ({
        file: r.file, at: Math.max(0, r.at), gain_db: r.gain_db, lane: r.lane || 1,
        ...(r.loop ? { loop: true } : {}),
        ...(r.fade_in ? { fade_in: r.fade_in } : {}),
        ...(r.fade_out ? { fade_out: r.fade_out } : {}),
        ...((r.mute || st.mute["s" + (r.lane || 1)]) ? { mute: true } : {})
      }));
      const vt = JSON.parse(JSON.stringify(st.voice_timing));
      for (const lang of ["fa", "en"]) {
        vt[lang] = vt[lang] || {};
        if (st.mute[lang]) vt[lang].mute = true;
      }
      d = await api("/api/sound/save", { shot, sfx, shot_dur: st.shot_dur, dur_from: st.dur_from && st.dur_from !== "latest" ? st.dur_from : null, voice_timing: vt });
      st.sfx = (d.sfx || []).map(pack);
      st.shot_dur = d.shot_dur ?? null;
      st.dur_from = d.dur_from || "latest";
      st.voice_timing = Object.assign({ fa: { at: 0 }, en: { at: 0 } }, d.voice_timing || {});
      msg("ذخیره شد");
      redraw();
    } catch (err) { msg(err.message || String(err)); }
  };
  const close = () => { stopPlay(st); el.close(); };
  el.querySelectorAll("[data-close]").forEach(b => { b.onclick = close; });
  el.addEventListener("cancel", e => { e.preventDefault(); close(); });
  el.addEventListener("close", () => { stopPlay(st); el.remove(); OPEN = null; });
  el.showModal();
  redraw();
}
