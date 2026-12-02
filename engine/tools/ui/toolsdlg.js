import { api, askConfirm, esc, fail, toast } from './core.js';
import { openTabDialog } from './tabdlg.js';
import { buildExport } from './exportpane.js';
import { openFlowPanel } from './flow_panel.js';
import { openVoicesDialog } from './voicesdlg.js';
import { projectsPane } from './projectspane.js';
import { aiPane } from './aipane.js';
import { reload } from './panels.js';
/* «ابزارها»: one dialog, one tab per tool. To add a tool, add one entry to TABS. */
const D = 'toolsDlg';
let DLG = null;
// the single place that opens the services and keys screen
const openServices = () => {
  DLG && DLG.close();
  openVoicesDialog('key');
};
const FOLDERS = [
  ['project', 'پوشهٔ پروژه', '.'], ['images', 'پوشهٔ تصویرها', 'images'], ['audio', 'پوشهٔ صداها', 'audio'],
  ['voices', 'پوشهٔ فایل‌های صدا و کاتالوگ', 'voices'], ['inbox', 'پوشهٔ inbox', 'inbox'], ['docs', 'پوشهٔ docs', 'docs'],
  ['scenario', 'فایل سناریو', 'scenario/story.txt'], ['reference', 'فایل رفرنس‌ها', 'scenario/reference.txt'], ['prompts', 'فایل پرامپت‌ها', 'prompts/prompts.txt']
];
const flowPane = p => {
  p.innerHTML = `<h3>ساخت با Flow</h3><p>تصویرها را از روی پرامپت‌های پروژه با Flow می‌سازد.</p><p class="muted">پنل Flow می‌گوید کدام تصویرها مانده و چه چیزی ساخته شده.</p>
    <div class="pkrow vr"><button type="button" class="vpill" data-help="tdFlow" data-t="flow">باز کردن پنل Flow</button></div>`;
};
const servicesPane = p => {
  p.innerHTML = `<h3>سرویس‌ها و کلیدها</h3><p>کلید سرویس صدا و مدل پیش‌فرض را اینجا تنظیم کن.</p>
    <div class="pkrow vr"><button type="button" class="vpill" data-help="tdServices" data-t="services">باز کردن سرویس‌ها</button></div>`;
};
const foldersPane = p => {
  p.innerHTML = `<h3>پوشه‌ها و فایل‌ها</h3>` + FOLDERS.map(([k, l, rel]) => `<div class="vcard"><div class="pkrow vr"><b class="grow">${ l }<br><bdi dir="ltr" class="muted">${ esc(rel) }</bdi></b><button type="button" class="vpill o" data-help="tdOpen" data-open="${ k }">باز کردن</button></div></div>`).join('') + `<div class="vcard"><div class="pkrow vr"><b class="grow">آپلود سناریو<br><span class="muted">فایل متنی سناریو را انتخاب کن</span></b><button type="button" class="vpill" id="tdUpload" data-help="tdUpload" data-t="upload">آپلود سناریو</button><input type="file" id="tdUpFile" accept=".txt,.md,text/plain" hidden></div><p class="muted" data-upl role="status"></p></div>`;
  p.querySelector('#tdUpFile').addEventListener('change', e => uploadScenario(p, e.target));
};
async function uploadScenario(p, inp) {
  const f = inp.files && inp.files[0], msg = p.querySelector('[data-upl]');
  inp.value = '';
  if (!f)
    return;
  try {
    const text = await f.text();
    if (!text.trim()) {
      msg.textContent = 'فایل خالی است';
      return;
    }
    if (text.includes('\ufffd')) {
      msg.textContent = 'این فایل UTF-8 نیست؛ آن را با کدگذاری UTF-8 ذخیره کن و دوباره بفرست';
      return;
    }
    // a kit story (scene headers) replaces story.txt, so ask first; any other text only goes to inbox/
    if (/^=== scene-\d{2,3} \|/m.test(text) && !(await askConfirm('سناریوی فعلی با این فایل جایگزین شود؟ (یک پشتیبان ساخته می‌شود و با «برگرد» برمی‌گردد)')))
      return;
    msg.textContent = '…';
    const r = await api('/api/scenario/upload', { name: f.name, text });
    if (r.kind === 'story') {
      msg.textContent = `سناریو جایگزین شد (${ r.scenes } صحنه)`;
      await reload();
    } else
      msg.textContent = 'فایل در inbox ذخیره شد؛ تبدیل خودکار با هوش مصنوعی در مرحلهٔ بعد اضافه می‌شود';
  } catch (er) {
    msg.textContent = '';
    fail(er);
  }
}
const updatePane = async p => {
  let ver = '';
  try {
    const r = await fetch('/api/settings');
    if (!r.ok)
      throw new Error('settings');
    ver = (await r.json()).version || '';
  } catch (e) {
    ver = '';
  }
  p.innerHTML = `<h3>به‌روزرسانی</h3>${ ver ? `<p>نسخهٔ نصب‌شده: <bdi dir="ltr" data-ver>${ esc(ver) }</bdi></p>` : '<p class="muted">نسخهٔ نصب‌شده خوانده نشد</p>' }
    <div class="pkrow vr"><button type="button" class="vpill o" data-help="tdCheck" data-t="check">بررسی نسخهٔ تازه</button><button type="button" class="vpill" data-help="tdUpdate" data-t="update">به‌روزرسانی</button></div>
    <p class="muted" data-upmsg role="status"></p><pre data-upout hidden style="max-height:240px;overflow:auto;direction:ltr;text-align:left;white-space:pre-wrap"></pre>`;
};
const TABS = [
  { id: 'projects', label: 'پروژه‌ها', help: 'tdTabProjects', render: projectsPane },
  { id: 'flow', label: 'ساخت با Flow', help: 'tdTabFlow', render: flowPane },
  { id: 'export', label: 'خروجی برای ادیتور', help: 'tdTabExport', render: buildExport },
  { id: 'services', label: 'سرویس‌ها و کلیدها', help: 'tdTabServices', render: servicesPane },
  { id: 'ai', label: 'هوش مصنوعی', help: 'tdTabAi', render: p => aiPane(p, openServices) },
  { id: 'folders', label: 'پوشه‌ها و فایل‌ها', help: 'tdTabFolders', render: foldersPane },
  { id: 'update', label: 'به‌روزرسانی', help: 'tdTabUpdate', render: updatePane }
];
async function update(root, btn, check) {
  const msg = root.querySelector('[data-upmsg]'), out = root.querySelector('[data-upout]'), bs = [...root.querySelectorAll('[data-t=check],[data-t=update]')];
  if (!check && !(await askConfirm('کیت به‌روز بشود؟ فایل‌های ابزار جایگزین می‌شوند.', 'به‌روزرسانی')))
    return;
  bs.forEach(b => b.disabled = true);
  msg.textContent = '…';
  try {
    const r = await api('/api/update', { check });
    if (check) {
      msg.textContent = r.up_to_date ? 'به‌روز است' : `نسخهٔ ${ r.latest } آماده است`;
    } else {
      out.hidden = false;
      out.textContent = r.output || '';
      msg.textContent = r.ok ? (r.restart ? 'برای اعمال، پنجرهٔ سرور را ببند و دوباره اجرا کن' : 'به‌روز است') : 'به‌روزرسانی انجام نشد';
    }
  } catch (e) {
    msg.textContent = '';
    fail(e);
  } finally {
    bs.forEach(b => b.disabled = false);
  }
}
async function onClick(e, b, d) {
  const root = b.closest('.vpane');
  if (b.dataset.t === 'upload')
    root.querySelector('#tdUpFile').click();
  else if (b.dataset.open) {
    try {
      await api('/api/open', { target: b.dataset.open });
      toast('باز شد');
    } catch (er) {
      fail(er);
    }
  } else if (b.dataset.t === 'flow') {
    d.close();
    openFlowPanel();
  } else if (b.dataset.t === 'services')
    openServices();
  else if (b.dataset.t === 'check' || b.dataset.t === 'update')
    update(root, b, b.dataset.t === 'check');
}
export function openToolsDialog(tab) {
  DLG = openTabDialog({ id: D, title: 'ابزارها', tabs: TABS, tab, onClick });
  return DLG;
}
