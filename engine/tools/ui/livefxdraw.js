import { fa } from './core.js';
/* Card 057: live visual overlays for the effects of one picture. */
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
function node(tag, cls = '', text = '') {
  const n = document.createElement(tag);
  n.className = cls;
  if (text) n.textContent = text;
  return n;
}
function image(src, parent) {
  const im = node('img');
  im.alt = '';
  im.draggable = false;
  if (src) im.src = src;
  parent.appendChild(im);
  return im;
}
function rand(seed, i) {
  const x = Math.sin((i + 1) * 127.1 + (Number(seed) || 7) * 311.7) * 43758.5453;
  return x - Math.floor(x);
}

export function createLiveEffect(a, e, filled, previewKind) {
  const cur = "";
  const id = e.effect, p = filled(e), layer = a.overlay;
  const fns = [];
  const layerEl = css => {
    const n = node('div', 'live-fill');
    n.style.cssText = css || '';
    layer.appendChild(n);
    return n;
  };
  let draw = null;
  if (previewKind(id) === 'render') return null;
  if (id === 'vignette') {
    const n = layerEl('background:radial-gradient(ellipse at center, transparent ' + (p.start * 100) + '%, rgba(0,0,0,' + p.strength + ') 100%)');
    draw = () => {};
    fns.push(n);
  } else if (id === 'fog' || id === 'glow_pulse') {
    const n = layerEl();
    fns.push(n);
    draw = (t, u, q) => {
      if (id === 'fog') {
        n.style.opacity = clamp(q * p.opacity);
        n.style.background = 'linear-gradient(100deg, transparent, rgba(245,245,240,' + clamp(p.density * 1.5) + '), transparent, rgba(245,245,240,' + clamp(p.density * 1.5) + '), transparent)';
        n.style.backgroundSize = '200% 100%';
        n.style.backgroundPosition = (q * 100) + '% 0';
      } else {
        const pulse = p.mode === 'pulse' ? (1 + Math.sin(q * Math.PI * 2 * (p.cycles || 1) - Math.PI / 2)) / 2 : 1;
        n.style.background = 'radial-gradient(circle at ' + p.x * 100 + '% ' + p.y * 100 + '%, rgba(' + p.red + ',' + p.green + ',' + p.blue + ',' + clamp(p.alpha * pulse * p.opacity) + '), transparent ' + Math.max(1, p.r * 220) + '%)';
      }
    };
  } else if (['bubbles_up', 'dust', 'fire_sparks', 'leaves_fall', 'papers_fly', 'shimmer', 'smoke', 'wind_streaks', 'film_grain'].includes(id)) {
    const c = node('canvas');
    c.width = 640; c.height = 360;
    layer.appendChild(c);
    fns.push(c);
    const g = c.getContext('2d');
    draw = (t, u, q) => {
      g.clearRect(0, 0, 640, 360);
      const count = id === 'film_grain' ? 900 : Math.min(200, Math.max(0, p.count || 0));
      for (let i = 0; i < count; i++) {
        const r1 = rand(p.seed, i * 3), r2 = rand(p.seed, i * 3 + 1), r3 = rand(p.seed, i * 3 + 2);
        const life = (r3 + u / (id === 'dust' ? 5 : 3)) % 1;
        let x = r1 * 640, y = r2 * 360;
        g.save();
        g.globalAlpha = clamp(p.opacity ?? 1) * .75;
        if (id === 'bubbles_up') {
          x = (p.x0 + (p.x1 - p.x0) * r1) * 640 + Math.sin(u * 2 + i) * 5;
          y = (p.y_start + (p.y_end - p.y_start) * life) * 360;
          g.strokeStyle = 'rgba(255,255,255,.85)'; g.lineWidth = 1.5;
          g.beginPath(); g.arc(x, y, 2 + r2 * 5, 0, Math.PI * 2); g.stroke();
        } else if (id === 'dust') {
          x += Math.sin(u * .6 + i) * 15; y -= life * 20;
          g.fillStyle = 'rgba(255,250,230,.8)'; g.beginPath(); g.arc(x, y, .7 + r3 * 1.5, 0, Math.PI * 2); g.fill();
        } else if (id === 'fire_sparks') {
          x = (p.x + (r1 - .5) * .18) * 640 + Math.sin(u * 3 + i) * 8;
          y = (p.y - p.rise * life) * 360;
          g.globalAlpha *= 1 - life; g.fillStyle = '#ffb347'; g.shadowColor = '#ff8c00'; g.shadowBlur = 8;
          g.beginPath(); g.arc(x, y, 1 + r2 * 2.2, 0, Math.PI * 2); g.fill();
        } else if (id === 'smoke') {
          x = (p.x + p.drift * life * 3 + (r1 - .5) * .05) * 640;
          y = (p.y - p.rise * life) * 360;
          const rad = 12 + life * 42, gr = g.createRadialGradient(x, y, 0, x, y, rad);
          gr.addColorStop(0, 'rgba(230,230,230,' + .35 * (1 - life) + ')'); gr.addColorStop(1, 'rgba(230,230,230,0)');
          g.fillStyle = gr; g.fillRect(x - rad, y - rad, rad * 2, rad * 2);
        } else if (id === 'shimmer') {
          x = (p.x0 + (p.x1 - p.x0) * r1) * 640; y = (p.y0 + (p.y1 - p.y0) * r2) * 360;
          g.globalAlpha *= Math.max(0, Math.sin(u * 3 + i * 1.7));
          g.strokeStyle = '#fff8dc'; g.lineWidth = 1.5;
          g.beginPath(); g.moveTo(x - 4, y); g.lineTo(x + 4, y); g.moveTo(x, y - 4); g.lineTo(x, y + 4); g.stroke();
        } else if (id === 'wind_streaks') {
          const dir = p.direction === 'left' ? -1 : 1;
          x = dir > 0 ? life * 800 - 80 : 720 - life * 800;
          y = (p.y * .5 + (i + 1) / (count + 1) * .6) * 360;
          g.strokeStyle = 'rgba(255,255,255,.65)'; g.lineWidth = 1.5;
          g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + 35, y - 6, x + 75, y); g.stroke();
        } else if (id === 'film_grain') {
          const frame = Math.floor(u * 20);
          x = rand(p.seed + frame, i * 2) * 640; y = rand(p.seed + frame, i * 2 + 1) * 360;
          g.globalAlpha = clamp(p.strength);
          g.fillStyle = i % 2 ? '#fff' : '#000'; g.fillRect(x, y, 1.5, 1.5);
        } else {
          x = ((p.x0 ?? .1) + ((p.x1 ?? .9) - (p.x0 ?? .1)) * r1 + life * .15) * 640;
          y = id === 'papers_fly' ? (p.y + (r2 - .5) * .5 - life * .4) * 360 : (-.05 + life * 1.05) * 360;
          if (id === 'papers_fly') x += life * 160;
          g.translate(x, y); g.rotate(u * (1 + r2) + i);
          g.fillStyle = id === 'leaves_fall' ? ['#b66b2e', '#c99a3d', '#8c5a2b'][i % 3] : '#f4eedc';
          if (id === 'leaves_fall') { g.beginPath(); g.ellipse(0, 0, 6, 3, 0, 0, Math.PI * 2); g.fill(); }
          else g.fillRect(-7, -9, 14, 18);
        }
        g.restore();
      }
    };
  } else if (['callout', 'checklist', 'numbered', 'title'].includes(id)) {
    const items = p.items || [], els = [];
    const label = (text, x, y) => {
      const n = node('div', '', text);
      n.style.cssText = 'position:absolute;direction:rtl;padding:4px 10px;border-radius:4px;white-space:pre-line;font-size:' + (16 * (p.text_size || 1)) + 'px;' +
        (p.tone === 'light' ? 'background:rgba(255,255,255,.88);color:#222;' : 'background:rgba(35,32,28,.82);color:#fff;');
      if (x !== undefined) { n.style.left = x * 100 + '%'; n.style.top = y * 100 + '%'; n.style.transform = 'translate(-50%,-50%)'; }
      layer.appendChild(n); fns.push(n);
      return n;
    };
    if (id === 'title' || id === 'checklist') {
      const n = label(id === 'title' ? p.text + (p.subtitle ? '\n' + p.subtitle : '') : '', p.x, p.y);
      if (id === 'title') {
        const pos = p.position;
        if (Array.isArray(pos)) { n.style.left = pos[0] * 100 + '%'; n.style.top = pos[1] * 100 + '%'; }
        else {
          const v = String(pos || 'bottom-center');
          n.style.top = v.startsWith('top') ? '15%' : v.startsWith('center') || v.startsWith('middle') ? '50%' : '85%';
          n.style.left = v.endsWith('left') ? '20%' : v.endsWith('right') ? '80%' : '50%';
        }
        if (!p.text && !p.subtitle) n.hidden = true;
        draw = (t, u) => { n.style.opacity = clamp(u / .3); };
      } else {
        n.style.top = String(p.position).includes('bottom') ? '65%' : '10%';
        n.style.right = '5%'; n.style.transform = 'none';
        draw = (t, u) => {
          const shown = items.filter((it, i) => u >= i * p.stagger);
          n.textContent = shown.map(it => '✓ ' + it.text).join('\n');
          n.style.display = shown.length ? '' : 'none';
        };
      }
    } else {
      items.forEach((it, i) => {
        const at = Array.isArray(it.at) ? it.at : [clamp(it.x + .08, .08, .92), clamp(it.y - .1, .08, .92)];
        els.push(label(id === 'numbered' ? fa(String(i + 1)) + '. ' + it.text : it.text, at[0], at[1]));
      });
      const c = node('canvas'); c.width = 640; c.height = 360; layer.insertBefore(c, els[0] || null); fns.push(c);
      draw = (t, u) => {
        const g = c.getContext('2d'); g.clearRect(0, 0, 640, 360);
        items.forEach((it, i) => {
          const visible = u >= i * p.stagger;
          els[i].style.display = visible ? '' : 'none';
          if (visible) {
            const at = Array.isArray(it.at) ? it.at : [clamp(it.x + .08, .08, .92), clamp(it.y - .1, .08, .92)];
            g.strokeStyle = '#fff'; g.fillStyle = '#fff'; g.lineWidth = 1.5;
            g.beginPath(); g.moveTo(it.x * 640, it.y * 360); g.lineTo(at[0] * 640, at[1] * 360); g.stroke();
            g.beginPath(); g.arc(it.x * 640, it.y * 360, 3, 0, Math.PI * 2); g.fill();
          }
        });
      };
    }
  } else if (id === 'photo_drop') {
    if (!p.image) {
      const n = labelEmpty(layer);
      fns.push(n);
      draw = () => {};
    } else {
      const n = image('/' + String(p.image).replace(/^\/+/, '').split('/').map(encodeURIComponent).join('/'), layer);
      n.style.cssText = 'position:absolute;left:' + p.x * 100 + '%;top:' + p.y * 100 + '%;width:' + p.width * 100 + '%;height:auto;object-fit:contain;border:' + Math.round(p.border * 180) + 'px solid #fff;box-shadow:0 4px 14px rgba(0,0,0,' + p.shadow + ');' + (p.red_frame ? 'outline:1px solid #b33;' : '');
      fns.push(n);
      draw = (t, u) => {
        const k = clamp(u / p.drop), fall = Math.pow(k, 2.2), s = Math.max(0, u - p.drop);
        const wob = k >= 1 && s < .3 ? Math.sin(s * 38) * Math.exp(-s * 9) : 0;
        const sc = 1.14 + (1 - 1.14) * fall;
        const rot = p.rotation * (.25 + .75 * fall) + wob * 2;
        n.style.opacity = clamp(u / (p.drop * .3));
        n.style.transform = 'translate(-50%,-50%) translateY(' + (-10 * (1 - fall) * 3) + '%) rotate(' + rot + 'deg) scale(' + sc + ')';
      };
    }
  } else if (id === 'blur_focus') {
    const n = layerEl('backdrop-filter:blur(' + p.blur + 'px);-webkit-backdrop-filter:blur(' + p.blur + 'px);');
    const mask = 'radial-gradient(circle at ' + p.x * 100 + '% ' + p.y * 100 + '%, transparent ' + p.radius * 100 + '%, black ' + (p.radius * 100 + 15) + '%)';
    n.style.maskImage = mask; n.style.webkitMaskImage = mask;
    fns.push(n); draw = () => {};
  }
  return { e, p, id, draw, els: fns };
}
function labelEmpty(layer) {
  const n = node('div', 'live-badge', 'برای «افتادن عکس کاغذی» عکسی انتخاب نشده است');
  n.style.cssText = 'position:absolute;left:12px;top:50%';
  layer.appendChild(n);
  return n;
}
