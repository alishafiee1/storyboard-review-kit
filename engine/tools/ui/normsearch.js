/* Small search helpers (card 036): normalise text so Arabic ي/ك match Persian ی/ک, Latin is case-insensitive, diacritics and extra spaces do not matter. */
export function norm(s) {
  return String(s == null ? '' : s).toLowerCase()
    .replace(/[يى]/g, 'ی').replace(/ك/g, 'ک')
    .replace(/[ً-ٰٟـ]/g, '').replace(/\s+/g, ' ').trim();
}
/* true when the query is empty or is inside any of the names */
export function matches(query, names) {
  const q = norm(query);
  return !q || names.some(n => norm(n).includes(q));
}
