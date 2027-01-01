import { api } from './core.js';
import { reload } from './panels.js';
/* Names of the chosen edit style and picture style in the top bar. The picture style (style_default) is picked from the list of engine/styles. */
const $ = s => document.getElementById(s);
/* Persian display text for some picture styles. The option value stays s.name so saved settings keep working. */
const STYLE_LABEL_FA = { 'cinematic': 'سینمایی', 'flat-vector': 'برداری ساده', 'watercolor': 'آبرنگی' };
const styleLabel = s => STYLE_LABEL_FA[s.name] || s.name;
async function refresh() {
  const e = $('stEdit'), sel = $('stImg');
  if (!e || !sel)
    return;
  try {
    const [cat, st] = await Promise.all([api('/api/fx/catalog', {}), api('/api/styles', {})]);
    const es = (cat.styles || []).find(s => s.id === cat.edit_style);
    e.textContent = es ? 'ادیت: ' + es.title_fa : '';
    sel.replaceChildren(new Option('سبک تصویر: —', ''), ...st.styles.map(s => new Option('سبک تصویر: ' + styleLabel(s), s.name)));
    sel.value = st.default || '';
  } catch (er) {
    e.textContent = '';
  }
}
export function boot_stylebar() {
  const sel = $('stImg');
  if (sel)
    sel.addEventListener('change', async () => {
      try {
        await api('/api/settings', { style_default: sel.value });
        await reload();
      } finally {
        refresh();
      }
    });
  window.addEventListener('edit-style-changed', refresh);
  setTimeout(refresh, 0);
}
