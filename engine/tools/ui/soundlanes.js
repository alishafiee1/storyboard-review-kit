
import { esc, fa } from './core.js';

export const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
export const sec = v => fa(Number(v).toFixed(1).replace(".", "٫"));

export function dialogueSpan(list, delay) {
  const rows = list || [];
  if (!rows.length) return null;
  const start = delay + (Number(rows[0].start) || 0);
  const end = delay + Math.max(...rows.map(r => (Number(r.start) || 0) + (Number(r.dur) || 0)));
  return { start, end, len: Math.max(0.2, end - start) };
}

export function sfxLen(r, lengths) {
  if (r.loop) return Math.max(0.4, (r.shotDur || 1) - r.at);
  const n = lengths[r.file] ?? lengths[String(r.file).replace(/\.[^.]+$/, "")];
  return Math.max(0.3, Number(n) || 1.5);
}

export function autoDuration(st) {
  const ends = [];
  for (const lang of ["fa", "en"]) {
    const sp = dialogueSpan(st.voices[lang], Number(st.voice_timing[lang]?.at) || 0);
    if (sp) ends.push([lang, sp.end]);
  }
  st.sfx.forEach((r, i) => ends.push(["sfx:" + i, r.at + sfxLen(r, st.lengths)]));
  const latest = Math.max(st.baseDur || 0.5, ...ends.map(e => e[1]), 0.5);
  if (st.dur_from && st.dur_from !== "latest") {
    const hit = ends.find(e => e[0] === st.dur_from);
    if (hit) return { dur: hit[1], ends, latest };
  }
  return { dur: latest, ends, latest };
}

export function shownDuration(st) {
  if (st.shot_dur != null) return Math.max(0.2, Number(st.shot_dur));
  return autoDuration(st).dur;
}

export function snapTime(st, t, skip) {
  if (!st.snap) return t;
  const marks = [0, shownDuration(st)];
  for (const lang of ["fa", "en"]) {
    const sp = dialogueSpan(st.voices[lang], Number(st.voice_timing[lang]?.at) || 0);
    if (sp && skip !== lang) marks.push(sp.start, sp.end);
  }
  st.sfx.forEach((r, i) => {
    if (skip !== "sfx:" + i) marks.push(r.at, r.at + sfxLen(r, st.lengths));
  });
  let best = t, dist = 0.12;
  for (const m of marks) {
    const d = Math.abs(m - t);
    if (d < dist) { dist = d; best = m; }
  }
  return best;
}

function wave(canvas, url, cache) {
  if (!url || !canvas) return;
  const draw = buf => {
    const c = canvas.getContext("2d");
    const w = canvas.width = Math.max(40, canvas.clientWidth || 80);
    const h = canvas.height = Math.max(16, canvas.clientHeight || 28);
    c.clearRect(0, 0, w, h);
    c.fillStyle = "rgba(40,50,40,.45)";
    const data = buf.getChannelData(0);
    const step = Math.max(1, Math.floor(data.length / w));
    for (let x = 0; x < w; x++) {
      let m = 0;
      for (let i = 0; i < step; i++) m = Math.max(m, Math.abs(data[x * step + i] || 0));
      const bh = Math.max(1, m * h);
      c.fillRect(x, (h - bh) / 2, 1, bh);
    }
  };
  if (cache[url]) { draw(cache[url]); return; }
  fetch(url).then(r => r.arrayBuffer()).then(b => new AudioContext().decodeAudioData(b)).then(buf => { cache[url] = buf; draw(buf); }).catch(() => {});
}

export function drawLanes(st) {
  const dur = shownDuration(st);
  const span = Math.max(dur, autoDuration(st).latest, 0.5);
  const px = st.zoom;
  const tl = st.tl;
  let width = Math.max(640, span * px, (tl.parentElement && tl.parentElement.clientWidth) || 0);
  tl.style.width = width + "px";
  width = Math.max(width, tl.offsetWidth || 0);
  const x = t => (t / span) * width;
  const ticks = [];
  const step = span <= 8 ? 1 : Math.ceil(span / 8);
  for (let t = 0; t <= span + 1e-6; t += step)
    ticks.push("<span class=\"sndtick\" style=\"left:" + x(t) + "px\">" + fa(String(t).replace(".", "٫")) + "</span>");
  const laneBtn = id => "<button type=\"button\" class=\"outline\" data-mute=\"" + id + "\">" + (st.mute[id] ? "صدا‌دار" : "بی‌صدا") + "</button>"
    + "<button type=\"button\" class=\"outline\" data-solo=\"" + id + "\">" + (st.solo === id ? "همه" : "تنها") + "</button>";
  const block = (cls, key, start, len, label, fadeIn, fadeOut) =>
    "<div class=\"sndblk " + cls + (st.sel === key ? " sel" : "") + "\" data-key=\"" + key + "\" style=\"left:" + x(start) + "px;width:" + Math.max(18, x(len)) + "px\">"
    + "<i class=\"sndfade in\" data-fade=\"in\" data-key=\"" + key + "\" style=\"width:" + Math.max(6, x(fadeIn || 0)) + "px\"></i>"
    + "<canvas></canvas><span>" + esc(label) + "</span>"
    + "<i class=\"sndfade out\" data-fade=\"out\" data-key=\"" + key + "\" style=\"width:" + Math.max(6, x(fadeOut || 0)) + "px\"></i></div>";
  let html = "<div class=\"sndlane ruler\">" + ticks.join("") + "</div>";
  html += "<div class=\"sndlane\"><span class=\"sndname\">نمایش تصویر · " + sec(dur) + " ثانیه</span><div class=\"sndshot\" style=\"position:absolute;left:0;top:8px;height:28px;width:" + x(dur) + "px;background:#eef1ea;border:1px solid var(--line)\"></div></div>";
  for (const lang of ["fa", "en"]) {
    const vt = st.voice_timing[lang] || {};
    const sp = dialogueSpan(st.voices[lang], Number(vt.at) || 0);
    const title = lang === "fa" ? "دیالوگ فارسی" : "دیالوگ انگلیسی";
    html += "<div class=\"sndlane\" data-lane=\"" + lang + "\"><span class=\"sndname\">" + title + " " + laneBtn(lang) + "</span>";
    if (sp) html += block("voice", lang, sp.start, sp.len, (st.voices[lang][0].file || title), vt.fade_in, vt.fade_out);
    html += "</div>";
  }
  for (const lane of [1, 2]) {
    html += "<div class=\"sndlane\" data-lane=\"s" + lane + "\"><span class=\"sndname\">افکت‌های صوتی " + fa(String(lane)) + " " + laneBtn("s" + lane) + "</span>";
    st.sfx.forEach((r, i) => {
      if ((r.lane || 1) !== lane) return;
      html += block(lane === 2 ? "alt" : "", "sfx:" + i, r.at, sfxLen(r, st.lengths), r.file, r.fade_in, r.fade_out);
    });
    html += "</div>";
  }
  html += "<i class=\"sndplayhead\" style=\"left:" + x(st.head || 0) + "px\"></i>";
  html += "<i class=\"sndend\" data-end title=\"پایان تصویر\" style=\"left:" + x(dur) + "px\"></i>";
  tl.innerHTML = html;
  tl.querySelectorAll(".sndblk").forEach(el => {
    const key = el.dataset.key;
    let url = "";
    if (key === "fa" || key === "en") url = (st.voices[key][0] || {}).url || "";
    else url = st.urls[st.sfx[+key.slice(4)].file] || "";
    wave(el.querySelector("canvas"), url, st.waves);
  });
}
