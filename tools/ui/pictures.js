import { api, askConfirm, fail, toast } from './core.js';
import { reload } from './panels.js';
import { S } from './state.js';
/* Deleting an empty picture slot (no picture, versions, prompt or lines): the marker leaves story.txt; Ctrl+Z brings it back. */
export const isEmptySlot = (m, b) => !!m && !m.src && !(m.versions && m.versions.length) && !m.prompt && !m.off && !(m.archived && m.archived.length) && !!b && b.images.length === 1 && !b.items.length;
export const blockOfImg = m => S.BL.find(b => b.images.includes(m));
export function boot_pictures() {
  document.addEventListener('click', async e => {
    const t = e.target.closest('[data-idel]');
    if (!t)
      return;
    const id = t.closest('figure.shot')?.dataset.id;
    if (!id || !(await askConfirm('این جای خالی حذف شود؟', 'حذف')))
      return;
    try {
      await api('/api/delslot', { id });
      await reload();
      toast('جای خالی حذف شد');
    } catch (err) {
      fail(err);
    }
  });
}
