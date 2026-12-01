/* Pure helpers for the gallery drop line: one position = one line, and no line where a drop changes nothing. */
/* list = [{id, scene, el}] in reading order */
export function normTile(t, list) {
  if (!t || t.scene || t.before)
    return t;
  const i = list.findIndex(x => x.id === t.id), n = list[i + 1];
  return i >= 0 && n && n.scene === list[i].scene ? { id: n.id, before: true, el: n.el } : t;
}
export function tileNoop(t, ids, list) {
  const pos = (ids || []).map(id => list.findIndex(x => x.id === id));
  if (!t || !pos.length || pos.some(p => p < 0))
    return false;
  const s = pos[0], e = pos[pos.length - 1], sc = list[s].scene;
  if (pos.some((p, k) => p !== s + k || list[p].scene !== sc))
    return false;
  const nx = list[e + 1], endsScene = !nx || nx.scene !== sc;
  if (t.scene)
    return t.scene === sc && endsScene;
  const i = list.findIndex(x => x.id === t.id);
  if (i >= s && i <= e)
    return true;
  return t.before ? i === e + 1 && !endsScene : false;
}
/* secs = [{id, el}] scenes in order (without scene-00) */
export function normScene(t, secs, own) {
  if (!t)
    return t;
  const i = secs.findIndex(x => x.id === t.id);
  if (i >= 0 && !t.before && secs[i + 1])
    t = { sec: secs[i + 1].el, el: secs[i + 1].el, id: secs[i + 1].id, before: true };
  if (own) {
    const o = secs.findIndex(x => x.id === own);
    if (t.id === own || t.before && o >= 0 && secs[o + 1] && secs[o + 1].id === t.id)
      return null;
  }
  return t;
}

/* edge auto-scroll while dragging: a rAF loop scrolls `g` faster the closer the pointer is to its top/bottom edge.
   st = the drag state (holds lx/ly/raf); onScroll() re-targets the drop line; alive() says whether the drag is still going. */
export function edgeScroll(st, g, onScroll, alive) {
  if (st.raf)
    return;
  const tick = () => {
    st.raf = 0;
    if (!alive())
      return;
    const r = g.getBoundingClientRect(), Z = 60;
    const k = st.ly < r.top + Z ? -(Z - (st.ly - r.top)) / Z : st.ly > r.bottom - Z ? (Z - (r.bottom - st.ly)) / Z : 0;
    if (!k)
      return;
    const top = g.scrollTop;
    g.scrollBy(0, Math.sign(k) * Math.round(4 + 18 * Math.min(1, Math.abs(k))));
    if (g.scrollTop === top)  // already at the end: stop; the next pointer move starts it again
      return;
    onScroll();
    st.raf = requestAnimationFrame(tick);
  };
  st.raf = requestAnimationFrame(tick);
}
export function stopEdgeScroll(st) {
  if (st.raf)
    cancelAnimationFrame(st.raf);
  st.raf = 0;
}
