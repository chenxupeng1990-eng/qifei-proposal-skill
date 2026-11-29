// Measure low-level layout slips on rendered pages with P0 (blocking) vs P2 (advisory) grading:
// P0 blocking: canvas overflow, container clipping / ellipsis truncation, broken images,
//   keepout overlap, orphan last lines, and Logo slot drift.
// P2 advisory: busy photo texture under text (skipping opaque solid-color cards/badges/SVG labels),
//   off-scale font sizes, and near-miss left edges.
// Usage: node scripts/check_page_layout.mjs <project> <page.html> [more.html ...] [--out reviews/visual/LAYOUT-CHECK.json] [--strict]
// A page file may hold several `.slide-canvas[data-slide-id]` slides or be a single 1920×1080 page.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright-core';

const args = process.argv.slice(2);
const strictIndex = args.indexOf('--strict');
const strictMode = strictIndex >= 0;
if (strictMode) args.splice(strictIndex, 1);
const outIndex = args.indexOf('--out');
const outRelative = outIndex >= 0 ? args.splice(outIndex, 2)[1] : 'reviews/visual/LAYOUT-CHECK.json';
const [project, ...files] = args;
if (!project || !files.length) {
  console.error('Usage: node scripts/check_page_layout.mjs <project> <page.html> [...] [--out <report.json>] [--strict]');
  process.exit(2);
}

// Thresholds: an orphan is a last line of at most 3 characters (punctuation not counted);
// texture is the mean neighbour-pixel luminance change under a text block with the text hidden.
const ORPHAN_MAX_CHARS = 3;
const TEXTURE_MAX_BUSY = 4;
const ALIGN_NEAR_MISS = [3, 14];
const SIZE_TOLERANCE = 1;
const LOGO_TOLERANCE = 4;

// The type scale and Logo slot come from DESIGN.md's compiled tokens (design-tokens.json).
const tokensPath = path.join(project, 'deck', 'design-tokens.json');
const tokens = existsSync(tokensPath) ? JSON.parse(readFileSync(tokensPath, 'utf8')) : {};
const scalePx = Object.values(tokens.type_scale || {}).map(level => Number(level && level.px)).filter(Boolean);
const logoSlot = tokens.logo && tokens.logo.slot;

