// soft-snap-start
/* Snap when this close to the aligned position, above or below, as a share of the picture block height. */
const SNAP_RANGE = 0.30;
export function softSnapTarget(top, blocks) {
  let best = null, distance = Infinity;
  for (const b of blocks) {
    const d = Math.abs(b.top - top);
    if (d <= b.height * SNAP_RANGE && d < distance) {
      best = b;
      distance = d;
    }
  }
  return best;
}
// soft-snap-end

/* The list of pictures scrolls freely. After a manual scroll ends, it settles gently only near a picture. */
export function createSoftScroll(h) {
  /* The top is used because it is where the buttons and keys already place each block. */
  let softScroll = null, softTimer = 0, softHeld = false;
  function cancelSoftSnap() {
    clearTimeout(softTimer);
    softScroll = null;
    softHeld = false;
  }
  function scheduleSoftSnap() {
    clearTimeout(softTimer);
    if (softScroll && !softHeld)
      softTimer = setTimeout(settleList, 150);
  }
  function manualScroll(hold = false) {
    const list = h.list();
    if (!softScroll)
      softScroll = { start: list.scrollTop, moved: false };
    if (hold)
      softHeld = true;
    h.unlock();
    scheduleSoftSnap();
  }
  function settleList() {
    const state = softScroll, list = h.list();
    softScroll = null;
    if (!state || !list.clientHeight || h.playing() || (!state.moved && Math.abs(list.scrollTop - state.start) < 1))
      return;
    const lr = list.getBoundingClientRect(), top = list.scrollTop, max = list.scrollHeight - list.clientHeight;
    const blocks = h.blocks().map(x => {
      const r = x.el.getBoundingClientRect();
      return { i: x.i, top: Math.max(0, Math.min(max, r.top - lr.top + top)), height: r.height };
    });
    /* the very top can hold a warning above the first picture: leave it readable */
    const target = top <= 1 ? null : softSnapTarget(top, blocks);
    h.unlock();
    h.settle(target, top);
  }
  const list = h.list();
  list.addEventListener('wheel', e => {
    if (!e.ctrlKey && e.deltaY && Math.abs(e.deltaY) >= Math.abs(e.deltaX))
      manualScroll();
  }, { passive: true });
  list.addEventListener('touchstart', e => {
    if (e.touches.length === 1)
      manualScroll(true);
  }, { passive: true });
  list.addEventListener('pointerdown', e => {
    if (e.pointerType !== 'touch' && e.target === list)
      manualScroll(true);
  }, { passive: true });
  const release = e => {
    if (e.pointerType === 'touch' || e.touches && e.touches.length || !softHeld)
      return;
    softHeld = false;
    scheduleSoftSnap();
  };
  for (const type of ['touchend', 'touchcancel', 'pointerup', 'pointercancel'])
    window.addEventListener(type, release, { passive: true });
  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || !['PageUp', 'PageDown', 'Home', 'End'].includes(e.key) || !h.keyboard())
      return;
    const t = e.target;
    if (['SELECT', 'TEXTAREA', 'INPUT'].includes(t.tagName) || t.isContentEditable || document.querySelector('dialog[open]'))
      return;
    manualScroll();
  });
  list.addEventListener('scroll', () => {
    if (softScroll) {
      softScroll.moved = true;
      scheduleSoftSnap();
    }
  }, { passive: true });
  return { cancel: cancelSoftSnap };
}


export const reducedMotion = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
