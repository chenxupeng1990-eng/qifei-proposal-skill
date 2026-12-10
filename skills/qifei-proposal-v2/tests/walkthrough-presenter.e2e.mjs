// 讲解台页内步进：像讲者一样按 →/←/V，检查页码、步数、画面和双屏同步。
// Usage: node tests/walkthrough-presenter.e2e.mjs <Presenter.html> <walkthrough slide id>
import { existsSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright-core';

const [file, wtId] = process.argv.slice(2);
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
].find(c => c && existsSync(c));
if (!browserPath) { console.error('Chrome not found'); process.exit(3); }

const report = { steps: [], errors: [] };
const browser = await chromium.launch({ executablePath: browserPath, headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.on('pageerror', e => report.errors.push(String(e)));
  await page.goto(pathToFileURL(path.resolve(file)).href);
  await page.waitForFunction(() => document.querySelector('.wt-root.wt-ready'), null, { timeout: 30000 });
  const snap = async label => {
    await page.waitForTimeout(2700);  // 等转场动画走完
    report.steps.push(await page.evaluate(label => {
      const s = window.__qifeiPresenter.currentSlide();
      const root = document.querySelector('.wt-root');
      const shown = [...document.querySelectorAll('.wt-text')].filter(t => t.style.visibility === 'visible').map(t => t.dataset.scene);
      return { label, id: s.id, step: s.step, counter: document.getElementById('page-counter').textContent,
        wtOn: root.classList.contains('wt-on'), text: shown, motion: window.__qifeiPresenter.isMotionOn(),
        prevDisabled: document.getElementById('btn-prev').disabled, nextDisabled: document.getElementById('btn-next').disabled };
    }, label));
  };
  const key = async k => { await page.keyboard.press(k); };
  await snap('open');
  await key('ArrowRight'); await snap('→ 进入穿行页');
  await key('ArrowRight'); await snap('→ 第二幕');
  await key('ArrowRight'); await snap('→ 下一页');
  await key('ArrowLeft'); await snap('← 回到穿行页');
  await key('ArrowLeft'); await snap('← 第一幕');
  await key('v'); await key('ArrowRight'); await page.waitForTimeout(50);
  report.steps.push(await page.evaluate(() => ({ label: 'V 关动效后 → 立即到位', step: window.__qifeiPresenter.currentStep(),
    motion: window.__qifeiPresenter.isMotionOn(), button: document.getElementById('btn-motion').textContent,
    text: [...document.querySelectorAll('.wt-text')].filter(t => t.style.visibility === 'visible').map(t => t.dataset.scene) })));
  // 双屏：观众窗口收到带 step 的同步消息后，停在同一步
  await page.evaluate(() => window.postMessage({ __qifeiDual: true, type: 'sync', idx: 1, lang: 'zh', step: 0 }, '*'));
  await page.waitForTimeout(300);
  report.steps.push(await page.evaluate(() => ({ label: '同步消息 step=0', step: window.__qifeiPresenter.currentStep() })));
  report.wtId = wtId;
} finally {
  await browser.close();
}
console.log(JSON.stringify(report));