function browserPath() {
  const candidates = [
    process.env.CHROME_PATH,
    process.env.EDGE_PATH,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Google', 'Chrome', 'Application', 'chrome.exe'),
    process.env.PROGRAMFILES && path.join(process.env.PROGRAMFILES, 'Google', 'Chrome', 'Application', 'chrome.exe'),
    process.env['PROGRAMFILES(X86)'] && path.join(process.env['PROGRAMFILES(X86)'], 'Google', 'Chrome', 'Application', 'chrome.exe'),
    process.env.PROGRAMFILES && path.join(process.env.PROGRAMFILES, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
    process.env['PROGRAMFILES(X86)'] && path.join(process.env['PROGRAMFILES(X86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
  ];
  return candidates.find(candidate => candidate && existsSync(candidate));
}

// Runs in the page: text blocks, broken images, keepouts, and solid-surface detection for one slide.
function measure(rootSelector) {
  const root = rootSelector ? document.querySelector(rootSelector) : document.body;
  const canvas = root.getBoundingClientRect();
  const ignored = el => el.closest('[data-screen-ignore]');

  function parseAlpha(bgColor) {
    if (!bgColor || bgColor === 'transparent') return 0;
    const m = bgColor.match(/rgba?\(([^)]+)\)/);
    if (!m) return 0;
    const parts = m[1].split(/[,\s/]+/).filter(Boolean);
    if (parts.length < 4) return 1;
    const a = parseFloat(parts[3]);
    return Number.isNaN(a) ? 0 : a;
  }

  function hasSolidCardSurface(el) {
    if (el.closest('svg')) return true;
    for (let cur = el; cur && cur !== root && cur !== document.body; cur = cur.parentElement) {
      const cs = getComputedStyle(cur);
      const hasBgImage = cs.backgroundImage && cs.backgroundImage !== 'none';
      if (hasBgImage) return false;
      if (parseAlpha(cs.backgroundColor) >= 0.85) return true;
    }
    return false;
  }

  const blocks = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
  for (let el = walker.currentNode; el; el = walker.nextNode()) {
    if (ignored(el)) continue;
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') continue;
    const ownText = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim();
    if (!ownText) continue;
    const range = document.createRange();
    range.selectNodeContents(el);
    const lines = [];
    for (const r of range.getClientRects()) {
      const last = lines[lines.length - 1];
      if (last && Math.abs(last.top - r.top) < r.height / 2) {
        last.right = Math.max(last.right, r.right);
        last.left = Math.min(last.left, r.left);
      } else {
        lines.push({ top: r.top, left: r.left, right: r.right, height: r.height });
      }
    }
    const rect = el.getBoundingClientRect();
    if (!rect.width || !rect.height) continue;

    // Characters on the last visual line, measured by walking text from the end.
    let lastLineChars = 0;
    if (lines.length > 1) {
      const lastTop = lines[lines.length - 1].top;
      const node = [...el.childNodes].reverse().find(n => n.nodeType === 3 && n.textContent.trim());
      if (node) {
        const r = document.createRange();
        for (let i = node.textContent.length - 1; i >= 0; i -= 1) {
          r.setStart(node, i);
          r.setEnd(node, i + 1);
          const box = r.getClientRects()[0];
          if (!box || Math.abs(box.top - lastTop) > lines[lines.length - 1].height / 2) break;
          if (node.textContent[i].trim() && !/[，。、；：！？,.;:!?”’」）)]/.test(node.textContent[i])) lastLineChars += 1;
        }
      }
    }

    const overflowX = el.clientWidth > 0 && (el.scrollWidth - el.clientWidth > 2) && /hidden|clip|scroll|auto/.test(style.overflow + style.overflowX);
    const overflowY = el.clientHeight > 0 && (el.scrollHeight - el.clientHeight > 2) && /hidden|clip|scroll|auto/.test(style.overflow + style.overflowY);
    const truncated = style.textOverflow === 'ellipsis' && el.clientWidth > 0 && (el.scrollWidth - el.clientWidth > 1);

    blocks.push({
      text: ownText.slice(0, 40),
      fontSize: parseFloat(style.fontSize),
      x: rect.left - canvas.left,
      y: rect.top - canvas.top,
      w: rect.width,
      h: rect.height,
      lines: lines.length,
      lastLineChars,
      outsideCanvas: rect.left < canvas.left - 1 || rect.top < canvas.top - 1 || rect.right > canvas.right + 1 || rect.bottom > canvas.bottom + 1,
      clipped: overflowX || overflowY,
      truncated,
      onSolidSurface: hasSolidCardSurface(el),
    });
  }

  // Detect broken or unloaded images on the slide.
  const brokenImages = [];
  for (const img of root.querySelectorAll('img')) {
    if (ignored(img)) continue;
    const cs = getComputedStyle(img);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    if (!img.complete || img.naturalWidth === 0) {
      brokenImages.push({
        src: (img.getAttribute('src') || '').slice(0, 120),
        alt: (img.getAttribute('alt') || '').slice(0, 40),
      });
    }
  }

  // Protected areas (faces, products) are marked by the agent as empty boxes with data-keepout="人脸" etc.
  const keepouts = [...root.querySelectorAll('[data-keepout]')].map(k => {
    const r = k.getBoundingClientRect();
    return { label: k.dataset.keepout || '保护区', x: r.left - canvas.left, y: r.top - canvas.top, w: r.width, h: r.height };
  });
  const marks = [...root.querySelectorAll('[data-logo], [data-graphic]')].map(m => {
    const r = m.getBoundingClientRect();
    return { text: m.hasAttribute('data-logo') ? 'Logo' : (m.dataset.graphic || '图形'), x: r.left - canvas.left, y: r.top - canvas.top, w: r.width, h: r.height };
  });
  const logoEl = root.querySelector('[data-logo]');
  const lr = logoEl && logoEl.getBoundingClientRect();
  const logo = lr ? { x: lr.left - canvas.left, y: lr.top - canvas.top, w: lr.width, h: lr.height } : null;
  return { width: canvas.width, height: canvas.height, blocks, brokenImages, logo, keepouts, marks };
}

function setTextHidden({ rootSelector, hidden }) {
  const root = rootSelector ? document.querySelector(rootSelector) : document.body;
  let style = document.getElementById('__layout_check_hide');
  if (!style) { style = document.createElement('style'); style.id = '__layout_check_hide'; document.head.append(style); }
  root.classList.toggle('__layout_check_hidden', hidden);
  style.textContent = '.__layout_check_hidden, .__layout_check_hidden * { color: transparent !important; text-shadow: none !important; }';
}

// Runs in the page: local busyness per block from a text-free screenshot.
async function textureStats({ png, boxes, scale }) {
  const image = new Image();
  image.src = `data:image/png;base64,${png}`;
  await image.decode();
  const c = document.createElement('canvas');
  c.width = image.width;
  c.height = image.height;
  const ctx = c.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(image, 0, 0);
  return boxes.map(b => {
    if (b.onSolidSurface) return 0;
    const x = Math.max(0, Math.floor(b.x * scale));
    const y = Math.max(0, Math.floor(b.y * scale));
    const w = Math.max(1, Math.min(c.width - x, Math.floor(b.w * scale)));
    const h = Math.max(1, Math.min(c.height - y, Math.floor(b.h * scale)));
    const data = ctx.getImageData(x, y, w, h).data;
    const lum = (px, py) => {
      const i = (py * w + px) * 4;
      return 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2];
    };
    let total = 0;
    let n = 0;
    for (let py = 0; py + 4 < h; py += 4) {
      for (let px = 0; px + 4 < w; px += 4) {
        const l = lum(px, py);
        total += Math.abs(l - lum(px + 4, py)) + Math.abs(l - lum(px, py + 4));
        n += 2;
      }
    }
    return n ? total / n : 0;
  });
}

