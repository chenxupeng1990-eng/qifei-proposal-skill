#!/usr/bin/env node
// Extract pixel-exact 1920x1080 DOM coordinates for `[data-motion-anchor]` elements inside
// `.slide-canvas[data-slide-id]` slides so motion plugins never hardcode pixel positions or page numbers.
//
// Usage:
//   node scripts/extract_motion_anchors.mjs <project> <page.html> [more.html ...] [--out exports/motion-anchors.json]
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright-core';

const args = process.argv.slice(2);
const outIdx = args.indexOf('--out');
const outRelative = outIdx >= 0 ? args.splice(outIdx, 2)[1] : 'exports/motion-anchors.json';
const [project, ...files] = args;
if (!project || !files.length) {
  console.error('Usage: node scripts/extract_motion_anchors.mjs <project> <page.html> [...] [--out exports/motion-anchors.json]');
  process.exit(2);
}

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

function collectAnchorsInPage() {
  const slides = [...document.querySelectorAll('.slide-canvas[data-slide-id], [data-slide-id].slide')];
  const out = [];
  for (const slide of slides) {
    const id = slide.dataset.slideId || '';
    const key = slide.dataset.slideKey || id;
    const canvas = slide.getBoundingClientRect();
    const scaleX = canvas.width ? 1920 / canvas.width : 1;
    const scaleY = canvas.height ? 1080 / canvas.height : 1;
    const anchors = {};
    for (const el of slide.querySelectorAll('[data-motion-anchor]')) {
      const name = (el.getAttribute('data-motion-anchor') || '').trim();
      if (!name) continue;
      const r = el.getBoundingClientRect();
      const x = Math.round((r.left - canvas.left) * scaleX * 10) / 10;
      const y = Math.round((r.top - canvas.top) * scaleY * 10) / 10;
      const w = Math.round(r.width * scaleX * 10) / 10;
      const h = Math.round(r.height * scaleY * 10) / 10;
      anchors[name] = {
        x, y, w, h,
        cx: Math.round((x + w / 2) * 10) / 10,
        cy: Math.round((y + h / 2) * 10) / 10,
      };
    }
    out.push({ id, key, anchors });
  }
  return out;
}

const executablePath = browserPath();
if (!executablePath) throw new Error('Chrome/Edge/Chromium not found. Set CHROME_PATH or EDGE_PATH.');

const result = {
  schema_version: '1.0',
  generated_at: new Date().toISOString(),
  canvas: { width: 1920, height: 1080 },
  id_to_key: {},
  key_to_id: {},
  slides: {},
};

const browser = await chromium.launch({ executablePath, headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  for (const file of files) {
    const full = path.isAbsolute(file) ? file : path.join(project, file);
    await page.goto(`${pathToFileURL(full).href}?export=1&review=1`, { waitUntil: 'load' });
    await page.evaluate(() => document.fonts && document.fonts.ready);
    const items = await page.evaluate(collectAnchorsInPage);
    for (const item of items) {
      result.id_to_key[item.id] = item.key;
      result.key_to_id[item.key] = item.id;
      if (Object.keys(item.anchors).length > 0) {
        result.slides[item.key] = item.anchors;
      }
    }
  }
} finally {
  await browser.close();
}

const outPath = path.isAbsolute(outRelative) ? outRelative : path.join(project, outRelative);
mkdirSync(path.dirname(outPath), { recursive: true });
writeFileSync(outPath, `${JSON.stringify(result, null, 2)}\n`, 'utf8');
console.log(`Extracted anchors for ${Object.keys(result.slides).length} slide(s) → ${outRelative}`);
