/* Look: font size and colour theme, saved in localStorage and set on <html> (review.html applies them before first paint). */
const FONTS = [['s', 'کوچک'], ['m', 'معمولی'], ['l', 'بزرگ']];
const THEMES = [['paper', 'کاغذی', '#F3EEE4'], ['light', 'روشن', '#FFFFFF'], ['dim', 'کم‌نور', '#2B313B'], ['dark', 'تیره', '#121316'], ['hc', 'کنتراست بالا', '#000000']];
const get = (k, d) => { try { return localStorage.getItem(k) || d; } catch (e) { return d; } };
const put = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } };
export function applyLook() {
  const h = document.documentElement, f = get('fontSize', 'm'), t = get('theme', 'paper');
  h.classList.remove('font-s', 'font-m', 'font-l');
  h.classList.add('font-' + (FONTS.some(x => x[0] === f) ? f : 'm'));
  h.dataset.theme = THEMES.some(x => x[0] === t) ? t : 'paper';
}
export function buildLook(box) {
  const f = get('fontSize', 'm'), t = get('theme', 'paper');
  box.innerHTML = `<h4>ظاهر</h4>
    <div class="look-seg" role="radiogroup" aria-label="اندازهٔ نوشته" data-help="lookfont">${FONTS.map(([k, n]) =>
      `<label><input type="radio" name="lookfont" value="${k}"${k === f ? ' checked' : ''}>${n}</label>`).join('')}</div>
    <div class="look-sw" data-help="looktheme">${THEMES.map(([k, n, c]) =>
      `<button type="button" data-help="looktheme" data-theme-pick="${k}" aria-pressed="${k === t}"><i style="background:${c}"></i>${n}</button>`).join('')}</div>`;
  box.querySelectorAll('input[name=lookfont]').forEach(i => i.addEventListener('change', () => { put('fontSize', i.value); applyLook(); }));
  box.querySelectorAll('[data-theme-pick]').forEach(b => b.addEventListener('click', () => {
    put('theme', b.dataset.themePick);
    applyLook();
    box.querySelectorAll('[data-theme-pick]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  }));
}
