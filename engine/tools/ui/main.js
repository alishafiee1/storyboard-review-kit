/* Entry point of the page: every file is a module; the code that used to run while the scripts loaded now runs here, in the same order, once all modules exist. */
import { applyLook } from './look.js';
import { S } from './state.js';
import { audio } from './core.js';
import { LA } from './render.js';
import { boot_core } from './core.js';
import { boot_drawer } from './drawer.js';
import { boot_render } from './render.js';
import { boot_versions } from './versions.js';
import { boot_pictures } from './pictures.js';
import { boot_backups } from './backups.js';
import { boot_dialogs } from './dialogs.js';
import { boot_prompts } from './prompts.js';
import { boot_voicesdlg } from './voicesdlg.js';
import { boot_panels } from './panels.js';
import { boot_player } from './player.js';
import { boot_gallery } from './gallery.js';
import { boot_select } from './select.js';
import { boot_aichat } from './aichat.js';
import { boot_topmore } from './topmore.js';
import { boot_flow_panel } from './flow_panel.js';
import { boot_helptip } from './helptip.js';
import { boot_updater } from './updater.js';
import { boot_stylebar } from './stylebar.js';
/* the English lines are shown by default for a new user; a choice made with the فا / EN pill is remembered and wins */
try {
  const v = localStorage.getItem('showEN');
  document.getElementById('showEN').checked = v === null || v === '1';
} catch (e) {
  document.getElementById('showEN').checked = true;
}
applyLook();
boot_core();
boot_drawer();
boot_render();
boot_versions();
boot_pictures();
boot_backups();
boot_dialogs();
boot_prompts();
boot_voicesdlg();
boot_panels();
boot_player();
boot_gallery();
boot_flow_panel();
boot_select();
boot_aichat();
boot_topmore();
boot_helptip();
boot_updater();
boot_stylebar();
/* a read-only handle for the browser tests (they wait for the page to finish a reload) */
window.__kit = {
  S,
  audio,
  get LA() { return LA; }
};
window.audio = audio;
Object.defineProperty(window, 'LA', {
  get: () => LA,
  configurable: true
});