function classifyProblems(slide, stds) {
  const p0 = [];
  const p2 = [];

  for (const img of slide.brokenImages || []) {
    p0.push(`破图：图片加载失败（src="${img.src || '(empty)'}"${img.alt ? `, alt="${img.alt}"` : ''}）`);
  }

  slide.blocks.forEach((b, i) => {
    if (b.lines > 1 && b.lastLineChars > 0 && b.lastLineChars <= ORPHAN_MAX_CHARS) {
      p0.push(`孤字尾行：「${b.text}」最后一行只有 ${b.lastLineChars} 个字`);
    }
    if (b.outsideCanvas) {
      p0.push(`越界：「${b.text}」超出画布`);
    }
    if (b.truncated) {
      p0.push(`截断：「${b.text}」触发省略号截断（ellipsis）`);
    } else if (b.clipped) {
      p0.push(`溢出：「${b.text}」超出所在容器被裁切`);
    }
    if (!b.onSolidSurface && stds[i] > TEXTURE_MAX_BUSY && !/^\d{1,3}$/.test(b.text)) {
      p2.push(`压纹理：「${b.text}」下方底图纹理杂（${stds[i].toFixed(1)}），建议检查可读性或加浅底衬`);
    }
  });

  if (scalePx.length) {
    const off = new Map();
    slide.blocks.forEach(b => {
      if (!scalePx.some(px => Math.abs(px - b.fontSize) <= SIZE_TOLERANCE)) {
        off.set(b.fontSize, off.get(b.fontSize) || b.text);
      }
    });
    for (const [size, text] of off) {
      p2.push(`字号不在字号表里：「${text}」${size}px（字号表：${scalePx.join('/')}px）`);
    }
  }

  const overlap = (a, b) =>
    Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) *
    Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
  for (const k of slide.keepouts || []) {
    for (const item of [...slide.blocks, ...(slide.marks || [])]) {
      if (overlap(k, item) > 0) p0.push(`压住保护区「${k.label}」：「${item.text}」`);
    }
  }

  if (logoSlot && slide.logo) {
    const keys = ['x', 'y', 'w', 'h'].filter(k => typeof logoSlot[k] === 'number');
    const drift = keys.filter(k => Math.abs(slide.logo[k] - logoSlot[k]) > LOGO_TOLERANCE);
    if (drift.length) {
      p0.push(`Logo 不在规定位置：${drift.map(k => `${k} ${Math.round(slide.logo[k])}（应为 ${logoSlot[k]}）`).join('，')}`);
    }
  }

  const lefts = slide.blocks.map(b => Math.round(b.x));
  const seen = new Set();
  for (let i = 0; i < lefts.length; i += 1) {
    for (let j = i + 1; j < lefts.length; j += 1) {
      const d = Math.abs(lefts[i] - lefts[j]);
      const key = [Math.min(lefts[i], lefts[j]), Math.max(lefts[i], lefts[j])].join('-');
      if (d >= ALIGN_NEAR_MISS[0] && d <= ALIGN_NEAR_MISS[1] && !seen.has(key)) {
        seen.add(key);
        p2.push(`左缘没对齐：「${slide.blocks[i].text}」与「${slide.blocks[j].text}」相差 ${d}px`);
      }
    }
  }

  return { p0, p2 };
}

