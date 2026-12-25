import { api, askConfirm, esc, fail, toast } from './core.js';
import { openTabDialog } from './tabdlg.js';
import { buildExport } from './exportpane.js';
import { openFlowPanel } from './flow_panel.js';
import { openVoicesDialog } from './voicesdlg.js';
import { projectsPane } from './projectspane.js';
import { aiPane } from './aipane.js';
import { openAiChat } from './aichat.js';
import { reload } from './panels.js';
import { updatePane, onUpdateClick } from './updater.js';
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
  fetch('/api/projects').then(r => r.json()).then(r => {
    const b = p.querySelector('.vcard bdi');
    if (r && r.current && b && b.textContent === '.' && b.isConnected)
      b.textContent = r.current;
  }).catch(() => {});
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
    // a kit story (scene headers) replaces story.txt only after the server asks and the user confirms; any other text goes to inbox/
    msg.textContent = '…';
    let r = await api('/api/scenario/upload', { name: f.name, text });
    if (r.kind === 'confirm') {
      if (!(await askConfirm('سناریوی فعلی با این فایل جایگزین شود؟ (یک پشتیبان ساخته می‌شود و با «برگردان» برمی‌گردد)'))) {
        msg.textContent = '';
        return;
      }
      r = await api('/api/scenario/upload', { name: f.name, text, replace: true });
    }
    if (r.kind === 'story') {
      msg.textContent = `سناریو جایگزین شد (${ r.scenes } صحنه)`;
      await reload();
    } else
    {
      msg.textContent = 'فایل در inbox ذخیره شد ';
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'vpill';
      b.textContent = 'تبدیل با هوش مصنوعی';
      b.onclick = () => openAiChat({ job: 'convert', payload: { inbox_file: String(r.path || '').split(/[\\/]/).pop() } });
      msg.append(b);
    }
  } catch (er) {
    msg.textContent = '';
    fail(er);
  }
}
const stylePane = async p => {
  p.innerHTML = '<h3>سبک ادیت</h3><p class="muted" data-testid="style-msg" role="status">…</p><div data-testid="style-list"></div>';
  const msg = p.querySelector('[data-testid="style-msg"]'), list = p.querySelector('[data-testid="style-list"]');
  const draw = (styles, cur) => {
    list.innerHTML = styles.filter(s => s.status === 'active').map(s => `<div class="vcard" data-style="${ esc(s.id) }"><div class="pkrow vr"><b class="grow">${ esc(s.title_fa) }<br><span class="muted">${ esc(s.description_fa || s.title_en || '') }</span></b><button type="button" class="vpill${ s.id === cur ? ' o' : '' }" data-testid="style-pick-${ esc(s.id) }" data-help="tdPickStyle" data-pick="${ esc(s.id) }">${ s.id === cur ? '✓ انتخاب‌شده' : 'انتخاب' }</button></div>${ s.sample_url ? `<video controls muted playsinline preload="metadata" src="${ esc(s.sample_url) }" style="max-width:100%"></video>` : '' }</div>`).join('');
    msg.textContent = cur ? '' : 'هنوز سبکی برای پروژه انتخاب نشده';
  };
  try {
    const cat = await api('/api/fx/catalog', {});
    let cur = cat.edit_style || '';
    draw(cat.styles, cur);
    p.onclick = async e => {
      const b = e.target.closest('[data-pick]');
      if (!b)
        return;
      try {
        cur = (await api('/api/fx/edit_style', { style: b.dataset.pick })).edit_style;
        draw(cat.styles, cur);
        window.dispatchEvent(new Event('edit-style-changed'));
        toast('سبک ادیت ذخیره شد');
      } catch (er) {
        fail(er);
      }
    };
  } catch (er) {
    msg.textContent = String(er.message || er);
  }
};
const TABS = [
  { id: 'style', label: 'سبک ادیت', help: 'tdTabStyle', render: stylePane },
  { id: 'projects', label: 'پروژه‌ها', help: 'tdTabProjects', render: projectsPane },
  { id: 'flow', label: 'ساخت با Flow', help: 'tdTabFlow', render: flowPane },
  { id: 'export', label: 'خروجی برای ادیتور', help: 'tdTabExport', render: buildExport },
  { id: 'services', label: 'سرویس‌ها و کلیدها', help: 'tdTabServices', render: servicesPane },
  { id: 'ai', label: 'هوش مصنوعی', help: 'tdTabAi', render: p => aiPane(p, openServices) },
  { id: 'folders', label: 'پوشه‌ها و فایل‌ها', help: 'tdTabFolders', render: foldersPane },
  { id: 'update', label: 'به‌روزرسانی', help: 'tdTabUpdate', render: updatePane }
];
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
    onUpdateClick(b);
}
export function openToolsDialog(tab) {
  DLG = openTabDialog({ id: D, title: 'ابزارها', tabs: TABS, tab, onClick });
  return DLG;
}
