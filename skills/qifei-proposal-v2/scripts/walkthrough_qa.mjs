// 「D 穿行」验收截图。之后用 `python3 scripts/build_walkthrough.py qa <out>` 出结论。
//
//   node scripts/walkthrough_qa.mjs <preview.html 的 URL 或路径> <out> [--cast] [--size 2000x1286@2]
//
// 1. frames/  每段转场的边界帧（start−0.001、start、25%、50%、88%、终点），三种屏宽
// 2. text/    每个静止位上，去掉文字后每个文字框背后的背景（算对比度）
// 3. cast/    --cast 时：有头、开 GPU 的浏览器，按实际屏幕尺寸来回快速翻动，录下浏览器真正合成出来的帧（算露底）
//             无头浏览器不走 GPU 合成，测不出丢图块；截图会强制重画，也测不出。只能录帧。
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright-core';

const args = process.argv.slice(2);
const target = args[0], out = args[1];
if (!target || !out) { console.error('用法: node scripts/walkthrough_qa.mjs <preview.html|URL> <out> [--cast] [--size 2000x1286@2]'); process.exit(2); }
const doCast = args.includes('--cast');
const sizeArg = args.includes('--size') ? args[args.indexOf('--size') + 1] : '2000x1286@2';
const [, cw, ch, cdpr] = sizeArg.match(/^(\d+)x(\d+)(?:@([\d.]+))?$/) || [];
const url = /^https?:|^file:/.test(target) ? target : pathToFileURL(path.resolve(target)).href;
const join = (u, qs) => u + (u.includes('?') ? '&' : '?') + qs;

const browserPath = [
  process.env.CHROME_PATH,
  process.env.EDGE_PATH,
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Google', 'Chrome', 'Application', 'chrome.exe'),
  process.env.PROGRAMFILES && path.join(process.env.PROGRAMFILES, 'Google', 'Chrome', 'Application', 'chrome.exe'),
  process.env['PROGRAMFILES(X86)'] && path.join(process.env['PROGRAMFILES(X86)'], 'Google', 'Chrome', 'Application', 'chrome.exe'),
  process.env['PROGRAMFILES(X86)'] && path.join(process.env['PROGRAMFILES(X86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
  process.env.PROGRAMFILES && path.join(process.env.PROGRAMFILES, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
].find(c => c && existsSync(c));
if (!browserPath) { console.error('Chrome not found（可用 CHROME_PATH 指定）'); process.exit(3); }

for (const d of ['frames', 'text', 'cast']) mkdirSync(path.join(out, d), { recursive: true });
const ready = page => page.waitForFunction(() => window.__wt && document.querySelector('.wt-root.wt-ready'), null, { timeout: 30000 });
const views = [[1440, 900], [1366, 768], [1920, 1080]];
const errors = [];
const boxes = [];

const browser = await chromium.launch({ executablePath: browserPath, headless: true });
for (const [w, h] of views) {
  const page = await browser.newPage({ viewport: { width: w, height: h } });
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(join(url, 'screenshot=1')); await ready(page);
  const steps = await page.evaluate(() => window.__wt.steps);
  const ps = [0];
  for (let i = 0; i < steps - 1; i++) ps.push(i + 0.119, i + 0.12, i + 0.25, i + 0.5, i + 0.88, i + 1);
  for (const p of ps) {
    await page.evaluate(v => window.__wt.setP(v), p); await page.waitForTimeout(80);
    await page.screenshot({ path: path.join(out, 'frames', `${w}x${h}_p${p.toFixed(3)}.png`) });
  }
  for (let p = 0; p < steps; p++) {
    await page.evaluate(v => window.__wt.setP(v), p); await page.waitForTimeout(80);
    const found = await page.$$eval('.wt-text', els => els.flatMap(block => {
      if (getComputedStyle(block).visibility !== 'visible') return [];
      return [...block.querySelectorAll('[data-text-role]')].map(el => {
        const r = document.createRange(); r.selectNodeContents(el); const b = r.getBoundingClientRect();
        return { text: el.textContent.trim(), color: getComputedStyle(el).color, role: el.dataset.textRole, x: b.left, y: b.top, w: b.width, h: b.height };
      });
    }));
    const style = await page.addStyleTag({ content: '.wt-text, .wt-text *{color:transparent!important;text-shadow:none!important}' });
    for (const [i, b] of found.filter(b => b.w > 2 && b.h > 2).entries()) {
      const clip = { x: Math.max(0, b.x), y: Math.max(0, b.y), width: Math.min(b.w, w - Math.max(0, b.x)), height: Math.min(b.h, h - Math.max(0, b.y)) };
      const file = path.join('text', `${w}x${h}_p${p}_${i}.png`);
      await page.screenshot({ path: path.join(out, file), clip });
      boxes.push({ ...b, view: `${w}x${h}`, p, file, clipped: clip.width < b.w - 1 || clip.height < b.h - 1 });
    }
    await style.evaluate(n => n.remove());
  }
  await page.close();
}
await browser.close();

let castFrames = 0;
if (doCast) {
  const b = await chromium.launch({ executablePath: browserPath, headless: false });
  const ctx = await b.newContext({ viewport: { width: +cw, height: +ch }, deviceScaleFactor: +(cdpr || 1) });
  const page = await ctx.newPage(); const cdp = await ctx.newCDPSession(page);
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(join(url, 'screenshot=1')); await ready(page);
  const steps = await page.evaluate(() => window.__wt.steps);
  const frames = [];
  cdp.on('Page.screencastFrame', f => { frames.push(f.data); cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {}); });
  await cdp.send('Page.startScreencast', { format: 'png', maxWidth: 1000, maxHeight: 1000, everyNthFrame: 1 });
  // 讲者连按：每 350ms 按一次，来回三趟，动画还没走完就被下一次打断
  for (let k = 0; k < 3; k++) {
    for (let i = 1; i < steps; i++) { await page.evaluate(n => window.__wt.setStep(n), i); await page.waitForTimeout(350); }
    for (let i = steps - 2; i >= 0; i--) { await page.evaluate(n => window.__wt.setStep(n), i); await page.waitForTimeout(350); }
  }
  // 再慢放一趟完整动画
  await page.evaluate(() => window.__wt.setStep(1)); await page.waitForTimeout(2800);
  await cdp.send('Page.stopScreencast');
  frames.forEach((d, i) => writeFileSync(path.join(out, 'cast', `${String(i).padStart(4, '0')}.png`), Buffer.from(d, 'base64')));
  castFrames = frames.length;
  await b.close();
}

writeFileSync(path.join(out, 'text_boxes.json'), JSON.stringify(boxes, null, 1));
writeFileSync(path.join(out, 'report.json'), JSON.stringify({ url, frames: 'frames/', text_boxes: boxes.length, cast_frames: castFrames, cast_size: doCast ? sizeArg : null, errors }, null, 1));
console.log(JSON.stringify({ text_boxes: boxes.length, cast_frames: castFrames, errors: errors.length }));
if (errors.length) { console.error(errors.join('\n')); process.exit(1); }