const executablePath = browserPath();
if (!executablePath) throw new Error('Chrome/Edge/Chromium not found. Set CHROME_PATH or EDGE_PATH.');
const browser = await chromium.launch({ executablePath, headless: true });
const report = {
  at: new Date().toISOString(),
  thresholds: { ORPHAN_MAX_CHARS, TEXTURE_MAX_BUSY, ALIGN_NEAR_MISS, SIZE_TOLERANCE, LOGO_TOLERANCE },
  type_scale_px: scalePx,
  logo_slot: logoSlot || null,
  strict: strictMode,
  summary: { pages: 0, p0_count: 0, p2_count: 0 },
  pages: {},
};
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  for (const file of files) {
    const full = path.isAbsolute(file) ? file : path.join(project, file);
    await page.goto(`${pathToFileURL(full).href}?export=1&review=1`, { waitUntil: 'load' });
    await page.waitForFunction(() => window.__qifeiReady !== false, null, { timeout: 30000 }).catch(() => {});
    await page.evaluate(() => document.fonts && document.fonts.ready);
    const ids = await page.evaluate(() =>
      [...document.querySelectorAll('.slide-canvas[data-slide-id], [data-slide-id].slide')].map(n => n.dataset.slideId)
    );
    const targets = ids.length
      ? ids.map(id => ({ id, selector: `[data-slide-id="${id}"]` }))
      : [{ id: path.basename(file, path.extname(file)), selector: null }];
    for (const target of targets) {
      const slide = await page.evaluate(measure, target.selector);
      await page.evaluate(setTextHidden, { rootSelector: target.selector, hidden: true });
      const locator = target.selector ? page.locator(target.selector).first() : page;
      const shot = await locator.screenshot({ type: 'png', animations: 'disabled' });
      await page.evaluate(setTextHidden, { rootSelector: target.selector, hidden: false });
      const stds = await page.evaluate(textureStats, { png: shot.toString('base64'), boxes: slide.blocks, scale: 1 });
      const { p0, p2 } = classifyProblems(slide, stds);
      report.pages[target.id] = {
        file,
        problems: p0,
        p0,
        p2,
        blocks: slide.blocks.length,
        broken_images: (slide.brokenImages || []).length,
      };
    }
  }
} finally {
  await browser.close();
}

const pageList = Object.values(report.pages);
const p0Total = pageList.reduce((n, p) => n + p.p0.length, 0);
const p2Total = pageList.reduce((n, p) => n + p.p2.length, 0);
report.summary = { pages: pageList.length, p0_count: p0Total, p2_count: p2Total };

const out = path.isAbsolute(outRelative) ? outRelative : path.join(project, outRelative);
mkdirSync(path.dirname(out), { recursive: true });
writeFileSync(out, `${JSON.stringify(report, null, 2)}\n`, 'utf8');

for (const [id, p] of Object.entries(report.pages)) {
  for (const problem of p.p0) console.log(`[P0] ${id}: ${problem}`);
  for (const advisory of p.p2) console.log(`[P2] ${id}: ${advisory}`);
}
const failed = strictMode ? (p0Total + p2Total > 0) : (p0Total > 0);
console.log(
  `${failed ? 'FAIL' : 'PASS'}: ${pageList.length} page(s), P0=${p0Total}, P2=${p2Total} → ${outRelative}`
);
process.exit(failed ? 1 : 0);
