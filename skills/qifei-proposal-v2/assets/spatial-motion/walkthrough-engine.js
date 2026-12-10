/* 穿行（walkthrough）引擎：讲者按键，一幕一幕走进品牌场景。
 * 规范见 references/spatial-motion-reserve.md「D 穿行」。由 scripts/build_walkthrough.py pack 打包，
 * 在讲解台里通过 window.__qifeiPresenter.registerStepper 接管本页的 →/←；单独打开时自己处理按键。
 *
 * 渲染只用 2D canvas：所有图片层画进 planes 张整屏画布，显存固定，不随层数增长。
 * 不要改回"一层一个 DOM 元素"：大屏 Retina 下合成层超出 Chrome 图块预算，快速翻动时会露底（2026-12 实测）。
 */
(function () {
  "use strict";
  const specs = window.QIFEI_WALKTHROUGHS || [];
  const P = window.__qifeiPresenter || null;
  const q = new URLSearchParams(location.search);
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const seg = (t, a, b) => clamp((t - a) / (b - a));
  const ease = t => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  const easeOut = t => 1 - Math.pow(1 - t, 3);
  const REST = { tx: 0, ty: 0, s: 1 };
  const mix = (a, b, k) => ({
    tx: (a.tx ?? 0) + ((b.tx ?? 0) - (a.tx ?? 0)) * k,
    ty: (a.ty ?? 0) + ((b.ty ?? 0) - (a.ty ?? 0)) * k,
    s: (a.s ?? 1) + ((b.s ?? 1) - (a.s ?? 1)) * k,
  });

  function mount(spec, host) {
    const planes = Math.max(1, spec.planes || 1);
    const scenes = spec.scenes || [];
    const steps = scenes.length;
    const dur = spec.duration_ms || 2400;
    const root = document.createElement("div");
    root.className = "wt-root";
    root.dataset.slideKey = spec.slide_key || "";
    const canvases = [], ctxs = [], slots = [];
    for (let k = 0; k < planes; k++) {
      const c = document.createElement("canvas");
      c.className = "wt-plane";
      root.appendChild(c);
      canvases.push(c);
      ctxs.push(c.getContext("2d"));
      const slot = document.createElement("div");
      slot.className = "wt-slot";
      root.appendChild(slot);
      slots.push(slot);
    }
    host.appendChild(root);

    // 文字：每幕一个整屏文字块，放在指定 plane 之上；reveal=lines 时逐行从遮罩里升起
    const texts = scenes.map(sc => {
      if (!sc.text || !sc.text.html) return null;
      const el = document.createElement("div");
      el.className = "wt-text";
      el.dataset.scene = sc.id || "";
      el.innerHTML = sc.text.html;
      slots[clamp(sc.text.plane ?? 0, 0, planes - 1)].appendChild(el);
      const lines = [];
      if (sc.text.reveal === "lines") {
        el.querySelectorAll("[data-line]").forEach(line => {
          line.classList.add("wt-line");
          line.innerHTML = `<span class="wt-in">${line.innerHTML}</span>`;
          lines.push(line.firstElementChild);
        });
      }
      return { el, lines, cfg: sc.text };
    });

    const imgs = new Map();
    for (const sc of scenes) {
      for (const L of [...(sc.layers || []), sc.sweeper].filter(Boolean)) {
        if (!imgs.has(L.src)) { const im = new Image(); im.decoding = "async"; im.src = L.src; imgs.set(L.src, im); }
      }
    }

    let W = 0, H = 0, DPR = 1, p = 0, anim = 0, ready = false;
    function resize() {
      const r = root.getBoundingClientRect();
      W = r.width; H = r.height;
      if (!W || !H) return;
      DPR = Math.max(1, Math.min(window.devicePixelRatio || 1, 3200 / W)); // 画布最宽 3200px
      for (const c of canvases) { c.width = Math.round(W * DPR); c.height = Math.round(H * DPR); }
      for (const x of ctxs) x.imageSmoothingQuality = "high";
      draw();
    }

    function drawLayer(c, L, st) {
      const im = imgs.get(L.src);
      if (!im || !im.complete || !im.naturalWidth) return;
      const over = L.over !== false && !L.__sweeper;
      const bw = over ? W * 1.04 : W, bh = over ? H * 1.04 : H;
      const x0 = over ? -W * 0.02 : 0, y0 = over ? -H * 0.02 : 0;
      const [ox, oy] = L.origin || [0.5, 0.5];
      c.setTransform(DPR, 0, 0, DPR, 0, 0);
      c.translate(x0 + ox * bw + (st.tx / 100) * bw, y0 + oy * bh + (st.ty / 100) * bh);
      c.scale(st.s, st.s);
      c.drawImage(im, -ox * bw, -oy * bh, bw, bh);
    }

    // 一幕在某个状态下画进各 plane，限定在 [x0, x1) 的竖条里
    function drawScene(i, phase, k, x0, x1) {
      const sc = scenes[i];
      for (const L of sc.layers || []) {
        const st = phase === "exit" ? mix(REST, L.exit || REST, k) : phase === "enter" ? mix(L.enter || REST, REST, k) : REST;
        const c = ctxs[clamp(L.plane ?? 0, 0, planes - 1)];
        c.save(); c.setTransform(DPR, 0, 0, DPR, 0, 0); c.beginPath(); c.rect(x0, 0, x1 - x0, H); c.clip();
        drawLayer(c, L, st);
        c.restore();
      }
      if (sc.sweeper && phase !== "enter") { // 门柱落定后属于这一幕
        const c = ctxs[planes - 1];
        c.save(); c.setTransform(DPR, 0, 0, DPR, 0, 0); c.beginPath(); c.rect(x0, 0, x1 - x0, H); c.clip();
        drawLayer(c, { ...sc.sweeper, __sweeper: true }, { tx: sc.sweeper.to ?? 0, ty: 0, s: 1 });
        c.restore();
      }
    }

    function placeText(i, phase, k, clipL, clipR, reveal) {
      const t = texts[i];
      if (!t) return;
      const st = phase === "exit" ? mix(REST, t.cfg.exit || REST, k) : phase === "enter" ? mix(t.cfg.enter || REST, REST, k) : REST;
      t.el.style.visibility = "visible";
      t.el.style.transform = `translate(${st.tx}cqw, ${st.ty}cqh) scale(${st.s})`;
      t.el.style.clipPath = clipL <= 0 && clipR >= 100 ? "" : `inset(0 ${100 - clipR}% 0 ${clipL}%)`;
      t.lines.forEach((el, j) => {
        const r = reveal === null ? 1 : easeOut(seg(reveal, 0.72 + j * 0.05, 0.92 + j * 0.05));
        el.style.transform = `translateY(${(1 - r) * 110}%)`;
      });
    }

    function draw() {
      if (!ready || !W) return;
      for (let k = 0; k < planes; k++) { ctxs[k].setTransform(1, 0, 0, 1, 0, 0); ctxs[k].clearRect(0, 0, canvases[k].width, canvases[k].height); }
      texts.forEach(t => t && (t.el.style.visibility = "hidden"));
      const i = Math.floor(clamp(p, 0, steps - 1));
      const u = p - i;
      if (u <= 1e-6 || i >= steps - 1) {
        drawScene(i, "rest", 0, 0, W);
        placeText(i, "rest", 0, 0, 100, null);
        return;
      }
      const nx = scenes[i + 1], sw = nx.sweeper;
      const w = ease(seg(u, 0.12, 0.88));
      const x = (sw.from ?? 105) + ((sw.to ?? 0) - (sw.from ?? 105)) * w;  // 门柱左缘，画宽 %
      const cut = clamp(x + (sw.spine ?? 5), 0, 100), cutX = (cut / 100) * W;
      const a = ease(seg(u, 0, 0.85)), s = easeOut(seg(u, 0.3, 1));
      drawScene(i, "exit", a, 0, Math.min(W, cutX + 1));
      placeText(i, "exit", a, 0, cut, null);
      drawScene(i + 1, "enter", s, cutX, W);
      placeText(i + 1, "enter", s, cut, 100, u);
      const c = ctxs[planes - 1];  // 门柱本身不受切缝限制，盖在切缝上
      drawLayer(c, { ...sw, __sweeper: true }, { tx: x, ty: 0, s: 1 });
    }

    function setP(v) { cancelAnimationFrame(anim); anim = 0; p = clamp(v, 0, steps - 1); draw(); }
    function animateTo(target) {
      cancelAnimationFrame(anim);
      const from = p, span = Math.abs(target - from) * dur, t0 = performance.now();
      if (span < 1) return setP(target);
      const tick = now => {
        const k = clamp((now - t0) / span);
        p = from + (target - from) * k; draw();
        anim = k < 1 ? requestAnimationFrame(tick) : 0;
      };
      anim = requestAnimationFrame(tick);
    }

    const api = {
      steps,
      setStep(n, opt = {}) { const t = clamp(n, 0, steps - 1); if (opt.animate) animateTo(t); else setP(t); },
      setP,
      root,
    };
    Promise.all([...imgs.values()].map(im => (im.decode ? im.decode().catch(() => {}) : null))).then(() => {
      ready = true; resize(); root.classList.add("wt-ready");
    });
    new ResizeObserver(resize).observe(root);
    return api;
  }

  if (P) {
    // 讲解台：挂在 .slide-frame 里，只在本页显示
    const host = document.querySelector(".slide-frame");
    for (const spec of specs) {
      const api = mount(spec, host);
      const show = snap => api.root.classList.toggle("wt-on", snap.key === spec.slide_key || snap.id === spec.slide_key);
      P.onSlideChange(show);
      show(P.currentSlide());
      P.registerStepper(spec.slide_key, api);
    }
  } else if (specs.length) {
    // 单独预览：→/空格 下一步，← 上一步；?p= 冻帧（QA 用），?screenshot=1 隐藏提示
    const host = document.getElementById("wt-stage") || document.body;
    const api = mount(specs[0], host);
    api.root.classList.add("wt-on");
    let step = Math.round(clamp(Number(q.get("p") || 0), 0, api.steps - 1));
    if (q.has("p")) api.setP(Number(q.get("p")));
    window.__wt = { setP: api.setP, steps: api.steps, setStep: n => { step = n; api.setStep(n, { animate: true }); } };
    document.addEventListener("keydown", e => {
      if (["ArrowRight", "PageDown", " ", "Enter"].includes(e.key)) { e.preventDefault(); if (step < api.steps - 1) api.setStep(++step, { animate: true }); }
      if (["ArrowLeft", "PageUp"].includes(e.key)) { e.preventDefault(); if (step > 0) api.setStep(--step, { animate: true }); }
    });
  }
})();
