import { api, esc, fa, fail } from './core.js';
/* Card 056: sound effects of one picture on a timeline as long as that picture. Opened from the picture menu. */

const STYLE = [
"dialog.sndt { width:min(1040px,94vw); }",
"dialog.sndt .sndhead { display:flex; justify-content:space-between; align-items:flex-start; gap:16px; }",
"dialog.sndt .sndhead img { margin-left:42px; width:220px; aspect-ratio:16/9; object-fit:cover; border:1px solid var(--line); }",
"dialog.sndt { position:relative; }",
"dialog.sndt .sndx { position:absolute; top:8px; left:8px; z-index:2; }",
"dialog.sndt .sndtl { position:relative; direction:ltr; margin:18px 8px 8px; border:1px solid var(--line); background:var(--paper); overflow:hidden; }",
"dialog.sndt .sndtick { position:absolute; top:0; bottom:0; border-left:1px solid var(--line); color:var(--ink-muted); font-size:12px; padding-top:2px; }",
"dialog.sndt .sndblk { position:absolute; height:36px; border:1px solid #a9b79e; background:#dde3d6; border-radius:7px; display:flex; align-items:center; justify-content:center; padding:0 8px; cursor:grab; font-size:13px; white-space:nowrap; overflow:hidden; touch-action:none; }",
"dialog.sndt .sndtl, dialog.sndt .sndtl *, dialog.sndt.snd-dragging, dialog.sndt.snd-dragging *:not(input):not(textarea):not(select) { -webkit-user-select:none; user-select:none; }",
"dialog.sndt input, dialog.sndt textarea { -webkit-user-select:text; user-select:text; }",
"dialog.sndt .sndblk.alt { background:#f3e4dc; border-color:#d7b3a4; }",
"dialog.sndt .sndplayhead { position:absolute; top:0; bottom:0; width:2px; background:#b5523a; pointer-events:none; }",
"dialog.sndt .sndrow, dialog.sndt .sndcols { display:grid; grid-template-columns:1.3fr 1fr 1.5fr 1fr 1.3fr .7fr; gap:8px; align-items:center; padding:8px 0; }",
"dialog.sndt .sndrow { border-top:1px solid var(--line); }",
"dialog.sndt .sndcols { color:var(--ink-muted); font-size:13px; }",
"dialog.sndt .snddelay { display:flex; align-items:center; gap:6px; justify-content:center; }",
"dialog.sndt .sndrow input[type=range] { width:100%; }",
"dialog.sndt .sndadd { display:flex; gap:8px; align-items:center; margin-top:8px; }",
"dialog.sndt footer { display:flex; gap:8px; align-items:center; margin-top:14px; }",
"dialog.sndt .sp { flex:1; }"
].join("");

let OPEN = null;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const sec = v => fa(Number(v).toFixed(1).replace(".", "٫"));

function stopPlay(st) {
  if (!st) return;
  st.playing = false;
  cancelAnimationFrame(st.raf);
  clearTimeout(st.endTimer);
  (st.timers || []).forEach(clearTimeout);
  (st.audios || []).forEach(a => { try { a.pause(); } catch (e) {} });
  st.timers = [];
  st.audios = [];
  const head = st.el.querySelector(".sndplayhead");
  if (head) head.style.left = "0%";
}

