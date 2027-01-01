
import { clamp, shownDuration } from './soundlanes.js';

export function stopPlay(st) {
  if (!st) return;
  st.playing = false;
  cancelAnimationFrame(st.raf);
  clearTimeout(st.endTimer);
  (st.timers || []).forEach(clearTimeout);
  (st.audios || []).forEach(a => { try { a.pause(); } catch (e) {} });
  st.timers = [];
  st.audios = [];
}

function audible(st, lane) {
  if (st.solo) return st.solo === lane;
  return !st.mute[lane];
}

function schedule(st, url, at, gain, fadeIn, fadeOut, len) {
  if (!url) return;
  const start = () => {
    const a = new Audio(url);
    const vol = clamp(Math.pow(10, (gain || 0) / 20), 0, 1);
    a.volume = fadeIn > 0 ? 0 : vol;
    st.audios.push(a);
    a.play().catch(() => {});
    if (fadeIn > 0) {
      const t0 = performance.now();
      const up = () => {
        const p = clamp((performance.now() - t0) / (fadeIn * 1000), 0, 1);
        a.volume = vol * p;
        if (p < 1 && !a.paused) requestAnimationFrame(up);
      };
      requestAnimationFrame(up);
    }
    if (fadeOut > 0 && len > fadeOut) {
      st.timers.push(setTimeout(() => {
        const t0 = performance.now();
        const down = () => {
          const p = clamp((performance.now() - t0) / (fadeOut * 1000), 0, 1);
          a.volume = vol * (1 - p);
          if (p < 1 && !a.paused) requestAnimationFrame(down);
          else { try { a.pause(); } catch (e) {} }
        };
        requestAnimationFrame(down);
      }, (len - fadeOut) * 1000));
    }
  };
  if (at <= 0.02) start();
  else st.timers.push(setTimeout(start, at * 1000));
}

export function playShot(st) {
  stopPlay(st);
  st.playing = true;
  const dur = shownDuration(st);
  const t0 = performance.now();
  const tick = now => {
    if (!st.playing) return;
    const t = (now - t0) / 1000;
    st.head = t;
    const head = st.tl.querySelector(".sndplayhead");
    if (head) head.style.left = (t / Math.max(dur, 0.5)) * (st.tl.clientWidth) + "px";
    if (t < dur) st.raf = requestAnimationFrame(tick);
  };
  st.raf = requestAnimationFrame(tick);
  for (const lang of ["fa", "en"]) {
    if (st.preview !== "both" && st.preview !== lang) continue;
    if (!audible(st, lang)) continue;
    const vt = st.voice_timing[lang] || {};
    if (vt.mute) continue;
    for (const v of st.voices[lang] || []) {
      const at = (Number(vt.at) || 0) + (Number(v.start) || 0);
      if (at >= dur) continue;
      schedule(st, v.url, at, vt.gain_db, Number(vt.fade_in) || 0, Number(vt.fade_out) || 0, Math.min(v.dur || 1, dur - at));
    }
  }
  st.sfx.forEach(r => {
    const lane = "s" + (r.lane || 1);
    if (!audible(st, lane) || r.mute || r.at >= dur) return;
    schedule(st, st.urls[r.file], r.at, r.gain_db, Number(r.fade_in) || 0, Number(r.fade_out) || 0, Math.max(0.2, dur - r.at));
  });
  st.endTimer = setTimeout(() => stopPlay(st), dur * 1000 + 300);
}

export function audition(url) {
  if (!url) return;
  const a = new Audio(url);
  a.play().catch(() => {});
  setTimeout(() => { try { a.pause(); } catch (e) {} }, 4000);
}