export async function openSoundTiming(m) {
  if (!m || OPEN) return;
  const shot = m.id;
  let d;
  try {
    d = await api("/api/sound/get", { shot });
  } catch (e) {
    fail(e);
    return;
  }
  const dur = Math.max(0.5, Number(d.dur) || 0);
  const pack = r => ({ file: r.file, base: Number(r.at) || 0, at: Number(r.at) || 0, gain_db: Number(r.gain_db || 0), loop: !!r.loop });
  let rows = (d.sfx || d.text_sfx || []).map(pack);
  const el = document.createElement("dialog");
  el.className = "dlg sndt";
  el.innerHTML = "<style>" + STYLE + "</style>"
    + "<button type=\"button\" class=\"outline sndx\" data-close aria-label=\"بستن\">×</button>"
    + "<header class=\"sndhead\"><div><h3>افکت‌های صوتی این تصویر</h3><p class=\"sub\"></p><p class=\"muted\">خط زمان به اندازهٔ طول همین تصویر است (" + sec(dur) + " ثانیه)</p></div>"
    + (m.src ? "<img src=\"" + esc(m.src) + "\" alt=\"\">" : "") + "</header>"
    + "<div class=\"sndtl\" data-tl></div>"
    + "<div class=\"sndcols\"><span>صدای انتخاب‌شده</span><span>شروع پایه</span><span>تأخیر / جابه‌جایی</span><span>زمان نهایی پخش</span><span>بلندی صدا</span><span></span></div>"
    + "<div data-rows></div>"
    + "<div class=\"sndadd\"><select data-pick></select><button type=\"button\" class=\"outline\" data-add>افزودن صدا</button></div>"
    + "<p class=\"muted\" data-msg aria-live=\"polite\"></p>"
    + "<footer><button type=\"button\" class=\"stamp\" data-play>پخش نما با این صداها</button><span class=\"sp\"></span><button type=\"button\" class=\"outline\" data-close>انصراف</button><button type=\"button\" class=\"stamp\" data-save>ذخیره</button></footer>";
  el.querySelector(".sub").textContent = (m.title ? m.title + " · " : "") + shot;
  document.body.appendChild(el);
  const st = { el, playing: false, timers: [], audios: [] };
  OPEN = st;
  const tl = el.querySelector("[data-tl]");
  const rowsBox = el.querySelector("[data-rows]");
  const pick = el.querySelector("[data-pick]");
  const msg = t => { el.querySelector("[data-msg]").textContent = t; };
  const files = d.sfx_files || [];
  pick.innerHTML = files.map(n => "<option value=\"" + esc(n) + "\">" + esc(n) + "</option>").join("") || "<option value=\"\">صدایی در کتابخانه نیست</option>";

  const draw = () => {
    const ticks = [];
    const step = dur <= 8 ? 1 : Math.ceil(dur / 8);
    for (let t = 0; t <= dur + 1e-6; t += step)
      ticks.push("<span class=\"sndtick\" style=\"left:" + ((t / dur) * 100) + "%\">" + fa(String(t).replace(".", "٫")) + "</span>");
    tl.style.height = (40 + Math.max(1, rows.length) * 48) + "px";
    tl.innerHTML = ticks.join("") + "<i class=\"sndplayhead\" style=\"left:0%\"></i>" + rows.map((r, i) => {
      const left = clamp(r.at / dur, 0, 0.72) * 100;
      return "<div class=\"sndblk" + (i % 2 ? " alt" : "") + "\" data-blk=\"" + i + "\" style=\"left:" + left + "%;top:" + (32 + i * 48) + "px;max-width:28%\">" + esc(r.file) + " · " + sec(r.at) + " ثانیه</div>";
    }).join("");
    rowsBox.innerHTML = rows.length ? rows.map((r, i) => {
      const delay = Math.round((r.at - r.base) * 10) / 10;
      return "<div class=\"sndrow\" data-i=\"" + i + "\">"
        + "<span dir=\"auto\">" + esc(r.file) + "</span>"
        + "<span>" + sec(r.base) + " ثانیه</span>"
        + "<span class=\"snddelay\"><button type=\"button\" class=\"outline\" data-delay=\"" + i + "\" data-step=\"-0.1\">−</button><span data-delaylab=\"" + i + "\">" + sec(delay) + " ثانیه</span><button type=\"button\" class=\"outline\" data-delay=\"" + i + "\" data-step=\"0.1\">+</button></span>"
        + "<label><input type=\"number\" min=\"0\" max=\"" + dur + "\" step=\"0.1\" value=\"" + r.at + "\" data-at=\"" + i + "\"></label>"
        + "<label><input type=\"range\" min=\"-24\" max=\"12\" step=\"1\" value=\"" + r.gain_db + "\" data-gain=\"" + i + "\"></label>"
        + "<span data-gainlab=\"" + i + "\">" + fa(String(r.gain_db)) + " dB</span></div>";
    }).join("") : "<p class=\"muted\">این تصویر افکت صوتی ندارد.</p>";
  };

  const setAt = (i, v) => {
    rows[i].at = Math.round(clamp(Number(v) || 0, 0, dur) * 10) / 10;
    draw();
  };

  tl.addEventListener("pointerdown", e => {
    const blk = e.target.closest("[data-blk]");
    if (!blk || (e.pointerType === "mouse" && e.button !== 0)) return;
    e.preventDefault();
    window.getSelection()?.removeAllRanges();
    const i = +blk.dataset.blk;
    const r = tl.getBoundingClientRect();
    const pointer = e.pointerId;
    el.classList.add("snd-dragging");
    // The block is redrawn on every move; capture on the timeline, which stays in place.
    tl.setPointerCapture(pointer);
    const move = ev => { if (ev.pointerId === pointer) setAt(i, ((ev.clientX - r.left) / r.width) * dur); };
    const up = ev => {
      if (ev && ev.pointerId !== pointer) return;
      tl.removeEventListener("pointermove", move);
      tl.removeEventListener("pointerup", up);
      tl.removeEventListener("pointercancel", up);
      tl.removeEventListener("lostpointercapture", up);
      el.removeEventListener("close", finish);
      el.classList.remove("snd-dragging");
      if (tl.hasPointerCapture(pointer)) tl.releasePointerCapture(pointer);
    };
    const finish = () => up(null);
    tl.addEventListener("pointermove", move);
    tl.addEventListener("pointerup", up);
    tl.addEventListener("pointercancel", up);
    tl.addEventListener("lostpointercapture", up);
    el.addEventListener("close", finish);
    move(e);
  });
  tl.addEventListener("selectstart", e => e.preventDefault());
  tl.addEventListener("dragstart", e => e.preventDefault());
  el.addEventListener("change", e => {
    const at = e.target.closest("[data-at]");
    if (at) setAt(+at.dataset.at, at.value);
  });
  el.addEventListener("click", e => {
    const b = e.target.closest("[data-delay]");
    if (!b) return;
    const i = +b.dataset.delay;
    setAt(i, rows[i].at + Number(b.dataset.step));
  });
  el.addEventListener("input", e => {
    const g = e.target.closest("[data-gain]");
    if (!g) return;
    rows[+g.dataset.gain].gain_db = Number(g.value) || 0;
    const lab = el.querySelector("[data-gainlab=\"" + g.dataset.gain + "\"]");
    if (lab) lab.textContent = fa(String(rows[+g.dataset.gain].gain_db)) + " dB";
  });
  el.querySelector("[data-add]").onclick = () => {
    const file = pick.value;
    if (!file) return;
    rows.push({ file, base: 0, at: 0, gain_db: 0, loop: false });
    draw();
  };

  const play = () => {
    stopPlay(st);
    st.playing = true;
    const t0 = performance.now();
    const head = tl.querySelector(".sndplayhead");
    const tick = now => {
      if (!st.playing) return;
      const t = (now - t0) / 1000;
      if (head) head.style.left = clamp(t / dur, 0, 1) * 100 + "%";
      if (t < dur) st.raf = requestAnimationFrame(tick);
    };
    st.raf = requestAnimationFrame(tick);
    rows.forEach(r => {
      const url = (d.urls || {})[r.file];
      if (!url) return;
      const start = () => {
        const a = new Audio(url);
        a.volume = clamp(Math.pow(10, (r.gain_db || 0) / 20), 0, 1);
        st.audios.push(a);
        a.play().catch(() => {});
      };
      if (r.at <= 0.02) start();
      else st.timers.push(setTimeout(start, r.at * 1000));
    });
    st.endTimer = setTimeout(() => stopPlay(st), dur * 1000 + 400);
  };

  el.querySelector("[data-play]").onclick = play;
  el.querySelector("[data-save]").onclick = async () => {
    try {
      const sfx = rows.filter(r => r.file).map(r => ({ file: r.file, at: clamp(r.at, 0, dur), gain_db: r.gain_db, ...(r.loop ? { loop: true } : {}) }));
      d = await api("/api/sound/save", { shot, sfx });
      rows = (d.sfx || []).map(pack);
      draw();
      msg("ذخیره شد");
    } catch (e) {
      msg(e.message || String(e));
    }
  };
  const close = () => { stopPlay(st); el.close(); };
  el.querySelectorAll("[data-close]").forEach(b => { b.onclick = close; });
  el.addEventListener("cancel", e => { e.preventDefault(); close(); });
  el.addEventListener("close", () => { stopPlay(st); el.remove(); OPEN = null; });
  draw();
  el.showModal();
}
