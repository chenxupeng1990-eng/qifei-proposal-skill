/* 网页办公室编辑器 —— 装进网页文件里，双击打开就能看、就能改，Ctrl+S 存回文件。
 * 原理：先把网页原文完整读进来做一份干净副本，页面照常显示（动画、脚本都正常跑），
 * 每次修改同时改页面和副本，保存时只写副本，所以脚本生成的东西不会混进文件。
 * 地址后面加 ?oe=off 可以不带编辑功能地打开。 */
(function () {
  'use strict';
  var W = window, D = document;
  var ST = W.__oe || (W.__oe = {});

  /* ---------- 第一遍：读原文，加编号，重新显示 ---------- */
  if (!ST.stage) {
    if (/[?&]oe=off\b/.test(location.search)) { ST.stage = -1; return; }
    ST.stage = 1;
    var self = D.currentScript, pre = '', h = D.documentElement, attrs = '';
    for (var n = self.parentNode.firstChild; n && n !== self; n = n.nextSibling)
      pre += n.nodeType === 1 ? n.outerHTML : n.nodeType === 3 ? n.data : n.nodeType === 8 ? '<!--' + n.data + '-->' : '';
    for (var i = 0; i < h.attributes.length; i++)
      attrs += ' ' + h.attributes[i].name + '="' + h.attributes[i].value.replace(/&/g, '&amp;').replace(/"/g, '&quot;') + '"';
    ST.head = '<!DOCTYPE html>\n<html' + attrs + '>\n<head>' + pre + self.outerHTML;
    D.write('<plaintext data-oe-raw style="display:none">');
    D.addEventListener('DOMContentLoaded', function () {
      var raw = ST.head + D.querySelector('plaintext[data-oe-raw]').textContent;
      var model = new DOMParser().parseFromString(raw, 'text/html');
      ST.model = model; ST.next = 0;
      tagTree(model.documentElement);
      ST.stage = 2;
      D.open(); D.write('<!DOCTYPE html>\n' + model.documentElement.outerHTML); D.close();
    });
    return;
  }
  if (ST.stage !== 2) return;
  ST.stage = 3;

  function tagTree(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var t = all[i].tagName.toLowerCase();
      if (t === 'html' || t === 'head') continue;
      if (!all[i].hasAttribute('data-oe')) all[i].setAttribute('data-oe', ++ST.next);
    }
  }

  var M = ST.model, SVGNS = 'http://www.w3.org/2000/svg';
  var PAGE_SEL = '.slide,[data-page]';
  var SVG_PART = { g: 1, text: 1, circle: 1, rect: 1, ellipse: 1, path: 1, line: 1, polyline: 1, polygon: 1, image: 1, use: 1, foreignObject: 1 };
  var REPLACED = /^(IMG|VIDEO|CANVAS|IFRAME|INPUT|BUTTON|SELECT|TEXTAREA|svg)$/;

  /* ---------- 小工具 ---------- */
  function idOf(e) { return e && e.getAttribute && e.getAttribute('data-oe'); }
  function byId(doc, id) { return id == null ? null : doc.querySelector('[data-oe="' + id + '"]'); }
  var REG = {}; // 编号 → 页面上哪个才是原件
  function liveOf(id) {
    if (id == null) return null;
    var e = REG[id]; if (e && e.isConnected && e.getAttribute('data-oe') === String(id)) return e;
    e = byId(D, id); if (e) REG[id] = e; else delete REG[id];
    return e;
  }
  function claim(root) { // 新出现的一批东西：编号已经有主的，是复制品，摘掉它的编号
    var list = (root.hasAttribute && root.hasAttribute('data-oe') ? [root] : []).concat([].slice.call(root.querySelectorAll ? root.querySelectorAll('[data-oe]') : []));
    list.forEach(function (x) { var id = x.getAttribute('data-oe'), o = REG[id]; if (o && o !== x && o.isConnected && o.getAttribute('data-oe') === id) x.removeAttribute('data-oe'); else REG[id] = x; });
  }
  function claimAll() { // 开头认一遍：同一个编号有好几个时，位置和副本对得上的那个是原件
    var by = {};
    [].slice.call(D.querySelectorAll('[data-oe]')).forEach(function (x) { var id = x.getAttribute('data-oe'); (by[id] = by[id] || []).push(x); });
    for (var id in by) {
      var c = by[id], best = c[0];
      if (c.length > 1) { var m = byId(M, id), want = m && m.parentNode && m.parentNode.getAttribute ? m.parentNode.getAttribute('data-oe') : null, bs = -1;
        c.forEach(function (x) { var sc = (x.parentElement && x.parentElement.getAttribute('data-oe') === want ? 2 : 0) + (x.closest('[data-oe-gen]') ? -5 : 0); if (sc > bs) { bs = sc; best = x; } });
        c.forEach(function (x) { if (x !== best) x.removeAttribute('data-oe'); }); }
      REG[id] = best;
    }
    if (W.MutationObserver) new MutationObserver(function (ms) { ms.forEach(function (mu) { [].slice.call(mu.addedNodes).forEach(function (n) { if (n.nodeType === 1) claim(n); }); }); }).observe(D.documentElement, { childList: true, subtree: true });
  }
  function modelOf(el) { return byId(M, idOf(el)); }
  function tagged(e) { return !!e && e.nodeType === 1 && e.hasAttribute('data-oe') && !e.closest('[data-oe-gen]') && (e.ownerDocument !== D || liveOf(e.getAttribute('data-oe')) === e); }
  function cs(e) { return getComputedStyle(e); }
  function isSvgPart(e) { return e.namespaceURI === SVGNS && e.tagName !== 'svg' && !!SVG_PART[e.tagName]; }
  function pageOf(e) { return e && e.closest ? e.closest(PAGE_SEL) : null; }
  var DOC_SEL = '[data-doc],article.doc,main.md,.markdown-body';
  function freeAt(e) { return !!(e && e.closest) && (!!e.closest(PAGE_SEL) || !e.closest(DOC_SEL)); }
  function pages() { return [].slice.call(D.querySelectorAll(PAGE_SEL)).filter(tagged); }
  function rectOf(e) { return e.getBoundingClientRect(); }
  function scaleOf(e) { // 页面被整体缩放时，屏幕上的 1 像素对应网页里的多少
    var p = e.parentElement; if (!p || !p.offsetWidth) return 1;
    var k = rectOf(p).width / p.offsetWidth; return k > 0 ? k : 1;
  }
  function isObj(e) {
    if (!tagged(e) || e === D.body) return false;
    if (e.namespaceURI === SVGNS) return e.tagName === 'svg' || !!SVG_PART[e.tagName];
    if (/^(SCRIPT|STYLE|LINK|META|TEMPLATE|BR|WBR|SOURCE|TRACK|PLAINTEXT)$/.test(e.tagName)) return false;
    var c = cs(e);
    if (c.display === 'contents' || c.display === 'none') return false;
    if (c.display === 'inline' && !REPLACED.test(e.tagName)) return false;
    return true;
  }
  function sameBox(a, b) {
    var r = rectOf(a), s = rectOf(b);
    return Math.abs(r.left - s.left) < 2 && Math.abs(r.top - s.top) < 2 && Math.abs(r.width - s.width) < 2 && Math.abs(r.height - s.height) < 2;
  }
  // 从页面往下到鼠标所在处，能单独选中的一层层东西
  function chainOf(t) {
    var page = pageOf(t), top = page || D.body, arr = [];
    for (var e = t; e && e !== top && e !== D.documentElement; e = e.parentNode) if (e.nodeType === 1 && isObj(e)) arr.unshift(e);
    for (var j = 0; j < arr.length - 1; j++) if (isTextLeaf(arr[j]) && arr[j].namespaceURI !== SVGNS) { arr = arr.slice(0, j + 1); break; } // 字里面的东西不单独选
    var out = [];
    for (var i = 0; i < arr.length; i++) {
      if (i < arr.length - 1 && (out.length && sameBox(out[out.length - 1], arr[i]) || isLayoutOnly(arr[i]) || /^(TBODY|THEAD|TFOOT|TR)$/.test(arr[i].tagName))) continue;
      out.push(arr[i]);
    }
    var free = freeAt(t);
    // 自由画布里，占满一屏的大外框（每一屏的 section 之类）不算一层：点里面的东西直接选中那个东西
    if (free && !page) while (out.length > 1 && isBig(out[0])) out.shift();
    return { page: page, arr: out, free: free };
  }
  function isBig(e) { if (e.namespaceURI === SVGNS) return false; var r = e.getBoundingClientRect(); return r.width >= innerWidth * .9 && r.height >= innerHeight * .6; }
  function isLayoutOnly(e) { // 只管排版、自己看不见的外框（比如把两张卡片排成一行的那层）：点的时候跳过
    if (e.namespaceURI === SVGNS || REPLACED.test(e.tagName) || e.hasAttribute('id') || e.hasAttribute('data-group')) return false;
    var c = cs(e);
    if (c.backgroundImage !== 'none' || !/rgba\(0, 0, 0, 0\)|transparent/.test(c.backgroundColor)) return false;
    if (parseFloat(c.borderTopWidth) || parseFloat(c.borderLeftWidth) || parseFloat(c.borderBottomWidth) || c.boxShadow !== 'none' || c.outlineStyle !== 'none') return false;
    for (var n = e.firstChild; n; n = n.nextSibling) if (n.nodeType === 3 && n.data.trim()) return false;
    var kids = 0; for (var k = e.firstElementChild; k; k = k.nextElementSibling) if (isObj(k)) kids++;
    return kids >= 2;
  }
  function isTextLeaf(e) {
    if (!e || e.namespaceURI === SVGNS || REPLACED.test(e.tagName)) return false;
    if (!e.textContent.trim()) return false;
    var all = e.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var c = all[i]; if (c.tagName === 'BR') continue;
      if (c.tagName === 'INPUT' && /^(checkbox|radio)$/.test(c.type)) continue;
      if (REPLACED.test(c.tagName) || c.namespaceURI === SVGNS) return false;
      var d = cs(c).display;
      if (d === 'inline-block' && !c.querySelector('*:not(br)') && c.textContent.trim()) continue; // 一个个单独做动画的字，也算这行字的一部分
      if (d !== 'inline' && d !== 'none') return false;
    }
    return true;
  }
  function el(doc, tag, attrs, html) {
    var e = doc.createElement(tag);
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (html != null) e.innerHTML = html;
    return e;
  }
  // 把一段网页文字变成元素（画里的零件要放在 svg 里才能正确识别）
  function parseIn(doc, html, svgCtx) {
    var t = doc.createElement('template');
    t.innerHTML = svgCtx ? '<svg xmlns="http://www.w3.org/2000/svg">' + html + '</svg>' : html;
    var n = svgCtx ? t.content.firstChild.firstElementChild : t.content.firstElementChild;
    return doc.importNode(n, true);
  }
  function cleanForModel(node) {
    [].slice.call(node.querySelectorAll('[data-oe-gen]')).forEach(function (x) { x.remove(); });
    [node].concat([].slice.call(node.querySelectorAll('[contenteditable]'))).forEach(function (x) { x.removeAttribute && x.removeAttribute('contenteditable'); });
    [node].concat([].slice.call(node.querySelectorAll('[data-oe-ce]'))).forEach(function (x) { x.removeAttribute && x.removeAttribute('data-oe-ce'); });
    return node;
  }
  function freshIds(node) {
    [node].concat([].slice.call(node.querySelectorAll('*'))).forEach(function (x) { x.setAttribute('data-oe', ++ST.next); });
  }

  /* ---------- 修改都走这几样基本动作，每样都能撤销 ---------- */
  var undoStack = [], redoStack = [], dirty = false;
  function prim(p) { // 执行一个动作，返回把它撤回去的动作
    var m, l, inv;
    if (p.t === 'attr') {
      m = byId(M, p.id); l = liveOf(p.id); if (!m) return null;
      inv = { t: 'attr', id: p.id, name: p.name, val: m.getAttribute(p.name) };
      if (p.val == null) m.removeAttribute(p.name); else m.setAttribute(p.name, p.val);
      if (l && !p.modelOnly) {
        if (p.name === 'style') mergeStyle(l, inv.val, p.val);
        else if (p.val == null) l.removeAttribute(p.name); else l.setAttribute(p.name, p.val);
        if (p.name === 'checked') l.checked = p.val != null;
        else if (p.name === 'open') l.open = p.val != null;
        else if (p.name === 'selected') l.selected = p.val != null;
        else if (p.name === 'value' && 'value' in l) l.value = p.val == null ? '' : p.val;
      }
      return inv;
    }
    if (p.t === 'inner' || p.t === 'text') {
      m = byId(M, p.id); l = liveOf(p.id); if (!m) return null;
      var key = p.t === 'inner' ? 'innerHTML' : 'textContent';
      inv = { t: p.t, id: p.id, val: m[key] };
      m[key] = p.val;
      if (l && !p.modelOnly) { l[key] = p.val; afterLiveChange(l); }
      return inv;
    }
    if (p.t === 'remove') {
      m = byId(M, p.id); l = liveOf(p.id); if (!m) return null;
      inv = { t: 'insert', html: m.outerHTML, svg: m.namespaceURI === SVGNS && m.tagName !== 'svg', pid: idOf(m.parentNode), nid: nextTaggedId(m) };
      m.remove(); if (l) { bye(l); l.remove(); }
      return inv;
    }
    if (p.t === 'insert') {
      var mp = p.pid === 'root' ? M.body : byId(M, p.pid), lp = liveOf(p.pid);
      if (!mp) return null;
      var mn = parseIn(M, p.html, p.svg), mnext = byId(M, p.nid);
      mp.insertBefore(mn, mnext && mnext.parentNode === mp ? mnext : null);
      if (lp) {
        var ln = parseIn(D, p.html, p.svg), lnext = liveOf(p.nid);
        lp.insertBefore(ln, lnext && lnext.parentNode === lp ? lnext : null);
        afterLiveChange(ln);
      }
      return { t: 'remove', id: idOf(mn) };
    }
  }
  function bye(l) { // 要删掉的东西：让页面脚本停掉挂在它上面的动画（元素上写了 _stop 就调它，并发 oe:remove）
    tell('oe:remove', l);
    [l].concat([].slice.call(l.querySelectorAll('*'))).forEach(function (x) { if (typeof x._stop === 'function') try { x._stop(); } catch (e) {} });
  }
  function mergeStyle(l, oldV, newV) {
    var a = D.createElement('i'), b = D.createElement('i'), i, n;
    a.setAttribute('style', oldV || ''); b.setAttribute('style', newV || '');
    for (i = 0; i < a.style.length; i++) { n = a.style[i]; if (!b.style.getPropertyValue(n)) l.style.removeProperty(n); }
    for (i = 0; i < b.style.length; i++) { n = b.style[i]; l.style.setProperty(n, b.style.getPropertyValue(n), b.style.getPropertyPriority(n)); }
    if (!l.getAttribute('style')) l.removeAttribute('style');
  }
  function nextTaggedId(m) { for (var s = m.nextElementSibling; s; s = s.nextElementSibling) if (s.hasAttribute('data-oe')) return idOf(s); return null; }
  function run(list, label) { // 一次用户操作 = 若干基本动作
    var inv = [];
    list.forEach(function (p) { var r = prim(p); if (r) inv.unshift(r); });
    if (!inv.length) return;
    undoStack.push({ redo: list, undo: inv, label: label }); redoStack = [];
    if (undoStack.length > 200) undoStack.shift();
    changed();
  }
  function record(redoList, undoList, label) { undoStack.push({ redo: redoList, undo: undoList, label: label }); redoStack = []; changed(); }
  function undo() {
    var op = undoStack.pop(); if (!op) return toast('没有可以撤销的了');
    op.undo.forEach(prim); redoStack.push(op); select(null); changed();
  }
  function redo() {
    var op = redoStack.pop(); if (!op) return;
    op.redo.forEach(prim); undoStack.push(op); select(null); changed();
  }
  function tell(name, target, detail) { try { (target || D).dispatchEvent(new CustomEvent(name, { bubbles: true, detail: detail || {} })); } catch (e) {} }
  function changed() { dirty = true; refreshAll(); ui.status(); tell('oe:change'); filmLater(); }
  function afterLiveChange(l) { tell('oe:change'); }
  function selectAllIn(e) { var r = D.createRange(); r.selectNodeContents(e); var s = getSelection(); s.removeAllRanges(); s.addRange(r); }
  D.addEventListener('input', function (e) { if (edit && e.target === edit.root) tell('oe:input', e.target); }, true); // 正在打字：想边打边变的网页可以听这个

  /* ---------- 存文件 ---------- */
  function serialize() {
    var c = M.documentElement.cloneNode(true);
    [].forEach.call(c.querySelectorAll('input[type=checkbox]'), function (x) { var t = x.nextSibling; if (t && t.nodeType === 3 && /^\u00a0\S/.test(t.data)) t.data = ' ' + t.data.slice(1); }); // 待办框后面那个不会被吞掉的空格：后面有字了，存成普通空格
    cleanForModel(c);
    [c].concat([].slice.call(c.querySelectorAll('[data-oe]'))).forEach(function (x) { x.removeAttribute('data-oe'); });
    return '<!DOCTYPE html>\n' + c.outerHTML;
  }
  function fileName() { var n = decodeURIComponent(location.pathname.split('/').pop() || ''); return /\.html?$/i.test(n) ? n : 'page.html'; }
  async function save() {
    commitEdit();
    var html = serialize();
    if (/^https?:$/.test(location.protocol) && ST.putOk !== false) { // 文件是从「首页」那种能收文件的地方打开的：直接存回原处
      try {
        var post = function (extra) { return fetch(location.pathname + '?oe-save=1' + (ST.rev ? '&rev=' + ST.rev : '') + (extra || ''), { method: 'POST', headers: { 'Content-Type': 'text/plain; charset=utf-8' }, body: html }).then(function (res) { return res.ok ? res.json().catch(function () { return null; }) : null; }); };
        var rj = await post();
        if (rj && rj.oeConflict) { // 打开之后，别人（或另一个窗口）已经存过新的了
          var pick = await ui.ask('这个网页在你打开之后被别人改过', '直接保存会盖掉对方的改动（对方那份会留在历史版本里）。', ['先不存', '另存一份我的', '用我的盖掉']);
          if (pick === 0 || pick == null) return;
          rj = await post(pick === 1 ? '&mode=copy' : '&mode=force');
          if (rj && rj.copy) { dirty = false; ui.status(); toast('已另存为「' + rj.copy.split('/').pop().replace(/\.html?$/i, '') + '」，原来那份没动'); return; }
        }
        if (rj && rj.oeSaved) { if (rj.rev) ST.rev = rj.rev; dirty = false; ui.status(); toast('已存好'); return; }
      } catch (e) {}
      ST.putOk = false;
    }
    if (W.showSaveFilePicker && W.isSecureContext) {
      try {
        if (!ST.fh) ST.fh = await W.showSaveFilePicker({ suggestedName: fileName(), types: [{ description: '网页', accept: { 'text/html': ['.html', '.htm'] } }] });
        var w = await ST.fh.createWritable(); await w.write(html); await w.close();
        dirty = false; ui.status(); toast('已存好：' + ST.fh.name); return;
      } catch (e) { if (e && e.name === 'AbortError') return; }
    }
    var a = el(D, 'a', { download: fileName(), href: URL.createObjectURL(new Blob([html], { type: 'text/html' })) });
    D.documentElement.appendChild(a); a.click(); a.remove();
    dirty = false; ui.status(); toast('已下载改好的文件，用它替换原来的就行');
  }
  W.addEventListener('beforeunload', function (e) { if (dirty) { e.preventDefault(); e.returnValue = ''; } });

  /* ---------- 选中、悬停 ---------- */
  var sel = null, hover = null, edit = null, drag = null, presenting = false, gripFor = null;
  function gripBlock(arr) { // 文档里能上下换位置的那一块：最里面的段落、列表项、图、表
    for (var i = arr.length - 1; i >= 0; i--) { var e = arr[i], d = cs(e).display; if (d === 'block' || d === 'list-item' || d === 'table' || d.indexOf('flex') >= 0 || d.indexOf('grid') >= 0) return e.parentElement && tagged(e.parentElement) ? e : null; }
    return null;
  }
  /* ---------- 调格式：选中的东西直接改字号、粗细、颜色、对齐 ---------- */
  function fmtSel(what, val) {
    var list = picked().filter(function (x) { return !x.matches(PAGE_SEL) || what === 'bg'; }); if (!list.length) return;
    var first = list[0], ops = [];
    list.forEach(function (x) {
      var m = modelOf(x), props = {}; if (!m) return;
      if (isSvgPart(x)) { if (what === 'fg' || what === 'bg') ops.push({ t: 'attr', id: idOf(x), name: x.tagName === 'text' || what === 'bg' ? 'fill' : 'stroke', val: val }); return; }
      if (what === 'size+' || what === 'size-') { var k = what === 'size+' ? 1.12 : 1 / 1.12, nf = function (e) { return Math.max(8, Math.round(parseFloat(cs(e).fontSize) * k * 10) / 10) + 'px'; };
        props['font-size'] = nf(x); // 里面单独定了字号的字，一起按比例变
        [].slice.call(x.querySelectorAll('[data-oe]')).forEach(function (d) { var dm = tagged(d) && modelOf(d); if (dm && d.namespaceURI !== SVGNS && d.textContent.trim() && cs(d).fontSize !== cs(d.parentElement).fontSize) ops.push({ t: 'attr', id: idOf(d), name: 'style', val: styleWith(dm, { 'font-size': nf(d) }) }); }); }
      else if (what === 'italic') props['font-style'] = cs(first).fontStyle === 'italic' ? 'normal' : 'italic';
      else if (what === 'underline') props['text-decoration'] = /underline/.test(cs(first).textDecorationLine) ? 'none' : 'underline';
      else if (what === 'bold') props['font-weight'] = +cs(first).fontWeight >= 600 ? '400' : '700';
      else if (what === 'left' || what === 'center' || what === 'right') props['text-align'] = what;
      else if (what === 'fg') props.color = val;
      else if (what === 'bg') props.background = val;
      ops.push({ t: 'attr', id: idOf(x), name: 'style', val: styleWith(m, props) });
    });
    if (ops.length) { run(ops, '改样式'); ui.draw(); ui.bar(); }
  }
  function fmtText(what, val) { // 改字的时候：对选中的那几个字起作用
    if (!edit) return;
    if (what === 'fg' || what === 'hl') { D.execCommand('styleWithCSS', false, true); D.execCommand(what === 'fg' ? 'foreColor' : 'hiliteColor', false, val || (what === 'fg' ? 'inherit' : 'transparent')); D.execCommand('styleWithCSS', false, false); return; }
    if (what === 'link') { var s = getSelection(), a = s.anchorNode && (s.anchorNode.nodeType === 1 ? s.anchorNode : s.anchorNode.parentNode).closest('a'), url = prompt('链接地址（留空是去掉链接）', a ? a.getAttribute('href') : 'https://'); if (url == null) return; if (a && s.isCollapsed) { var r = D.createRange(); r.selectNodeContents(a); s.removeAllRanges(); s.addRange(r); } return url ? D.execCommand('createLink', false, url) : D.execCommand('unlink'); }
    if (/^(p|h1|h2|h3|blockquote)$/.test(what)) return D.execCommand('formatBlock', false, what);
    D.execCommand({ b: 'bold', i: 'italic', u: 'underline', s: 'strikeThrough', ul: 'insertUnorderedList', ol: 'insertOrderedList', clear: 'removeFormat' }[what]);
  }
  /* ---------- 旋转 ---------- */
  function angleOf(e) { var v = cs(e).rotate; return v && v !== 'none' ? parseFloat(v) || 0 : 0; }
  function startRotate(ev) {
    var e = sel, m = e && modelOf(e); if (!m) return; ev.preventDefault(); ev.stopPropagation();
    var r = rectOf(e), cx = r.left + r.width / 2, cy = r.top + r.height / 2, a0 = Math.atan2(ev.clientY - cy, ev.clientX - cx), base = angleOf(e), before = m.getAttribute('style'), now = base;
    curLock = 'grabbing'; setCur(curLock);
    function mv(me) { var a = base + (Math.atan2(me.clientY - cy, me.clientX - cx) - a0) * 180 / Math.PI; a = Math.round(((a % 360) + 540) % 360 - 180); if (!me.altKey) { var q = Math.round(a / 45) * 45; if (Math.abs(a - q) <= 4) a = q; } if (me.shiftKey) a = Math.round(a / 15) * 15; now = a; e.style.rotate = a ? a + 'deg' : ''; ui.draw(); ui.angle(a); drawLinks(); tell('oe:move', e); }
    function up() { W.removeEventListener('pointermove', mv, true); W.removeEventListener('pointerup', up, true); curLock = ''; curNow = null; refreshCur(); ui.angle(null);
      if (now === base) return; var v = styleWith(m, { rotate: now ? now + 'deg' : null }); m.setAttribute('style', v || ''); if (!v) m.removeAttribute('style');
      record([{ t: 'attr', id: idOf(e), name: 'style', val: v }], [{ t: 'attr', id: idOf(e), name: 'style', val: before }], '旋转'); }
    W.addEventListener('pointermove', mv, true); W.addEventListener('pointerup', up, true);
  }
  /* ---------- 组合 / 取消组合：几样东西包成一个整体，一起挪、一起缩放 ---------- */
  function pct(v, total) { return r2(v / (total || 1) * 100) + '%'; }
  function group() {
    var list = picked().filter(function (x) { return !x.matches(PAGE_SEL) && !isSvgPart(x); }), par = list[0] && list[0].parentElement;
    if (list.length < 2) return toast('先选中两样以上（按住 Shift 点，或拉框）');
    if (list.some(function (x) { return x.parentElement !== par || moveInfo(x).kind !== 'abs' || !x.offsetParent || x.offsetParent !== list[0].offsetParent; })) return toast('只有同一页里自由摆放的东西能组合');
    var op = list[0].offsetParent, pw = op.clientWidth, ph = op.clientHeight, L = 1e9, T = 1e9, R = -1e9, B = -1e9;
    list.forEach(function (x) { L = Math.min(L, x.offsetLeft); T = Math.min(T, x.offsetTop); R = Math.max(R, x.offsetLeft + x.offsetWidth); B = Math.max(B, x.offsetTop + x.offsetHeight); });
    var order = [].slice.call(par.children).filter(function (x) { return list.indexOf(x) >= 0; }), g = M.createElement('div');
    g.setAttribute('data-group', ''); g.setAttribute('style', 'position:absolute;left:' + pct(L, pw) + ';top:' + pct(T, ph) + ';width:' + pct(R - L, pw) + ';height:' + pct(B - T, ph));
    order.forEach(function (x) { var mm = modelOf(x), c = mm.cloneNode(true), tall = !!mm.style.height || /^(IMG|VIDEO|CANVAS|svg)$/.test(x.tagName);
      c.setAttribute('style', styleWith(mm, { left: pct(x.offsetLeft - L, R - L), top: pct(x.offsetTop - T, B - T), right: 'auto', bottom: 'auto', width: pct(x.offsetWidth, R - L), height: tall ? pct(x.offsetHeight, B - T) : null }) || ''); g.appendChild(c); });
    g.setAttribute('data-oe', ++ST.next);
    var last = modelOf(order[order.length - 1]), ops = [{ t: 'insert', html: g.outerHTML, pid: idOf(par), nid: nextTaggedId(last) }].concat(order.map(function (x) { return { t: 'remove', id: idOf(x) }; }));
    // 先删原来的再放组合进去（里面的东西编号不变，连着它们的线照样认得）
    run(ops.slice(1).concat([{ t: 'insert', html: g.outerHTML, pid: idOf(par), nid: nextTaggedId(last) }]), '组合');
    select(liveOf(g.getAttribute('data-oe')));
  }
  function ungroup(e) {
    if (!e || !e.hasAttribute('data-group')) return; var m = modelOf(e), par = e.parentElement, op = e.offsetParent; if (!m || !op) return;
    var pw = op.clientWidth, ph = op.clientHeight, kids = [].slice.call(e.children).filter(tagged), nid = nextTaggedId(m), ops = [{ t: 'remove', id: idOf(e) }], ids = [];
    kids.forEach(function (x) { var mm = modelOf(x), c = mm.cloneNode(true), tall = !!mm.style.height;
      c.setAttribute('style', styleWith(mm, { left: pct(e.offsetLeft + x.offsetLeft, pw), top: pct(e.offsetTop + x.offsetTop, ph), width: pct(x.offsetWidth, pw), height: tall ? pct(x.offsetHeight, ph) : null }) || '');
      ops.push({ t: 'insert', html: c.outerHTML, pid: idOf(par), nid: nid }); ids.push(idOf(x)); });
    run(ops, '取消组合'); selectMany(ids.map(liveOf).filter(Boolean));
  }
  /* ---------- 每页的备注（讲的时候给自己看的话），存在这一页里一个看不见的块上 ---------- */
  function notesOf(pg) { return pg ? [].filter.call(pg.children, function (x) { return x.hasAttribute('data-notes') && tagged(x); })[0] || null : null; }
  function notesText(pg) { var n = notesOf(pg); return n ? n.textContent : ''; }
  function setNotes(pg, text) {
    var n = notesOf(pg), m = modelOf(pg); if (!m || text === notesText(pg)) return;
    if (n) return run(text.trim() ? [{ t: 'text', id: idOf(n), val: text }] : [{ t: 'remove', id: idOf(n) }], '改备注');
    if (!text.trim()) return;
    var a = M.createElement('aside'); a.setAttribute('data-notes', ''); a.setAttribute('hidden', ''); a.textContent = text; a.setAttribute('data-oe', ++ST.next);
    run([{ t: 'insert', html: a.outerHTML, pid: idOf(pg), nid: null }], '改备注');
  }
  /* ---------- 查找和替换（Ctrl+F）：找的是网页里能改的字 ---------- */
  var FIND = { q: '', hits: [], i: -1 };
  function findNodes() {
    var out = [], tw = D.createTreeWalker(D.body, NodeFilter.SHOW_TEXT, { acceptNode: function (n) { var p = n.parentNode; if (!p || !p.closest || !n.data.trim()) return NodeFilter.FILTER_REJECT; if (p.closest('[data-oe-gen],script,style,[data-oe-live],[hidden],[data-oe-off]')) return NodeFilter.FILTER_REJECT; var h = p.closest('[data-oe]'); return h && tagged(h) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT; } }), n;
    while ((n = tw.nextNode())) out.push(n); return out;
  }
  function findRun(q, keep) {
    FIND.q = q; FIND.hits = []; if (!keep) FIND.i = -1;
    if (q) { var ql = q.toLowerCase(); findNodes().forEach(function (n) { var t = n.data.toLowerCase(), at = 0, k; while ((k = t.indexOf(ql, at)) >= 0) { FIND.hits.push({ n: n, a: k, b: k + q.length }); at = k + q.length; } }); }
    if (FIND.hits.length) FIND.i = clampI(FIND.i < 0 ? firstVisibleHit() : FIND.i); else FIND.i = -1;
    findPaint(); return FIND.hits.length;
  }
  function clampI(i) { var n = FIND.hits.length; return n ? ((i % n) + n) % n : -1; }
  function hitRange(h) { var r = D.createRange(); try { r.setStart(h.n, h.a); r.setEnd(h.n, h.b); } catch (e) { return null; } return r; }
  function firstVisibleHit() { for (var i = 0; i < FIND.hits.length; i++) { var r = hitRange(FIND.hits[i]), q = r && r.getBoundingClientRect(); if (q && q.bottom > 0 && q.height) return i; } return 0; }
  function findPaint() {
    if (!W.CSS || !CSS.highlights || !W.Highlight) return;
    var all = FIND.hits.map(hitRange).filter(Boolean), cur = FIND.i >= 0 ? hitRange(FIND.hits[FIND.i]) : null;
    if (all.length) CSS.highlights.set('oe-find', new (W.Highlight.bind.apply(W.Highlight, [null].concat(all)))()); else CSS.highlights.delete('oe-find');
    if (cur) CSS.highlights.set('oe-find-cur', new W.Highlight(cur)); else CSS.highlights.delete('oe-find-cur');
  }
  function findGo(d) { if (!FIND.hits.length) return; FIND.i = clampI(FIND.i + d); var h = FIND.hits[FIND.i], r = hitRange(h); findPaint(); if (r) { var el0 = h.n.parentNode, q = r.getBoundingClientRect(); if (q.top < 70 || q.bottom > innerHeight - 90) el0.scrollIntoView({ block: 'center' }); } }
  function hostOf(n) { var h = n.parentNode.closest('[data-oe]'); while (h && !tagged(h)) h = h.parentNode.closest('[data-oe]'); return h; }
  function syncHosts(hosts, label) { // 页面上的字已经改了：把这些块同步进文件，记成一步
    var redo = [], undo2 = [];
    hosts.forEach(function (h) { var m = modelOf(h); if (!m) return; var tmp = h.cloneNode(true); cleanForModel(tmp); var after = tmp.innerHTML, before = m.innerHTML; if (after === before) return; m.innerHTML = after; redo.push({ t: 'inner', id: idOf(h), val: after }); undo2.unshift({ t: 'inner', id: idOf(h), val: before }); });
    if (redo.length) record(redo, undo2, label);
  }
  function findReplace(to, all) {
    if (!FIND.hits.length) return 0; commitEdit();
    var list = all ? FIND.hits.slice() : [FIND.hits[FIND.i]], hosts = [], n = 0;
    list.slice().reverse().forEach(function (h) { var host = hostOf(h.n); if (!host) return; h.n.data = h.n.data.slice(0, h.a) + to + h.n.data.slice(h.b); if (hosts.indexOf(host) < 0) hosts.push(host); n++; });
    syncHosts(hosts, '替换'); var keepI = FIND.i; findRun(FIND.q, true); FIND.i = FIND.hits.length ? clampI(all ? 0 : keepI) : -1; findPaint(); if (!all && FIND.hits.length) findGo(0);
    return n;
  }
  function findClose() { FIND.q = ''; FIND.hits = []; FIND.i = -1; findPaint(); }

  function distribute(axis) { // 三样以上：两头不动，中间的排成等距
    var list = picked().filter(function (x) { return !x.matches(PAGE_SEL); }); if (list.length < 3) return toast('选中三样以上才能排等距');
    var h = axis === 'h', rs = list.map(function (x) { return { e: x, r: rectOf(x) }; }).sort(function (a, b) { return h ? a.r.left - b.r.left : a.r.top - b.r.top; });
    var total = rs.reduce(function (a, x) { return a + (h ? x.r.width : x.r.height); }, 0), first = rs[0].r, last = rs[rs.length - 1].r, span = (h ? last.right - first.left : last.bottom - first.top), gap = (span - total) / (rs.length - 1), pos = h ? first.left : first.top;
    var els = [], ds = []; rs.forEach(function (x) { els.push(x.e); ds.push(h ? { dx: pos - x.r.left, dy: 0 } : { dx: 0, dy: pos - x.r.top }); pos += (h ? x.r.width : x.r.height) + gap; });
    moveMany(els, ds, '等距'); selectMany(list);
  }
  var fmtClip = null;
  function toEdgePage(pg, last) { var ps = pages(), m = modelOf(pg), i = ps.indexOf(pg); if (!m || (last ? i === ps.length - 1 : i === 0)) return; var id = idOf(pg), ref = last ? nextTaggedId(modelOf(ps[ps.length - 1])) : idOf(ps[0]); run([{ t: 'remove', id: id }, { t: 'insert', html: m.outerHTML, pid: idOf(m.parentNode), nid: ref }], '挪页'); var l = liveOf(id); if (l) { l.scrollIntoView({ block: 'center' }); select(l); } }
  function toEdge(e, front) { // 放到最上面 / 最下面一层
    var m = modelOf(e); if (!m) return; var sibs = [].filter.call(m.parentNode.children, function (x) { return x.hasAttribute('data-oe') && !/^(SCRIPT|STYLE)$/.test(x.tagName); }), i = sibs.indexOf(m);
    if (front ? i === sibs.length - 1 : i === 0) return toast(front ? '已经在最上面了' : '已经在最下面了');
    var id = idOf(m); run([{ t: 'remove', id: id }, { t: 'insert', html: m.outerHTML, svg: isSvgPart(e), pid: idOf(m.parentNode), nid: front ? nextTaggedId(sibs[sibs.length - 1]) : idOf(sibs[0]) }], front ? '置顶' : '置底'); select(liveOf(id));
  }
  function copySel(cut) { // 不经过键盘的复制（右键菜单用）
    var list = picked().filter(function (x) { return modelOf(x); }); if (!list.length) return;
    var text = list.map(function (x) { return x.textContent.trim(); }).join('\n') || ' ';
    clipObj = { text: text, n: 0, loose: true, items: list.map(function (x) { return { html: modelOf(x).outerHTML, id: idOf(x), pid: idOf(x.parentNode), svg: isSvgPart(x), page: idOf(pageOf(x)), isPage: x.matches(PAGE_SEL) }; }) };
    try { if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { clipObj.loose = false; }, function () {}); } catch (x) {}
    if (cut) { run(list.map(function (x) { return { t: 'remove', id: idOf(x) }; }), '剪切'); select(null); clipObj.cut = true; }
  }
  function ctxItems(onPage) {
    var one = sel && multi.length < 2 && !sel.matches(PAGE_SEL), many = multi.length > 1, pg = sel && sel.matches(PAGE_SEL), it = [];
    if (one || many) it.push(['剪切', 'Ctrl+X', function () { copySel(true); }], ['复制', 'Ctrl+C', function () { copySel(false); }]);
    if (pg) it.push(['复制这一页', 'Ctrl+C', function () { copySel(false); }]);
    if (clipObj) it.push(['粘贴', 'Ctrl+V', function () { pasteObjects(); }]);
    if (one) it.push(['复制一份', 'Ctrl+D', function () { duplicate(sel); }], ['-'], ['放到最上面', '', function () { toEdge(sel, true); }], ['上移一层', 'Ctrl+Shift+]', function () { shiftEl(sel, 1); }], ['下移一层', 'Ctrl+Shift+[', function () { shiftEl(sel, -1); }], ['放到最下面', '', function () { toEdge(sel, false); }]);
    if (one && freeAt(sel) && !isTextLeaf(sel)) it.push(['-'], ['左右翻转', '', function () { flip(sel, 0); }], ['上下翻转', '', function () { flip(sel, 1); }]);
    if (one && sel.hasAttribute('data-group')) it.push(['-'], ['取消组合', 'Ctrl+Shift+G', function () { ungroup(sel); }]);
    if (many) it.push(['-'], ['组合', 'Ctrl+G', function () { group(); }], ['横向等距', '', function () { distribute('h'); }], ['纵向等距', '', function () { distribute('v'); }]);
    if (pg) it.push(['-'], ['在后面新建一页', 'Ctrl+M', function () { newPage(sel); }], ['复制一份这一页', 'Ctrl+D', function () { duplicate(sel); }]);
    if (one || many || pg) it.push(['-'], ['删除', 'Delete', function () { if (many) { run(picked().map(function (x) { return { t: 'remove', id: idOf(x) }; }), '删除'); select(null); } else removeEl(sel); }]);
    if (one) it.push(['选中外面那一层', 'Esc', function () { var c = chainOf(sel), i = c.arr.indexOf(sel); select(i > 0 ? c.arr[i - 1] : (c.page && c.page !== sel ? c.page : null)); }], ['改源码', '', function () { editSource(sel); }]);
    return it;
  }
  W.addEventListener('contextmenu', function (e) { // 右键：选中点到的东西，弹出常用操作
    if (TB && TB.wants(e)) return;
    if (presenting || edit || inUI(e) || (drag && drag.armed)) return; var t = e.target.nodeType === 1 ? e.target : e.target.parentNode;
    if (isLive(t) || !freeAt(t)) return; var c = chainOf(t); if (!c.arr.length && !c.page) return;
    var hit = picked().filter(function (x) { return c.arr.indexOf(x) >= 0; })[0];
    if (!hit) select(c.arr.length && !(c.arr.length === 1 && !c.page && isBig(c.arr[0])) ? c.arr[0] : c.page);
    var items = ctxItems(); if (!items.length) return; e.preventDefault(); ui.ctx(e.clientX, e.clientY, items);
  }, true);
  function flip(e, v) { var m = modelOf(e); if (!m) return; var p = (cs(e).scale === 'none' ? '1 1' : cs(e).scale).split(' '), sx = parseFloat(p[0]) || 1, sy = p.length > 1 ? parseFloat(p[1]) || 1 : sx; if (v) sy = -sy; else sx = -sx; run([{ t: 'attr', id: idOf(e), name: 'style', val: styleWith(m, { scale: sx === 1 && sy === 1 ? '' : sx + ' ' + sy }) }], '翻转'); ui.draw(); }
  function centerOnPage(axis) { // 把选中的东西放到这一页的正中（只动一个方向）
    var list = picked().filter(function (x) { return !x.matches(PAGE_SEL); }), pg = list[0] && pageOf(list[0]); if (!pg) return;
    var pr = rectOf(pg), u = unionRect(list), d = axis === 'h' ? { dx: pr.left + pr.width / 2 - u.left - u.width / 2, dy: 0 } : { dx: 0, dy: pr.top + pr.height / 2 - u.top - u.height / 2 };
    moveMany(list, d, '居中'); if (list.length > 1) selectMany(list); else select(list[0]);
  }
  /* ---------- 直接改这样东西的网页源码（HTML / 样式），给会写网页的人和模型用 ---------- */
  function editSource(e) {
    var m = modelOf(e); if (!m) return;
    var c = m.cloneNode(true); [c].concat([].slice.call(c.querySelectorAll('[data-oe]'))).forEach(function (x) { x.removeAttribute('data-oe'); });
    [].slice.call(c.querySelectorAll('script[data-oe-lib],script[data-oe-editor]')).forEach(function (x) { x.textContent = ''; });
    var svg = isSvgPart(e), id = idOf(e);
    ui.dialog('改源码 &lt;' + e.tagName.toLowerCase() + '&gt;', '这是这样东西的网页源码，标签、样式、内容都能改；改完点「好」，改错了 Ctrl+Z 退回。', c.outerHTML, function (v) {
      var n; try { n = parseIn(M, v.trim(), svg); } catch (x) { n = null; }
      if (!n) return toast('源码不完整，没有改');
      freshIds(n); var mm = byId(M, id); if (!mm) return;
      run([{ t: 'insert', html: n.outerHTML, svg: svg, pid: idOf(mm.parentNode), nid: id }, { t: 'remove', id: id }], '改源码');
      select(liveOf(idOf(n)));
    });
  }
  /* ---------- 改字时的快捷键（对照微软和谷歌的官方清单） ---------- */
  function curBlock() { var n = caretEl(), root = edit.root; if (!n || n === root) return root; var b = n; while (b && b !== root && !/^(P|H[1-6]|LI|BLOCKQUOTE|PRE|DIV|TD|TH)$/.test(b.tagName)) b = b.parentNode; return b || root; }
  function sizeText(d) {
    var s = getSelection(); if (!s.rangeCount) return; var b = curBlock();
    if (s.isCollapsed) { if (b) b.style.fontSize = Math.max(8, Math.round(parseFloat(cs(b).fontSize) + d * 2)) + 'px'; return; }
    var base = parseFloat(cs(caretEl() || b).fontSize); D.execCommand('styleWithCSS', false, false); D.execCommand('fontSize', false, '7');
    var made = []; [].forEach.call(edit.root.querySelectorAll('font[size="7"]'), function (f) { var sp = el(D, 'span'); sp.style.fontSize = Math.max(8, Math.round(base + d * 2)) + 'px'; while (f.firstChild) sp.appendChild(f.firstChild); f.replaceWith(sp); made.push(sp); });
    if (made.length) { var r = D.createRange(); r.setStartBefore(made[0]); r.setEndAfter(made[made.length - 1]); s.removeAllRanges(); s.addRange(r); }
  }
  function moveBlock(dir) {
    var b = curBlock(), s = getSelection(); if (!b || b === edit.root) return; var a = s.anchorNode, ao = s.anchorOffset, sib = dir < 0 ? b.previousElementSibling : b.nextElementSibling; if (!sib) return;
    if (dir < 0) b.parentNode.insertBefore(b, sib); else sib.after(b);
    try { var r = D.createRange(); r.setStart(a, ao); r.collapse(true); s.removeAllRanges(); s.addRange(r); } catch (x) {}
  }
  function toggleTodo() {
    var b = curBlock(); if (!b || b === edit.root) return; var s = getSelection();
    if (b.tagName === 'LI') { var cb = todoBox(b); if (cb) { var nx = cb.nextSibling; cb.remove(); if (nx && nx.nodeType === 3) nx.data = nx.data.replace(/^[  ]/, ''); b.style.removeProperty('list-style'); if (!b.getAttribute('style')) b.removeAttribute('style'); } else { b.style.listStyle = 'none'; b.insertBefore(D.createTextNode(' '), b.firstChild); b.insertBefore(el(D, 'input', { type: 'checkbox' }), b.firstChild); } return; }
    var ul = el(D, 'ul'), li = el(D, 'li'); li.style.listStyle = 'none'; li.appendChild(el(D, 'input', { type: 'checkbox' })); var sp = D.createTextNode('\u00a0'); li.appendChild(sp); while (b.firstChild) li.appendChild(b.firstChild); ul.appendChild(li); b.replaceWith(ul);
    var r = D.createRange(); r.selectNodeContents(li); r.collapse(false); s.removeAllRanges(); s.addRange(r);
  }
  function textShortcut(e, mod, k) {
    if (!mod && !e.altKey) return false;
    var sh = e.shiftKey, alt = e.altKey, code = e.code || '', b = curBlock(), up = e.key === 'ArrowUp', down = e.key === 'ArrowDown';
    if (mod && !alt && /^[elrj]$/.test(k) && (!sh || k !== 'l')) { if (b) { b.style.textAlign = { e: 'center', l: 'left', r: 'right', j: 'justify' }[k]; } return true; }
    if (mod && alt && /^Digit[0-6]$/.test(code)) { D.execCommand('formatBlock', false, code === 'Digit0' ? 'p' : 'h' + code.slice(5)); return true; }
    if (mod && sh && !alt && k === 'n') { D.execCommand('formatBlock', false, 'p'); return true; }
    if (mod && sh && (code === 'Period' || code === 'Comma')) { sizeText(code === 'Period' ? 1 : -1); return true; }
    if (mod && !sh && !alt && (e.key === ']' || e.key === '[')) { sizeText(e.key === ']' ? .5 : -.5); return true; }
    if (mod && sh && !alt && (k === 'l' || code === 'Digit8')) { D.execCommand('insertUnorderedList'); return true; }
    if (mod && sh && !alt && code === 'Digit7') { D.execCommand('insertOrderedList'); return true; }
    if (mod && sh && !alt && code === 'Digit9') { toggleTodo(); return true; }
    if (mod && sh && !alt && k === 'x') { D.execCommand('strikeThrough'); return true; }
    if (mod && !alt && code === 'Backslash') { D.execCommand('removeFormat'); return true; }
    if ((alt && sh && (up || down)) || (mod && sh && !alt && (up || down) && b && b.tagName === 'LI')) { moveBlock(up ? -1 : 1); return true; }
    if ((alt && sh && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) || (mod && !alt && k === 'm')) { var out = e.key === 'ArrowLeft' || (k === 'm' && sh);
      if (b && b.tagName === 'LI') mdKey({ key: 'Tab', shiftKey: out, preventDefault: function () {} }); else if (b && b !== edit.root) { var ml = Math.max(0, (parseFloat(b.style.marginLeft) || 0) + (out ? -2 : 2)); b.style.marginLeft = ml ? ml + 'em' : ''; if (!b.getAttribute('style')) b.removeAttribute('style'); } return true; }
    return false;
  }
  /* ---------- 表格：改格子的时候加减行列 ---------- */
  function tableOp(what) { TB.cmd(what); }
  /* ---------- 插入：文本框、形状、图片、表格、分割线 ---------- */
  function caretEl() { var s0 = getSelection(), an = edit && s0.rangeCount ? s0.anchorNode : null; return an && edit.root.contains(an) ? (an.nodeType === 1 ? an : an.parentNode) : null; }
  function insertHost(hint) { // 往哪放：幻灯片的当前页；文档里当前这一段的后面；别的网页放进眼前这一屏
    var at = hint || sel; if (edit && !hint) { var s0 = getSelection(), an = s0.rangeCount ? s0.anchorNode : null; at = an && edit.root.contains(an) ? (an.nodeType === 1 ? an : an.parentNode) : edit.root; }
    if (!at || !D.contains(at)) at = D.elementFromPoint(innerWidth / 2, innerHeight / 2) || D.body;
    var pg = pageOf(at); if (!pg) { var ps = pages(); if (ps.length) pg = ps.reduce(function (a, b) { var ra = rectOf(a), rb = rectOf(b), m = innerHeight / 2; return Math.abs((ra.top + ra.bottom) / 2 - m) < Math.abs((rb.top + rb.bottom) / 2 - m) ? a : b; }); }
    if (pg && !isBigFlow(pg)) return { kind: 'page', el: pg };
    var doc = at.closest ? at.closest(DOC_SEL) : null; if (!doc && !pg) doc = D.querySelector(DOC_SEL);
    if (doc && tagged(doc)) { var blk = at !== doc && doc.contains(at) ? at : null; while (blk && blk.parentNode !== doc) blk = blk.parentNode; return { kind: 'doc', el: doc, after: blk && tagged(blk) ? blk : null }; }
    var sc = pg || scopeOf(at.nodeType === 1 ? at : D.body); return { kind: 'flow', el: tagged(sc) ? sc : D.body };
  }
  function isBigFlow(pg) { return !pg.matches('.slide') && cs(pg).position === 'static'; } // 写了 data-page 的长页面的一屏：不是能放绝对定位的画布
  var insN = 0;
  function insertThing(kind, src) {
    var hint = caretEl() || (edit ? edit.root : null); commitEdit(); // 先把正在改的字收好（新打出来的段落这时才有编号）
    var h = insertHost(hint && D.contains(hint) ? hint : null), abs = h.kind === 'page', off = (insN++ % 5), P = function (l, t, extra) { return abs ? 'position:absolute;left:' + (l + off * 2) + '%;top:' + (t + off * 3) + '%;' + (extra || '') : (extra || ''); }, html;
    var cell = 'border:1px solid #cbd5e1;padding:6px 10px', tdS = h.kind === 'doc' ? '' : ' style="' + cell + '"';
    if (kind === 'text') html = '<p style="' + P(36, 44, 'margin:0;') + '">点两下改字</p>';
    else if (kind === 'title') html = h.kind === 'doc' ? '<h2>小标题</h2>' : '<h3 style="' + P(34, 40, 'margin:0;') + '">小标题</h3>';
    else if (kind === 'rect') html = '<div style="' + P(38, 36, 'width:' + (abs ? '22%' : '260px') + ';height:' + (abs ? '26%' : '150px') + ';background:var(--accent,#3b82f6);border-radius:10px;') + '"></div>';
    else if (kind === 'circle') html = '<div style="' + P(42, 34, 'width:' + (abs ? '16%' : '160px') + ';aspect-ratio:1;background:var(--accent,#3b82f6);border-radius:50%;') + '"></div>';
    else if (kind === 'line') html = '<div style="' + P(30, 50, 'width:' + (abs ? '40%' : '100%') + ';height:3px;background:currentColor;') + '"></div>';
    else if (kind === 'hr') html = '<hr>';
    else if (kind === 'html') html = src;
    else if (kind === 'img') html = '<img alt="" src="' + src + '" style="' + P(30, 24, abs ? 'width:40%;' : 'max-width:100%;display:block;margin:12px auto;') + '">';
    else if (kind === 'table') html = '<table style="' + P(24, 36, (abs ? 'width:52%;' : h.kind === 'doc' ? '' : 'width:100%;') + (h.kind === 'doc' ? '' : 'border-collapse:collapse;')) + '"><tbody>' + ['th', 'td', 'td'].map(function (t, i) { return '<tr>' + [1, 2, 3].map(function (j) { return '<' + t + tdS + '>' + (i ? '' : '第 ' + j + ' 列') + '</' + t + '>'; }).join('') + '</tr>'; }).join('') + '</tbody></table>';
    else return;
    var n = parseIn(M, html); if (!n.getAttribute('style')) n.removeAttribute('style'); freshIds(n);
    var mp = modelOf(h.el) || M.body, nid = null;
    if (h.after) nid = nextTaggedId(modelOf(h.after)); else if (h.kind !== 'page') { var sc = [].filter.call(mp.children, function (x) { return x.tagName === 'SCRIPT' && x.hasAttribute('data-oe'); })[0]; nid = sc ? idOf(sc) : null; }
    run([{ t: 'insert', html: n.outerHTML, pid: idOf(mp), nid: nid }], '插入');
    var l = liveOf(idOf(n)); if (l) { var r = rectOf(l); if (r.bottom < 0 || r.top > innerHeight) l.scrollIntoView({ block: 'center' }); select(l); if ((kind === 'text' || kind === 'title') && h.kind !== 'doc') { startEdit(l); selectAllIn(l); } else if (h.kind === 'doc' && (kind === 'title' || kind === 'text')) { startEdit(editRootFor(l, false)); selectAllIn(l); } }
  }
  function addImage(file) { // 大图先缩一缩再放进文件里
    if (!file || !/^image\//.test(file.type)) return;
    var rd = new FileReader();
    rd.onload = function () {
      var url = rd.result, put = function (u) { if (edit && !/^(TD|TH)$/.test(edit.root.tagName)) { D.execCommand('insertHTML', false, '<img alt="" src="' + u + '" style="max-width:100%">'); } else insertThing('img', u); };
      if (file.size < 400000 || /svg|gif/.test(file.type)) return put(url);
      var im = new Image(); im.onload = function () { var k = Math.min(1, 1600 / Math.max(im.width, im.height)), c = D.createElement('canvas'); c.width = Math.round(im.width * k); c.height = Math.round(im.height * k); c.getContext('2d').drawImage(im, 0, 0, c.width, c.height); var out = c.toDataURL(/png/.test(file.type) ? 'image/png' : 'image/jpeg', .86); put(out.length < url.length ? out : url); }; im.onerror = function () { put(url); }; im.src = url;
    };
    rd.readAsDataURL(file);
  }
  // 从 Word、网页复制来的内容：只留标题、段落、列表、表格、粗斜体、链接、颜色这些，别的样式都不带
  function cleanPaste(html, blocks) {
    var doc = new DOMParser().parseFromString(html, 'text/html'), KEEP = /^(P|BR|B|STRONG|I|EM|U|S|DEL|A|CODE|PRE|BLOCKQUOTE|UL|OL|LI|H1|H2|H3|H4|H5|H6|TABLE|THEAD|TBODY|TR|TD|TH|IMG|HR|SUB|SUP|SPAN)$/, INL = /^(BR|B|STRONG|I|EM|U|S|DEL|A|CODE|SUB|SUP|SPAN)$/;
    (function walk(n) {
      [].slice.call(n.childNodes).forEach(function (c) {
        if (c.nodeType === 8) return c.remove(); if (c.nodeType !== 1) return;
        if (/^(SCRIPT|STYLE|META|LINK|TITLE|HEAD|IFRAME|OBJECT|SVG|svg|BUTTON|INPUT|SELECT|TEXTAREA)$/.test(c.tagName)) return c.remove();
        walk(c);
        var st = c.style, keep = {}; ['color', 'background-color', 'font-weight', 'font-style', 'text-decoration-line'].forEach(function (k) { var v = st.getPropertyValue(k); if (v && !/^(inherit|initial|normal|none|transparent|rgb\(0, 0, 0\)|#000(000)?|black|windowtext)$/i.test(v)) keep[k] = v; });
        var ok = KEEP.test(c.tagName) && (blocks || INL.test(c.tagName));
        if (c.tagName === 'DIV' && blocks && ![].some.call(c.children, function (x) { return !INL.test(x.tagName); }) && c.textContent.trim()) { var p = doc.createElement('p'); while (c.firstChild) p.appendChild(c.firstChild); c.replaceWith(p); return; }
        if (!ok || (c.tagName === 'SPAN' && !Object.keys(keep).length)) { var end = !blocks && !INL.test(c.tagName) && c.textContent.trim() && c.nextSibling ? doc.createElement('br') : null; while (c.firstChild) c.parentNode.insertBefore(c.firstChild, c); if (end) c.parentNode.insertBefore(end, c); return c.remove(); }
        var href = c.getAttribute('href'), src = c.getAttribute('src'), alt = c.getAttribute('alt'), cspan = c.getAttribute('colspan'), rspan = c.getAttribute('rowspan');
        [].slice.call(c.attributes).forEach(function (a) { c.removeAttribute(a.name); });
        if (c.tagName === 'A' && href && !/^javascript:/i.test(href)) c.setAttribute('href', href);
        if (c.tagName === 'IMG') { if (!src || /^file:/i.test(src)) return c.remove(); c.setAttribute('src', src); c.setAttribute('alt', alt || ''); c.setAttribute('style', 'max-width:100%'); }
        if (cspan) c.setAttribute('colspan', cspan); if (rspan) c.setAttribute('rowspan', rspan);
        if (c.tagName === 'SPAN') for (var k in keep) c.style.setProperty(k, keep[k]);
      });
    })(doc.body);
    return doc.body.innerHTML.replace(/<p>\s*(?:&nbsp;)?\s*<\/p>/g, '');
  }
  /* ---------- 复制、剪切、粘贴选中的东西（可以贴到别的页上） ---------- */
  var clipObj = null;
  function typingIn(t) { return !!t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName || '') || t.isContentEditable); }
  function onCopy(e, cut) {
    if (TB && TB.copy(e, cut)) return;
    if (edit || presenting || !sel || isLive(e.target) || typingIn(e.composedPath ? e.composedPath()[0] : e.target)) return;
    var list = picked().filter(function (x) { return modelOf(x); }); if (!list.length) return;
    var text = list.map(function (x) { return x.textContent.trim(); }).join('\n') || ' ';
    clipObj = { text: text, n: 0, items: list.map(function (x) { return { html: modelOf(x).outerHTML, id: idOf(x), pid: idOf(x.parentNode), svg: isSvgPart(x), page: idOf(pageOf(x)), isPage: x.matches(PAGE_SEL) }; }) };
    e.clipboardData.setData('text/plain', text);
    e.clipboardData.setData('text/html', list.map(function (x) { var c = modelOf(x).cloneNode(true); [c].concat([].slice.call(c.querySelectorAll('[data-oe]'))).forEach(function (y) { y.removeAttribute('data-oe'); }); return c.outerHTML; }).join(''));
    e.preventDefault();
    if (cut) { run(list.map(function (x) { return { t: 'remove', id: idOf(x) }; }), '剪切'); select(null); clipObj.cut = true; }
  }
  function pasteObjects() {
    var tgt = sel ? (sel.matches(PAGE_SEL) ? sel : pageOf(sel)) : null, ops = [], ids = []; clipObj.n++;
    clipObj.items.forEach(function (it) {
      var c = cloneHtml(parseIn(M, it.html, it.svg)), pid, nid = null;
      if (it.isPage) { var ref = tgt ? modelOf(tgt) : byId(M, it.id); if (!ref) return; pid = idOf(ref.parentNode); nid = nextTaggedId(ref); }
      else {
        var par = byId(M, it.pid), here = !tgt || idOf(tgt) === it.page;
        if (par && here) { pid = it.pid; var orig = byId(M, it.id); nid = orig && orig.parentNode === par ? nextTaggedId(orig) : null;
          if (!it.svg && !clipObj.cut) { var k = clipObj.n; if (/%$/.test(c.style.left) && /%$/.test(c.style.top)) { c.style.left = r2(parseFloat(c.style.left) + 1.6 * k) + '%'; c.style.top = r2(parseFloat(c.style.top) + 2.6 * k) + '%'; } else { var tr = /(-?[\d.]+)px\s+(-?[\d.]+)px/.exec(c.style.translate || ''); c.style.translate = ((tr ? +tr[1] : 0) + 20 * k) + 'px ' + ((tr ? +tr[2] : 0) + 20 * k) + 'px'; } } }
        else if (tgt) pid = idOf(tgt); else return;
      }
      ops.push({ t: 'insert', html: c.outerHTML, svg: it.svg, pid: pid, nid: nid }); ids.push(idOf(c));
    });
    if (!ops.length) return toast('先点一下要贴到的那一页');
    run(ops, '粘贴'); selectMany(ids.map(liveOf).filter(Boolean));
  }
  D.addEventListener('copy', function (e) { onCopy(e, false); }, true);
  D.addEventListener('cut', function (e) { onCopy(e, true); }, true);
  D.addEventListener('paste', function (e) {
    var t0 = e.composedPath ? e.composedPath()[0] : e.target;
    if (presenting || isLive(e.target) || (typingIn(t0) && !(edit && edit.root.contains(t0)))) return;
    if (TB && TB.paste(e)) return;
    var cd = e.clipboardData, img = cd && [].filter.call(cd.files || [], function (x) { return /^image\//.test(x.type); })[0];
    if (img) { e.preventDefault(); e.stopPropagation(); return addImage(img); }
    if (edit) {
      if (e.defaultPrevented || !cd) return; var html = cd.getData('text/html'); if (!html) return;
      var n0 = caretEl(); if (n0 && n0.closest('pre')) return;
      e.preventDefault(); e.stopPropagation();
      var rich = /^(TD|TH|LI|BLOCKQUOTE|DIV|ARTICLE|SECTION|MAIN)$/.test(edit.root.tagName) || !!edit.root.querySelector('p,h1,h2,h3,ul,ol,div');
      var cp = cleanPaste(html, rich && !/^(TD|TH)$/.test(edit.root.tagName));
      return D.execCommand('insertHTML', false, /<\/(table|pre|ul|ol|blockquote)>\s*$/.test(cp) ? cp + '<p><br></p>' : cp); // 贴进来的最后是表格这类：后面垫一个空段，光标落在外面
    }
    if (clipObj && cd && (clipObj.loose || cd.getData('text/plain') === clipObj.text)) { e.preventDefault(); pasteObjects(); }
  }, true);
  D.addEventListener('dragover', function (e) { if (!presenting && e.dataTransfer && [].indexOf.call(e.dataTransfer.types || [], 'Files') >= 0 && !isLive(e.target)) e.preventDefault(); }, true);
  D.addEventListener('drop', function (e) { if (presenting || isLive(e.target) || !e.dataTransfer) return; var f = [].filter.call(e.dataTransfer.files || [], function (x) { return /^image\//.test(x.type); }); if (!f.length) return; e.preventDefault(); e.stopPropagation(); var pg = pageOf(e.target); if (pg && !edit) select(pg); f.forEach(addImage); }, true);

  /* ---------- 鼠标的样子：让人一眼知道现在点下去会怎样 ----------
     没选中的东西上：手指（点一下选中）；选中的东西上：张开的手（按住能拖）；正在拖：抓紧的手；
     选中的文字框里面：打字的竖线（再点就改字），靠边是手；空白处拉框：十字；拉大小时一直是对应的箭头。 */
  var curNow = '', curLock = '', curCss = null, lastXY = null;
  function setCur(v) {
    v = curLock || v || ''; if (v === curNow) return; curNow = v;
    if (!curCss) { curCss = el(D, 'style', { 'data-oe-gen': '' }); D.head.appendChild(curCss); }
    curCss.textContent = v ? 'html body,html body *{cursor:' + v + '!important}' : '';
  }
  function wantCursor(t, x, y) {
    if (presenting || !t || !t.closest) return '';
    if (drag && drag.moved) return drag.marq ? 'crosshair' : 'grabbing';
    if (isLive(t) || controlOf(t) || (edit && edit.root.contains(t))) return '';
    var c = chainOf(t); if (!c.arr.length) return '';
    var hit = picked().filter(function (o) { return c.arr.indexOf(o) >= 0; })[0];
    if (hit) {
      if (!c.page && isBig(hit)) return '';
      if (multi.length < 2 && (isTextLeaf(hit) || (hit.tagName === 'text' && hit.namespaceURI === SVGNS))) { var r = rectOf(hit), m = Math.min(8, r.width / 4, r.height / 4); return x - r.left < m || r.right - x < m || y - r.top < m || r.bottom - y < m ? 'grab' : 'text'; }
      return 'grab';
    }
    if (!c.free) return isTextLeaf(c.arr[c.arr.length - 1]) ? 'text' : 'pointer'; // 文档：字上点一下就是改字
    if (!c.page && c.arr.length === 1 && isBig(c.arr[0])) return '';
    return 'pointer';
  }
  function refreshCur() { if (!lastXY) return; var t = D.elementFromPoint(lastXY[0], lastXY[1]); if (t && ui.host && (t === ui.host || ui.host.contains(t))) return setCur(''); setCur(wantCursor(t, lastXY[0], lastXY[1])); }
  function gripDown(ev, g) { // 按住把手开始拖
    ev.preventDefault(); ev.stopPropagation(); commitEdit(); sel = g;
    drag = { x: ev.clientX, y: ev.clientY, chain: chainOf(g), target: g, wasSel: true, moved: false, ppt: false, grip: true, id: ev.pointerId };
  }
  function select(e) {
    if (TB) TB.drop();
    if (e !== sel) commitEdit();
    multi = [];
    sel = e && tagged(e) ? e : null; ui.draw(); ui.bar(); refreshCur(); ui.notesSync();
  }
  // 一次选一批：multi 里是全部选中的，sel 是其中最后一个
  var multi = [];
  function selectMany(list) {
    list = list.filter(function (x, i) { return x && tagged(x) && list.indexOf(x) === i; });
    if (list.length < 2) return select(list[0] || null);
    commitEdit(); multi = list; sel = list[list.length - 1]; ui.draw(); ui.bar(); refreshCur();
  }
  function picked() { return multi.length > 1 ? multi.filter(function (x) { return D.contains(x); }) : (sel ? [sel] : []); }
  function unionRect(list) {
    var l = 1e9, t = 1e9, r = -1e9, b = -1e9;
    list.forEach(function (x) { var q = rectOf(x); l = Math.min(l, q.left); t = Math.min(t, q.top); r = Math.max(r, q.right); b = Math.max(b, q.bottom); });
    return { left: l, top: t, right: r, bottom: b, width: r - l, height: b - t };
  }
  function scopeOf(e) { // 这样东西所在的「一块画布」：幻灯片的页；否则是包着它的那一屏；再否则是整个网页
    var p = pageOf(e); if (p) return p;
    for (var x = e && e.nodeType === 1 ? e : null; x && x !== D.body && x !== D.documentElement; x = x.parentElement) if (tagged(x) && isBig(x)) return x;
    return D.body;
  }
  function inView(r) { return r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; }
  function topObjects(page) { // 这一块里「点一下就能选中」的那一层东西（不是幻灯片的页时，只算眼前看得见的）
    var real = page.matches && page.matches(PAGE_SEL);
    return [].slice.call(page.querySelectorAll('[data-oe]')).filter(function (x) {
      if (!isObj(x) || isSvgPart(x) || cs(x).pointerEvents === 'none' || !freeAt(x)) return false;
      var r = rectOf(x); if (r.width < 2 || r.height < 2 || (!real && (!inView(r) || isBig(x)))) return false;
      return chainOf(x).arr[0] === x;
    });
  }
  function moveMany(list, deltas, label) { // deltas：每个东西在屏幕上要挪多少
    var ops = [];
    list.forEach(function (x, i) { var k = scaleOf(x) || 1, d = deltas[i] || deltas; if (d.dx || d.dy) ops = ops.concat(applyMove(x, moveInfo(x), d.dx / k, d.dy / k, false)); });
    if (ops.length) run(ops, label);
  }
  function alignMany(how) {
    var list = picked(); if (list.length < 2) return;
    var u = unionRect(list);
    moveMany(list, list.map(function (x) {
      var r = rectOf(x);
      return { dx: how === 'l' ? u.left - r.left : how === 'c' ? u.left + u.width / 2 - r.left - r.width / 2 : how === 'r' ? u.right - r.right : 0,
        dy: how === 't' ? u.top - r.top : how === 'm' ? u.top + u.height / 2 - r.top - r.height / 2 : how === 'b' ? u.bottom - r.bottom : 0 };
    }), '对齐');
    selectMany(list);
  }

  /* ---------- 改字 ---------- */
  function editRootFor(leaf, ppt) {
    var r = leaf;
    if (r.tagName === 'LI') r = r.closest('ul,ol') || r;
    if (!ppt) {
      var p = r.parentElement;
      if (p && tagged(p) && p !== D.body && !p.matches(PAGE_SEL) && !/^(TR|TABLE|TBODY|THEAD)$/.test(p.tagName) && isFlow(p)) r = p;
    }
    if (/^(TD|TH)$/.test(r.tagName)) return r;
    return r;
  }
  function isFlow(p) { // 一列竖着排的文字（文档里的一节）
    var c = cs(p); if (c.display.indexOf('flex') >= 0 && c.flexDirection.indexOf('row') === 0) return false;
    if (c.display.indexOf('grid') >= 0) return false;
    return true;
  }
  function startEdit(root, x, y) {
    if (edit && edit.root === root) return;
    commitEdit();
    sel = null; if (TB) TB.onEdit(root);
    edit = { root: root, before: modelOf(root) ? modelOf(root).innerHTML : '' };
    // 开始改字前就在的、没有编号的东西：是页面程序画的，收尾时不抄进文件
    edit.gen = [].slice.call(root.querySelectorAll('*')).filter(function (x) { return !x.hasAttribute('data-oe') && !(x.parentElement && x.parentElement.closest('[data-oe-gen]') && x.parentElement !== root); });
    edit.genBox = []; edit.gen.forEach(function (x) { var b = x.parentElement; if (b && b !== root && tagged(b) && edit.genBox.indexOf(b) < 0) { var mb = modelOf(b); if (mb && !mb.children.length && !mb.textContent.trim()) edit.genBox.push(b); } });
    root.setAttribute('contenteditable', 'true');
    [].slice.call(root.querySelectorAll('img,svg,video,canvas,iframe,figure,input,select,textarea,button,[data-chart],[data-oe-gen]')).forEach(function (c) {
      if (c.closest('[data-oe-ce]') && c.closest('[data-oe-ce]') !== c) return;
      c.setAttribute('contenteditable', 'false'); c.setAttribute('data-oe-ce', '');
    });
    try { D.execCommand('defaultParagraphSeparator', false, 'p'); } catch (e) {}
    root.focus({ preventScroll: true });
    if (x != null) caretAt(x, y);
    edit.gen.forEach(function (x) { x.setAttribute('data-oe-g', ''); }); edit.boxIds = edit.genBox.map(idOf); edit.gen = edit.genBox = null;
    histInit();
    ui.draw(); ui.bar(); setCur('');
  }
  function caretAt(x, y) {
    var r = D.caretRangeFromPoint ? D.caretRangeFromPoint(x, y) : null;
    if (!r && D.caretPositionFromPoint) { var p = D.caretPositionFromPoint(x, y); if (p) { r = D.createRange(); r.setStart(p.offsetNode, p.offset); } }
    if (r && edit && edit.root.contains(r.startContainer)) { var s = getSelection(); s.removeAllRanges(); s.addRange(r); }
  }
  function commitEdit() {
    if (!edit) return;
    clearTimeout(edit.ht); var r = edit.root, m = modelOf(r), boxIds = edit.boxIds || [], gen = [].slice.call(r.querySelectorAll('[data-oe-g]')); edit = null;
    gen.forEach(function (x) { x.removeAttribute('data-oe-g'); });
    r.removeAttribute('contenteditable');
    [].slice.call(r.querySelectorAll('[data-oe-ce]')).forEach(function (c) { c.removeAttribute('contenteditable'); c.removeAttribute('data-oe-ce'); });
    if (!m) return;
    gen = gen.filter(function (x) { return !x.hasAttribute('data-oe-gen'); }); gen.forEach(function (x) { x.setAttribute('data-oe-gen', ''); });
    var seen = {};
    [].slice.call(r.querySelectorAll('*')).forEach(function (c) {
      if (c.closest('[data-oe-gen]')) return;
      var id = idOf(c); if (!id || seen[id]) c.setAttribute('data-oe', id = String(++ST.next)); seen[id] = 1;
    });
    var tw = D.createTreeWalker(r, NodeFilter.SHOW_TEXT), tn;
    while ((tn = tw.nextNode())) if (tn.data.indexOf('\u200b') >= 0) tn.data = tn.data.replace(/\u200b/g, '');
    if (/^(TD|TH)$/.test(r.tagName)) { while (r.lastChild && ((r.lastChild.nodeType === 1 && r.lastChild.tagName === 'BR') || (r.lastChild.nodeType === 3 && !r.lastChild.data.replace(/[\u200b\s]/g, ''))) && r.childNodes.length > 1) r.lastChild.remove(); if (r.childNodes.length === 1 && r.firstChild.tagName === 'BR') r.firstChild.remove(); } // 格子末尾多出来的空行不留
    var tmp = r.cloneNode(true); cleanForModel(tmp);
    gen.forEach(function (x) { x.removeAttribute('data-oe-gen'); });
    [].slice.call(tmp.querySelectorAll('[data-oe]')).forEach(function (c) { // 原来就有的东西：属性以副本为准（页面程序运行时加的 class、样式不进文件）
      var mm = byId(M, c.getAttribute('data-oe')); if (!mm || !m.contains(mm)) return;
      [].slice.call(c.attributes).forEach(function (a) { if (!mm.hasAttribute(a.name)) c.removeAttribute(a.name); });
      [].slice.call(mm.attributes).forEach(function (a) { if (c.getAttribute(a.name) !== a.value) c.setAttribute(a.name, a.value); });
      if (boxIds.indexOf(c.getAttribute('data-oe')) >= 0) c.innerHTML = ''; // 留给程序画图的空容器：保持空
    });
    var after = tmp.innerHTML, before = m.innerHTML;
    if (after === before) { ui.draw(); return; }
    m.innerHTML = after;
    record([{ t: 'inner', id: idOf(r), val: after }], [{ t: 'inner', id: idOf(r), val: before }], '改字');
  }
  // Markdown：行首打「- 」「1. 」「# 」「> 」，自动变成列表、标题、引用
  function blockIn(node, root) {
    for (var e = node.nodeType === 1 ? node : node.parentNode; e && e !== root.parentNode; e = e.parentNode) {
      if (e === root) return e;
      var d = cs(e).display; if (d === 'block' || d === 'list-item') return e;
    }
    return root;
  }
  function textBefore(block, rg) { var r = D.createRange(); r.selectNodeContents(block); r.setEnd(rg.startContainer, rg.startOffset); return r.toString(); }
  /* Markdown：边打边变。看的是「打进去之后光标前面的字」，所以中文输入法下也认。
     行首：# ~ ###### 标题、- * + 列表、1. 有序、> 引用、[] 待办（后面跟一个空格）；--- 回车是分割线；``` 回车是代码块。
     行内：**粗体**、*斜体*、`代码`、~~删除线~~、[字](网址)。整段粘贴 Markdown 文字也会变好。 */
  var SPACE = '[ \\u00a0\\u3000]';
  function mdBlock() { // 行首的记号 + 空格
    var s = getSelection(); if (!edit || !s.rangeCount || !s.isCollapsed) return false;
    var rg = s.getRangeAt(0), root = edit.root; if (!root.contains(rg.startContainer)) return false;
    var block = blockIn(rg.startContainer, root); if (block.closest('pre')) return false;
    var m = new RegExp('^([#＃]{1,6}|[-*+－—·•]|\\d+[.)。、．）]|>|》|＞|\\[[ xX]?\\]|【[ xX]?】|［[ xX]?］|[-*+－] ?(?:\\[[ xX]?\\]|【[ xX]?】))' + SPACE + '$').exec(textBefore(block, rg));
    if (!m) return false;
    var tok = m[1], task = /\[|【|［/.test(tok), done = /[xX]/.test(tok);
    if (block.tagName === 'LI' && !task) return false;
    if (/^H\d$/.test(block.tagName) && /^[#＃]/.test(tok)) return false;
    if (block === root && root.querySelector('p,div,li,h1,h2,h3,h4,ul,ol,table,figure,blockquote,section')) return false;
    var r0 = D.createRange(); r0.selectNodeContents(block); r0.setEnd(rg.startContainer, rg.startOffset); r0.deleteContents();
    var box, target;
    if (task && block.tagName === 'LI') { // 已经是列表里的一条：前面加个勾选框
      block.style.listStyle = 'none'; var cb0 = el(D, 'input', { type: 'checkbox' }); if (done) cb0.setAttribute('checked', '');
      block.insertBefore(D.createTextNode(' '), block.firstChild); block.insertBefore(cb0, block.firstChild);
      var c0 = D.createRange(); c0.setStart(block.childNodes[1], 1); c0.collapse(true); s.removeAllRanges(); s.addRange(c0);
      return true;
    }
    if (/^[#＃]/.test(tok)) box = target = el(D, 'h' + tok.length);
    else if (tok === '>' || tok === '》' || tok === '＞') box = target = el(D, 'blockquote');
    else { box = el(D, /^\d/.test(tok) ? 'ol' : 'ul'); target = el(D, 'li'); box.appendChild(target); }
    while (block.firstChild) target.appendChild(block.firstChild);
    var lead = null;
    if (task) { target.style.listStyle = 'none'; var cb = el(D, 'input', { type: 'checkbox' }); if (done) cb.setAttribute('checked', ''); lead = D.createTextNode('\u00a0'); target.insertBefore(lead, target.firstChild); target.insertBefore(cb, target.firstChild); }
    else if (!target.textContent && !target.querySelector('br,img')) { target.innerHTML = ''; target.appendChild(D.createElement('br')); }
    if (/^(TD|TH|CAPTION|SUMMARY|FIGCAPTION|DT|DD|LEGEND)$/.test(block.tagName)) { // 表格格子这类不能被换掉的：列表、标题放进它里面，不然格子本身变成列表、表格就散了
      block.appendChild(box);
    } else if (block === root) { // 整个文字框换了种类：当成一次单独的修改
      ['class', 'style'].forEach(function (a) { if (block.hasAttribute(a)) box.setAttribute(a, block.getAttribute(a)); });
      freshIds(box);
      var m0 = modelOf(block), html = cleanForModel(box.cloneNode(true)).outerHTML;
      edit = null; block.removeAttribute('contenteditable');
      var pid = idOf(block.parentNode), nid = m0 ? nextTaggedId(m0) : null, oldHtml = m0 ? m0.outerHTML : '';
      block.replaceWith(box);
      if (m0) { var mn = parseIn(M, html); m0.replaceWith(mn); }
      record([{ t: 'remove', id: idOf(block) }, { t: 'insert', html: html, pid: pid, nid: nid }],
        [{ t: 'remove', id: idOf(box) }, { t: 'insert', html: oldHtml, pid: pid, nid: nid }], 'Markdown');
      startEdit(box);
    } else { // 前后紧挨着同一种列表：并进去
      var prev = block.previousElementSibling;
      if (/^(UL|OL)$/.test(box.tagName) && prev && prev.tagName === box.tagName) { prev.appendChild(target); block.remove(); }
      else block.replaceWith(box);
    }
    var c = D.createRange(); if (lead) c.setStart(lead, 1); else c.setStart(target, 0); c.collapse(true); s.removeAllRanges(); s.addRange(c);
    return true;
  }
  function mdInline() { // 行内的记号：打完收尾的那个符号就变
    var s = getSelection(); if (!edit || !s.rangeCount || !s.isCollapsed) return false;
    var rg = s.getRangeAt(0), t = rg.startContainer; if (t.nodeType !== 3 || !edit.root.contains(t) || t.parentNode.closest('pre,code')) return false;
    var before = t.data.slice(0, rg.startOffset), mm, tag, inner, len, href;
    if ((mm = /\*\*([^*]+)\*\*$/.exec(before)) || (mm = /__([^_]+)__$/.exec(before))) { tag = 'b'; inner = mm[1]; len = mm[0].length; }
    else if ((mm = /~~([^~]+)~~$/.exec(before))) { tag = 's'; inner = mm[1]; len = mm[0].length; }
    else if ((mm = /(?:^|[^*])\*([^*\s](?:[^*]*[^*\s])?)\*$/.exec(before))) { tag = 'i'; inner = mm[1]; len = inner.length + 2; }
    else if ((mm = /`([^`]+)`$/.exec(before))) { tag = 'code'; inner = mm[1]; len = mm[0].length; }
    else if ((mm = /[!！]\[([^\]]*)\][(（]([^)）\s]+)[)）]$/.exec(before))) { tag = 'img'; inner = mm[1]; href = mm[2]; len = mm[0].length; }
    else if ((mm = /\[([^\]]+)\][(（]([^)）\s]+)[)）]$/.exec(before))) { tag = 'a'; inner = mm[1]; href = mm[2]; len = mm[0].length; }
    else return false;
    var r = D.createRange(); r.setStart(t, rg.startOffset - len); r.setEnd(t, rg.startOffset); r.deleteContents();
    var n = el(D, tag); if (tag === 'img') { n.setAttribute('src', href); n.setAttribute('alt', inner); n.setAttribute('style', 'max-width:100%'); } else { n.textContent = inner; if (href) n.setAttribute('href', /^[a-z][\w+.-]*:|^[#/.]/i.test(href) ? href : 'https://' + href); } r.insertNode(n);
    var sp = D.createTextNode('​'); n.after(sp);
    var c = D.createRange(); c.setStart(sp, 1); c.collapse(true); s.removeAllRanges(); s.addRange(c);
    return true;
  }
  /* 改字时的撤销：每一小段输入、每一次自动变格式都记一份。Ctrl+Z 一步步退——自动变出来的列表、标题，也退回成刚打的那几个字 */
  function pathOf(root, n, o) { var p = []; for (; n && n !== root; n = n.parentNode) p.unshift([].indexOf.call(n.parentNode.childNodes, n)); return n ? { p: p, o: o } : null; }
  function nodeAt(root, q) { var n = root; for (var i = 0; i < q.p.length && n; i++) n = n.childNodes[q.p[i]]; return n; }
  function editSnap() { var r = edit.root, s = getSelection(); r.normalize(); var ok = s.rangeCount && r.contains(s.anchorNode); return { h: r.innerHTML, a: ok ? pathOf(r, s.anchorNode, s.anchorOffset) : null, f: ok ? pathOf(r, s.focusNode, s.focusOffset) : null }; }
  function editRestore(sn) { var r = edit.root; r.innerHTML = sn.h; var s = getSelection(); try { var a = sn.a && nodeAt(r, sn.a), f = sn.f && nodeAt(r, sn.f); if (a && f) s.setBaseAndExtent(a, Math.min(sn.a.o, a.nodeType === 3 ? a.data.length : a.childNodes.length), f, Math.min(sn.f.o, f.nodeType === 3 ? f.data.length : f.childNodes.length)); else { var rg = D.createRange(); rg.selectNodeContents(r); rg.collapse(false); s.removeAllRanges(); s.addRange(rg); } } catch (e) {} }
  function histInit() { edit.hist = [editSnap()]; edit.hi = 0; }
  function histPush() { if (!edit || !edit.hist) return; clearTimeout(edit.ht); edit.ht = 0; var sn = editSnap(), top = edit.hist[edit.hi]; if (top && top.h === sn.h) { edit.hist[edit.hi] = sn; return; } edit.hist.length = edit.hi + 1; edit.hist.push(sn); if (edit.hist.length > 150) edit.hist.shift(); edit.hi = edit.hist.length - 1; }
  function histSoon() { if (!edit) return; clearTimeout(edit.ht); edit.ht = setTimeout(histPush, 450); }
  function histFlush() { if (edit && edit.ht) histPush(); }
  function histGo(d) { if (!edit || !edit.hist) return; histFlush(); var i = edit.hi + d; if (i < 0) { commitEdit(); return undo(); } if (i >= edit.hist.length) { if (edit.hist.length <= 1 && redoStack.length) { commitEdit(); return redo(); } return; } /* 这段字里撤到头了：接着撤上一步操作（像 Word） */ edit.hi = i; editRestore(edit.hist[i]); ui.draw(); ui.bar(); tell('oe:input', edit.root); }
  function autoLink() { // 打完一个网址再打空格：自动变成链接
    var s = getSelection(); if (!edit || !s.rangeCount || !s.isCollapsed) return false; var t = s.anchorNode; if (!t || t.nodeType !== 3 || t.parentNode.closest('a,pre,code')) return false;
    var m = /(^|[\s　])((?:https?:\/\/|www\.)[^\s　<>]{3,})[  　]$/.exec(t.data.slice(0, s.anchorOffset)); if (!m) return false;
    var end = s.anchorOffset - 1, r = D.createRange(); r.setStart(t, end - m[2].length); r.setEnd(t, end); var a = el(D, 'a'); a.setAttribute('href', /^www\./i.test(m[2]) ? 'https://' + m[2] : m[2]); r.surroundContents(a);
    var c = D.createRange(); c.setStart(a.nextSibling, 1); c.collapse(true); s.removeAllRanges(); s.addRange(c); return true;
  }
  function mdAfterInput(data) {
    if (!edit) return; if (data != null && !/[  　*`~_)）]$/.test(data)) return histSoon(); // 不是会触发变格式的字：攒一小段再记
    try { histPush(); if (mdBlock() || mdInline() || autoLink()) { histPush(); ui.draw(); ui.bar(); } } catch (e) {}
  }
  D.addEventListener('input', function (e) {
    if (!edit || !edit.hist || e.isComposing || e.inputType === 'insertCompositionText') return;
    if (e.inputType === 'insertParagraph' || e.inputType === 'insertFromPaste' || e.inputType === 'insertLineBreak') return histPush();
    if (/^insert/.test(e.inputType || 'insertText')) mdAfterInput(e.data == null ? '' : e.data); else histSoon();
  }, true);
  D.addEventListener('compositionend', function () { setTimeout(function () { mdAfterInput(null); }, 0); }, true);
  function mdKey(ev) { // 回车：--- 变分割线，``` 变代码块；代码块里回车是换行，连按两次回车出来。退格：在标题、引用、待办的最前面，退回普通的一段
    if (ev.isComposing || ev.keyCode === 229 || (ev.shiftKey && ev.key !== 'Tab')) return false;
    var s = getSelection(); if (!s.rangeCount || !s.isCollapsed) return false;
    var rg = s.getRangeAt(0), root = edit.root, block = blockIn(rg.startContainer, root), pre = block.closest ? block.closest('pre') : null;
    function caretIn(n) { var c = D.createRange(); c.selectNodeContents(n); c.collapse(true); s.removeAllRanges(); s.addRange(c); }
    function newPara(after) { var p = el(D, 'p'); p.appendChild(D.createElement('br')); after.after(p); caretIn(p); return p; }
    function toPara(b) { var p = el(D, 'p'); while (b.firstChild) p.appendChild(b.firstChild); if (!p.firstChild) p.appendChild(D.createElement('br')); b.replaceWith(p); caretIn(p); return p; }
    var plain = block !== root && root.contains(block), empty = !block.textContent.replace(/[​\s]/g, '') && !block.querySelector('img');
    var li = (rg.startContainer.nodeType === 1 ? rg.startContainer : rg.startContainer.parentNode).closest('li'); if (li && (!root.contains(li) || li === root)) li = null;
    function isList(x) { return !!x && /^(UL|OL)$/.test(x.tagName); }
    function liEmpty(x) { var c = x.cloneNode(true); [].forEach.call(c.querySelectorAll('ul,ol,input'), function (y) { y.remove(); }); return !c.textContent.replace(/[​\s]/g, '') && !c.querySelector('img'); }
    function liStart(x) { var r = D.createRange(); r.selectNodeContents(x); r.setEnd(rg.startContainer, rg.startOffset); return !r.toString().replace(/[​]/g, '').replace(/^[  ]$/, todoBox(x) ? '' : ' '); }
    function keepSel(fn) { var a = s.anchorNode, ao = s.anchorOffset; fn(); try { var r = D.createRange(); r.setStart(a, ao); r.collapse(true); s.removeAllRanges(); s.addRange(r); } catch (e) {} }
    function nested(x) { var up = x.parentNode.parentNode; return !!up && root.contains(up) && x.parentNode !== root && (up.tagName === 'LI' || isList(up)); }
    function outdent(x) { // 退一层：挪到上一层那一条的后面；它后面的兄弟跟着它，成了它下面的一层
      if (!nested(x)) return false; var list = x.parentNode, up = list.parentNode, host = up.tagName === 'LI' ? up : list;
      keepSel(function () { var rest = []; for (var y = x.nextElementSibling; y; y = y.nextElementSibling) rest.push(y);
        if (rest.length) { var sub = el(D, list.tagName.toLowerCase()); rest.forEach(function (y) { sub.appendChild(y); }); x.appendChild(sub); }
        host.after(x); if (!list.children.length) list.remove(); });
      return true;
    }
    function indent(x) { // 进一层：变成上一条下面的一层
      var prev = x.previousElementSibling; if (!prev) return false;
      keepSel(function () { if (isList(prev)) return prev.appendChild(x); var sub = isList(prev.lastElementChild) ? prev.lastElementChild : prev.appendChild(el(D, x.parentNode.tagName.toLowerCase())); sub.appendChild(x); });
      return true;
    }
    function liToPara(x) { // 这一条变回普通的一段，列表从这里断开
      var list = x.parentNode, p = el(D, 'p'), rest = el(D, list.tagName.toLowerCase()), cb = todoBox(x);
      if (cb) { var lab = cb.parentNode.tagName === 'LABEL' ? cb.parentNode : null, nx0 = cb.nextSibling; cb.remove(); if (nx0 && nx0.nodeType === 3) nx0.data = nx0.data.replace(/^[  ]/, ''); if (lab) { while (lab.firstChild) x.insertBefore(lab.firstChild, lab); lab.remove(); } }
      [].slice.call(x.childNodes).forEach(function (n) { if (n.nodeType === 1 && isList(n)) { while (n.firstChild) rest.appendChild(n.firstChild); } else p.appendChild(n); });
      for (var y = x.nextSibling; y;) { var ny = y.nextSibling; rest.appendChild(y); y = ny; }
      if (!p.textContent && !p.querySelector('img,br')) p.appendChild(D.createElement('br'));
      list.after(p); if (rest.children.length) p.after(rest); x.remove(); if (!list.children.length) list.remove(); caretIn(p); return true;
    }
    function unbullet(x) { // 文字框本身就是一个列表（幻灯片里常见）：出不去，就把这一行的圆点去掉
      var cb = todoBox(x); if (cb) { var nx1 = cb.nextSibling; cb.remove(); if (nx1 && nx1.nodeType === 3) nx1.data = nx1.data.replace(/^[  ]/, ''); }
      if (x.style.listStyle === 'none' && !cb) return false; x.style.listStyle = 'none'; return true;
    }
    if (ev.key === 'Tab') { if (!li) return false; ev.preventDefault(); if (ev.shiftKey) outdent(li); else indent(li); return true; }
    if (li && ev.key === 'Enter' && liEmpty(li)) { ev.preventDefault(); if (!outdent(li)) { if (li.parentNode === root) unbullet(li); else liToPara(li); } return true; } // 空的一条再回车：先退一层，退到头就出列表
    if (li && ev.key === 'Backspace' && liStart(li)) { // 在一条的最前面按退格：先退一层，再变回普通段落
      if (outdent(li)) { ev.preventDefault(); return true; }
      if (li.parentNode === root) { if (unbullet(li)) { ev.preventDefault(); return true; } return false; }
      ev.preventDefault(); return liToPara(li);
    }
    if (ev.key === 'Backspace') {
      if (!plain || textBefore(block, rg).replace(/\u200b/g, '')) return false;
      if (/^(H[1-6]|BLOCKQUOTE)$/.test(block.tagName) || (block.tagName === 'PRE' && empty)) { ev.preventDefault(); toPara(block); return true; }
      return false;
    }
    if (ev.key !== 'Enter') return false;
    if (plain && empty && block.tagName === 'BLOCKQUOTE') { ev.preventDefault(); toPara(block); return true; } // 空的引用再回车：出引用
    if (li && todoBox(li)) { block = li; // 待办：回车出下一条待办；空的一条回车就结束
      ev.preventDefault();
      var tail = D.createRange(); tail.selectNodeContents(block); tail.setStart(rg.startContainer, rg.startOffset);
      var li = el(D, 'li'); li.style.listStyle = 'none'; li.appendChild(el(D, 'input', { type: 'checkbox' })); var sp = D.createTextNode('\u00a0'); li.appendChild(sp); li.appendChild(tail.extractContents()); block.after(li);
      var c3 = D.createRange(); c3.setStart(sp, 1); c3.collapse(true); s.removeAllRanges(); s.addRange(c3); return true;
    }
    if (pre && root.contains(pre) && pre !== root) {
      ev.preventDefault();
      var ra = D.createRange(); ra.selectNodeContents(pre); ra.setStart(rg.startContainer, rg.startOffset);
      var rb = D.createRange(); rb.selectNodeContents(pre); rb.setEnd(rg.startContainer, rg.startOffset);
      var after = ra.toString(), before = rb.toString(), atEnd = after === '' || after === '\n';
      if (atEnd && (before === '' || /\n$/.test(before))) { // 在末尾的空行上再回车：出代码块
        var tw = D.createTreeWalker(pre, NodeFilter.SHOW_TEXT), last = null, x; while ((x = tw.nextNode())) if (x.data) last = x;
        if (last && before) last.data = last.data.replace(/\n$/, '');
        if (!pre.textContent.trim()) { var np = newPara(pre); pre.remove(); caretIn(np); } else newPara(pre);
        return true;
      }
      rg.deleteContents(); var tn = D.createTextNode('\n'); rg.insertNode(tn);
      if (after === '') tn.after(D.createTextNode('\n')); // 末尾垫一个换行，光标才下得去
      var c2 = D.createRange(); c2.setStartAfter(tn); c2.collapse(true); s.removeAllRanges(); s.addRange(c2);
      return true;
    }
    if (block === root && !/^(DIV|ARTICLE|SECTION|MAIN|LI|UL|OL|BLOCKQUOTE|PRE)$/.test(root.tagName)) { ev.preventDefault(); D.execCommand('insertLineBreak'); return true; } // 一个标题、一段话这样的文字框：回车是在框里换一行
    if (block === root || block.tagName === 'LI') return false;
    var line = block.textContent.replace(/​/g, '').trim(), fence;
    if (/^[|｜].*[|｜]$/.test(line) && line.length > 2) { // | 甲 | 乙 | 回车：变成表格，这一行是表头
      ev.preventDefault(); var heads = line.replace(/｜/g, '|').slice(1, -1).split('|').map(function (x) { return x.trim(); }), tb = el(D, 'table'), bd = el(D, 'tbody'), r1 = el(D, 'tr'), r2 = el(D, 'tr');
      heads.forEach(function (h) { var th = el(D, 'th'); th.textContent = h; r1.appendChild(th); var td = el(D, 'td'); td.appendChild(D.createElement('br')); r2.appendChild(td); });
      bd.appendChild(r1); bd.appendChild(r2); tb.appendChild(bd); block.replaceWith(tb); var pa = el(D, 'p'); pa.appendChild(D.createElement('br')); tb.after(pa); caretIn(r2.cells[0]); return true;
    }
    if (/^(-{3,}|\*{3,}|_{3,}|—{2,})$/.test(line)) { ev.preventDefault(); var hr = el(D, 'hr'); block.replaceWith(hr); newPara(hr); return true; }
    if ((fence = /^(```|~~~|···)\s*([\w+#-]*)$/.exec(line))) {
      ev.preventDefault(); var pr = el(D, 'pre'), cd = el(D, 'code'); if (fence[2]) cd.setAttribute('class', 'language-' + fence[2]); cd.appendChild(D.createTextNode('\n')); pr.appendChild(cd); block.replaceWith(pr);
      var c = D.createRange(); c.setStart(cd.firstChild, 0); c.collapse(true); s.removeAllRanges(); s.addRange(c); return true;
    }
    return false;
  }
  // 一段 Markdown 文字 → 网页内容（粘贴时用）
  function mdEsc(t) { return t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
  function mdSpan(t) {
    var codes = [];
    t = mdEsc(t).replace(/`([^`]+)`/g, function (_, c) { codes.push(c); return '\u0001' + (codes.length - 1) + '\u0001'; });
    t = t.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, '<img alt="$1" src="$2">').replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '<a href="$2">$1</a>')
      .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/__([^_]+)__/g, '<b>$1</b>').replace(/~~([^~]+)~~/g, '<s>$1</s>')
      .replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\w)/g, '$1<i>$2</i>').replace(/(^|[^_\w])_([^_\s][^_]*?)_(?!\w)/g, '$1<i>$2</i>');
    return t.replace(/\u0001(\d+)\u0001/g, function (_, i) { return '<code>' + codes[+i] + '</code>'; });
  }
  function looksLikeMd(t) { return /(^|\n)\s{0,3}(#{1,6} |[-*+] |\d+[.)] |> |```|\|.+\||-{3,}\s*(\n|$))/.test(t) || /\*\*[^*\n]+\*\*|\[[^\]\n]+\]\([^)\s]+\)|`[^`\n]+`/.test(t); }
  function mdToHtml(src) {
    var lines = src.replace(/\r\n?/g, '\n').split('\n'), out = [], i = 0, para = [];
    function flush() { if (para.length) { out.push('<p>' + para.map(mdSpan).join('<br>') + '</p>'); para = []; } }
    function list(indent) { // 从第 i 行起，同一缩进的一串列表
      var first = /^(\s*)([-*+]|\d+[.)])\s+/.exec(lines[i]), ord = /\d/.test(first[2]), h = '';
      while (i < lines.length) {
        var m = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(lines[i]); if (!m) { if (lines[i].trim() && /^\s+/.test(lines[i]) && h) { h = h.replace(/<\/li>$/, ' ' + mdSpan(lines[i].trim()) + '</li>'); i++; continue; } break; }
        if (m[1].length < indent) break;
        if (m[1].length > indent + 1) { h = h.replace(/<\/li>$/, '') + list(m[1].length) + '</li>'; continue; }
        var tk = /^\[([ xX]?)\]\s+(.*)$/.exec(m[3]);
        h += tk ? '<li style="list-style:none"><input type="checkbox"' + (/x/i.test(tk[1]) ? ' checked' : '') + '> ' + mdSpan(tk[2]) + '</li>' : '<li>' + mdSpan(m[3]) + '</li>'; i++;
      }
      return (ord ? '<ol>' : '<ul>') + h + (ord ? '</ol>' : '</ul>');
    }
    while (i < lines.length) {
      var l = lines[i], m;
      if ((m = /^\s*(```|~~~)\s*([\w+#-]*)\s*$/.exec(l))) { flush(); var buf = []; i++; while (i < lines.length && !new RegExp('^\\s*' + m[1] + '\\s*$').test(lines[i])) buf.push(lines[i++]); i++; out.push('<pre><code' + (m[2] ? ' class="language-' + m[2] + '"' : '') + '>' + mdEsc(buf.join('\n')) + '\n</code></pre>'); continue; }
      if (!l.trim()) { flush(); i++; continue; }
      if ((m = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/.exec(l))) { flush(); out.push('<h' + m[1].length + '>' + mdSpan(m[2]) + '</h' + m[1].length + '>'); i++; continue; }
      if (/^\s{0,3}(-{3,}|\*{3,}|_{3,})\s*$/.test(l)) { flush(); out.push('<hr>'); i++; continue; }
      if (/^\s*>/.test(l)) { flush(); var q = []; while (i < lines.length && /^\s*>/.test(lines[i])) q.push(lines[i++].replace(/^\s*>\s?/, '')); out.push('<blockquote>' + mdToHtml(q.join('\n')) + '</blockquote>'); continue; }
      if (/^\s*\|.*\|\s*$/.test(l) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1])) {
        flush(); var cells = function (r) { return r.trim().replace(/^\||\|$/g, '').split('|').map(function (c) { return mdSpan(c.trim()); }); };
        var th = cells(l), rows = []; i += 2; while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(cells(lines[i++]));
        out.push('<table><tr>' + th.map(function (c) { return '<th>' + c + '</th>'; }).join('') + '</tr>' + rows.map(function (r) { return '<tr>' + r.map(function (c) { return '<td>' + c + '</td>'; }).join('') + '</tr>'; }).join('') + '</table>'); continue;
      }
      if (/^(\s*)([-*+]|\d+[.)])\s+/.test(l)) { flush(); out.push(list(/^(\s*)/.exec(l)[1].length)); continue; }
      para.push(l.trim()); i++;
    }
    flush(); return out.join('');
  }
  D.addEventListener('paste', function (e) { // 粘贴进来的是 Markdown 文字：变成排好的内容
    if (!edit || !edit.root.contains(e.target.nodeType === 1 ? e.target : e.target.parentNode)) return;
    var cd = e.clipboardData; if (!cd) return;
    var txt = cd.getData('text/plain'), s = getSelection(), n = s.rangeCount ? s.getRangeAt(0).startContainer : null;
    if (!txt || (n && (n.nodeType === 1 ? n : n.parentNode).closest('pre'))) return;
    if (!looksLikeMd(txt) || /^(TD|TH)$/.test(edit.root.tagName)) return;
    if (cd.getData('text/html') && !/\n/.test(txt.trim())) return; // 从别的网页复制来的一小段带格式的字：照原样贴
    e.preventDefault(); e.stopPropagation();
    var html = mdToHtml(txt), single = /^<p>((?:(?!<p>)[\s\S])*)<\/p>$/.exec(html);
    var host = blockIn(n || edit.root, edit.root), inline = host === edit.root ? !/^(DIV|ARTICLE|SECTION|MAIN|TD|LI|BLOCKQUOTE)$/.test(host.tagName) : !!single;
    if (inline && !single) html = html.replace(/<\/(p|h\d|li|blockquote|pre)>/g, ' ').replace(/<(?!\/?(b|i|s|a|code)\b)[^>]+>/g, '');
    D.execCommand('insertHTML', false, single ? single[1] : (!inline && /<\/(table|pre)>\s*$/.test(html) ? html + '<p><br></p>' : html));
  }, true);

  // 画里的字：弹一个小输入框
  function editSvgText(t) {
    commitEdit();
    var r = rectOf(t), inp = ui.input(r, t.textContent);
    inp.onkeydown = function (e) { e.stopPropagation(); if (e.key === 'Enter') inp.blur(); if (e.key === 'Escape') { inp.value = t.textContent; inp.blur(); } };
    inp.onblur = function () {
      var v = inp.value; inp.remove();
      if (v !== t.textContent) run([{ t: 'text', id: idOf(t), val: v }], '改字');
    };
  }

  /* ---------- 挪位置、改大小 ---------- */
  function px(v) { return parseFloat(v) || 0; }
  function moveInfo(e) { // 这个东西用什么方式挪
    if (isSvgPart(e)) return { kind: 'svg', base: e.getAttribute('transform') || '' };
    var c = cs(e);
    if (c.position === 'absolute' || c.position === 'fixed') {
      var op = containerOf(e), k = scaleOf(e), r = rectOf(e), pr = rectOf(op);
      // 用屏幕上的位置倒推，不受动画里临时位移的影响太多；画（svg）没有 offsetLeft，也只能这么算
      var left = e.offsetLeft != null ? e.offsetLeft : (r.left - pr.left) / k - op.clientLeft;
      var top = e.offsetTop != null ? e.offsetTop : (r.top - pr.top) / k - op.clientTop;
      var w0 = e.offsetWidth != null ? e.offsetWidth : r.width / k, h0 = e.offsetHeight != null ? e.offsetHeight : r.height / k;
      // 靠「四边都贴住」撑开大小的东西，只挪左上角会变形：先看看挪一下大小变不变
      var lock = false, ol = e.style.left, ot = e.style.top, orr = e.style.right, ob = e.style.bottom;
      if (e.namespaceURI !== SVGNS) {
        e.style.left = (left + 1) + 'px'; e.style.top = (top + 1) + 'px'; e.style.right = ''; e.style.bottom = '';
        if (Math.abs(e.offsetWidth - w0) > 1 || Math.abs(e.offsetHeight - h0) > 1) lock = true;
        e.style.right = 'auto'; e.style.bottom = 'auto';
        if (Math.abs(e.offsetWidth - w0) > 1 || Math.abs(e.offsetHeight - h0) > 1) lock = true;
        e.style.left = ol; e.style.top = ot; e.style.right = orr; e.style.bottom = ob;
      }
      return { kind: 'abs', left: left, top: top, pw: op.clientWidth || 1, ph: op.clientHeight || 1, op: op, lock: lock, w0: w0, h0: h0 };
    }
    // 位移以文件里写的为准（动画播放中的临时位移不算进去）
    var m = modelOf(e), t = m && m.style && m.style.translate ? m.style.translate.split(/\s+/) : ['0px', '0px'];
    return { kind: 'flow', tx: px(t[0]), ty: px(t[1] || 0) };
  }
  function containerOf(e) { // 绝对定位时，位置是相对谁算的
    if (e.offsetParent) return e.offsetParent;
    for (var p = e.parentElement; p && p !== D.body; p = p.parentElement) {
      var c = cs(p); if (c.position !== 'static' || c.transform !== 'none' || c.translate !== 'none') return p;
    }
    return D.body;
  }
  function styleWith(m, props) { // 在副本元素的样式上改几项，算出新的样式文字
    var tmp = M.createElement('div'); tmp.setAttribute('style', m.getAttribute('style') || '');
    for (var k in props) { if (props[k] == null) tmp.style.removeProperty(k); else tmp.style.setProperty(k, props[k]); }
    return tmp.getAttribute('style') || null;
  }
  function applyMove(e, info, dx, dy, live) { // dx dy：网页里的距离（已经除掉缩放）
    var m = modelOf(e); if (!m) return [];
    if (info.kind === 'svg') {
      var ctm = e.parentNode.getScreenCTM ? e.parentNode.getScreenCTM() : null;
      var k = scaleOf(e) || 1, ux = ctm ? dx * k / ctm.a : dx, uy = ctm ? dy * k / ctm.d : dy;
      var base = info.base, mt = /^\s*translate\(\s*([-\d.e]+)[ ,]+([-\d.e]+)\s*\)\s*/.exec(base), bx = 0, by = 0;
      if (mt) { bx = +mt[1]; by = +mt[2]; base = base.slice(mt[0].length); }
      var v = 'translate(' + r2(bx + ux) + ' ' + r2(by + uy) + ')' + (base ? ' ' + base : '');
      if (live) { e.setAttribute('transform', v); return []; }
      return [{ t: 'attr', id: idOf(e), name: 'transform', val: v }];
    }
    var props;
    if (info.kind === 'abs') {
      props = { left: r2((info.left + dx) / info.pw * 100) + '%', top: r2((info.top + dy) / info.ph * 100) + '%', right: null, bottom: null };
      if (info.lock) { var bs = cs(e).boxSizing === 'border-box', c2 = cs(e);
        var ew = bs ? 0 : px(c2.paddingLeft) + px(c2.paddingRight) + px(c2.borderLeftWidth) + px(c2.borderRightWidth);
        var eh = bs ? 0 : px(c2.paddingTop) + px(c2.paddingBottom) + px(c2.borderTopWidth) + px(c2.borderBottomWidth);
        props.right = 'auto'; props.bottom = 'auto';
        props.width = r2((info.w0 - ew) / info.pw * 100) + '%'; props.height = r2((info.h0 - eh) / info.ph * 100) + '%'; }
    } else props = { translate: r2(info.tx + dx) + 'px ' + r2(info.ty + dy) + 'px' };
    if (live) { for (var p in props) e.style.setProperty(p, props[p]); return []; }
    return [{ t: 'attr', id: idOf(e), name: 'style', val: styleWith(m, props) }];
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function resizeKind(e) {
    if (isSvgPart(e)) return 'none';
    if (/^(IMG|VIDEO|CANVAS|svg)$/.test(e.tagName)) return e.tagName === 'svg' && e.getAttribute('preserveAspectRatio') === 'none' ? 'free' : 'ratio';
    if (isTextLeaf(e)) return 'width';
    return 'free';
  }

  /* ---------- 对齐辅助线 ---------- */
  function snapTargets(e, skip) {
    var real = pageOf(e), page = real || (freeAt(e) ? scopeOf(e.parentElement) : null), xs = [], ys = [], bx = [];
    var scope = page ? [].slice.call(page.querySelectorAll('[data-oe]')) : [];
    if (!real) scope = scope.filter(function (o) { return inView(rectOf(o)) && !isBig(o); });
    if (page && page !== D.body) { var pr = rectOf(page); xs.push(pr.left, pr.left + pr.width / 2, pr.right); ys.push(pr.top, pr.top + pr.height / 2, pr.bottom); bx.push({ l: pr.left, t: pr.top, r: pr.right, b: pr.bottom, page: true }); }
    scope.forEach(function (o) {
      if (o === e || e.contains(o) || o.contains(e) || !isObj(o) || isSvgPart(o)) return;
      if (skip && skip.some(function (g) { return g === o || g.contains(o); })) return;
      var r = rectOf(o); if (r.width < 4 || r.height < 4 || r.width > 2000) return;
      xs.push(r.left, r.left + r.width / 2, r.right); ys.push(r.top, r.top + r.height / 2, r.bottom); bx.push({ l: r.left, t: r.top, r: r.right, b: r.bottom });
    });
    return { xs: xs, ys: ys, bx: bx };
  }
  function snap(r, dx, dy, T) { // 吸附：边和中线对齐别的东西；和左右（上下）邻居等间距。做法照 Excalidraw 的 snapping（MIT）
    var best = { dx: 0, dy: 0, gx: null, gy: null }, lim = 8, bx = T.bx || [];
    [r.left + dx, r.left + r.width / 2 + dx, r.right + dx].forEach(function (x) {
      T.xs.forEach(function (t) { var d = t - x; if (Math.abs(d) < lim && (best.gx == null || Math.abs(d) < Math.abs(best.dx))) { best.dx = d; best.gx = t; } });
    });
    [r.top + dy, r.top + r.height / 2 + dy, r.bottom + dy].forEach(function (y) {
      T.ys.forEach(function (t) { var d = t - y; if (Math.abs(d) < lim && (best.gy == null || Math.abs(d) < Math.abs(best.dy))) { best.dy = d; best.gy = t; } });
    });
    var m = { l: r.left + dx, t: r.top + dy, r: r.right + dx, b: r.bottom + dy };
    function gaps(lo, hi, plo, phi, key) { // lo hi：这个方向上的两头；plo phi：另一个方向上的两头
      var c = bx.filter(function (b) { return !b.page && b.r - b.l >= 12 && b.b - b.t >= 12 && b[plo] < m[phi] - 2 && b[phi] > m[plo] + 2; }).sort(function (a, b) { return a[lo] - b[lo]; }), w = m[hi] - m[lo], out = null;
      function tryIt(d, segs, A, B) { var cur = out ? out.d : (best['g' + key] != null ? best['d' + key] : null), keep = cur != null && Math.abs(d - cur) < 1; if (keep && out) return; if (!keep && (Math.abs(d) >= lim || (cur != null && Math.abs(d) >= Math.abs(cur)))) return;
        out = { d: keep ? cur : d, keep: keep && !(out && !out.keep), segs: segs.map(function (g) { return [g[0], g[1]]; }), at: (Math.max(A[plo], B[plo], m[plo]) + Math.min(A[phi], B[phi], m[phi])) / 2 }; }
      for (var i = 0; i + 1 < c.length; i++) { var A = c[i], B = null; for (var j = i + 1; j < c.length; j++) if (c[j][lo] >= A[hi] - .5) { B = c[j]; break; } if (!B) continue; var g = B[lo] - A[hi]; if (g < 3) continue;
        if (w < g - 4) { var d0 = (A[hi] + B[lo]) / 2 - (m[lo] + m[hi]) / 2; tryIt(d0, [[A[hi], m[lo] + d0], [m[hi] + d0, B[lo]]], A, B); } // 正好放在两个中间
        tryIt(B[hi] + g - m[lo], [[A[hi], B[lo]], [B[hi], B[hi] + g]], A, B); // 接在右（下）边，间距一样
        tryIt(A[lo] - g - m[hi], [[A[lo] - g, A[lo]], [A[hi], B[lo]]], A, B); // 接在左（上）边
      }
      return out;
    }
    var gx = gaps('l', 'r', 't', 'b', 'x'); if (gx) { best.dx = gx.d; if (!gx.keep) best.gx = null; best.gapx = gx; }
    var gy = gaps('t', 'b', 'l', 'r', 'y'); if (gy) { best.dy = gy.d; if (!gy.keep) best.gy = null; best.gapy = gy; }
    // 对齐线只画到对上的那几样东西为止
    var f = { l: r.left + dx + best.dx, t: r.top + dy + best.dy, r: r.right + dx + best.dx, b: r.bottom + dy + best.dy };
    if (best.gx != null) { var ya = [f.t, f.b]; bx.forEach(function (b) { if ([b.l, (b.l + b.r) / 2, b.r].some(function (v) { return Math.abs(v - best.gx) < .6; })) ya.push(b.t, b.b); }); best.sx = { at: best.gx, a: Math.min.apply(null, ya), b: Math.max.apply(null, ya) }; }
    if (best.gy != null) { var xa = [f.l, f.r]; bx.forEach(function (b) { if ([b.t, (b.t + b.b) / 2, b.b].some(function (v) { return Math.abs(v - best.gy) < .6; })) xa.push(b.l, b.r); }); best.sy = { at: best.gy, a: Math.min.apply(null, xa), b: Math.max.apply(null, xa) }; }
    return best;
  }
  function lockSnap(g, dx, dy) { if (!dx) { g.dx = 0; g.gx = g.sx = g.gapx = null; } if (!dy) { g.dy = 0; g.gy = g.sy = g.gapy = null; } } // 按着 Shift 只走一个方向：另一个方向不吸

  /* ---------- 鼠标 ---------- */
  function inUI(e) { return e.composedPath && e.composedPath().indexOf(ui.host) >= 0; }
  // 网页自带的控件：点一下照常用（勾选、展开、按按钮、拖滑块）
  var CONTROL_SEL = 'input,select,textarea,button,summary,label,option,[data-click],[role=button]';
  function controlOf(t) {
    var c = t.closest ? t.closest(CONTROL_SEL) : null; if (!c || !c.closest('[data-oe]') || c.closest('[data-oe-gen]')) return null;
    if (c.tagName === 'LABEL' && !freeAt(c)) { // 文档里「勾选框 + 一句话」：点框是打勾，点字是改字（框藏起来、整块当按钮用的那种除外）
      var box = c.querySelector('input[type=checkbox],input[type=radio]'), r = box && box.getBoundingClientRect();
      if (box && r.width > 4 && r.height > 4 && cs(box).opacity !== '0') return null;
    }
    return c;
  }
  /* ---------- 文档里点在空白处：算到最近的那行字上（像 Word） ---------- */
  var NEAR_SKIP = 'figure,table,svg,img,video,canvas,iframe,[data-chart],[data-oe-gen],[data-oe-quiet],[data-oe-live],pre,' + CONTROL_SEL;
  function typable(e) { return isTextLeaf(e) || (/^(P|H[1-6]|LI|BLOCKQUOTE)$/.test(e.tagName) && !e.textContent.replace(/[​\s]/g, '') && !e.querySelector('img,svg,video,canvas,iframe,input')); }
  function nearText(t, x, y) { // t：实际点到的那个不是字的东西；回 { leaf, x, y }（挪进那行字里的点）
    if (!t || !t.closest || freeAt(t) || t.closest(NEAR_SKIP) || isLive(t)) return null;
    var doc = t.closest(DOC_SEL); if (!doc) return null;
    var list = t.querySelectorAll('p,h1,h2,h3,h4,h5,h6,li,blockquote,dt,dd,figcaption,div,td,th'), best = null, bd = Infinity;
    for (var i = 0; i < list.length; i++) {
      var e = list[i]; if (!tagged(e) || !typable(e)) continue;
      if (e.closest('pre,[data-oe-gen],[data-oe-quiet],[data-oe-live],[data-click]') || (e.parentElement && e.parentElement !== t && isTextLeaf(e.parentElement))) continue;
      var r = e.getBoundingClientRect(); if (!r.width || !r.height) continue;
      var dy = y < r.top ? r.top - y : y > r.bottom ? y - r.bottom : 0, dx = x < r.left ? r.left - x : x > r.right ? x - r.right : 0, d = dy * 4 + dx; // 先比上下，再比左右
      if (d < bd) { bd = d; best = { leaf: e, r: r, dy: dy }; }
    }
    if (!best) return null;
    if (best.dy > 0) { // 这一行上摆着的是图、表这类不是字的东西：不跳走
      var dr = doc.getBoundingClientRect();
      for (var k = 1; k <= 9; k++) { var px = dr.left + dr.width * k / 10, h = D.elementFromPoint(px, y); if (h && h !== t && t.contains(h) && h.closest('figure,table,img,svg,[data-chart],pre,details')) return null; }
    }
    var r2 = best.r, m = Math.min(3, r2.width / 3, r2.height / 3);
    return { leaf: best.leaf, x: Math.min(Math.max(x, r2.left + m), r2.right - m), y: Math.min(Math.max(y, r2.top + m), r2.bottom - m) };
  }
  function rowBlock(t, x, y) { // 鼠标在文档左右留白里：这一行上的那一块（把手跟着它，不会一移过去就没了）
    if (!t || !t.closest || freeAt(t) || isLive(t)) return null; var doc = t.closest(DOC_SEL); if (!doc) return null;
    var dr = doc.getBoundingClientRect(), dir = x < dr.left + dr.width / 2 ? 1 : -1, steps = [8, 16, 24, 36, 48, 64, 90, 130, 180, 240];
    for (var i = 0; i < steps.length; i++) {
      var h = D.elementFromPoint(x + dir * steps[i], y); if (!h || h === t || !doc.contains(h) || h === doc) continue;
      var g = gripBlock(chainOf(h).arr); if (g) return g;
    }
    return null;
  }
  function todoBox(li) { return li && li.tagName === 'LI' ? li.querySelector(':scope > input[type=checkbox], :scope > label > input[type=checkbox]') : null; }
  function movableControl(c) { // 按住拖时：这些控件可以挪；滑块、输入框、下拉的拖动归它自己
    if (c.tagName === 'TEXTAREA' || c.tagName === 'SELECT' || c.tagName === 'OPTION') return false;
    if (c.tagName === 'INPUT') return /^(checkbox|radio|button|submit|reset|color|file)$/.test(c.type);
    return true;
  }
  function objFor(c, arr) { for (var i = arr.length - 1; i >= 0; i--) if (arr[i] === c || arr[i].contains(c)) return arr[i]; return c; }
  var LONG = 450; // 手机上长按多久算「要挪它」
  function isLive(t) { return !!(t && t.closest && t.closest('canvas,[data-oe-live]')); } // 画布这类：照常交给页面自己的程序
  W.addEventListener('pointerdown', function (e) {
    if (e.button !== 0 || inUI(e)) return;
    if (presenting) return playDown(e);
    var t = e.target.nodeType === 1 ? e.target : e.target.parentNode;
    var forced = null, tcl = TB ? TB.cellOf(t) : null;
    if (tcl && !controlOf(t)) { // 表格里：按着 Shift 点是选一块；已经在这张表里干活时，点哪格就改哪格
      if (e.shiftKey && TB.shift(tcl)) { e.preventDefault(); e.stopPropagation(); return; }
      if (!(edit && edit.root === tcl) && !(edit && tcl.contains(edit.root)) && (TB.active(tcl) || (edit && edit.root.contains(tcl)))) { startEdit(tcl, e.clientX, e.clientY); return; }
    }
    if (edit && edit.root.contains(t)) { // 正在改字：交给浏览器放光标、选字；点的是控件就先停下改字
      var ht = D.elementFromPoint(e.clientX, e.clientY) || t, hc = controlOf(ht);
      if (!hc && e.pointerType === 'touch') { // 手指点得不准时，浏览器会把这一下算到旁边的字上：找手指附近的控件
        [].slice.call(edit.root.querySelectorAll('input,select,button,summary')).forEach(function (x) {
          var r = rectOf(x), pad = 14;
          if (e.clientX >= r.left - pad && e.clientX <= r.right + pad && e.clientY >= r.top - pad && e.clientY <= r.bottom + pad) hc = hc || x;
        });
        if (hc) ht = hc;
      }
      if (!hc || /^(TD|TH)$/.test(edit.root.tagName)) return;
      if (hc.tagName === 'INPUT' && /^(checkbox|radio)$/.test(hc.type) && !forcedTouch(e)) return; // 改字时点勾选框：照常打勾，不打断改字
      commitEdit();
      if (t !== hc && !hc.contains(t)) { t = ht; forced = hc; } // 浏览器把这一下算到了外面那段字上：之后替它点一下控件
    }
    if (isLive(t)) { if (edit || sel) { commitEdit(); select(null); } return; }
    var c = chainOf(t);
    if (!c.free && e.pointerType !== 'touch' && !controlOf(t) && !e.shiftKey && !c.arr.some(isTextLeaf) && !(TB && TB.cellOf(t))) { // 文档里点在空白处：光标落到最近的那行字
      var nt = nearText(t, e.clientX, e.clientY);
      if (nt && !(sel && sel === c.arr[c.arr.length - 1])) { e.preventDefault(); e.stopPropagation(); startEdit(editRootFor(nt.leaf, false), nt.x, nt.y); return; }
    }
    if (!c.arr.length && !(c.page && tagged(c.page))) { // 页面脚本自己加的按钮之类：照常用
      if (edit || sel) { commitEdit(); select(null); }
      if (c.free && e.pointerType !== 'touch' && (t === D.body || t === D.documentElement)) drag = { x: e.clientX, y: e.clientY, chain: c, target: D.body, blank: true, moved: false, ppt: true, id: e.pointerId }; // 网页空白处：可以拉框
      return;
    }
    var ppt = c.free, touch = e.pointerType === 'touch', ctl = controlOf(t);
    if (!ppt && !touch && !ctl) { // 文档：点字就是改字
      var leaf = null;
      for (var i = c.arr.length - 1; i >= 0; i--) if (isTextLeaf(c.arr[i])) { leaf = c.arr[i]; break; }
      if (!leaf) { var ce = t.closest('td,th'); if (ce && tagged(ce) && !ce.children.length) leaf = ce; } // 空的格子也是点一下就能打字
      if (leaf && !(sel && sel === c.arr[c.arr.length - 1] && !isTextLeaf(sel))) { startEdit(editRootFor(leaf, false)); return; }
    }
    if (!touch && !ctl) { e.preventDefault(); e.stopPropagation(); }
    if (!(edit && ctl && edit.root.contains(ctl))) commitEdit();
    var grp = null;
    if (ppt && !touch && !ctl && c.arr.length) {
      var cur0 = picked(), hit = cur0.filter(function (x) { return c.arr.indexOf(x) >= 0; })[0];
      if (e.shiftKey || e.ctrlKey || e.metaKey) { // 按住 Shift 点：加进这一批，或者从里面拿掉
        var one = hit || c.arr.filter(function (x) { return sel && x.parentNode === sel.parentNode; })[0] || c.arr[0];
        selectMany(hit ? cur0.filter(function (x) { return x !== hit; }) : cur0.filter(function (x) { return !x.matches(PAGE_SEL); }).concat([one]));
        return;
      }
      if (multi.length > 1 && hit) grp = { hit: hit, list: cur0 };
    }
    var target = c.arr.length ? c.arr[0] : c.page, idx = sel ? c.arr.indexOf(sel) : -1;
    if (idx >= 0) target = sel;
    else if (ctl && !ppt) target = objFor(ctl, c.arr);
    else if (!ppt && c.arr.length) target = touch ? (gripBlock(c.arr) || c.arr[c.arr.length - 1]) : c.arr[c.arr.length - 1];
    if (!ppt && target && wholeDoc(target)) { commitEdit(); select(null); return; } // 点文档的空白处：什么都不选（免得一按 Delete 整篇没了）
    if (grp) target = grp.hit;
    drag = { x: e.clientX, y: e.clientY, chain: c, blank: !c.page && ppt && !grp && target && isBig(target), target: target, wasSel: idx >= 0 && !grp, moved: false, ppt: ppt, touch: touch, ctl: ctl, id: e.pointerId, forced: forced, group: grp && grp.list };
    if (touch) drag.timer = setTimeout(function () { // 长按：选中它，接下来手指拖动就是挪它
      if (!drag || drag.moved || drag.target === drag.chain.page) return;
      drag.armed = true; select(drag.target); drag.wasSel = true;
      if (navigator.vibrate) try { navigator.vibrate(12); } catch (x) {}
      var sl = getSelection(); if (sl) sl.removeAllRanges();
    }, LONG);
  }, true);
  // 长按之后手指再动：拦住页面滚动（还没长按就动，说明是在滑页面）
  D.addEventListener('touchmove', function (e) { if (drag && drag.armed) e.preventDefault(); }, { passive: false, capture: true });
  W.addEventListener('pointercancel', function () { if (drag) { clearTimeout(drag.timer); drag = null; ui.draw(); } }, true);
  W.addEventListener('contextmenu', function (e) { if (drag && drag.armed) e.preventDefault(); }, true);
  W.addEventListener('pointermove', function (e) {
    if (presenting) return playMove(e);
    if (!drag) {
      if (e.pointerType === 'touch') return;
      lastXY = [e.clientX, e.clientY];
      if (inUI(e)) return setCur('');
      if (e.buttons) return;
      var t = e.target.nodeType === 1 ? e.target : e.target.parentNode, c = isLive(t) ? { arr: [] } : chainOf(t);
      var h = null;
      if (c.arr.length) {
        var i = sel ? c.arr.indexOf(sel) : -1;
        h = i >= 0 ? (c.arr[i + 1] || null) : (c.free ? c.arr[0] : c.arr[c.arr.length - 1]);
        if (edit && h && edit.root.contains(h)) h = null;
        if (!c.free) { var last = c.arr[c.arr.length - 1]; gripFor = gripBlock(c.arr); if (isTextLeaf(last)) h = null; }
        else gripFor = null;
      } else gripFor = null;
      var ge = ui.gripEl; // 正往左边的把手移：路上经过的空白不算离开这一块
      if (ge && D.contains(ge) && !freeAt(ge)) { var gq = rectOf(ge); if (e.clientX < gq.left + 2 && e.clientX > gq.left - 84 && e.clientY >= gq.top - 4 && e.clientY <= gq.bottom + 4) { gripFor = ge; h = hover; } }
      if (!gripFor && !c.free) gripFor = rowBlock(t, e.clientX, e.clientY);
      if (h !== hover || gripFor !== ui.gripEl) { hover = h; ui.grip(gripFor); ui.draw(); }
      setCur(wantCursor(t, e.clientX, e.clientY));
      return;
    }
    if (e.pointerId !== drag.id) return;
    lastXY = [e.clientX, e.clientY];
    var dx = e.clientX - drag.x, dy = e.clientY - drag.y, dist = Math.abs(dx) + Math.abs(dy);
    if (!drag.moved) {
      if (drag.touch && !drag.armed) { if (dist > 10) { clearTimeout(drag.timer); drag = null; } return; } // 在滑页面
      if (drag.ctl && !movableControl(drag.ctl) && !drag.armed) { if (dist > 4) drag = null; return; }
      if (dist < 4) return;
      if (drag.target === drag.chain.page || drag.blank) { // 拖空白处：拉一个框，框住的都选中
        if (!drag.ppt || drag.touch) { drag = null; return; }
        drag.moved = true; drag.marq = topObjects(drag.target); sel = null; multi = []; hover = null;
      }
      if (drag.marq) return marquee(e);

      clearTimeout(drag.timer);
      drag.moved = true; hover = null;
      if (drag.group) { // 一批一起挪
        drag.infos = drag.group.map(moveInfo); drag.k = scaleOf(drag.target); drag.r = unionRect(drag.group);
        drag.T = snapTargets(drag.target, drag.group); ui.bar();
      }
    }
    setCur(drag.marq ? 'crosshair' : 'grabbing');
    if (drag.marq) return marquee(e);
    if (drag.group) {
      if (e.shiftKey) { if (Math.abs(dx) >= Math.abs(dy)) dy = 0; else dx = 0; }
      var gs = !e.altKey ? snap(drag.r, dx, dy, drag.T) : { dx: 0, dy: 0 }; if (e.shiftKey) lockSnap(gs, dx, dy);
      drag.guides = gs; drag.dx = dx + gs.dx; drag.dy = dy + gs.dy;
      drag.group.forEach(function (x, i) { applyMove(x, drag.infos[i], drag.dx / drag.k, drag.dy / drag.k, true); });
      drawLinks(); ui.draw(); tell('oe:move', drag.target); return;
    }
    if (!drag.info) {
      sel = drag.target; multi = [];
      if (drag.ctl) { ST.noClick = true; var sl = getSelection(); if (sl) sl.removeAllRanges(); }
      drag.info = moveInfo(sel); drag.k = scaleOf(sel); drag.r = rectOf(sel);
      drag.T = drag.ppt && !isSvgPart(sel) ? snapTargets(sel) : null;
      drag.flowDoc = !drag.ppt && drag.info.kind === 'flow';
      ui.bar();
    }
    if (drag.flowDoc) { drag.drop = dropSpot(sel, e.clientY); ui.draw(); return; }
    if (e.shiftKey && drag.ppt) { if (Math.abs(dx) >= Math.abs(dy)) dy = 0; else dx = 0; }
    var s = drag.T && !e.altKey ? snap(drag.r, dx, dy, drag.T) : { dx: 0, dy: 0 }; if (e.shiftKey && drag.ppt) lockSnap(s, dx, dy);
    drag.guides = s; drag.dx = dx + s.dx; drag.dy = dy + s.dy;
    applyMove(sel, drag.info, drag.dx / drag.k, drag.dy / drag.k, true);
    drawLinks(); ui.draw(); tell('oe:move', sel);
  }, true);
  W.addEventListener('pointerup', function (e) {
    if (presenting) return playUp(e);
    if (e.pointerType !== 'touch') setTimeout(refreshCur, 0);
    if (!drag || e.pointerId !== drag.id) return;
    var g = drag; drag = null; clearTimeout(g.timer);
    if (g.marq) { ui.marq(null); return selectMany(multi.slice()); }
    if (g.blank && g.target === D.body) return;
    if (g.moved && (e.ctrlKey || e.metaKey) && g.ppt && !g.flowDoc && !g.marq) { // 按住 Ctrl 松手：拖出来的是复制品
      var srcs = g.group || [sel], infos = g.group ? g.infos : [g.info], ins = [], ids = [];
      srcs.forEach(function (x, i) { var m = modelOf(x); if (!m || x.matches(PAGE_SEL)) return; var mv = applyMove(x, infos[i], g.dx / g.k, g.dy / g.k, false)[0]; if (!mv) return;
        var c = cloneHtml(m); c.setAttribute(mv.name, mv.val); ins.push({ t: 'insert', html: c.outerHTML, svg: isSvgPart(x), pid: idOf(x.parentNode), nid: nextTaggedId(m) }); ids.push(idOf(c));
        if (mv.name === 'style') { var st0 = m.getAttribute('style'); if (st0 == null) x.removeAttribute('style'); else x.setAttribute('style', st0); } else { var tv = m.getAttribute(mv.name); if (tv == null) x.removeAttribute(mv.name); else x.setAttribute(mv.name, tv); } });
      if (ins.length) { run(ins, '拖出一份'); selectMany(ids.map(liveOf).filter(Boolean)); } drawLinks(); ui.draw(); return;
    }
    if (g.moved && g.group) {
      var gops = [];
      g.group.forEach(function (x, i) { gops = gops.concat(applyMove(x, g.infos[i], g.dx / g.k, g.dy / g.k, false)); });
      var ginv = gops.map(function (p) { var m = byId(M, p.id); return { t: 'attr', id: p.id, name: p.name, val: m.getAttribute(p.name) }; });
      gops.forEach(function (p) { prim(p); });
      record(gops, ginv, '挪动'); ui.bar();
      return;
    }
    if (g.moved) {
      if (g.flowDoc) { if (g.drop) moveTo(sel, g.drop); ui.draw(); return; }
      var ops = applyMove(sel, g.info, g.dx / g.k, g.dy / g.k, false);
      // 页面上已经是新位置了，副本跟上，并记下怎么撤回
      var inv = ops.map(function (p) { var m = byId(M, p.id); return { t: 'attr', id: p.id, name: p.name, val: m.getAttribute(p.name) }; });
      ops.forEach(function (p) { prim(p); });
      record(ops, inv, '挪动');
      return;
    }
    if (g.armed) return; // 长按了但没拖：已经选中
    if (g.grip) return select(g.target);
    var c = g.chain;
    if (g.forced) { // 替浏览器点一下真正按到的控件
      var fc = g.forced; ST.forceClick = fc;
      ST.forceT = setTimeout(function () { if (ST.forceClick === fc) { ST.forceClick = null; fc.click(); } }, 350);
      return;
    }
    if (g.ctl) { // 控件照常用；外层已经选中时，顺便选中这个控件
      if (g.wasSel && sel !== g.target) select(objFor(g.ctl, c.arr));
      return;
    }
    if (g.touch && !g.ppt) { // 手机上的文档：轻点字就是改字
      for (var j = c.arr.length - 1; j >= 0; j--) if (isTextLeaf(c.arr[j])) { startEdit(editRootFor(c.arr[j], false), e.clientX, e.clientY); return; }
      return select(g.target);
    }
    if (g.wasSel) {
      var i = c.arr.indexOf(sel), deeper = c.arr[i + 1];
      if (sel.tagName === 'text' && sel.namespaceURI === SVGNS) return editSvgText(sel);
      if (isTextLeaf(sel)) return startEdit(editRootFor(sel, true), e.clientX, e.clientY);
      if (deeper && /^(TD|TH)$/.test(deeper.tagName) && sel.tagName === 'TABLE') { startEdit(deeper, e.clientX, e.clientY); return; }
      if (deeper) return select(deeper);
      return;
    }
    select(presenting && g.target === c.page ? null : g.target); // 放映时点空白：只是取消选中
  }, true);

  function marquee(e) {
    var x0 = Math.min(drag.x, e.clientX), y0 = Math.min(drag.y, e.clientY), x1 = Math.max(drag.x, e.clientX), y1 = Math.max(drag.y, e.clientY);
    multi = drag.marq.filter(function (o) { var r = rectOf(o), cx = r.left + r.width / 2, cy = r.top + r.height / 2; return cx >= x0 && cx <= x1 && cy >= y0 && cy <= y1; });
    sel = multi[multi.length - 1] || null;
    ui.marq({ left: x0, top: y0, width: x1 - x0, height: y1 - y0 }); ui.draw();
  }
  // 控件的状态存进文件：勾了哪几项、展开了哪块、滑块停在哪、选了哪一项
  function syncControl(x) {
    if (demo || presenting || !x || !tagged(x)) return;
    var m = modelOf(x); if (!m) return;
    var ops = [], id = idOf(x);
    function want(el, name, val) { var mm = modelOf(el); if (mm && mm.getAttribute(name) !== val) ops.push({ t: 'attr', id: idOf(el), name: name, val: val }); }
    if (x.tagName === 'DETAILS') want(x, 'open', x.open ? '' : null);
    else if (x.type === 'checkbox') want(x, 'checked', x.checked ? '' : null);
    else if (x.type === 'radio') [].slice.call(D.querySelectorAll('input[type=radio][name="' + (x.name || '').replace(/"/g, '') + '"]')).forEach(function (r) { if (tagged(r)) want(r, 'checked', r.checked ? '' : null); });
    else if (x.tagName === 'SELECT') [].slice.call(x.options).forEach(function (o) { if (tagged(o)) want(o, 'selected', o.selected ? '' : null); });
    else if (x.tagName === 'TEXTAREA') { if (m.textContent !== x.value) ops.push({ t: 'text', id: id, val: x.value, modelOnly: true }); }
    else if (x.tagName === 'INPUT' && !/^(button|submit|reset|file|password)$/.test(x.type)) want(x, 'value', x.value);
    if (!ops.length) return;
    var inv = [];
    ops.forEach(function (p) { var r = prim(Object.assign({}, p, { modelOnly: true })); if (r) inv.unshift(r); });
    record(ops, inv, '改控件');
  }
  function forcedTouch(e) { return e.pointerType === 'touch'; }
  D.addEventListener('change', function (e) { // 改字的时候打的勾：先记在页面上，改完字一起进文件
    var x = e.target; if (x && x.tagName === 'INPUT' && x.type === 'checkbox' && edit && edit.root.contains(x)) { if (x.checked) x.setAttribute('checked', ''); else x.removeAttribute('checked'); return; }
    syncControl(x);
  }, true);
  D.addEventListener('toggle', function (e) { if (e.target.tagName === 'DETAILS') syncControl(e.target); }, true);
  W.addEventListener('dblclick', function (e) {
    if (presenting || inUI(e)) return;
    var t = e.target.nodeType === 1 ? e.target : e.target.parentNode;
    if (isLive(t)) return;
    if (!controlOf(t) && dataOf(t) && !t.closest('table') && !isTextLeaf(t)) { e.preventDefault(); return dataDialog(t); }
    if (edit) return;
    var c = chainOf(t);
    for (var i = c.arr.length - 1; i >= 0; i--) {
      var x = c.arr[i];
      if (x.tagName === 'text' && x.namespaceURI === SVGNS) return editSvgText(x);
      if (isTextLeaf(x)) { e.preventDefault(); return startEdit(editRootFor(x, c.free), e.clientX, e.clientY); }
    }
  }, true);
  W.addEventListener('click', function (e) { // 编辑时不让链接跳走、不触发页面自己的点击
    if (presenting || inUI(e)) return;
    var t = e.target.nodeType === 1 ? e.target : e.target.parentNode;
    if (ST.forceClick && e.isTrusted) { var fc = ST.forceClick; ST.forceClick = null; clearTimeout(ST.forceT); e.preventDefault(); e.stopPropagation(); fc.click(); return; }
    if (ST.noClick) { ST.noClick = false; e.preventDefault(); e.stopPropagation(); return; }
    if ((e.ctrlKey || e.metaKey) && t.closest) { var lk = t.closest('a[href]'); if (lk && !/^javascript:/i.test(lk.getAttribute('href'))) { e.preventDefault(); e.stopPropagation(); W.open(lk.href, '_blank', 'noopener'); return; } } // 按住 Ctrl 点链接：打开它
    if (controlOf(t) || isLive(t)) return;
    if (edit && edit.root.contains(t)) { if (t.closest('a')) e.preventDefault(); return; }
    if (tagged(t) || (t.closest && t.closest('[data-oe]') && chainOf(t).arr.length)) { e.preventDefault(); e.stopPropagation(); }
  }, true);

  // 文档里拖段落：上下换位置
  function dropSpot(e, y) {
    var p = e.parentElement, best = null;
    [].slice.call(p.children).forEach(function (s) {
      if (!tagged(s) || !isObj(s)) return;
      var r = rectOf(s), mid = r.top + r.height / 2;
      var d = y < mid ? { before: s, y: r.top } : { before: s.nextElementSibling, y: r.bottom };
      var dist = Math.abs(y - (y < mid ? r.top : r.bottom));
      if (!best || dist < best.dist) { d.dist = dist; best = d; }
    });
    if (best && (best.before === e || best.before === e.nextElementSibling)) return null;
    return best;
  }
  function moveTo(e, drop) {
    var m = modelOf(e); if (!m) return;
    var html = m.outerHTML, pid = idOf(e.parentNode), nid = drop.before ? idOf(drop.before) : null;
    while (nid && drop.before && !tagged(drop.before)) { drop.before = drop.before.nextElementSibling; nid = drop.before ? idOf(drop.before) : null; }
    run([{ t: 'remove', id: idOf(e) }, { t: 'insert', html: html, pid: pid, nid: nid }], '换位置');
    select(liveOf(idOf(m)));
  }

  /* ---------- 改大小 ---------- */
  function startResize(dir, ev) {
    var e = sel; if (!e) return;
    ev.preventDefault(); ev.stopPropagation();
    var k = scaleOf(e), r = rectOf(e), kind = resizeKind(e), info = moveInfo(e), m = modelOf(e);
    var w0 = e.offsetWidth || r.width / k, h0 = e.offsetHeight || r.height / k;
    if (e.namespaceURI === SVGNS) { w0 = r.width / k; h0 = r.height / k; }
    var x0 = ev.clientX, y0 = ev.clientY, before = m.getAttribute('style'), last = null;
    var abs = info.kind === 'abs', op = abs ? info.op : null;
    var c0 = cs(e), exW = 0, exH = 0;
    if (c0.boxSizing !== 'border-box' && e.namespaceURI !== SVGNS) {
      exW = px(c0.paddingLeft) + px(c0.paddingRight) + px(c0.borderLeftWidth) + px(c0.borderRightWidth);
      exH = px(c0.paddingTop) + px(c0.paddingBottom) + px(c0.borderTopWidth) + px(c0.borderBottomWidth);
    }
    function calc(cx, cy, shift, alt) {
      var dx = (cx - x0) / k, dy = (cy - y0) / k, w = w0, h = h0, mx = 0, my = 0;
      if (alt) { dx *= 2; dy *= 2; } // 按着 Alt：两边一起长，中心不动
      if (dir.indexOf('e') >= 0) w = w0 + dx;
      if (dir.indexOf('w') >= 0) { w = w0 - dx; mx = dx; }
      if (dir.indexOf('s') >= 0) h = h0 + dy;
      if (dir.indexOf('n') >= 0) { h = h0 - dy; my = dy; }
      w = Math.max(12, w); h = Math.max(12, h);
      if ((kind === 'ratio') !== !!shift && kind !== 'width' && dir.length === 2) { var s = Math.max(w / w0, h / h0); w = w0 * s; h = h0 * s; if (dir.indexOf('w') >= 0) mx = w0 - w; if (dir.indexOf('n') >= 0) my = h0 - h; }
      if (alt) { if (/[ew]/.test(dir) || w !== w0) mx = (w0 - w) / 2; if (/[ns]/.test(dir) || h !== h0) my = (h0 - h) / 2; }
      var props = {};
      props.width = abs ? r2((w - exW) / op.clientWidth * 100) + '%' : r2(w - exW) + 'px';
      if (kind !== 'width') props.height = abs ? r2((h - exH) / op.clientHeight * 100) + '%' : r2(h - exH) + 'px';
      if (kind === 'width') props['max-width'] = 'none';
      var pc = e.parentElement ? cs(e.parentElement) : null;
      if (pc && pc.display.indexOf('flex') >= 0) props.flex = '0 0 auto';
      if (mx || my) {
        if (abs) { props.left = r2((info.left + mx) / info.pw * 100) + '%'; props.top = r2((info.top + my) / info.ph * 100) + '%'; props.right = null; props.bottom = null; }
        else if (info.kind === 'flow') props.translate = r2(info.tx + mx) + 'px ' + r2(info.ty + my) + 'px';
      }
      if (e.tagName === 'svg' || e.tagName === 'IMG') props['aspect-ratio'] = 'auto';
      return props;
    }
    function mv(me) { last = calc(me.clientX, me.clientY, me.shiftKey, me.altKey); for (var p in last) e.style.setProperty(p, last[p]); drawLinks(); ui.draw(); tell('oe:move', e); }
    curLock = dir + '-resize'; setCur(curLock);
    function up() {
      W.removeEventListener('pointermove', mv, true); W.removeEventListener('pointerup', up, true);
      curLock = ''; curNow = null; refreshCur();
      if (!last) return;
      var v = styleWith(m, last); m.setAttribute('style', v);
      record([{ t: 'attr', id: idOf(e), name: 'style', val: v }], [{ t: 'attr', id: idOf(e), name: 'style', val: before }], '改大小');
    }
    W.addEventListener('pointermove', mv, true); W.addEventListener('pointerup', up, true);
  }

  /* ---------- 复制、删除、叠放、整页 ---------- */
  var REF_ATTR = /^(for|list|form|aria-labelledby|aria-describedby|aria-controls|aria-owns|aria-activedescendant)$/;
  function reRef(root, map) { // 一份复制品里的编号换了：里面引用这些编号的地方跟着换（渐变、滤镜、链接、label、data-* 里写的编号）
    var keys = Object.keys(map); if (!keys.length) return;
    var esc = function (k) { return k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }, re = new RegExp('url\\(\\s*([\'"]?)#(' + keys.map(esc).join('|') + ')\\1\\s*\\)', 'g');
    [root].concat([].slice.call(root.querySelectorAll('*'))).forEach(function (x) {
      if (x.tagName === 'STYLE') { var t = x.textContent, t2 = t.replace(re, function (a, q, k) { return 'url(' + q + '#' + map[k] + q + ')'; }); keys.forEach(function (k) { t2 = t2.replace(new RegExp('#' + esc(k) + '(?![\\w-])', 'g'), '#' + map[k]); }); if (t2 !== t) x.textContent = t2; return; }
      [].slice.call(x.attributes).forEach(function (a) {
        var v = a.value, n = a.name, nv = v;
        if (v.indexOf('url(') >= 0) nv = v.replace(re, function (z, q, k) { return 'url(' + q + '#' + map[k] + q + ')'; });
        else if ((n === 'href' || n === 'xlink:href') && v.charAt(0) === '#' && map[v.slice(1)]) nv = '#' + map[v.slice(1)];
        else if (REF_ATTR.test(n)) nv = v.split(/\s+/).map(function (k) { return map[k] || k; }).join(' ');
        else if (/^data-/.test(n) && n !== 'data-oe' && map[v]) nv = map[v];
        if (nv !== v) x.setAttribute(n, nv);
      });
    });
  }
  function cloneHtml(m) {
    var c = m.cloneNode(true); freshIds(c);
    var map = {};
    [c].concat([].slice.call(c.querySelectorAll('[id]'))).forEach(function (x) { if (x.id) { var n = x.id + '-' + (ST.next++); map[x.id] = n; x.id = n; } });
    [].slice.call(c.querySelectorAll('[data-from],[data-to]')).forEach(function (x) {
      ['data-from', 'data-to'].forEach(function (a) { var v = x.getAttribute(a); if (v && map[v]) x.setAttribute(a, map[v]); });
    });
    reRef(c, map);
    var rn = {}; // 单选按钮：复制出来的一组和原来那组分开，点新的不会把旧的顶掉
    [].slice.call(c.querySelectorAll('input[type=radio][name]')).forEach(function (x) { var nm = x.getAttribute('name'); if (!rn[nm]) rn[nm] = nm + '-' + (ST.next++); x.setAttribute('name', rn[nm]); });
    return c;
  }
  function dupOp(e) {
    var m = modelOf(e); if (!m) return;
    var c = cloneHtml(m), page = e.matches(PAGE_SEL);
    if (!page && !isSvgPart(e)) {
      var info = moveInfo(e);
      if (info.kind === 'abs') { c.style.left = r2((info.left + 20) / info.pw * 100) + '%'; c.style.top = r2((info.top + 20) / info.ph * 100) + '%'; }
      else c.style.translate = r2(info.tx + 20) + 'px ' + r2(info.ty + 20) + 'px';
    }
    return { op: { t: 'insert', html: c.outerHTML, svg: isSvgPart(e), pid: idOf(e.parentNode), nid: nextTaggedId(m) }, id: idOf(c) };
  }
  function duplicate(e) { var d = dupOp(e); if (!d) return; run([d.op], '复制'); select(liveOf(d.id)); }
  function duplicateMany(list) {
    var ds = list.map(dupOp).filter(Boolean); if (!ds.length) return;
    run(ds.map(function (d) { return d.op; }), '复制');
    selectMany(ds.map(function (d) { return liveOf(d.id); }));
  }
  var kbSel = null; // 文档里按 Esc 选中的块：工具条先不出来（不然盖住上一行，点不到），鼠标移到这一块上才出来
  function blockOfEdit() { // 改字时按 Esc：选中光标所在的那一块（一段、一个列表、一张表、一张图），而不是整篇
    var r = edit && edit.root; if (!r) return null; if (/^(TD|TH)$/.test(r.tagName)) return r.closest('table') || r;
    if (!(r.matches(DOC_SEL) || isBig(r))) return r;
    var n = caretEl(); while (n && n !== r && n.parentNode !== r) n = n.parentNode; return n && n !== r && tagged(n) ? n : null;
  }
  function wholeDoc(e) { return !!e && (e === D.body || (e.matches(DOC_SEL) && !e.matches(PAGE_SEL))); }
  function removeEl(e) { if (wholeDoc(e)) return toast('这是整篇文档，不能整个删掉'); var p = e.parentNode; run([{ t: 'remove', id: idOf(e) }], '删除'); select(null); }
  function shiftEl(e, dir) { // 叠放顺序 / 页面顺序：和前一个或后一个换位置
    var m = modelOf(e); if (!m) return;
    var sib = dir > 0 ? m.nextElementSibling : m.previousElementSibling;
    while (sib && !sib.hasAttribute('data-oe')) sib = dir > 0 ? sib.nextElementSibling : sib.previousElementSibling;
    if (!sib) return toast(dir > 0 ? '已经在最上面了' : '已经在最下面了');
    var nid = dir > 0 ? nextTaggedId(sib) : idOf(sib), html = m.outerHTML, id = idOf(m);
    run([{ t: 'remove', id: id }, { t: 'insert', html: html, svg: isSvgPart(e), pid: idOf(m.parentNode), nid: nid }], dir > 0 ? '上移' : '下移');
    select(liveOf(id)); var l = liveOf(id); if (l && l.matches(PAGE_SEL)) l.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
  function newPage(after, tpl) {
    var m = modelOf(after); if (!m) return;
    var lay = SL ? SL.layouts() : [];
    if (tpl === undefined && lay.length) { var ar = rectOf(after); return ui.ctx(Math.max(20, Math.min(innerWidth - 220, ar.left + ar.width / 2 - 100)), Math.max(20, Math.min(innerHeight - 60 - 30 * lay.length, innerHeight / 2 - 15 * lay.length)), lay.map(function (x) { return [x.name, '', function () { newPage(after, x.html); }]; }).concat([['-'], ['空白页', '', function () { newPage(after, null); }]])); }
    if (tpl) { var tn = parseIn(M, tpl); freshIds(tn); run([{ t: 'insert', html: tn.outerHTML, pid: idOf(m.parentNode), nid: nextTaggedId(m) }], '新建页'); var tl = liveOf(idOf(tn)); if (tl) { tl.scrollIntoView({ block: 'center', behavior: 'smooth' }); select(tl); } return; }
    var c = m.cloneNode(false); freshIds(c); c.removeAttribute('id');
    var cls = (c.getAttribute('class') || '').split(/\s+/).filter(function (x) { return x && !/^(cover|end|title)$/.test(x); });
    if (cls.length) c.setAttribute('class', cls.join(' '));
    var hd = M.createElement('h2'), p = M.createElement('p');
    hd.textContent = '新的一页'; p.textContent = '点这里输入内容'; c.appendChild(hd); c.appendChild(p); freshIds(hd); freshIds(p);
    run([{ t: 'insert', html: c.outerHTML, pid: idOf(m.parentNode), nid: nextTaggedId(m) }], '新建页');
    var l = liveOf(idOf(c)); if (l) { l.scrollIntoView({ block: 'center', behavior: 'smooth' }); select(l); }
  }

  /* ---------- 键盘 ---------- */
  W.addEventListener('keydown', function (e) {
    if (inUI(e) && e.target !== ui.host) return;
    var mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
    if (SL && SL.key(e)) return;
    if (TB && TB.key(e)) return;
    if (!presenting && !edit && isLive(e.target) && !(mod && /^[szy]$/.test(k))) return; // 交还给网页的那一块：除了保存、撤销，按键都归它
    if (presenting) { presentKey(e); return; }
    if (mod && k === 's') { e.preventDefault(); return save(); }
    if (mod && (k === 'f' || k === 'h') && !e.shiftKey && !e.altKey) { e.preventDefault(); return ui.find(k === 'h'); }
    if (edit) {
      if (e.key === 'Escape') { var r = blockOfEdit(); commitEdit(); r = r && D.contains(r) ? r : null; kbSel = r && !freeAt(r) ? r : null; select(r); e.preventDefault(); return; }
      if (TB && TB.editKey(e)) return;
      if (SL && SL.exitKey(e)) return;
      if (/^(TD|TH)$/.test(edit.root.tagName) && (e.key === 'ArrowUp' || e.key === 'ArrowDown') && !e.shiftKey && !mod && !e.altKey) {
        var cl = edit.root, sg = getSelection(), rr = sg.rangeCount ? sg.getRangeAt(0).getClientRects()[0] : null, cr = rectOf(cl), lh = parseFloat(cs(cl).lineHeight) || 22, upK = e.key === 'ArrowUp';
        var edge = !rr || !cl.textContent || (upK ? rr.top - cr.top < lh * 1.2 : cr.bottom - rr.bottom < lh * 1.2);
        if (edge) { var tb0 = cl.closest('table'), rows0 = [].slice.call(tb0.rows), nr0 = rows0[rows0.indexOf(cl.parentElement) + (upK ? -1 : 1)], nc0 = nr0 ? nr0.cells[Math.min(cl.cellIndex, nr0.cells.length - 1)] : null;
          if (nc0 && tagged(nc0)) { e.preventDefault(); e.stopPropagation(); commitEdit(); startEdit(nc0); var rg0 = D.createRange(); rg0.selectNodeContents(nc0); rg0.collapse(false); sg.removeAllRanges(); sg.addRange(rg0); return; } }
      }
      if (/^(TD|TH)$/.test(edit.root.tagName) && e.key === 'Tab') {
        e.preventDefault();
        var cell = edit.root, row = cell.parentElement, tbl = cell.closest('table'), next = null;
        if (e.key === 'Tab') {
          var cells = [].slice.call(tbl.querySelectorAll('td,th')), i = cells.indexOf(cell);
          next = cells[i + (e.shiftKey ? -1 : 1)];
        } else {
          var rows = [].slice.call(tbl.rows), ri = rows.indexOf(row), nr = rows[ri + 1];
          next = nr ? nr.cells[Math.min(cell.cellIndex, nr.cells.length - 1)] : null;
        }
        commitEdit();
        if (next && tagged(next)) { startEdit(next); selectAllIn(next); } else if (e.shiftKey || !TB.tabNew(cell)) select(cell);
        return;
      }
      if (textShortcut(e, mod, k)) { e.preventDefault(); e.stopPropagation(); histPush(); ui.draw(); return; }
      if (mod && k === 'k') { e.preventDefault(); e.stopPropagation(); return fmtText('link'); }
      if (e.key === 'Tab' && !e.isComposing) { // 列表里 Tab 往里缩一层，Shift+Tab 退出来；代码块里是两个空格
        var cn = caretEl(); e.preventDefault(); e.stopPropagation();
        var near = cn && cn.closest('li,td,th,pre'), tc = near && /^(TD|TH)$/.test(near.tagName) ? near : null; // 离光标最近的是格子，才按「到下一格」算
        if (tc && edit.root.contains(tc) && tc !== edit.root) { // 表格里 Tab 到下一格；最后一格再按就加一行
          var tbl = tc.closest('table'), all = [].slice.call(tbl.querySelectorAll('td,th')).filter(function (x) { return x.closest('table') === tbl; }), nx = all[all.indexOf(tc) + (e.shiftKey ? -1 : 1)];
          if (!nx && !e.shiftKey) { var tr = el(D, 'tr'); [].forEach.call(tc.parentNode.cells, function () { var d = el(D, 'td'); d.appendChild(D.createElement('br')); tr.appendChild(d); }); tc.parentNode.after(tr); nx = tr.cells[0]; }
          if (nx) selectAllIn(nx); return;
        }
        histFlush();
        if (cn && cn.closest('pre')) D.execCommand('insertText', false, '  ');
        else if (cn && cn.closest('li')) mdKey(e);
        else if (!e.shiftKey) D.execCommand('insertText', false, '\u2003\u2003');
        histPush(); return;
      }
      if (mod && (k === 'z' || k === 'y')) { e.preventDefault(); e.stopPropagation(); return histGo(k === 'y' || e.shiftKey ? 1 : -1); }
      if (e.key === 'Enter' || e.key === 'Backspace' || e.key === 'Delete') histFlush();
      if (mdKey(e)) { histPush(); e.stopPropagation(); return; }
      e.stopPropagation();
      return;
    }
    var ae = D.activeElement || {}, typing = ae.tagName === 'TEXTAREA' || ae.tagName === 'SELECT' || (ae.tagName === 'INPUT' && !/^(checkbox|radio|button|submit|reset|range|color|file)$/.test(ae.type)) || !!ae.isContentEditable; // 焦点在勾选框、滑块上不算在打字：Ctrl+Z 照样是撤销
    if (typing) return;
    if (mod && k === 'z') { e.preventDefault(); return e.shiftKey ? redo() : undo(); }
    if (mod && k === 'y') { e.preventDefault(); return redo(); }
    if (e.key === 'F5') { if (pages().length) { e.preventDefault(); return present(e.shiftKey ? curPage() : pages()[0]); } }
    if (mod && k === 'a') { // 这一页的东西全选
      var at = sel || hover || D.elementFromPoint(innerWidth / 2, innerHeight / 2), pg = pageOf(at) || (at && freeAt(at) && !/^(INPUT|TEXTAREA)$/.test((D.activeElement || {}).tagName || '') ? scopeOf(at) : null);
      if (pg) { e.preventDefault(); return selectMany(topObjects(pg)); }
    }
    if (pages().length && !D.documentElement.hasAttribute('data-oe-noshow')) { // 幻灯片：Ctrl+M 新建页，PageUp / PageDown 翻页
      if (mod && k === 'm') { var cp = curPage(); if (cp) { e.preventDefault(); return newPage(cp); } }
      if ((e.key === 'PageDown' || e.key === 'PageUp') && !(sel && sel.matches(PAGE_SEL))) { var pl0 = pages(), np0 = pl0[pl0.indexOf(curPage()) + (e.key === 'PageDown' ? 1 : -1)]; if (np0) { e.preventDefault(); np0.scrollIntoView({ block: 'center' }); select(np0); filmMark(); } return; }
    }
    if (!sel) return;
    if (mod && k === 'g') { e.preventDefault(); return e.shiftKey ? ungroup(sel) : group(); }
    if (multi.length > 1) {
      var list = picked();
      if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); run(list.map(function (x) { return { t: 'remove', id: idOf(x) }; }), '删除'); return select(null); }
      if (mod && k === 'd') { e.preventDefault(); return duplicateMany(list); }
      if (e.key === 'Escape') return select(null);
      if (/^Arrow/.test(e.key)) {
        e.preventDefault();
        var s2 = e.shiftKey ? 10 : 1, kk = scaleOf(sel) || 1;
        moveMany(list, { dx: (e.key === 'ArrowLeft' ? -s2 : e.key === 'ArrowRight' ? s2 : 0) * kk, dy: (e.key === 'ArrowUp' ? -s2 : e.key === 'ArrowDown' ? s2 : 0) * kk }, '微调');
        return selectMany(list);
      }
      return;
    }
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); return removeEl(sel); }
    if (mod && k === 'd') { e.preventDefault(); return duplicate(sel); }
    var hasTxt = !sel.matches(PAGE_SEL) && !!sel.textContent.trim();
    if (e.altKey && !mod && (e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !sel.matches(PAGE_SEL) && pageOf(sel)) { e.preventDefault(); var mr = modelOf(sel); if (!mr) return; var ang = ((Math.round((parseFloat(mr.style.rotate) || 0) / 15) * 15 + (e.key === 'ArrowRight' ? 15 : -15)) % 360 + 540) % 360 - 180; return run([{ t: 'attr', id: idOf(sel), name: 'style', val: styleWith(mr, { rotate: ang ? ang + 'deg' : null }) }], '旋转'), ui.draw(); }
    if (mod && e.shiftKey && k === 'c' && !sel.matches(PAGE_SEL)) { e.preventDefault(); var c0 = cs(sel); fmtClip = { 'font-size': c0.fontSize, 'font-weight': c0.fontWeight, 'font-style': c0.fontStyle, color: c0.color, 'text-align': c0.textAlign, 'text-decoration': c0.textDecorationLine === 'none' ? null : c0.textDecorationLine, background: /rgba\(0, 0, 0, 0\)|transparent/.test(c0.backgroundColor) && c0.backgroundImage === 'none' ? null : (c0.backgroundImage !== 'none' ? c0.backgroundImage : c0.backgroundColor), 'border-radius': c0.borderRadius === '0px' ? null : c0.borderRadius }; return toast('已复制这样东西的格式，选中别的按 Ctrl+Shift+V 套上去'); }
    if (mod && e.shiftKey && k === 'v' && fmtClip) { e.preventDefault(); var fo = []; picked().forEach(function (x) { var mm = modelOf(x); if (mm && !x.matches(PAGE_SEL) && !isSvgPart(x)) fo.push({ t: 'attr', id: idOf(x), name: 'style', val: styleWith(mm, fmtClip) }); }); if (fo.length) run(fo, '套格式'); return ui.draw(); }
    if (mod && e.shiftKey && (e.code === 'Period' || e.code === 'Comma') && hasTxt) { e.preventDefault(); return fmtSel(e.code === 'Period' ? 'size+' : 'size-'); }
    if (mod && !e.shiftKey && !e.altKey && hasTxt && /^[elrbiu]$/.test(k) && freeAt(sel)) { e.preventDefault(); return fmtSel({ e: 'center', l: 'left', r: 'right', b: 'bold', i: 'italic', u: 'underline' }[k]); }
    if (sel.matches(PAGE_SEL) && mod && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) { e.preventDefault(); if (e.shiftKey) toEdgePage(sel, e.key === 'ArrowDown'); else shiftEl(sel, e.key === 'ArrowDown' ? 1 : -1); return; }
    if (mod && (e.key === ']' || e.key === '}')) { e.preventDefault(); return shiftEl(sel, 1); }
    if (mod && (e.key === '[' || e.key === '{')) { e.preventDefault(); return shiftEl(sel, -1); }
    if (e.key === 'Escape') { var c = chainOf(sel), i = c.arr.indexOf(sel); return select(i > 0 ? c.arr[i - 1] : null); }
    if (!mod && !e.altKey && e.key.length === 1 && e.key !== ' ' && multi.length < 2 && freeAt(sel) && (isTextLeaf(sel) || /^(TD|TH)$/.test(sel.tagName)) && !sel.matches(PAGE_SEL)) { // 选中一个文字框直接打字：进去接着写（和 PPT 一样）
      var er = editRootFor(sel, true); startEdit(er); var rgE = D.createRange(); rgE.selectNodeContents(er); rgE.collapse(false); var sE = getSelection(); sE.removeAllRanges(); sE.addRange(rgE); return;
    }
    if (e.key === 'F2' && isTextLeaf(sel)) { e.preventDefault(); return startEdit(editRootFor(sel, freeAt(sel))); }
    if (e.key === 'Enter') { if (isTextLeaf(sel)) { e.preventDefault(); return startEdit(editRootFor(sel, freeAt(sel))); } }
    if (sel.matches(PAGE_SEL) && /^(ArrowUp|ArrowDown|ArrowLeft|ArrowRight|PageUp|PageDown|Home|End)$/.test(e.key)) { // 选中一页时：上下键翻到前一页、后一页
      var pl = pages(), pi = pl.indexOf(sel), ni = e.key === 'Home' ? 0 : e.key === 'End' ? pl.length - 1 : pi + (/Up|Left/.test(e.key) ? -1 : 1);
      if (pl[ni]) { e.preventDefault(); pl[ni].scrollIntoView({ block: 'center' }); select(pl[ni]); filmMark(); } return;
    }
    if (/^Arrow/.test(e.key) && !sel.matches(PAGE_SEL)) {
      e.preventDefault();
      var st = e.shiftKey ? 10 : 1, dx = e.key === 'ArrowLeft' ? -st : e.key === 'ArrowRight' ? st : 0, dy = e.key === 'ArrowUp' ? -st : e.key === 'ArrowDown' ? st : 0;
      var ops = applyMove(sel, moveInfo(sel), dx, dy, false); run(ops, '微调');
    }
  }, true);

  ['keyup', 'keypress'].forEach(function (k) { W.addEventListener(k, function (e) { if (edit || /^(INPUT|TEXTAREA)$/.test((e.target || {}).tagName || '')) e.stopPropagation(); }, true); });

  /* ---------- 连线：两头挂在方块上，方块挪了线跟着走 ---------- */
  function drawLinks() {
    [].slice.call(D.querySelectorAll('svg[data-from][data-to]')).forEach(function (s) {
      var a = D.getElementById(s.getAttribute('data-from')), b = D.getElementById(s.getAttribute('data-to'));
      var g = s.querySelector('g[data-oe-gen]');
      if (!g) { g = D.createElementNS(SVGNS, 'g'); g.setAttribute('data-oe-gen', ''); s.appendChild(g); }
      if (!a || !b) { g.innerHTML = ''; return; }
      var fr = rectOf(s), k = scaleOf(s); if (!fr.width) return;
      var ra = rectOf(a), rb = rectOf(b), key = [fr.left, fr.top, fr.width, ra.left, ra.top, ra.width, ra.height, rb.left, rb.top, rb.width, rb.height].map(Math.round).join(',');
      if (s.__oeKey === key && g.firstChild) return; s.__oeKey = key;
      s.setAttribute('viewBox', '0 0 ' + r2(fr.width / k) + ' ' + r2(fr.height / k));
      function box(x) { var r = rectOf(x); return { l: (r.left - fr.left) / k, t: (r.top - fr.top) / k, r: (r.right - fr.left) / k, b: (r.bottom - fr.top) / k, cx: (r.left + r.width / 2 - fr.left) / k, cy: (r.top + r.height / 2 - fr.top) / k }; }
      var A = box(a), B = box(b), dx = B.cx - A.cx, dy = B.cy - A.cy, p, q, horiz = Math.abs(dx) * 0.6 >= Math.abs(dy);
      if (horiz) { p = { x: dx > 0 ? A.r : A.l, y: A.cy }; q = { x: dx > 0 ? B.l : B.r, y: B.cy }; }
      else { p = { x: A.cx, y: dy > 0 ? A.b : A.t }; q = { x: B.cx, y: dy > 0 ? B.t : B.b }; }
      var shape = s.getAttribute('data-shape') || 'curve', d;
      if (shape === 'line') d = 'M' + r2(p.x) + ' ' + r2(p.y) + ' L' + r2(q.x) + ' ' + r2(q.y);
      else if (shape === 'elbow') d = horiz ? 'M' + r2(p.x) + ' ' + r2(p.y) + ' H' + r2((p.x + q.x) / 2) + ' V' + r2(q.y) + ' H' + r2(q.x) : 'M' + r2(p.x) + ' ' + r2(p.y) + ' V' + r2((p.y + q.y) / 2) + ' H' + r2(q.x) + ' V' + r2(q.y);
      else { var mx = (p.x + q.x) / 2, my = (p.y + q.y) / 2; d = horiz ? 'M' + r2(p.x) + ' ' + r2(p.y) + ' C' + r2(mx) + ' ' + r2(p.y) + ' ' + r2(mx) + ' ' + r2(q.y) + ' ' + r2(q.x) + ' ' + r2(q.y) : 'M' + r2(p.x) + ' ' + r2(p.y) + ' C' + r2(p.x) + ' ' + r2(my) + ' ' + r2(q.x) + ' ' + r2(my) + ' ' + r2(q.x) + ' ' + r2(q.y); }
      var ang = horiz ? (q.x > p.x ? 0 : Math.PI) : (q.y > p.y ? Math.PI / 2 : -Math.PI / 2), L = 9, head = '';
      if (s.getAttribute('data-arrow') !== 'none') {
        var x1 = q.x - L * Math.cos(ang - 0.45), y1 = q.y - L * Math.sin(ang - 0.45), x2 = q.x - L * Math.cos(ang + 0.45), y2 = q.y - L * Math.sin(ang + 0.45);
        head = '<path class="head" d="M' + r2(x1) + ' ' + r2(y1) + ' L' + r2(q.x) + ' ' + r2(q.y) + ' L' + r2(x2) + ' ' + r2(y2) + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>';
      }
      g.innerHTML = '<path class="line" d="' + d + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>' + head;
    });
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  // 里面单独放着一份数据（<script type="application/json">）的东西：可以直接改那份数据，网页自己的程序会重画
  function dataOf(e) { for (var x = e; x && x.nodeType === 1 && x !== D.body; x = x.parentElement) { var s = x.querySelector(':scope > script[type="application/json"]'); if (s && tagged(s)) return s; } return null; }
  function dataDialog(e) {
    var s = dataOf(e); if (!s) return toast('这里没有单独放数据');
    var txt = s.textContent.trim(); try { txt = JSON.stringify(JSON.parse(txt), null, 1); } catch (x) {}
    ui.dialog('改数据', '改完点「好」，图会按新的数重画', txt, function (v) {
      try { JSON.parse(v); } catch (x) { return toast('格式不对，没有改'); }
      run([{ t: 'text', id: idOf(s), val: '\n' + v + '\n' }], '改数据');
    });
  }

  /* ---------- 换主题：开头那组颜色、字体 ---------- */
  function themeVars() {
    var st = [].slice.call(M.querySelectorAll('style'));
    for (var i = 0; i < st.length; i++) {
      var m = /:root\s*\{([^}]*)\}/.exec(st[i].textContent); if (!m) continue;
      var vars = [], re = /(--[\w-]+)\s*:\s*([^;]+);?/g, x;
      while ((x = re.exec(m[1]))) vars.push({ name: x[1], val: x[2].trim() });
      if (vars.length) return { style: st[i], vars: vars };
    }
    return null;
  }
  function setThemeVar(name, val) {
    var t = themeVars(); if (!t) return;
    var txt = t.style.textContent.replace(/(:root\s*\{[^}]*)/, function (blk) {
      return blk.replace(new RegExp('(' + name.replace(/[-]/g, '\\-') + '\\s*:\\s*)([^;}]+)'), function (_, a) { return a + val; });
    });
    run([{ t: 'text', id: idOf(t.style), val: txt }], '换主题');
    setTimeout(function () { drawLinks(); tell('oe:change'); }, 30);
  }

  /* ---------- 放映 ---------- */
  var cur = 0, step = 0;
  // 一页里分几步出现：页面写 data-steps="3"（不写就按里面最大的 data-at 算），东西写 data-at="2" 表示第 2 步才出现
  function stepsOf(p) { var n = +p.getAttribute('data-steps') || 0; [].slice.call(p.querySelectorAll('[data-at]')).forEach(function (e) { n = Math.max(n, +e.getAttribute('data-at') || 0); }); return n; }
  function applyStep(p) {
    p.setAttribute('data-step', step);
    if (presenting) tell('oe:step', p, { step: step, page: cur });
    [].slice.call(p.querySelectorAll('[data-at]')).forEach(function (e) { e.classList.toggle('oe-wait', (+e.getAttribute('data-at') || 0) > step); });
    stopDemo(); clearTimeout(demoT);
    if (presenting) { pvDraw(); ui.nav(cur + 1, pages().length, demoList(p).length > 0); if (step >= stepsOf(p) && demoList(p).length) demoT = setTimeout(function () { playDemo(p); }, +p.getAttribute('data-demo-delay') || 1700); }
  }
  function nextBeat() { var ps = pages(), p = ps[cur]; if (p && step < stepsOf(p)) { step++; applyStep(p); } else if (cur < ps.length - 1) { cur++; step = 0; showPage(); } }
  function prevBeat() { var p = pages()[cur]; if (p && step > 0) { step--; applyStep(p); } else if (cur > 0) { cur--; step = stepsOf(pages()[cur]); showPage(true); } }
  function present(from) {
    var ps = pages(); if (!ps.length || presenting || D.documentElement.hasAttribute('data-oe-noshow')) return;
    commitEdit(); select(null); hover = null; gripFor = null; ui.grip(null); presenting = true; setCur('');
    cur = Math.max(0, ps.indexOf(from)); step = 0;
    D.documentElement.classList.add('oe-present');
    if (D.documentElement.requestFullscreen) D.documentElement.requestFullscreen().catch(function () {});
    tell('oe:present', D, { on: true }); filmSync();
    ui.mode(true); showPage();
  }
  function showPage(keepStep) {
    var ps = pages(), was = cur; cur = Math.max(0, Math.min(ps.length - 1, cur));
    if (cur !== was) step = keepStep ? stepsOf(ps[cur]) : 0;
    commitEdit(); select(null);
    ps.forEach(function (p, i) {
      p.classList.toggle('oe-cur', i === cur);
      if (i === cur) { var k = Math.min(innerWidth / p.offsetWidth, innerHeight / p.offsetHeight); p.style.setProperty('--oe-pk', k); applyStep(p); }
      else { p.removeAttribute('data-step'); }
    });
  }
  function stopPresent() {
    if (pv && !pv.closed) pv.close(); pv = null; pvT0 = 0; clearInterval(pvTick);
    stopDemo(); clearTimeout(demoT); playReset();
    presenting = false; D.documentElement.classList.remove('oe-present');
    pages().forEach(function (p) { p.classList.remove('oe-cur'); p.style.removeProperty('--oe-pk'); p.removeAttribute('data-step'); [].slice.call(p.querySelectorAll('.oe-wait')).forEach(function (e) { e.classList.remove('oe-wait'); }); });
    D.documentElement.classList.remove('oe-black', 'oe-white', 'oe-still'); tell('oe:present', D, { on: false }); setTimeout(filmSync, 0);
    ui.mode(false); if (D.fullscreenElement) D.exitFullscreen().catch(function () {});
    fitPages(); var p = pages()[cur]; if (p) p.scrollIntoView({ block: 'center' });
  }
  // 放映时：翻页只认键盘和角落的小箭头；鼠标留给「现场拖、现场改」
  /* ---------- 演讲者视图：另开一个窗口给讲的人看——现在这页、下一步、备注、计时；大屏上只有干净的画面 ---------- */
  var pv = null, pvT0 = 0, pvTick = 0;
  function pvOpen() {
    if (pv && !pv.closed) { pv.focus(); return pvDraw(); }
    pv = W.open('', 'oe-presenter', 'width=1180,height=720'); if (!pv) return toast('浏览器拦住了新窗口：请允许这个网页弹出窗口');
    var d = pv.document; d.open(); d.write('<!DOCTYPE html><html><head><meta charset="utf-8"><title>演讲者视图</title></head><body></body></html>'); d.close();
    [].forEach.call(D.querySelectorAll('style,link[rel=stylesheet]'), function (n) { d.head.appendChild(d.importNode(n, true)); });
    var st = d.createElement('style'); st.textContent = 'html,body{margin:0!important;padding:0!important;height:100%;overflow:hidden!important;background:#16181d!important;color:#e8eaed!important;visibility:visible!important;font:15px/1.5 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif!important}' +
      '#pv{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(0,1fr);grid-template-rows:auto minmax(0,1fr);gap:14px 18px;height:100%;box-sizing:border-box;padding:14px 18px}' +
      '#pv .bar{grid-column:1/3;display:flex;align-items:center;gap:14px;font-variant-numeric:tabular-nums}#pv .bar b{font-size:26px;font-weight:700;letter-spacing:1px}#pv .bar span{color:#9aa0a6}#pv .bar i{flex:1}' +
      '#pv .bar button{all:unset;cursor:pointer;padding:6px 16px;border-radius:8px;background:#2a2d34;color:#e8eaed;font-size:14px}#pv .bar button:hover{background:#3a3e47}' +
      '#pv .col{display:flex;flex-direction:column;gap:10px;min-height:0;min-width:0}#pv h6{margin:0;font-size:12px;color:#9aa0a6;font-weight:600;letter-spacing:1.5px}' +
      '#pv .shot{position:relative;overflow:hidden;border-radius:8px;background:#000;box-shadow:0 0 0 1px #33363d;flex:none}#pv .shot.end{display:grid;place-items:center;color:#9aa0a6;aspect-ratio:16/9}' +
      '#pv .notes{flex:1;min-height:0;overflow:auto;white-space:pre-wrap;font-size:21px;line-height:1.7;color:#f1f3f4;padding-right:6px}#pv .notes.none{color:#6b7078;font-size:15px}' +
      '.oe-wait{opacity:0!important}.oe-film,oe-ui{display:none!important}';
    d.head.appendChild(st);
    d.body.innerHTML = '<div id="pv"><div class="bar"><b id="pvt">00:00</b><span id="pvc"></span><span id="pvn"></span><i></i><button data-k="reset">计时归零</button><button data-k="prev">‹ 上一步</button><button data-k="next">下一步 ›</button></div>' +
      '<div class="col"><h6>现在大屏上</h6><div class="shot" id="pvcur"></div></div><div class="col"><h6 id="pvnl">下一步</h6><div class="shot" id="pvnext"></div><h6>备注</h6><div class="notes" id="pvnotes"></div></div></div>';
    d.addEventListener('keydown', function (e) { if (presenting) presentKey(e); else if (e.key === 'Escape') pv.close(); });
    d.addEventListener('click', function (e) { var b = e.target.closest ? e.target.closest('button') : null; if (!b) return; var k = b.getAttribute('data-k'); if (k === 'reset') { pvT0 = Date.now(); pvClock(); } else if (presenting) { if (k === 'next') nextBeat(); else prevBeat(); } });
    pv.addEventListener('resize', function () { pvDraw(); });
    if (!pvT0) pvT0 = Date.now(); clearInterval(pvTick); pvTick = setInterval(pvClock, 500); pvClock(); pvDraw();
  }
  function pvClock() { if (!pv || pv.closed) { clearInterval(pvTick); pv = null; return; } var d = pv.document, t = Math.floor((Date.now() - pvT0) / 1000), now = new Date(), z = function (n) { return (n < 10 ? '0' : '') + n; }, e1 = d.getElementById('pvt'), e2 = d.getElementById('pvc'); if (e1) e1.textContent = (t >= 3600 ? Math.floor(t / 3600) + ':' : '') + z(Math.floor(t / 60) % 60) + ':' + z(t % 60); if (e2) e2.textContent = '现在 ' + z(now.getHours()) + ':' + z(now.getMinutes()); }
  function shotClone(page, pfx) { // 缩略图用的复制品：去掉脚本和编辑记号；图形内部的编号保留（加前缀避免重名），渐变、发光才画得出来
    var c = page.cloneNode(true), map = {};
    [c].concat([].slice.call(c.querySelectorAll('*'))).forEach(function (x) {
      if (x.tagName === 'SCRIPT') return x.remove();
      var id = x.getAttribute('id'); STRIP.forEach(function (a) { x.removeAttribute(a); });
      if (id && pfx != null) { map[id] = pfx + id; x.setAttribute('id', pfx + id); } else if (id) x.setAttribute('id', id);
    });
    if (pfx != null) reRef(c, map);
    return c;
  }
  function pvShot(box, page, st) {
    var d = pv.document; box.innerHTML = ''; box.className = 'shot'; box.style.height = '';
    if (!page) { box.className = 'shot end'; box.textContent = '放完了'; return; }
    var w = page.offsetWidth || 1280, h = page.offsetHeight || 720, k = box.clientWidth / w, c = shotClone(page, null); // 演讲者窗口是另一个网页：编号原样留着，按编号写的样式也照样生效
    [].slice.call(c.querySelectorAll('[data-at]')).concat(c.hasAttribute('data-at') ? [c] : []).forEach(function (x) { x.classList.toggle('oe-wait', (+x.getAttribute('data-at') || 0) > st); });
    c.classList.remove('oe-cur'); c.setAttribute('data-step', st);
    c.style.cssText += ';transform:scale(' + k + ')!important;transform-origin:0 0!important;margin:0!important;position:absolute!important;left:0!important;top:0!important;translate:none!important;visibility:visible!important;animation:none!important;pointer-events:none!important';
    var bc = cs(D.body); box.style.color = bc.color; box.style.fontFamily = bc.fontFamily; box.style.fontSize = bc.fontSize; box.style.lineHeight = bc.lineHeight; box.style.counterReset = 'page ' + pages().indexOf(page); // 页面里靠继承来的字色、字体、自动页码，在这边补上
    box.style.height = Math.round(h * k) + 'px'; box.appendChild(d.importNode(c, true));
  }
  function pvDraw() {
    if (!pv || pv.closed) return; var d = pv.document, ps = pages(), p = presenting ? ps[cur] : curPage(), i = ps.indexOf(p), st = presenting ? step : 0; if (!p || !d.getElementById('pvcur')) return;
    var more = presenting && st < stepsOf(p);
    pvShot(d.getElementById('pvcur'), p, st); pvShot(d.getElementById('pvnext'), more ? p : ps[i + 1], more ? st + 1 : 0);
    d.getElementById('pvnl').textContent = more ? '下一步（还是这一页）' : ps[i + 1] ? '下一页' : '后面没有了';
    d.getElementById('pvn').textContent = '第 ' + (i + 1) + ' / ' + ps.length + ' 页' + (stepsOf(p) ? ' · 第 ' + st + ' / ' + stepsOf(p) + ' 步' : '');
    var nt = notesText(p), ne = d.getElementById('pvnotes'); ne.textContent = nt || '这一页没有写备注'; ne.className = 'notes' + (nt ? '' : ' none'); ne.scrollTop = 0;
  }
  var pnum = '';
  function presentKey(e) {
    if (e.key === 'F5') { e.preventDefault(); return; }
    var a = D.activeElement;
    if (a && a.isContentEditable) { if (e.key === 'Enter' || e.key === 'Escape') { e.preventDefault(); a.blur(); } e.stopPropagation(); return; }
    if (e.ctrlKey || e.metaKey) return;
    if (a && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName) && !/^(checkbox|radio|button)$/.test(a.type)) return;
    if (/^\d$/.test(e.key)) { pnum = (pnum + e.key).slice(-3); return; } // 打页码再回车：直接跳到那一页
    if (e.key === 'Enter' && pnum) { var to = Math.max(1, Math.min(pages().length, +pnum)) - 1; pnum = ''; cur = to; step = 0; showPage(); e.preventDefault(); return; }
    pnum = '';
    if (['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter', 'n', 'N'].indexOf(e.key) >= 0) { nextBeat(); e.preventDefault(); }
    else if (['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace', 'p', 'P'].indexOf(e.key) >= 0) { prevBeat(); e.preventDefault(); }
    else if (e.key === 'Home' || e.key === 'End') { cur = e.key === 'Home' ? 0 : pages().length - 1; step = 0; showPage(); e.preventDefault(); }
    else if (e.key === 'b' || e.key === 'B' || e.key === '.') { D.documentElement.classList.remove('oe-white'); D.documentElement.classList.toggle('oe-black'); }
    else if (e.key === 'w' || e.key === 'W' || e.key === ',') { D.documentElement.classList.remove('oe-black'); D.documentElement.classList.toggle('oe-white'); }
    else if (e.key === 'Escape') { if (/oe-(black|white)/.test(D.documentElement.className)) D.documentElement.classList.remove('oe-black', 'oe-white'); else if (demo) stopDemo(); else stopPresent(); e.preventDefault(); }
    else if (e.key === 's' || e.key === 'S') ui.pnote(true);
    else if (e.key === 'c' || e.key === 'C') pvOpen();
    else if (e.key === 'v' || e.key === 'V') { var off = D.documentElement.classList.toggle('oe-still'); toast(off ? '动效已关（再按 V 打开）' : '动效已打开'); }
    else if (e.key === 'r' || e.key === 'R') { var p = pages()[cur]; if (p) playDemo(p); }
  }

  /* ---------- 放映时能玩的东西（和「编辑」是两回事） ----------
     放映时没有选中框、不能改文件。只有两类东西能动：
     1. 网页自带的控件（勾选、展开、滑块……）照常用；
     2. 作者标了「可以玩」的：data-play="drag" 能拖着玩，data-play="edit" 能现场改字（表格里的数改了图跟着变）。
        写了 data-demo="drag…" / "type…" 的，也算标了。
     这些都是临时的：退出放映就恢复原样，不进文件。 */
  var play = null, playSaved = [];
  function playKind(t) {
    var e = t.closest && t.closest('[data-play],[data-demo]'); if (!e || !tagged(e)) return null;
    var v = (e.getAttribute('data-play') || '') + ' ' + (e.getAttribute('data-demo') || '');
    return /\bdrag\b/.test(v) ? { e: e, kind: 'drag' } : /\b(edit|type)\b/.test(v) ? { e: e, kind: 'edit' } : null;
  }
  function keep(e, kind) { // 记下原样，退出放映时放回去
    for (var i = 0; i < playSaved.length; i++) if (playSaved[i].e === e) return;
    playSaved.push({ e: e, style: e.getAttribute('style'), html: kind === 'edit' ? e.innerHTML : null });
  }
  function playDown(e) {
    stopDemo(); clearTimeout(demoT); // 人一上手，那只手就让开
    var t = e.target.nodeType === 1 ? e.target : e.target.parentNode;
    if (controlOf(t) || isLive(t)) return;
    var a = D.activeElement, k = playKind(t);
    if (a && a.isContentEditable && !(k && k.e === a)) a.blur();
    if (!k) return;
    keep(k.e, k.kind);
    if (k.kind === 'edit') { if (!k.e.isContentEditable) { k.e.setAttribute('contenteditable', 'plaintext-only'); if (!k.e.isContentEditable) k.e.setAttribute('contenteditable', 'true'); } return; }
    e.preventDefault();
    play = { e: k.e, x: e.clientX, y: e.clientY, id: e.pointerId, info: moveInfo(k.e), k: scaleOf(k.e) || 1 };
    k.e.classList.add('oe-hold');
  }
  function playMove(e) {
    if (!play || e.pointerId !== play.id) return;
    applyMove(play.e, play.info, (e.clientX - play.x) / play.k, (e.clientY - play.y) / play.k, true); drawLinks();
  }
  function playUp(e) { if (play && (!e || e.pointerId === play.id)) { play.e.classList.remove('oe-hold'); play = null; } }
  function playReset() {
    playUp();
    playSaved.forEach(function (s) {
      var e = s.e; e.removeAttribute('contenteditable'); e.classList.remove('oe-hold'); if (!e.getAttribute('class')) e.removeAttribute('class');
      if (s.style == null) e.removeAttribute('style'); else e.setAttribute('style', s.style);
      if (s.html != null && e.innerHTML !== s.html) e.innerHTML = s.html;
    });
    playSaved = [];
    // 控件回到文件里存的样子
    [].slice.call(D.querySelectorAll('input,details,select,textarea')).forEach(function (x) {
      var m = tagged(x) && modelOf(x); if (!m) return;
      if (x.tagName === 'DETAILS') x.open = m.hasAttribute('open');
      else if (x.type === 'checkbox' || x.type === 'radio') x.checked = m.hasAttribute('checked');
      else if (x.tagName === 'SELECT') [].slice.call(x.options).forEach(function (o) { var mo = tagged(o) && modelOf(o); if (mo) o.selected = mo.hasAttribute('selected'); });
      else if (x.tagName === 'TEXTAREA') x.value = m.textContent;
      else if (m.hasAttribute('value')) x.value = m.getAttribute('value');
    });
    drawLinks(); tell('oe:change');
  }
  D.addEventListener('input', function (e) { if (presenting && e.target.isContentEditable) afterLiveChange(e.target); }, true);
  W.addEventListener('pointercancel', function () { playUp(); }, true);
  D.addEventListener('fullscreenchange', function () { if (!D.fullscreenElement && presenting) stopPresent(); });
  W.addEventListener('resize', function () { if (presenting) { var p = pages()[cur]; if (p) p.style.setProperty('--oe-pk', Math.min(innerWidth / p.offsetWidth, innerHeight / p.offsetHeight)); } });

  /* ---------- 自动演示：一只手在真东西上操作一遍，做完放回原样 ----------
     东西上写 data-demo="drag 150 -90"（拖过去再拖回来）、"type 150"（把字改成 150 再改回来）、"click"（点一下）。
     放映到这一页的最后一步时自动播；只动眼前的页面，不动要保存的内容。 */
  var demo = null, demoT = 0;
  function demoList(p) { return [].slice.call(p.querySelectorAll('[data-demo]')).filter(function (e) { return tagged(e) && !e.classList.contains('oe-wait'); }); }
  function stopDemo() {
    var d = demo; if (!d) return;
    demo = null; d.dead = true; d.timers.forEach(clearTimeout);
    for (var i = d.undo.length - 1; i >= 0; i--) try { d.undo[i](); } catch (x) {}
    ui.hand(null);
    tell('oe:change'); drawLinks(); ui.draw(); ui.bar();
  }
  function playDemo(p) {
    stopDemo(); clearTimeout(demoT);
    var items = demoList(p); if (!items.length) return;
    commitEdit(); select(null);
    var d = demo = { undo: [], timers: [], dead: false, touched: [] }, hx = innerWidth * .82, hy = innerHeight * .86;
    function wait(ms) { return new Promise(function (res) { d.timers.push(setTimeout(res, ms)); }); }
    function ease(k) { return k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; }
    function tween(ms, fn) { return new Promise(function (res) { var t0 = performance.now(); (function f(now) { if (d.dead) return; var k = Math.min(1, Math.max(0, (now - t0) / ms)); fn(ease(k)); if (k < 1) requestAnimationFrame(f); else res(); })(t0); }); }
    function glide(x, y) { var x0 = hx, y0 = hy, ms = Math.max(420, Math.min(1000, Math.hypot(x - x0, y - y0) * 1.5)); return tween(ms, function (t) { hx = x0 + (x - x0) * t; hy = y0 + (y - y0) * t; ui.hand(hx, hy); }); }
    function mid(e) { var r = rectOf(e); return [r.left + r.width / 2, r.top + r.height / 2]; }
    function pick(e) { d.touched.push(e); e.classList.add('oe-typing'); d.undo.push(function () { e.classList.remove('oe-typing'); if (!e.getAttribute('class')) e.removeAttribute('class'); }); }
    var acts = {
      drag: async function (e, a) {
        var dx = +a[0] || 0, dy = +a[1] || 0, c = mid(e); await glide(c[0], c[1]);
        ui.hand(hx, hy, true); await wait(380);
        var info = moveInfo(e), old = e.getAttribute('style'), k = scaleOf(e) || 1;
        d.undo.push(function () { e.classList.remove('oe-hold'); if (old == null) e.removeAttribute('style'); else e.setAttribute('style', old); });
        e.classList.add('oe-hold'); // 被「拿起来」的样子，页面想怎么画都行
        function to(t) { applyMove(e, info, dx * t, dy * t, true); hx = c[0] + dx * t * k; hy = c[1] + dy * t * k; ui.hand(hx, hy, true); drawLinks(); ui.draw(); }
        await tween(1300, to); await wait(700);
        await tween(1100, function (t) { to(1 - t); });
        d.undo.pop()(); if (!e.getAttribute('class')) e.removeAttribute('class'); ui.hand(hx, hy); drawLinks(); await wait(300);
      },
      type: async function (e, a) {
        var c = mid(e), old = e.textContent, want = a.join(' ');
        if (e.children.length) return;
        await glide(c[0], c[1]); ui.hand(hx, hy, true); pick(e); await wait(160); ui.hand(hx, hy); await wait(260);
        d.undo.push(function () { e.textContent = old; });
        async function retype(v) {
          for (var s = e.textContent; s.length;) { s = s.slice(0, -1); e.textContent = s || '​'; ui.draw(); await wait(70); }
          for (var i = 1; i <= v.length; i++) { e.textContent = v.slice(0, i); ui.draw(); await wait(130); }
          afterLiveChange(e); ui.draw();
        }
        await retype(want); await wait(1900); await retype(old);
        d.undo.pop(); d.undo.pop()(); await wait(500);
      },
      click: async function (e) {
        var t = e.matches('details') ? (e.querySelector('summary') || e) : e, c = mid(t), box = e.matches('input') ? e : e.querySelector('input[type=checkbox],input[type=radio]'), det = e.closest('details');
        var was = box ? box.checked : null, open = det ? det.open : null;
        await glide(c[0], c[1]); ui.hand(hx, hy, true); await wait(150);
        d.undo.push(function () { if (box) box.checked = was; if (det) det.open = open; });
        (box || t).click(); ui.hand(hx, hy); await wait(650);
      }
    };
    (async function () {
      await wait(60);
      for (var i = 0; i < items.length; i++) {
        var a = (items[i].getAttribute('data-demo') || '').trim().split(/\s+/), fn = acts[a[0]];
        if (fn) await fn(items[i], a.slice(1));
        await wait(350);
      }
      await wait(900);
      if (d.dead) return;
      await glide(innerWidth * .82, innerHeight * .9);
      stopDemo();
    })();
  }

  // 经典幻灯片是固定大小的画布，按窗口宽度整体缩放
  /* ---------- 幻灯片：左边一列缩略图（点一下跳过去，拖着换顺序） ---------- */
  var film = null, filmPad = null, FILM_W = 176, filmT = 0, filmDrag = null;
  function isDeck() { return !!D.querySelector('.slide[data-oe]') && !D.querySelector(DOC_SEL) && !D.documentElement.hasAttribute('data-oe-noshow'); } // 整份都是幻灯片才算；文档里嵌的一两页不算
  function filmSync() {
    var want = isDeck() && innerWidth >= 900 && ST.film !== false && !presenting;
    if (want && !film) {
      film = el(D, 'div', { 'data-oe-gen': '', class: 'oe-film' }); D.body.appendChild(film);
      filmPad = D.body.style.paddingLeft; D.body.style.paddingLeft = (px(cs(D.body).paddingLeft) + FILM_W) + 'px';
      film.addEventListener('pointerdown', function (e) { var it = e.target.closest('.oe-th'); if (!it || e.button !== 0) return; filmDrag = { i: +it.dataset.i, y: e.clientY, moved: false }; });
      film.addEventListener('click', function (e) {
        if (e.target.closest('.oe-fadd')) { var ps = pages(), at = sel && sel.matches(PAGE_SEL) ? sel : ps[ps.length - 1]; if (at) newPage(at); return; }
        var it = e.target.closest('.oe-th'); if (!it || (filmDrag && filmDrag.done)) return; var p = pages()[+it.dataset.i]; if (p) { commitEdit(); p.scrollIntoView({ block: 'center' }); select(p); filmMark(); }
      });
      film.addEventListener('contextmenu', function (e) { var it = e.target.closest('.oe-th'); if (it) { e.preventDefault(); var p = pages()[+it.dataset.i]; if (p) { select(p); filmMark(); } } });
    }
    if (!want && film) { film.remove(); film = null; if (filmPad) D.body.style.paddingLeft = filmPad; else D.body.style.removeProperty('padding-left'); }
    fitPages(); if (film) filmDraw();
  }
  var STRIP = ['data-oe', 'id', 'name', 'for', 'contenteditable', 'data-chart', 'data-source', 'data-count', 'data-fly', 'data-from', 'data-to', 'data-sheet', 'data-viz', 'data-demo', 'data-play', 'data-step', 'autoplay'];
  function filmDraw() {
    if (!film) return; var ps = pages(), TW = FILM_W - 46, top = film.scrollTop;
    film.innerHTML = '';
    ps.forEach(function (p, i) {
      var w = p.offsetWidth || 1280, h = p.offsetHeight || 720, k = TW / w, c = shotClone(p, 'oe-t' + i + '-');
      [].slice.call(c.querySelectorAll('input,select,textarea,button')).forEach(function (x) { x.setAttribute('tabindex', '-1'); });
      c.classList.remove('oe-cur'); c.classList.add('oe-thc');
      c.style.cssText += ';transform:scale(' + k + ')!important;transform-origin:0 0!important;margin:0!important;position:absolute!important;left:0!important;top:0!important;pointer-events:none!important;animation:none!important;translate:none!important;visibility:visible!important';
      var it = el(D, 'div', { class: 'oe-th', 'data-i': i }), bx = el(D, 'div', { class: 'oe-thb' }); bx.style.width = TW + 'px'; bx.style.height = Math.round(h * k) + 'px';
      it.appendChild(el(D, 'span', { class: 'oe-thn' }, String(i + 1))); bx.appendChild(c); it.appendChild(bx); film.appendChild(it);
      [].slice.call(c.querySelectorAll('svg')).forEach(function (v) { try { v.pauseAnimations(); } catch (e) {} }); // 缩略图里的动画都停住
    });
    film.appendChild(el(D, 'button', { class: 'oe-fadd', title: '在选中的那页后面加一页' }, '＋ 新建页'));
    film.scrollTop = top; filmMark();
  }
  function curPage() { var ps = pages(); if (sel) { var sp = sel.matches(PAGE_SEL) ? sel : pageOf(sel); if (sp && ps.indexOf(sp) >= 0) return sp; } var best = null, bd = 1e9, m = innerHeight / 2; ps.forEach(function (p) { var r = rectOf(p), d = Math.abs((r.top + r.bottom) / 2 - m); if (d < bd) { bd = d; best = p; } }); return best; }
  function filmMark() { ui.notesSync(); if (!film) return; var i = pages().indexOf(curPage()); [].forEach.call(film.querySelectorAll('.oe-th'), function (it, j) { var on = j === i; if (on && !it.classList.contains('on')) { var r = it.getBoundingClientRect(); if (r.top < 8 || r.bottom > innerHeight - 8) it.scrollIntoView({ block: 'nearest' }); } it.classList.toggle('on', on); }); }
  function filmLater() { clearTimeout(filmT); filmT = setTimeout(function () { filmDraw(); docSync(); }, 260); }
  W.addEventListener('pointermove', function (e) {
    if (!filmDrag || !film) return; if (!filmDrag.moved && Math.abs(e.clientY - filmDrag.y) < 6) return; filmDrag.moved = true;
    var items = [].slice.call(film.querySelectorAll('.oe-th')), to = items.length; items.forEach(function (it, j) { it.classList.remove('dropb', 'dropa'); var r = it.getBoundingClientRect(); if (to === items.length && e.clientY < r.top + r.height / 2) to = j; });
    filmDrag.to = to; if (items[to]) items[to].classList.add('dropb'); else if (items.length) items[items.length - 1].classList.add('dropa');
  }, true);
  W.addEventListener('pointerup', function () {
    var d = filmDrag; if (!d) return; filmDrag = d.moved ? { done: true } : null; setTimeout(function () { filmDrag = null; }, 0);
    if (!d.moved || d.to == null || d.to === d.i || d.to === d.i + 1) { if (film) [].forEach.call(film.querySelectorAll('.dropb,.dropa'), function (x) { x.classList.remove('dropb', 'dropa'); }); return; }
    var ps = pages(), e = ps[d.i], m = modelOf(e), before = ps[d.to], last = modelOf(ps[ps.length - 1]); if (!m) return;
    run([{ t: 'remove', id: idOf(e) }, { t: 'insert', html: m.outerHTML, pid: idOf(e.parentNode), nid: before ? idOf(before) : nextTaggedId(last) }], '换页的顺序');
    var l = liveOf(idOf(m)); if (l) { l.scrollIntoView({ block: 'center' }); select(l); }
  }, true);
  W.addEventListener('scroll', function () { if (film) filmMark(); if (tocList.length) tocMark(); }, { passive: true, capture: true });

  /* ---------- 文档：目录和字数 ---------- */
  var tocList = [], tocCur = -1;
  function docRoot() { var d = D.querySelector(DOC_SEL); return d && tagged(d) && !pages().length ? d : null; }
  function docSync() {
    var d = docRoot(); if (!d) { tocList = []; return ui.toc(null); }
    tocList = [].slice.call(d.querySelectorAll('h1,h2,h3')).filter(function (h) { return tagged(h) && h.textContent.trim(); });
    var txt = ''; (function walk(n) { for (var c = n.firstChild; c; c = c.nextSibling) { if (c.nodeType === 3) txt += c.data; else if (c.nodeType === 1 && !c.hasAttribute('data-oe-gen') && !/^(SCRIPT|STYLE)$/.test(c.tagName)) walk(c); } })(d);
    ui.toc(tocList.map(function (h) { return { lv: +h.tagName[1], t: h.textContent.trim() }; }), txt.replace(/[\s​]/g, '').length, rectOf(d).left);
    tocCur = -1; tocMark();
  }
  function tocMark() { var i = -1; tocList.forEach(function (h, j) { if (D.contains(h) && rectOf(h).top < 140) i = j; }); if (i !== tocCur) { tocCur = i; ui.tocOn(i); } }
  function tocGo(i) { var h = tocList[i]; if (h && D.contains(h)) { commitEdit(); h.scrollIntoView({ block: 'start', behavior: 'smooth' }); } }

  function fitPages() {
    var ps = pages(); if (!ps.length) return;
    var w = ps[0].offsetWidth, k = Math.max(0.25, Math.min(1.6, (D.documentElement.clientWidth - 64 - (film ? FILM_W : 0)) / (w || 1)));
    D.documentElement.style.setProperty('--oe-k', r2(k));
  }

  /* ---------- 界面（放在独立的一层里，不会混进网页） ---------- */
  var ui = (function () {
    var host = el(D, 'oe-ui', { 'data-oe-gen': '' });
    host.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483646;all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483646';
    var root = host.attachShadow({ mode: 'open' });
    root.innerHTML = '<style>' +
      '[hidden]{display:none!important}' +
      ':host{font:13px/1.4 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;color:#1f2328}' +
      '.box{position:fixed;pointer-events:none;box-sizing:border-box}' +
      '.hov{outline:1px solid rgba(37,99,235,.55);outline-offset:0}' +
      '.snaps i{position:fixed;pointer-events:none}.snaps .sl{background:#ff6b6b}.snaps .sx{width:7px;height:7px;background:linear-gradient(45deg,transparent 44%,#ff6b6b 44%,#ff6b6b 56%,transparent 56%),linear-gradient(-45deg,transparent 44%,#ff6b6b 44%,#ff6b6b 56%,transparent 56%)}' +
      '.snaps .sg{box-sizing:border-box;border-left:1px solid #ff6b6b;border-right:1px solid #ff6b6b;background:linear-gradient(#ff6b6b,#ff6b6b) center/100% 1px no-repeat}.snaps .sg.v{border:0;border-top:1px solid #ff6b6b;border-bottom:1px solid #ff6b6b;background:linear-gradient(#ff6b6b,#ff6b6b) center/1px 100% no-repeat}' +
      '.sel{outline:1px solid #2563eb;outline-offset:0}.sel.blk{outline:0;background:rgba(35,131,226,.14);border-radius:4px}.sel.moving{outline-color:rgba(37,99,235,.5)}' +
      '.msel{outline:1px solid rgba(37,99,235,.7);outline-offset:0}.uni{outline:1px dashed #2563eb;outline-offset:3px}.marq{position:fixed;border:1px solid #2563eb;background:rgba(37,99,235,.1);pointer-events:none}' +
      '.sel.page{outline:2px solid #2563eb;outline-offset:2px}' +
      '.edit{outline:1px dashed rgba(37,99,235,.75);outline-offset:2px}.edit.doc{outline:0}' +
      '.rot{position:absolute;bottom:-30px;width:18px;height:18px;border-radius:50%;background:#fff;box-shadow:0 0 0 .5px rgba(0,0,0,.14),0 1px 4px rgba(0,0,0,.22);pointer-events:auto;cursor:grab;display:grid;place-items:center}.rot::before{content:"";width:8px;height:8px;border:1.5px solid #4b5563;border-left-color:transparent;border-radius:50%}.rot:hover::before{border-color:#2563eb;border-left-color:transparent}' +
      '.ang{position:fixed;background:#111827;color:#fff;font-size:12px;padding:2px 7px;border-radius:6px;pointer-events:none}' +
      '.find{position:fixed;right:14px;top:14px;display:flex;align-items:center;gap:6px;padding:8px 10px;background:#fff;border:1px solid #e5e7eb;border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.18);pointer-events:auto;flex-wrap:wrap;max-width:calc(100vw - 28px)}' +
      '.find input{font:inherit;font-size:13px;padding:5px 8px;border:1px solid #d1d5db;border-radius:7px;width:150px;outline:0}.find input:focus{border-color:#2563eb}.find button{all:unset;cursor:pointer;padding:4px 8px;border-radius:6px;font-size:12.5px;color:#374151}.find button:hover{background:#f3f4f6}.find span{font-size:12px;color:#6b7280;min-width:44px;text-align:center;font-variant-numeric:tabular-nums}' +
      '.notes{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);width:min(560px,calc(100vw - 420px));min-width:260px;background:#fff;border:1px solid #e5e7eb;border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.16);padding:8px 10px 10px;pointer-events:auto}.notes h5{margin:0 0 5px;font-size:11px;color:#9ca3af;font-weight:600;letter-spacing:1px}.notes textarea{width:100%;box-sizing:border-box;height:72px;resize:vertical;border:1px solid #e5e7eb;border-radius:8px;padding:6px 8px;font:13px/1.5 system-ui,sans-serif;outline:0}.notes textarea:focus{border-color:#2563eb}' +
      '.pnote{position:fixed;left:50%;bottom:54px;transform:translateX(-50%);max-width:min(760px,90vw);background:rgba(17,24,39,.9);color:#f3f4f6;padding:12px 16px;border-radius:12px;font-size:16px;line-height:1.6;white-space:pre-wrap;pointer-events:none}' +
      '.h{position:absolute;width:9px;height:9px;background:#fff;border:1px solid #2563eb;border-radius:50%;pointer-events:auto;box-sizing:border-box;box-shadow:0 1px 2px rgba(0,0,0,.18)}.h[data-d=n],.h[data-d=s]{width:14px;height:6px;border-radius:3px}.h[data-d=e],.h[data-d=w]{width:6px;height:14px;border-radius:3px}.h::after{content:"";position:absolute;inset:-6px}' +
      '.guide{position:fixed;background:#ec4899;pointer-events:none}' +
      '.h,.grip,.bar,.dock{touch-action:none}' +
      '@media (pointer:coarse){.h{width:20px;height:20px;margin:-5px 0 0 -5px;border-radius:50%}.bar button,.dock button{padding:8px 10px;font-size:14px}}' +
      '.drop{position:fixed;height:3px;background:#2563eb;border-radius:2px;pointer-events:none}' +
      '.grip{position:fixed;width:18px;height:22px;display:flex;align-items:center;justify-content:center;color:#9ca3af;font-size:14px;letter-spacing:-2px;cursor:grab;border-radius:4px;pointer-events:auto;user-select:none}' +
      '.grip:hover{background:#eef2ff;color:#2563eb}.grip:active{cursor:grabbing}' +
      '.bar{position:fixed;display:none;gap:2px;padding:3px;background:#111827;border-radius:8px;box-shadow:0 6px 20px rgba(0,0,0,.25);pointer-events:auto;white-space:nowrap}' +
      '.bar button,.dock button{all:unset;cursor:pointer;color:#e5e7eb;padding:4px 8px;border-radius:5px;font-size:12px}' +
      '.bar button:hover,.dock button:hover{background:rgba(255,255,255,.14);color:#fff}' +
      '.bar{background:#fff;border:1px solid #e3e5e8;box-shadow:0 4px 16px rgba(0,0,0,.12),0 1px 2px rgba(0,0,0,.06);padding:3px;border-radius:9px}.bar button{color:#30343b;padding:5px 8px;border-radius:6px;font-size:12.5px}.bar button:hover{background:#f0f2f5;color:#111}.bar i{background:#e3e5e8!important}.bar button[data-b=del]:hover,.bar button[data-b=mdel]:hover{background:#fdecec;color:#d92d20}' +
      '.dock{position:fixed;right:14px;bottom:14px;display:flex;align-items:center;gap:2px;padding:4px;background:rgba(17,24,39,.92);border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.25);pointer-events:auto;backdrop-filter:blur(6px)}' +
      '.st{color:#9ca3af;font-size:12px;padding:0 8px}.st.d{color:#fbbf24}' +
      '.panel{position:fixed;right:14px;bottom:60px;width:280px;max-height:60vh;overflow:auto;background:#fff;border:1px solid #e5e7eb;border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.18);padding:12px;pointer-events:auto;display:none}' +
      '.panel h4{margin:0 0 8px;font-size:13px}.panel.hist{width:440px;max-height:70vh}.hv{border-top:1px solid #f0f1f3;padding:7px 0;font-size:12px}.hv>div{display:flex;gap:8px;align-items:center}.hv b{font-weight:600;flex:1}.hv em{font-style:normal;color:#6b7280}.hv button{all:unset;cursor:pointer;color:#2563eb;font-size:12px}.hv pre{margin:6px 0 0;white-space:pre-wrap;word-break:break-all;font:12px/1.55 ui-monospace,Menlo,monospace;max-height:40vh;overflow:auto}.hv pre i{display:block;font-style:normal;padding:0 4px}.hv pre i.a{background:#e6f4ea}.hv pre i.d{background:#fdecea;color:#6b7280}.hv pre i.m{color:#9ca3af}.row{display:flex;align-items:center;gap:8px;margin:6px 0}.row label{flex:1;font-size:12px;color:#4b5563;overflow:hidden;text-overflow:ellipsis}' +
      '.row input[type=text]{width:120px;font:inherit;font-size:12px;padding:3px 6px;border:1px solid #d1d5db;border-radius:6px}' +
      '.row input[type=color]{width:34px;height:24px;border:none;padding:0;background:none;cursor:pointer}' +
      '.dock{max-width:calc(100vw - 16px);overflow-x:auto;scrollbar-width:none;white-space:nowrap}.dock::-webkit-scrollbar{display:none}.dock button,.dock .st,.dock .wc{flex:none;white-space:nowrap}' +
      '@media (max-width:520px){.dock{left:8px;right:8px;bottom:8px}.dock .st{display:none}.dock button{padding:8px 9px}.panel{right:8px;left:8px;width:auto}.panel.ins{left:auto}.find{left:8px;right:8px;top:8px}.find input{flex:1;min-width:90px;width:auto}.notes{left:8px;right:8px;transform:none;width:auto;bottom:62px}}' +
      '.bar{max-width:calc(100vw - 12px);overflow-x:auto;scrollbar-width:none}.bar::-webkit-scrollbar{display:none}.bar button{flex:none}' +
      '.bar i{width:1px;align-self:stretch;margin:4px 3px;background:rgba(255,255,255,.2)}.bar small{font-size:9px;opacity:.8}.bar s,.bar u{text-decoration-thickness:1px}' +
      '.cA{border-bottom:3px solid #ef4444;line-height:1;padding:0 1px;font-weight:700}.cH{background:#fde047;color:#111;padding:0 3px;border-radius:2px;font-weight:700}.cB{display:inline-block;width:13px;height:13px;border-radius:3px;background:linear-gradient(135deg,#3b82f6,#ec4899);vertical-align:-2px;box-shadow:0 0 0 1px rgba(255,255,255,.5)}' +
      '.al{display:inline-block;width:13px;height:10px;vertical-align:-1px;background:linear-gradient(currentColor,currentColor) 0 0/100% 2px no-repeat,linear-gradient(currentColor,currentColor) 0 4px/60% 2px no-repeat,linear-gradient(currentColor,currentColor) 0 8px/80% 2px no-repeat}.al.c{background-position:0 0,50% 4px,50% 8px}.al.r{background-position:0 0,100% 4px,100% 8px}' +
      '.toc{position:fixed;left:14px;top:14px;width:208px;max-height:72vh;overflow:auto;padding:10px 6px;background:rgba(255,255,255,.9);backdrop-filter:blur(10px);border:1px solid #e5e7eb;border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.08);pointer-events:auto}' +
      '.toc h5{margin:0 8px 6px;font-size:11px;color:#9ca3af;font-weight:600;letter-spacing:1px}.toc a{display:block;padding:4px 8px;border-radius:6px;font-size:13px;color:#4b5563;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;border-left:2px solid transparent}.toc a:hover{background:#f3f4f6}.toc a.on{color:#2563eb;border-left-color:#2563eb;background:#eff6ff}.toc a.l2{padding-left:20px}.toc a.l3{padding-left:32px;font-size:12px}' +
      '.wc{color:#9ca3af;font-size:12px;padding:0 6px 0 0}' +
      '.ctx{position:fixed;min-width:190px;padding:5px;background:#fff;border:1px solid #e5e7eb;border-radius:10px;box-shadow:0 14px 36px rgba(0,0,0,.2);pointer-events:auto}.ctx button{all:unset;display:flex;justify-content:space-between;gap:24px;box-sizing:border-box;width:100%;padding:6px 10px;border-radius:6px;cursor:pointer;font-size:13px;color:#1f2328}.ctx button:hover{background:#2563eb;color:#fff}.ctx button span{opacity:.5;font-size:12px}.ctx hr{border:0;border-top:1px solid #e5e7eb;margin:4px 2px}' +
      '.pal{position:fixed;display:grid;grid-template-columns:repeat(9,22px);gap:5px;padding:8px;background:#111827;border-radius:10px;box-shadow:0 10px 28px rgba(0,0,0,.35);pointer-events:auto}' +
      '.pal button,.pal label{all:unset;box-sizing:border-box;width:22px;height:22px;border-radius:5px;cursor:pointer;box-shadow:0 0 0 1px rgba(255,255,255,.25);display:grid;place-items:center;color:#e5e7eb;font-size:11px;position:relative;overflow:hidden}.pal button:hover,.pal label:hover{box-shadow:0 0 0 2px #fff}.pal label input{position:absolute;inset:0;opacity:0;cursor:pointer}' +
      '.panel.ins{width:auto;right:14px;padding:6px;display:none}.panel.ins button{all:unset;display:block;box-sizing:border-box;width:132px;padding:7px 12px;border-radius:7px;cursor:pointer;font-size:13px;color:#1f2328}.panel.ins button:hover{background:#eef2ff;color:#2563eb}' +
      '.toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#111827;color:#fff;padding:8px 14px;border-radius:8px;font-size:13px;pointer-events:none;opacity:0;transition:opacity .2s}' +
      '.toast.on{opacity:1}' +
      '.mask{position:fixed;inset:0;background:rgba(0,0,0,.3);display:flex;align-items:center;justify-content:center;pointer-events:auto}' +
      '.dlg{background:#fff;border-radius:12px;padding:16px;width:min(760px,92vw);box-shadow:0 20px 50px rgba(0,0,0,.3)}' +
      '.dlg h3{margin:0 0 4px;font-size:15px}.dlg p{margin:0 0 10px;color:#6b7280;font-size:12px}' +
      '.dlg textarea{width:100%;box-sizing:border-box;height:min(46vh,340px);white-space:pre;tab-size:2;font:13px ui-monospace,Menlo,monospace;border:1px solid #d1d5db;border-radius:8px;padding:8px}' +
      '.dlg .ok{display:flex;justify-content:flex-end;gap:8px;margin-top:10px}.dlg button{font:inherit;padding:6px 14px;border-radius:7px;border:1px solid #d1d5db;background:#fff;cursor:pointer}.dlg button.p{background:#2563eb;color:#fff;border-color:#2563eb}' +
      '.svgin{position:fixed;pointer-events:auto;font:inherit;font-size:14px;padding:2px 6px;border:2px solid #2563eb;border-radius:4px;outline:none;min-width:60px}' +
      '.help{font-size:12px;color:#374151;line-height:1.7}.help b{color:#111827}' +
      '.pnav{position:fixed;left:50%;bottom:12px;transform:translateX(-50%);display:flex;align-items:center;gap:2px;padding:4px;background:rgba(17,24,39,.9);border-radius:999px;pointer-events:auto;opacity:.22;transition:opacity .25s;backdrop-filter:blur(6px)}' +
      '.pnav:hover{opacity:1}.pnav button{all:unset;cursor:pointer;color:#e5e7eb;padding:5px 12px;border-radius:999px;font-size:14px}.pnav button:hover{background:rgba(255,255,255,.16)}.pnav span{color:#9ca3af;font-size:12px;padding:0 6px;font-variant-numeric:tabular-nums}' +
      '@media (pointer:coarse){.pnav{opacity:.55}.pnav button{padding:9px 16px;font-size:17px}}' +
      '.hand{position:fixed;left:0;top:0;width:30px;height:30px;margin:-3px 0 0 -5px;pointer-events:none;z-index:9;filter:drop-shadow(0 4px 8px rgba(0,0,0,.3));transition:opacity .3s}' +
      '.hand svg{display:block;width:100%;height:100%;transition:transform .15s;transform-origin:20% 10%}.hand.down svg{transform:scale(.82)}' +
      '.hand i{position:absolute;left:5px;top:3px;width:0;height:0;border-radius:50%;box-shadow:0 0 0 0 rgba(37,99,235,.55)}.hand.down i{animation:rip .5s ease-out}' +
      '@keyframes rip{from{box-shadow:0 0 0 0 rgba(37,99,235,.55)}to{box-shadow:0 0 0 26px rgba(37,99,235,0)}}' +
      '</style>' +
      '<div class="box uni" hidden></div><div class="box hov" hidden></div><div class="box edit" hidden></div><div class="box sel" hidden></div>' +
      '<div class="guide gx" hidden></div><div class="guide gy" hidden></div><div class="drop" hidden></div><div class="grip" hidden title="按住上下拖，换位置">⋮⋮</div>' +
      '<div class="marq" hidden></div><div class="bar"></div>' +
      '<div class="dock"><span class="st">已保存</span><button data-a="undo" title="撤销 Ctrl+Z">↶</button><button data-a="redo" title="重做 Ctrl+Shift+Z">↷</button>' +
      '<span class="wc" hidden></span><button data-a="notes" hidden title="这一页的备注">备注</button><button data-a="toc" hidden title="目录">目录</button><button data-a="film" hidden title="显示 / 收起左边的缩略图">缩略图</button><button data-a="ins" title="插入文本框、形状、图片、表格">＋ 插入</button><button data-a="hist" title="每次保存的时间、改了哪几行">历史</button><button data-a="theme">主题</button><button data-a="present" hidden>▶ 放映</button><button data-a="help">?</button><button data-a="save">保存</button></div>' +
      '<div class="panel theme"></div><div class="panel hist"></div><div class="panel helpp"><div class="help">' +
      '<b>点一下</b> 选中，按住就能拖；<b>再点一下</b> 选中里面那一层，字就开始改。<br>' +
      '<b>双击</b> 直接改字；改字时认 Markdown：行首「# 」到「###### 」标题、「- 」「1. 」列表、「&gt; 」引用、「[] 」待办，「---」回车是分割线，「```」回车是代码块；**粗体**、*斜体*、`代码`、~~删除线~~、[字](网址)；整段 Markdown 也能直接粘贴。<br>' +
      '右下角<b>「＋ 插入」</b>加文本框、形状、图片、表格；图片也能直接粘贴或拖进来。选中后工具条上能调字号、粗细、颜色、对齐。<b>Ctrl+C / V</b> 复制粘贴选中的东西（先点别的页再粘贴，就贴到那一页）。<br><b>拖角</b> 改大小（按住 Shift 不保持比例），拖动时自动对齐，按住 Alt 不对齐。<br>' +
      '<b>按住 Shift 点</b> 或在空白处<b>拉框</b>，一次选一批，一起拖、一起对齐；<b>Ctrl+A</b> 选这一页全部。<br><b>右键</b>有常用操作。选中文字框直接打字就接着写；按住 <b>Shift</b> 拖只走横竖，按住 <b>Ctrl</b> 拖是拖出一份。<b>Ctrl+M</b> 新建页，<b>PageUp / PageDown</b> 翻页。<br><b>Ctrl+G</b> 组合，<b>Ctrl+Shift+G</b> 取消组合；选中后上方的小圆点拖着转。<b>Ctrl+F</b> 查找和替换。<br><b>Delete</b> 删除，<b>Ctrl+D</b> 复制，<b>Ctrl+[ / ]</b> 往下 / 往上一层，方向键微调。<br>' +
      '<b>Ctrl+S</b> 保存，<b>F5</b> 放映。</div></div>' +
      '<div class="pnav" hidden><button data-n="prev" title="上一步 ←">‹</button><span></span><button data-n="next" title="下一步 → / 空格">›</button><button data-n="pv" title="另开一个窗口：这一页、下一步、备注、计时（C）">演讲者视图</button><button data-n="note" title="显示 / 收起这一页的备注 S">备注</button><button data-n="demo" title="再演示一遍 R" hidden>↻ 演示</button><button data-n="exit" title="退出放映 Esc">✕</button></div>' +
      '<div class="hand" hidden><i></i><svg viewBox="0 0 26 26"><path d="M4 2 L4 21 L9.5 16.5 L13 24 L16 22.6 L12.6 15.2 L19.5 14.8 Z" fill="#111827" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg></div>' +
      '<div class="ang" hidden></div><div class="find" hidden><input class="fq" placeholder="查找"><span></span><button data-f="prev" title="上一个 Shift+Enter">↑</button><button data-f="next" title="下一个 Enter">↓</button><input class="fr" placeholder="替换成"><button data-f="one">替换</button><button data-f="all">全部替换</button><button data-f="x" title="关闭 Esc">✕</button></div>' +
      '<div class="notes" hidden><h5></h5><textarea placeholder="这一页讲的时候要说的话（只有自己看得到，放映时按 S 显示）"></textarea></div><div class="pnote" hidden></div>' +
      '<div class="ctx" hidden></div><div class="toc" hidden></div><div class="pal" hidden></div><input type="file" class="imgfile" accept="image/*" multiple hidden>' +
      '<div class="panel ins"><button data-k="text">文本框</button><button data-k="title">小标题</button><button data-k="img">图片…</button><button data-k="table">表格</button><button data-k="rect" data-only="page flow">矩形</button><button data-k="circle" data-only="page flow">圆</button><button data-k="line" data-only="page flow">线</button><button data-k="hr" data-only="doc flow">分割线</button></div>' +
      '<div class="toast"></div>';
    var $ = function (s) { return root.querySelector(s); };
    var hov = $('.hov'), selB = $('.sel'), editB = $('.edit'), bar = $('.bar'), gx = $('.gx'), gy = $('.gy'), dropL = $('.drop'), snapB = el(D, 'div', { class: 'snaps' }); root.appendChild(snapB);
    var uniB = $('.uni'), handles = {}, gripB = $('.grip'), gripEl = null, mboxes = [], marqB = $('.marq');
    function marq(r) { if (!r) { marqB.hidden = true; return; } place(marqB, r); }
    var rotH = el(D, 'div', { class: 'rot', title: '拖着转（按住 Shift 每 15° 一档）' }); rotH.addEventListener('pointerdown', function (ev) { startRotate(ev); }); selB.appendChild(rotH);
    var angEl = $('.ang'); function angle(a) { if (a == null) { angEl.hidden = true; return; } angEl.hidden = false; angEl.textContent = a + '°'; var r = selB.getBoundingClientRect(); angEl.style.left = (r.left + r.width / 2 - 18) + 'px'; angEl.style.top = (r.top - 58) + 'px'; }
    gripB.addEventListener('pointerdown', function (ev) { if (gripEl) gripDown(ev, gripEl); });
    ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'].forEach(function (d) {
      var h = el(D, 'div', { class: 'h', 'data-d': d }); h.style.cursor = d + '-resize';
      h.addEventListener('pointerdown', function (ev) { startResize(d, ev); });
      selB.appendChild(h); handles[d] = h;
    });
    function place(b, r, pad) { b.hidden = false; b.style.left = r.left + 'px'; b.style.top = r.top + 'px'; b.style.width = r.width + 'px'; b.style.height = r.height + 'px'; }
    function draw() {
      // 文档里像 Word：打字时不框正在改的那段，鼠标经过字也不出框；只有图、表这类整块的东西才提示能选
      if (hover && hover !== sel && !drag && D.contains(hover) && !hover.closest('[data-oe-quiet]') && (freeAt(hover) || /^(IMG|VIDEO|CANVAS|IFRAME|FIGURE|TABLE|svg)$/.test(hover.tagName) || hover.hasAttribute('data-chart'))) place(hov, rectOf(hover)); else hov.hidden = true;
      if (edit && D.contains(edit.root)) { place(editB, rectOf(edit.root)); editB.classList.toggle('doc', wholeDoc(edit.root) || isBig(edit.root) || !freeAt(edit.root)); } else editB.hidden = true;
      if (sel && !D.contains(sel)) sel = null;
      var many = multi.length > 1 || (drag && drag.marq) ? multi.filter(function (x) { return D.contains(x); }) : [];
      while (mboxes.length < many.length) { var nb = el(D, 'div', { class: 'box msel' }); root.insertBefore(nb, selB); mboxes.push(nb); }
      mboxes.forEach(function (b, i) { if (many[i]) place(b, rectOf(many[i])); else b.hidden = true; });
      if (many.length > 1) place(uniB, unionRect(many)); else uniB.hidden = true;
      if (many.length) { selB.hidden = true; if (many.length > 1 && !(drag && drag.moved)) placeBar(unionRect(many)); }
      else if (sel) {
        var r = rectOf(sel); place(selB, r);
        var isPage = sel.matches(PAGE_SEL); selB.classList.toggle('page', isPage); selB.classList.toggle('blk', !isPage && !freeAt(sel)); selB.classList.toggle('moving', !!(drag && drag.moved));
        var kind = isPage ? 'none' : resizeKind(sel), w = r.width, hh = r.height; if (!isPage && !freeAt(sel) && !/^(IMG|VIDEO|svg|FIGURE|TABLE)$/.test(sel.tagName)) kind = 'none'; // 文档里的一段字：只有底色，不出拉大小的点
        var pos = { nw: [0, 0], n: [.5, 0], ne: [1, 0], e: [1, .5], se: [1, 1], s: [.5, 1], sw: [0, 1], w: [0, .5] };
        for (var d in handles) {
          var show = kind === 'free' || (kind === 'ratio' && d.length === 2) || (kind === 'width' && (d === 'e' || d === 'w'));
          handles[d].style.display = show && !(drag && drag.moved) ? '' : 'none';
          var hw = d === 'n' || d === 's' ? 14 : d.length === 1 ? 6 : 9, hh2 = d === 'e' || d === 'w' ? 14 : d.length === 1 ? 6 : 9; if (d.length === 1 && (d === 'n' || d === 's' ? w : hh) < 36) handles[d].style.display = 'none'; // 太小的东西只留四个角
          handles[d].style.left = (pos[d][0] * w - hw / 2 - .5) + 'px'; handles[d].style.top = (pos[d][1] * hh - hh2 / 2 - .5) + 'px';
        }
        rotH.style.display = !isPage && kind !== 'none' && !isSvgPart(sel) && cs(sel).display !== 'inline' && !(drag && drag.moved) && !!pageOf(sel) ? '' : 'none'; rotH.style.left = (w / 2 - 9) + 'px';
        placeBar(r);
      } else { selB.hidden = true; }
      if (!sel && !edit && !(TB && TB.rng())) bar.style.display = 'none';
      var g = drag && drag.moved && drag.guides;
      gx.hidden = gy.hidden = true; var gh = '';
      if (g) { var X = function (x, y) { return '<i class="sx" style="left:' + (x - 3) + 'px;top:' + (y - 3) + 'px"></i>'; };
        if (g.sx) gh += '<i class="sl" style="left:' + (g.sx.at - .5) + 'px;top:' + g.sx.a + 'px;width:1px;height:' + (g.sx.b - g.sx.a) + 'px"></i>' + X(g.sx.at, g.sx.a) + X(g.sx.at, g.sx.b);
        if (g.sy) gh += '<i class="sl" style="top:' + (g.sy.at - .5) + 'px;left:' + g.sy.a + 'px;height:1px;width:' + (g.sy.b - g.sy.a) + 'px"></i>' + X(g.sy.a, g.sy.at) + X(g.sy.b, g.sy.at);
        if (g.gapx) g.gapx.segs.forEach(function (sg) { gh += '<i class="sg" style="left:' + sg[0] + 'px;top:' + (g.gapx.at - 4) + 'px;width:' + (sg[1] - sg[0]) + 'px;height:9px"></i>'; });
        if (g.gapy) g.gapy.segs.forEach(function (sg) { gh += '<i class="sg v" style="top:' + sg[0] + 'px;left:' + (g.gapy.at - 4) + 'px;height:' + (sg[1] - sg[0]) + 'px;width:9px"></i>'; });
      }
      if (snapB.__h !== gh) { snapB.innerHTML = gh; snapB.__h = gh; }
      var q = gripEl && D.contains(gripEl) ? rectOf(gripEl) : null;
      if (q && q.width > 0 && q.height > 0 && q.bottom > 0 && q.top < innerHeight && !(drag && drag.moved)) { gripB.hidden = false; gripB.style.left = Math.max(2, q.left - (gripEl.tagName === 'LI' ? 50 : gripEl.tagName === 'TABLE' ? 46 : 24)) + 'px'; gripB.style.top = (q.top + Math.min(q.height, 28) / 2 - 11) + 'px'; } else gripB.hidden = true;
      if (drag && drag.drop && sel) { var pr = rectOf(sel.parentElement); dropL.hidden = false; dropL.style.left = pr.left + 'px'; dropL.style.width = pr.width + 'px'; dropL.style.top = (drag.drop.y - 1.5) + 'px'; } else dropL.hidden = true;
      if (TB) TB.draw(); if (SL) SL.draw();
    }
    D.addEventListener('mousemove', function (e) {
      if (!kbSel) return; if (kbSel !== sel || !D.contains(kbSel)) { kbSel = null; return; }
      var q = kbSel.getBoundingClientRect(); if (e.clientX >= q.left && e.clientX <= q.right && e.clientY >= q.top && e.clientY <= q.bottom) { kbSel = null; placeBar(); }
    }, true);
    function placeBar(r) {
      if (r) lastBarRect = r; else r = lastBarRect; if (!r) return;
      if (bar.style.display === 'none') return;
      bar.style.visibility = kbSel && kbSel === sel ? 'hidden' : '';
      var top = r.top - bar.offsetHeight - 12; if (top < 6) top = r.bottom + (sel && pageOf(sel) && multi.length < 2 ? 40 : 12);
      bar.style.left = Math.max(6, Math.min(innerWidth - bar.offsetWidth - 6, r.left)) + 'px'; bar.style.top = Math.min(innerHeight - 40, top) + 'px';
    }
    function btns(list) { pal.hidden = true; bar.innerHTML = list.map(function (b) { return b[0] === '|' ? '<i></i>' : '<button data-b="' + b[0] + '" title="' + (b[2] || '') + '">' + b[1] + '</button>'; }).join(''); bar.style.display = 'flex'; }
    function barFor() {
      if (TB && TB.rng()) { bar.style.display = 'none'; return; }
      var TXT = [['t:b', '<b>B</b>', '粗体 Ctrl+B'], ['t:i', '<i>I</i>', '斜体 Ctrl+I'], ['t:u', '<u>U</u>', '下划线 Ctrl+U'], ['t:s', '<s>S</s>', '删除线'], ['pal:tfg', '<span class="cA">A</span>', '字的颜色'], ['pal:thl', '<span class="cH">A</span>', '高亮'], ['t:link', '链接', '加链接 / 改链接'], ['t:clear', '清格式', '去掉这几个字的格式']];
      if (edit && /^(TD|TH)$/.test(edit.root.tagName)) { var s0 = getSelection(); if (!s0.rangeCount || s0.isCollapsed || !edit.root.contains(s0.anchorNode)) { bar.style.display = 'none'; return; } if (bar.style.display === 'none' || !bar.querySelector('[data-b="t:b"]')) btns(TXT); placeBar(s0.getRangeAt(0).getBoundingClientRect()); return; } // 格子里：选中了字才出文字工具条
      if (edit && !freeAt(edit.root)) { // 文档里（像 Notion）：选中了字才出工具条，光打字时不挡着；换段落样式打「/」
        var sd = getSelection(), on = sd.rangeCount && !sd.isCollapsed && edit.root.contains(sd.anchorNode) && String(sd).trim() && !(SL && SL.open());
        if (!on) { bar.style.display = 'none'; pal.hidden = true; return; }
        if (bar.style.display !== 'none' && bar.querySelector('[data-b="t:h1"]')) return placeBar(sd.getRangeAt(0).getBoundingClientRect());
      }
      if (edit) { var blocks = !!edit.root.querySelector('p,h1,h2,h3,h4,ul,ol,blockquote,div'); btns((blocks ? [['t:p', '正文', '变回普通的一段'], ['t:h1', 'H1', '大标题'], ['t:h2', 'H2', '标题'], ['t:h3', 'H3', '小标题'], ['|']] : []).concat(TXT, [['|'], ['t:ul', '• 列表'], ['t:ol', '1. 列表'], ['|'], ['done', '完成', 'Esc']])); placeBar(!freeAt(edit.root) ? getSelection().getRangeAt(0).getBoundingClientRect() : blocks ? caretRect() || rectOf(edit.root) : rectOf(edit.root)); return; }
      if (!sel) { bar.style.display = 'none'; return; }
      if (multi.length > 1) { btns([['al', '左对齐'], ['ac', '左右居中'], ['ar', '右对齐'], ['at', '顶对齐'], ['am', '上下居中'], ['ab', '底对齐'], ['dh', '横向等距'], ['dv', '纵向等距'], ['|'], ['grp', '组合', 'Ctrl+G'], ['pc:h', '⇔', '整体放到这一页左右正中'], ['pc:v', '⇕', '整体放到这一页上下正中'], ['|'], ['mdup', '复制', 'Ctrl+D'], ['mdel', '删除', 'Delete']]); return placeBar(unionRect(picked())); }
      if (sel.matches(PAGE_SEL)) btns([['dup', '复制此页'], ['new', '新建页'], ['up', '上移', ''], ['down', '下移'], ['src', '&lt;/&gt;', '改这一页的网页源码'], ['del', '删除此页']].concat(D.documentElement.hasAttribute('data-oe-noshow') ? [] : [['show', '▶ 从这页放映']]));
      else {
        var b = [];
        if (isTextLeaf(sel) || (sel.tagName === 'text' && sel.namespaceURI === SVGNS)) b.push(['edit', '改字', 'Enter / 双击']);
        var hasText = !!sel.textContent.trim() && !/^(IMG|svg|VIDEO|CANVAS|HR)$/.test(sel.tagName);
        if (hasText) b.push(['f:size-', 'A<small>－</small>', '字小一点'], ['f:size+', 'A<small>＋</small>', '字大一点'], ['f:bold', '<b>B</b>', '加粗'], ['pal:fg', '<span class="cA">A</span>', '字的颜色']);
        if (!/^(IMG|VIDEO|CANVAS)$/.test(sel.tagName)) b.push(['pal:bg', '<span class="cB"></span>', isSvgPart(sel) ? '填充色' : '底色']);
        if (hasText && !isSvgPart(sel)) b.push(['f:left', '<span class="al l"></span>', '靠左'], ['f:center', '<span class="al c"></span>', '居中'], ['f:right', '<span class="al r"></span>', '靠右']);
        if (pageOf(sel) && !isSvgPart(sel)) b.push(['pc:h', '⇔', '放到这一页左右正中'], ['pc:v', '⇕', '放到这一页上下正中']);
        b.push(['|']);
        if (dataOf(sel)) b.push(['chart', '改数据']);
        if (sel.hasAttribute('data-group')) b.push(['ungrp', '取消组合', 'Ctrl+Shift+G']);
        b.push(['dup', '复制', 'Ctrl+D'], ['del', '删除', 'Delete'], ['more', '⋯', '更多：层次、组合、改源码…（右键也行）']);
        btns(b);
      }
      placeBar(rectOf(sel));
    }
    bar.addEventListener('pointerdown', function (e) { e.preventDefault(); });
    bar.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return; var a = b.dataset.b, s = sel;
      if (a.indexOf('pal:') === 0) return showPal(a.slice(4), b);
      pal.hidden = true;
      if (a.indexOf('t:') === 0) { fmtText(a.slice(2)); return placeBar(lastBarRect); }
      if (a.indexOf('tb:') === 0) return tableOp(a.slice(3));
      if (a.indexOf('f:') === 0) return fmtSel(a.slice(2));
      if (a.indexOf('pc:') === 0) return centerOnPage(a.slice(3));
      if (a === 'done') { var r = blockOfEdit(); commitEdit(); return select(r && D.contains(r) ? r : null); }
      if (!s) return;
      if (/^a[lcrtmb]$/.test(a)) return alignMany(a[1]);
      if (a === 'mdup') return duplicateMany(picked());
      if (a === 'mdel') { run(picked().map(function (x) { return { t: 'remove', id: idOf(x) }; }), '删除'); return select(null); }
      if (a === 'edit') return s.namespaceURI === SVGNS ? editSvgText(s) : startEdit(editRootFor(s, freeAt(s)));
      if (a === 'chart') return dataDialog(s);
      if (a === 'dh' || a === 'dv') return distribute(a[1]);
      if (a === 'more') { var mr = b.getBoundingClientRect(); return ui.ctx(mr.left, mr.bottom + 6, ctxItems()); }
      if (a === 'grp') return group();
      if (a === 'ungrp') return ungroup(s);
      if (a === 'src') return editSource(s);
      if (a === 'dup') return duplicate(s);
      if (a === 'del') return removeEl(s);
      if (a === 'front' || a === 'down') return shiftEl(s, 1);
      if (a === 'back' || a === 'up') return shiftEl(s, -1);
      if (a === 'new') return newPage(s);
      if (a === 'show') return present(s);
      if (a === 'parent') { var c = chainOf(s), i = c.arr.indexOf(s); return select(i > 0 ? c.arr[i - 1] : (c.page && c.page !== s ? c.page : null)); }
    });
    // 调色的小格子
    var pal = $('.pal'), palKind = '', lastBarRect = null;
    // 底色、高亮用浅色（压在字下面还看得清），字的颜色用压得住白底的深色；形状填充两种都给
    var SW_LIGHT = ['#f2f3f5', '#fde2e2', '#feead2', '#fff5c2', '#dff3dc', '#d7f0ef', '#e1eaff', '#ece2fe', '#fbe3ef'];
    var SW_MID = ['#dee0e3', '#fbbfbc', '#fbd4a8', '#fbe490', '#b7e3b1', '#a9ddd9', '#bacefd', '#d2c0fc', '#f5bcd6'];
    var SW_INK = ['#1f2329', '#646a73', '#d83931', '#de7802', '#b38600', '#2e8540', '#0f7b7b', '#245bdb', '#6425d0'];
    function showPal(kind, btn) {
      if (!pal.hidden && palKind === kind) { pal.hidden = true; return; }
      palKind = kind; var acc = cs(D.documentElement).getPropertyValue('--accent').trim();
      var rows = kind === 'tbg' || kind === 'thl' ? [SW_LIGHT, SW_MID] : kind === 'bg' ? [SW_LIGHT, SW_MID, SW_INK] : [SW_INK];
      var sw = function (c) { return '<button style="background:' + c + '" data-c="' + c + '" title="' + c + '"></button>'; };
      pal.innerHTML = rows.map(function (r) { return r.map(sw).join(''); }).join('') + (isColor(acc) ? sw(acc) : '') + '<button class="no" data-c="" title="去掉">✕</button><label title="别的颜色">＋<input type="color"></label>';
      pal.hidden = false; var r = btn.getBoundingClientRect(); pal.style.left = Math.max(6, Math.min(innerWidth - pal.offsetWidth - 6, r.left)) + 'px'; pal.style.top = (r.bottom + 6 + pal.offsetHeight > innerHeight ? r.top - pal.offsetHeight - 6 : r.bottom + 6) + 'px';
    }
    function usePal(c) { if (palKind === 'tbg') return TB.fill(c); if (palKind === 'tfg') fmtText('fg', c); else if (palKind === 'thl') fmtText('hl', c); else fmtSel(palKind, c || null); }
    pal.addEventListener('pointerdown', function (e) { if (e.target.tagName !== 'INPUT') e.preventDefault(); });
    pal.addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b) return; usePal(b.dataset.c); pal.hidden = true; });
    var palRange = null;
    pal.addEventListener('pointerdown', function (e) { if (e.target.tagName === 'INPUT') { var s = getSelection(); palRange = edit && s.rangeCount ? s.getRangeAt(0).cloneRange() : null; } }, true);
    pal.addEventListener('change', function (e) { if (e.target.type !== 'color') return; if (palRange && edit) { edit.root.focus({ preventScroll: true }); var s = getSelection(); s.removeAllRanges(); s.addRange(palRange); } usePal(e.target.value); pal.hidden = true; });
    function caretRect() { var s = getSelection(); if (!s.rangeCount || !edit || !edit.root.contains(s.anchorNode)) return null; var n = s.anchorNode.nodeType === 1 ? s.anchorNode : s.anchorNode.parentNode; while (n && n.parentNode !== edit.root && n !== edit.root) n = n.parentNode; return n && n !== edit.root ? rectOf(n) : null; }
    D.addEventListener('selectionchange', function () { if (edit && (/^(TD|TH)$/.test(edit.root.tagName) || !freeAt(edit.root))) return barFor(); if (edit && bar.style.display !== 'none' && edit.root.querySelector('p,h1,h2,h3,h4,ul,ol,blockquote,div')) { var r = caretRect(); if (r) placeBar(r); } });
    // 插入
    var insP = $('.ins'), fileIn = $('.imgfile');
    insP.addEventListener('pointerdown', function (e) { e.preventDefault(); });
    insP.addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b) return; insP.style.display = 'none'; if (b.dataset.k === 'img') return fileIn.click(); insertThing(b.dataset.k); });
    fileIn.addEventListener('change', function () { [].forEach.call(fileIn.files, addImage); fileIn.value = ''; });
    var stEl = $('.st'), dock = $('.dock'), theme = $('.theme'), helpP = $('.helpp'), histP = $('.hist');
    // 「历史」：只有从网页办公室打开（地址里有 /f/）才有后台可问；每一份旧版是某次保存前留的，所以「这次改了什么」= 这一份和它下一份的差别
    var HB = location.pathname.split('/f/'), histOK = HB.length > 1, histPath = histOK ? decodeURIComponent(HB.slice(1).join('/f/')) : '';
    if (!histOK) dock.querySelector('[data-a="hist"]').hidden = true;
    function histApi(u) { return fetch(HB[0] + '/' + u + (u.indexOf('?') < 0 ? '?' : '&') + 'path=' + encodeURIComponent(histPath)).then(function (r) { return r.json(); }); }
    function histText(ln) { var t = el(D, 'textarea'); t.innerHTML = ln.slice(1).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim(); return t.value; }
    function histShow() {
      histP.innerHTML = '<h4>历史（每次保存）</h4><div class="help">读取中…</div>';
      histApi('api/history?stat=1').then(function (r) {
        var vs = r.versions || [];
        if (!vs.length) { histP.innerHTML = '<h4>历史（每次保存）</h4><div class="help">还没有存过，没有旧的版本。</div>'; return; }
        histP.innerHTML = '<h4>历史（每次保存，新的在上面）</h4>' + vs.map(function (x) {
          var d = new Date(x.when * 1000), t = (d.getMonth() + 1) + '-' + d.getDate() + ' ' + ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
          return '<div class="hv" data-v="' + x.v + '"><div><b>' + t + ' 保存</b><em>' + (x.add == null ? '' : (x.add || x.del ? '+' + x.add + ' −' + x.del + ' 行' : '内容没变')) + '</em><button data-h="diff">改了什么</button><button data-h="see">看存之前的样子</button></div></div>';
        }).join('');
      }).catch(function () { histP.innerHTML = '<h4>历史</h4><div class="help">读不到历史，后台可能没开。</div>'; });
    }
    histP.addEventListener('click', function (e) {
      var b = e.target.closest('button[data-h]'); if (!b) return; var row = b.closest('.hv'), v = row.dataset.v;
      if (b.dataset.h === 'see') return W.open(HB[0] + '/h/' + histPath.split('/').map(encodeURIComponent).join('/') + '?v=' + v + '&oe=off', '_blank');
      var pre = row.querySelector('pre'); if (pre) { pre.remove(); return; }
      pre = el(D, 'pre'); pre.textContent = '读取中…'; row.appendChild(pre);
      histApi('api/diff?v=' + v).then(function (r) {
        var out = [], fmt = 0;
        (r.lines || []).forEach(function (ln) { var c = ln[0]; if (c !== '+' && c !== '-') return; var t = histText(ln); if (!t) { fmt++; return; } out.push('<i class="' + (c === '+' ? 'a' : 'd') + '">' + (c === '+' ? '+ ' : '− ') + t.replace(/[&<]/g, function (m) { return m === '&' ? '&amp;' : '&lt;'; }) + '</i>'); });
        if (fmt) out.push('<i class="m">另有 ' + fmt + ' 行只改了格式、没有字</i>');
        pre.innerHTML = out.join('') || '<i class="m">没有改字</i>';
      }).catch(function () { pre.textContent = '读不到'; });
    });
    dock.addEventListener('pointerdown', function (e) { e.preventDefault(); }); // 点工具条不抢走页面的焦点
    dock.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return; var a = b.dataset.a;
      if (a === 'undo') undo(); if (a === 'redo') redo(); if (a === 'save') save();
      if (a === 'present') present(sel && (pageOf(sel) || sel));
      if (a === 'toc') { tocShow = tocEl.hidden; docSync(); }
      if (a === 'notes') { notesOn = !notesOn; notesSync(); }
      if (a === 'film') { ST.film = !film; filmSync(); }
      if (a === 'ins') { var on = insP.style.display !== 'block'; insP.style.display = on ? 'block' : 'none'; theme.style.display = helpP.style.display = 'none'; if (on) { var h = insertHost(); [].forEach.call(insP.querySelectorAll('[data-only]'), function (x) { x.hidden = x.dataset.only.indexOf(h.kind) < 0; }); } }
      if (a === 'hist') { var hon = histP.style.display !== 'block'; histP.style.display = hon ? 'block' : 'none'; helpP.style.display = theme.style.display = insP.style.display = 'none'; if (hon) histShow(); }
      if (a !== 'hist') histP.style.display = 'none';
      if (a === 'help') { helpP.style.display = helpP.style.display === 'block' ? 'none' : 'block'; theme.style.display = insP.style.display = 'none'; }
      if (a === 'theme') { helpP.style.display = insP.style.display = 'none'; if (theme.style.display === 'block') theme.style.display = 'none'; else { fillTheme(); theme.style.display = 'block'; } }
    });
    var findEl = $('.find'), fq = $('.fq'), frp = $('.fr'), fcount = findEl.querySelector('span');
    function findShow() { fcount.textContent = FIND.hits.length ? (FIND.i + 1) + ' / ' + FIND.hits.length : (FIND.q ? '没找到' : ''); }
    function find(rep2) { commitEdit(); findEl.hidden = false; var s0 = String(getSelection()); if (s0 && s0.length < 60 && !/\n/.test(s0)) fq.value = s0; fq.focus(); fq.select(); findRun(fq.value); findShow(); if (rep2 && fq.value) { frp.focus(); frp.select(); } }
    function findHide() { findEl.hidden = true; findClose(); }
    fq.addEventListener('input', function () { findRun(fq.value); if (FIND.hits.length) findGo(0); findShow(); });
    findEl.addEventListener('keydown', function (e) { e.stopPropagation(); if (e.isComposing || e.keyCode === 229) return; if (e.key === 'Escape') { e.preventDefault(); findHide(); } else if (e.key === 'Enter') { e.preventDefault(); if (e.target === frp) { findReplace(frp.value, false); } else findGo(e.shiftKey ? -1 : 1); findShow(); } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f') { e.preventDefault(); fq.select(); } });
    ['keyup', 'keypress', 'copy', 'cut', 'paste'].forEach(function (k) { findEl.addEventListener(k, function (e) { e.stopPropagation(); }); });
    findEl.addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b) return; var f = b.dataset.f; if (f === 'x') return findHide(); if (f === 'prev') findGo(-1); if (f === 'next') findGo(1); if (f === 'one') findReplace(frp.value, false); if (f === 'all') { var n = findReplace(frp.value, true); toastFn('替换了 ' + n + ' 处'); } findShow(); });
    D.addEventListener('oe:change', function () { if (!findEl.hidden && FIND.q) { setTimeout(function () { findRun(FIND.q, true); findShow(); }, 0); } });
    // 备注
    var notesEl = $('.notes'), notesTa = notesEl.querySelector('textarea'), notesPg = null, notesOn = false, pnoteEl = $('.pnote'), pnoteOn = false;
    function notesSave() { if (notesPg && D.contains(notesPg)) setNotes(notesPg, notesTa.value); }
    function notesSync() { var pg = notesOn && !presenting ? curPage() : null; if (pg !== notesPg) { if (notesPg && D.activeElement === host && root.activeElement === notesTa) notesSave(); notesPg = pg; } notesEl.hidden = !pg; if (!pg) return; notesEl.querySelector('h5').textContent = '第 ' + (pages().indexOf(pg) + 1) + ' 页的备注'; if (root.activeElement !== notesTa) notesTa.value = notesText(pg); }
    notesTa.addEventListener('blur', notesSave); notesTa.addEventListener('keydown', function (e) { e.stopPropagation(); if (e.key === 'Escape') notesTa.blur(); });
    ['keyup', 'keypress', 'copy', 'cut', 'paste'].forEach(function (k) { notesTa.addEventListener(k, function (e) { e.stopPropagation(); }); });
    function pnote(toggle) { if (toggle) pnoteOn = !pnoteOn; var pg = presenting && pnoteOn ? pages()[cur] : null, t = pg ? notesText(pg) : ''; pnoteEl.hidden = !pg; if (pg) pnoteEl.textContent = t || '（这一页没有备注）'; }
    var tocEl = $('.toc'), tocShow = null;
    function toc(list, words, docLeft) {
      var wc = $('.wc'), tb = $('[data-a=toc]');
      if (!list) { tocEl.hidden = true; wc.hidden = true; tb.hidden = true; return; }
      wc.hidden = false; wc.textContent = words + ' 字'; tb.hidden = list.length < 2;
      var pr = D.elementFromPoint(40, 110), mine = pr && (pr === host || host.contains(pr)), room = docLeft >= 236 && (!pr || mine || pr === D.body || pr === D.documentElement); // 左边已经有网页自己的东西（比如它自带的目录）就不挤进去
      var on = list.length >= 2 && (tocShow == null ? room : tocShow);
      tocEl.hidden = !on; if (!on) return;
      var top = Math.min.apply(null, list.map(function (x) { return x.lv; }));
      var h = '<h5>目录</h5>' + list.map(function (x, i) { return '<a data-i="' + i + '" class="l' + (x.lv - top + 1) + '" title="' + esc(x.t) + '">' + esc(x.t) + '</a>'; }).join('');
      if (tocEl.__h !== h) { tocEl.innerHTML = h; tocEl.__h = h; }
    }
    function tocOn(i) { [].forEach.call(tocEl.querySelectorAll('a'), function (a, j) { a.classList.toggle('on', j === i); }); }
    tocEl.addEventListener('pointerdown', function (e) { e.preventDefault(); });
    tocEl.addEventListener('click', function (e) { var a = e.target.closest('a'); if (a) tocGo(+a.dataset.i); });
    var ctxEl = $('.ctx'), ctxList = [];
    function ctx(x, y, items) { ctxList = items; ctxEl.innerHTML = items.map(function (it, i) { return it[0] === '-' ? '<hr>' : '<button data-i="' + i + '">' + esc(it[0]) + '<span>' + esc(it[1] || '') + '</span></button>'; }).join(''); ctxEl.hidden = false; ctxEl.style.left = Math.max(4, Math.min(x, innerWidth - ctxEl.offsetWidth - 6)) + 'px'; ctxEl.style.top = Math.max(4, Math.min(y, innerHeight - ctxEl.offsetHeight - 6)) + 'px'; }
    ctxEl.addEventListener('pointerdown', function (e) { e.preventDefault(); e.stopPropagation(); });
    ctxEl.addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b) return; ctxEl.hidden = true; ctxList[+b.dataset.i][2](); });
    W.addEventListener('pointerdown', function (e) { if (!ctxEl.hidden && !(e.composedPath && e.composedPath().indexOf(ctxEl) >= 0)) ctxEl.hidden = true; }, true);
    W.addEventListener('keydown', function (e) { if (e.key === 'Escape') ctxEl.hidden = true; }, true); W.addEventListener('scroll', function () { ctxEl.hidden = true; }, true);
    function ask(title, text, labels) { // 问一句，返回点了第几个
      return new Promise(function (done) {
        var m = el(D, 'div', { class: 'mask' }, '<div class="dlg" style="width:min(440px,92vw)"><h3>' + esc(title) + '</h3><p style="font-size:13px;line-height:1.6">' + esc(text) + '</p><div class="ok">' + labels.map(function (l, i) { return '<button data-i="' + i + '"' + (i === labels.length - 1 ? ' class="p"' : '') + '>' + esc(l) + '</button>'; }).join('') + '</div></div>');
        root.appendChild(m); m.addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b && e.target !== m) return; m.remove(); done(b ? +b.dataset.i : null); });
      });
    }
    function isColor(v) { return /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(v); }
    function fillTheme() {
      var t = themeVars();
      if (!t) { theme.innerHTML = '<h4>主题</h4><div class="help">这个网页没把颜色、字体写在开头（:root），没法统一换。</div>'; return; }
      theme.innerHTML = '<h4>主题：改这里，全篇跟着变</h4>' + t.vars.map(function (v) {
        return '<div class="row"><label title="' + v.name + '">' + v.name.replace(/^--/, '') + '</label>' +
          (isColor(v.val) ? '<input type="color" data-v="' + v.name + '" value="' + (v.val.length === 4 ? '#' + v.val[1] + v.val[1] + v.val[2] + v.val[2] + v.val[3] + v.val[3] : v.val) + '">' : '') +
          '<input type="text" data-v="' + v.name + '" value="' + esc(v.val) + '"></div>';
      }).join('');
    }
    theme.addEventListener('change', function (e) { var i = e.target; if (i.dataset.v) { setThemeVar(i.dataset.v, i.value); fillTheme(); } });
    theme.addEventListener('keydown', function (e) { e.stopPropagation(); });
    function status() { stEl.textContent = dirty ? '未保存' : '已保存'; stEl.classList.toggle('d', dirty); $('[data-a=present]').hidden = !pages().length || D.documentElement.hasAttribute('data-oe-noshow'); $('[data-a=film]').hidden = !isDeck() || innerWidth < 900; $('[data-a=notes]').hidden = !isDeck(); notesSync(); }
    var tt; function toastFn(m) { var t = $('.toast'); t.textContent = m; t.classList.add('on'); clearTimeout(tt); tt = setTimeout(function () { t.classList.remove('on'); }, 2200); }
    function input(r, v) { var i = el(D, 'input', { class: 'svgin', value: v }); i.style.left = r.left + 'px'; i.style.top = (r.top - 4) + 'px'; i.style.width = Math.max(80, r.width + 30) + 'px'; root.appendChild(i); i.focus(); i.select(); return i; }
    function dialog(title, tip, val, ok) {
      var m = el(D, 'div', { class: 'mask' }, '<div class="dlg"><h3>' + title + '</h3><p>' + tip + '</p><textarea></textarea><div class="ok"><button>取消</button><button class="p">好</button></div></div>');
      root.appendChild(m); var ta = m.querySelector('textarea'); ta.value = val; ta.focus();
      ta.addEventListener('keydown', function (e) { e.stopPropagation(); });
      m.addEventListener('click', function (e) { if (e.target.tagName !== 'BUTTON') return; if (e.target.classList.contains('p')) ok(ta.value); m.remove(); });
    }
    var pnav = $('.pnav'), handEl = $('.hand');
    pnav.addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b) return; var n = b.dataset.n; if (n === 'prev') prevBeat(); if (n === 'next') nextBeat(); if (n === 'exit') stopPresent(); if (n === 'note') pnote(true); if (n === 'pv') pvOpen(); if (n === 'demo') { var p = pages()[cur]; if (p) playDemo(p); } });
    function mode(on) { pnav.hidden = !on; dock.style.display = on ? 'none' : ''; theme.style.display = helpP.style.display = 'none'; if (on) { findHide(); insP.style.display = 'none'; } else pnoteOn = false; notesSync(); pnote(); }
    function nav(i, n, hasDemo) { pnote(); pnav.querySelector('span').textContent = i + ' / ' + n; pnav.querySelector('[data-n=demo]').hidden = !hasDemo; }
    function hand(x, y, down) { if (x == null) { handEl.hidden = true; return; } handEl.hidden = false; handEl.style.transform = 'translate(' + x + 'px,' + y + 'px)'; handEl.classList.toggle('down', !!down); }
    var api = { ctx: ctx, ask: ask, angle: angle, find: find, pnote: pnote, notesSync: notesSync, toc: toc, tocOn: tocOn, pal: showPal, pickImg: function () { fileIn.click(); }, marq: marq, mode: mode, nav: nav, hand: hand, host: host, draw: draw, grip: function (g) { gripEl = g; api.gripEl = g; }, gripEl: null, bar: barFor, status: status, toast: toastFn, input: input, dialog: dialog };
    return api;
  })();
  function toast(m) { ui.toast(m); }
  /* ---------- 表格：行列把手、框选格子、加减行列、合并、拖列宽、整块复制粘贴（照飞书 / Notion 的做法） ---------- */
  var TB = (function () {
    var act = null, hv = null, rng = null, press = null, busy = null, sig = '', hold = false;
    // 把手的样子和交互照 Milkdown 的表格块（MIT 授权，Copyright (c) 2020-present Mirone）：只在鼠标所在的那一行那一列出一个小药丸，靠近边线才出加号
    var sroot = ui.host.shadowRoot, box = el(D, 'div', { class: 'tb' }), css = el(D, 'style');
    css.textContent = '.tb i{position:fixed;box-sizing:border-box;font-style:normal;pointer-events:auto;user-select:none}.tb svg{display:block;width:100%;height:100%}' +
      '.tb .hd{background:#fff;color:#9aa1ad;border-radius:100px;box-shadow:0 1px 3px rgba(15,23,42,.2),0 0 0 1px rgba(15,23,42,.06);cursor:grab;transition:background .15s,color .15s}.tb .hd svg{fill:currentColor}' +
      '.tb .hd:hover{background:#eef0f3;color:#4b5563}.tb .hd.on{background:#2563eb;color:#fff}.tb .hc{width:28px;height:16px;padding:0 6px}.tb .hr{width:16px;height:28px;padding:6px 0}.tb .hr svg{transform:rotate(90deg)}' +
      '.tb .pd{background:#fff;color:#2563eb;border-radius:100px;box-shadow:0 1px 3px rgba(15,23,42,.2),0 0 0 1px rgba(15,23,42,.06);cursor:pointer;z-index:2;animation:tbin .12s .1s both}.tb .pd:hover{background:#2563eb;color:#fff}.tb .pc{width:28px;height:16px;padding:0 6px}.tb .pr{width:16px;height:28px;padding:6px 0}' +
      '.tb .ln{pointer-events:none;background:#2563eb;animation:tbin .12s .1s both}.tb .ln.now{animation:none}.tb .cw{width:9px;cursor:col-resize}@keyframes tbin{from{opacity:0}to{opacity:1}}' +
      '.tb .rg{pointer-events:none;background:rgba(37,99,235,.1);box-shadow:inset 0 0 0 1px #2563eb}' +
      '.tb .grp{display:flex;gap:2px;padding:4px;background:#fff;border-radius:9px;box-shadow:0 4px 14px rgba(15,23,42,.14),0 0 0 1px rgba(15,23,42,.07);transform:translateX(-50%);z-index:4}' +
      '.tb .grp u{display:block;width:28px;height:28px;padding:5px;box-sizing:border-box;border-radius:6px;cursor:pointer;color:#4b5563;text-decoration:none}.tb .grp u:hover{background:#eef0f3;color:#111}.tb .grp u.red:hover{background:#fdecec;color:#d92d20}.tb .grp s{width:1px;margin:5px 3px;background:#e3e5e8}' +
      '.tb .grp svg{fill:none;stroke:currentColor;stroke-width:1.4;stroke-linecap:round;stroke-linejoin:round;pointer-events:none}.tb .hd svg,.tb .pd svg{pointer-events:none}' +
      '.pal{background:#fff;box-shadow:0 4px 16px rgba(15,23,42,.16),0 0 0 1px rgba(15,23,42,.08)}.pal button,.pal label{box-shadow:0 0 0 1px rgba(15,23,42,.14);color:#4b5563}.pal button:hover,.pal label:hover{box-shadow:0 0 0 2px #2563eb}';
    sroot.appendChild(css); sroot.insertBefore(box, sroot.querySelector('.box'));
    var IC = { grip: '<svg viewBox="0 0 16 16"><circle cx="4" cy="6" r="1.2"/><circle cx="8" cy="6" r="1.2"/><circle cx="12" cy="6" r="1.2"/><circle cx="4" cy="10" r="1.2"/><circle cx="8" cy="10" r="1.2"/><circle cx="12" cy="10" r="1.2"/></svg>',
      plus: '<svg viewBox="0 0 16 16"><path d="M8 4v8M4 8h8" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
      al: '<svg viewBox="0 0 18 18"><path d="M3 5h12M3 9h7M3 13h10"/></svg>', ac: '<svg viewBox="0 0 18 18"><path d="M3 5h12M5.5 9h7M4 13h10"/></svg>', ar: '<svg viewBox="0 0 18 18"><path d="M3 5h12M8 9h7M5 13h10"/></svg>',
      del: '<svg viewBox="0 0 18 18"><path d="M4 5.5h10M7.5 5.5V4h3v1.5M5.5 5.5l.6 8.5h5.8l.6-8.5M7.8 8v4M10.2 8v4"/></svg>',
      mg: '<svg viewBox="0 0 18 18"><path d="M3 4.5h12v9H3zM5 9h3M6.8 7.6L8.2 9l-1.4 1.4M13 9h-3M11.2 7.6L9.8 9l1.4 1.4"/></svg>', sp: '<svg viewBox="0 0 18 18"><path d="M3 4.5h12v9H3zM9 4.5v9"/></svg>',
      bg: '<svg viewBox="0 0 18 18"><rect x="3.5" y="3.5" width="11" height="11" rx="2.5"/><rect x="6.5" y="6.5" width="5" height="5" rx="1" fill="currentColor" stroke="none"/></svg>' };

    function ok(t) { return !!t && t.tagName === 'TABLE' && D.contains(t) && tagged(t) && !isLive(t) && !t.closest('[data-sheet]') && !!modelOf(t); }
    function cellOf(n) { var c = n && n.closest ? n.closest('td,th') : null, t = c && c.closest('table'); return c && ok(t) && tagged(c) ? c : null; }
    function span(x, n) { return Math.max(1, +x.getAttribute(n) || 1); }
    function grid(t) { // 把表格摊成一张「第几行第几列是哪个格子」的表，合并的格子占好几格
      var rows = [].filter.call(t.querySelectorAll('tr'), function (r) { return r.closest('table') === t; }), g = [], C = 0;
      rows.forEach(function (tr, r) {
        g[r] = g[r] || []; var c = 0;
        [].forEach.call(tr.children, function (x) {
          if (!/^(TD|TH)$/.test(x.tagName)) return; while (g[r][c]) c++;
          var w = span(x, 'colspan'), h = Math.min(span(x, 'rowspan'), rows.length - r);
          for (var i = 0; i < h; i++) { g[r + i] = g[r + i] || []; for (var j = 0; j < w; j++) g[r + i][c + j] = x; }
          c += w;
        });
      });
      g.forEach(function (row) { C = Math.max(C, row.length); });
      return { rows: rows, g: g, R: rows.length, C: C };
    }
    function pos(G, x) { for (var r = 0; r < G.R; r++) for (var c = 0; c < G.C; c++) if (G.g[r][c] === x) return [r, c]; return null; }
    function starts(G, r, c) { var x = G.g[r][c]; return !!x && x.parentNode === G.rows[r] && (c === 0 || G.g[r][c - 1] !== x); }
    function nextIn(G, r, c) { for (; c < G.C; c++) if (starts(G, r, c)) return idOf(G.g[r][c]); return null; } // 这一行里从第 c 列往后，第一个真正写在这一行的格子
    function rect(G, a, b) { // 两个角撑成整齐的一块；碰到合并的格子就撑大到把它包进去
      var q = { r0: Math.min(a[0], b[0]), r1: Math.max(a[0], b[0]), c0: Math.min(a[1], b[1]), c1: Math.max(a[1], b[1]) }, ch = true;
      q.r1 = Math.min(q.r1, G.R - 1); q.c1 = Math.min(q.c1, G.C - 1); q.r0 = Math.max(0, Math.min(q.r0, q.r1)); q.c0 = Math.max(0, Math.min(q.c0, q.c1));
      while (ch) { ch = false;
        for (var r = q.r0; r <= q.r1; r++) for (var c = q.c0; c <= q.c1; c++) {
          var x = G.g[r][c]; if (!x) continue; var p = pos(G, x), r2 = Math.min(G.R - 1, p[0] + span(x, 'rowspan') - 1), c2 = Math.min(G.C - 1, p[1] + span(x, 'colspan') - 1);
          if (p[0] < q.r0) { q.r0 = p[0]; ch = true; } if (p[1] < q.c0) { q.c0 = p[1]; ch = true; } if (r2 > q.r1) { q.r1 = r2; ch = true; } if (c2 > q.c1) { q.c1 = c2; ch = true; }
        } }
      return q;
    }
    function cells(G, q) { var out = []; for (var r = q.r0; r <= q.r1; r++) for (var c = q.c0; c <= q.c1; c++) { var x = G.g[r][c]; if (x && out.indexOf(x) < 0) out.push(x); } return out; }
    function edges(t, G) { // 每一列、每一行的边在屏幕上的位置
      var tr = rectOf(t), xs = [], ys = [], r, c;
      for (c = 0; c < G.C; c++) { xs[c] = null; for (r = 0; r < G.R; r++) if (G.g[r][c] && (c === 0 || G.g[r][c - 1] !== G.g[r][c])) { xs[c] = rectOf(G.g[r][c]).left; break; } }
      xs[G.C] = tr.right; for (c = G.C - 1; c >= 0; c--) if (xs[c] == null) xs[c] = xs[c + 1];
      for (r = 0; r < G.R; r++) { ys[r] = null; for (c = 0; c < G.C; c++) if (G.g[r][c] && (r === 0 || G.g[r - 1][c] !== G.g[r][c])) { ys[r] = rectOf(G.g[r][c]).top; break; } }
      ys[G.R] = tr.bottom; for (r = G.R - 1; r >= 0; r--) if (ys[r] == null) ys[r] = ys[r + 1];
      return { xs: xs, ys: ys, l: xs[0], t: ys[0], r: tr.right, b: tr.bottom };
    }
    function html(src, pick) { var n = parseIn(M, src); freshIds(n); return (pick ? n.querySelector(pick) : n).outerHTML; }
    function newCell(tag) { return html('<table><tbody><tr><' + tag + '></' + tag + '></tr></tbody></table>', tag); }
    function colgroup(mt) { return [].filter.call(mt.children, function (x) { return x.tagName === 'COLGROUP'; })[0] || null; }
    function batch(label, fn) { // 几步合成一步：撤销时一次撤回
      commitEdit(); var n0 = undoStack.length; fn();
      if (undoStack.length > n0 + 1) { var parts = undoStack.splice(n0), re = [], un = []; parts.forEach(function (p) { re = re.concat(p.redo); }); parts.reverse().forEach(function (p) { un = un.concat(p.undo); }); undoStack.push({ redo: re, undo: un, label: label }); }
      sig = '';
    }

    /* 改结构：都在文件副本上算，再一起执行 */
    function insRow(t, k) {
      var mt = modelOf(t), G = grid(mt), ops = [], done = [], inner = '', ref = G.rows[Math.min(k, G.R - 1)], head = k < G.R && ref.parentNode.tagName === 'THEAD';
      for (var c = 0; c < G.C; c++) { var up = k > 0 ? G.g[k - 1][c] : null, dn = k < G.R ? G.g[k][c] : null;
        if (up && up === dn) { if (done.indexOf(up) < 0) { done.push(up); ops.push({ t: 'attr', id: idOf(up), name: 'rowspan', val: String(span(up, 'rowspan') + 1) }); } }
        else inner += head ? '<th></th>' : '<td></td>'; }
      var tr = html('<table><tbody><tr>' + inner + '</tr></tbody></table>', 'tr'), par = ref.parentNode, nid = k < G.R ? idOf(ref) : nextTaggedId(ref);
      if (k >= G.R && par.tagName === 'THEAD') { var body = [].filter.call(mt.children, function (x) { return x.tagName === 'TBODY'; })[0]; if (body) { par = body; nid = null; } }
      ops.push({ t: 'insert', html: tr, pid: idOf(par), nid: nid }); run(ops, '加一行');
    }
    function insCol(t, k) {
      var mt = modelOf(t), G = grid(mt), ops = [], done = [], cg = colgroup(mt);
      for (var r = 0; r < G.R; r++) { var lf = k > 0 ? G.g[r][k - 1] : null, rt = k < G.C ? G.g[r][k] : null;
        if (lf && lf === rt) { if (done.indexOf(lf) < 0) { done.push(lf); ops.push({ t: 'attr', id: idOf(lf), name: 'colspan', val: String(span(lf, 'colspan') + 1) }); } continue; }
        var tag = G.rows[r].parentNode.tagName === 'THEAD' || ((!lf || lf.tagName === 'TH') && (!rt || rt.tagName === 'TH')) ? 'th' : 'td';
        ops.push({ t: 'insert', html: newCell(tag), pid: idOf(G.rows[r]), nid: nextIn(G, r, k) }); }
      if (cg) ops.push({ t: 'remove', id: idOf(cg) });
      run(ops, '加一列');
    }
    function delRow(t, r) {
      var mt = modelOf(t), G = grid(mt); if (G.R < 2) return false; var row = G.rows[r], ops = [{ t: 'remove', id: idOf(row) }], done = [];
      for (var c = 0; c < G.C; c++) { var x = G.g[r][c]; if (!x || done.indexOf(x) >= 0) continue; done.push(x); var rs = span(x, 'rowspan'); if (rs < 2) continue;
        if (x.parentNode === row) { var nx = G.rows[r + 1]; if (!nx) continue; var cl = x.cloneNode(true); if (rs > 2) cl.setAttribute('rowspan', rs - 1); else cl.removeAttribute('rowspan');
          ops.push({ t: 'insert', html: cl.outerHTML, pid: idOf(nx), nid: nextIn(G, r + 1, c + span(x, 'colspan')) }); }
        else ops.push({ t: 'attr', id: idOf(x), name: 'rowspan', val: rs > 2 ? String(rs - 1) : null }); }
      run(ops, '删掉一行'); return true;
    }
    function delCol(t, c) {
      var mt = modelOf(t), G = grid(mt); if (G.C < 2) return false; var ops = [], done = [], cg = colgroup(mt);
      for (var r = 0; r < G.R; r++) { var x = G.g[r][c]; if (!x || done.indexOf(x) >= 0) continue; done.push(x); var w = span(x, 'colspan');
        ops.push(w > 1 ? { t: 'attr', id: idOf(x), name: 'colspan', val: w > 2 ? String(w - 1) : null } : { t: 'remove', id: idOf(x) }); }
      if (cg) ops.push({ t: 'remove', id: idOf(cg) });
      run(ops, '删掉一列'); return true;
    }
    function merge(t, q) {
      var G = grid(modelOf(t)), tl = G.g[q.r0][q.c0], rest = cells(G, q).filter(function (x) { return x !== tl; }); if (!rest.length) return;
      var parts = [tl].concat(rest).map(function (x) { return x.innerHTML; }).filter(function (s) { return s.replace(/<br\s*\/?>|&nbsp;|\s/g, ''); }), ops = rest.map(function (x) { return { t: 'remove', id: idOf(x) }; });
      var w = q.c1 - q.c0 + 1, h = q.r1 - q.r0 + 1;
      ops.push({ t: 'attr', id: idOf(tl), name: 'colspan', val: w > 1 ? String(w) : null }, { t: 'attr', id: idOf(tl), name: 'rowspan', val: h > 1 ? String(h) : null });
      if (parts.join('<br>') !== tl.innerHTML) ops.push({ t: 'inner', id: idOf(tl), val: parts.join('<br>') });
      run(ops, '合并格子');
    }
    function split(t, q) {
      var G = grid(modelOf(t)), ops = [];
      cells(G, q).forEach(function (x) { var w = span(x, 'colspan'), h = span(x, 'rowspan'); if (w < 2 && h < 2) return; var p = pos(G, x), tag = x.tagName.toLowerCase();
        ops.push({ t: 'attr', id: idOf(x), name: 'colspan', val: null }, { t: 'attr', id: idOf(x), name: 'rowspan', val: null });
        for (var i = 0; i < h && p[0] + i < G.R; i++) for (var j = 0; j < w; j++) if (i || j) ops.push({ t: 'insert', html: newCell(tag), pid: idOf(G.rows[p[0] + i]), nid: nextIn(G, p[0] + i, p[1] + w) }); });
      if (ops.length) run(ops, '拆开格子');
    }
    function hasSpan(G, q) { return cells(G, q).some(function (x) { return span(x, 'colspan') > 1 || span(x, 'rowspan') > 1; }); }
    function clear(t, q) { var G = grid(modelOf(t)), ops = cells(G, q).filter(function (x) { return x.innerHTML !== ''; }).map(function (x) { return { t: 'inner', id: idOf(x), val: '' }; }); if (ops.length) run(ops, '清空格子'); }
    function styleCells(t, q, props, label) { var G = grid(modelOf(t)); run(cells(G, q).map(function (x) { return { t: 'attr', id: idOf(x), name: 'style', val: styleWith(x, props) }; }), label); }
    function moveRow(t, i, k) {
      var G = grid(modelOf(t)), row = G.rows[i]; if (hasSpan(G, { r0: 0, r1: G.R - 1, c0: 0, c1: G.C - 1 })) { toast('有合并的格子，先拆开再挪'); return -1; }
      var ref = k < G.R ? G.rows[k] : null; if ((ref || G.rows[G.R - 1]).parentNode !== row.parentNode) { toast('表头和正文之间不能互相挪'); return -1; }
      run([{ t: 'remove', id: idOf(row) }, { t: 'insert', html: row.outerHTML, pid: idOf(row.parentNode), nid: ref ? idOf(ref) : null }], '挪一行'); return k > i ? k - 1 : k;
    }
    function moveCol(t, i, k) {
      var mt = modelOf(t), G = grid(mt), ops = [], cg = colgroup(mt); if (hasSpan(G, { r0: 0, r1: G.R - 1, c0: 0, c1: G.C - 1 })) { toast('有合并的格子，先拆开再挪'); return -1; }
      G.rows.forEach(function (row, r) { var x = G.g[r][i], ref = k < G.C ? G.g[r][k] : null; if (!x) return; ops.push({ t: 'remove', id: idOf(x) }, { t: 'insert', html: x.outerHTML, pid: idOf(row), nid: ref ? idOf(ref) : null }); });
      if (cg && cg.children.length === G.C && idOf(cg.children[i])) { var col = cg.children[i], cref = k < G.C ? cg.children[k] : null; ops.push({ t: 'remove', id: idOf(col) }, { t: 'insert', html: col.outerHTML, pid: idOf(cg), nid: cref ? idOf(cref) : null }); }
      run(ops, '挪一列'); return k > i ? k - 1 : k;
    }
    function setWidths(t, ws) { // 列宽写成百分比，窗口变窄也还成比例
      var mt = modelOf(t), sum = ws.reduce(function (a, b) { return a + b; }, 0), cg = colgroup(mt), ops = [], pct = ws.map(function (w) { return (Math.round(w / sum * 1000) / 10) + '%'; });
      if (cg && cg.children.length === ws.length && [].every.call(cg.children, function (x) { return idOf(x); })) pct.forEach(function (p, i) { ops.push({ t: 'attr', id: idOf(cg.children[i]), name: 'style', val: styleWith(cg.children[i], { width: p }) }); });
      else { if (cg) ops.push({ t: 'remove', id: idOf(cg) }); var first = [].filter.call(mt.children, function (x) { return x.tagName !== 'CAPTION' && x !== cg && idOf(x); })[0];
        ops.push({ t: 'insert', html: html('<table><colgroup>' + pct.map(function (p) { return '<col style="width:' + p + '">'; }).join('') + '</colgroup></table>', 'colgroup'), pid: idOf(mt), nid: first ? idOf(first) : null }); }
      run(ops, '改列宽');
    }

    /* 选中一块格子 */
    function setRange(t, a, b, kind) {
      if (sel || multi.length) { hold = true; select(null); hold = false; } else commitEdit();
      var s = getSelection(); if (s.rangeCount) s.removeAllRanges(); if (D.activeElement && D.activeElement !== D.body && D.activeElement.blur && !typingIn(D.activeElement)) D.activeElement.blur();
      act = t; rng = { t: t, a: a, b: b, kind: kind || 'cell' }; sig = ''; ui.draw(); ui.bar();
    }
    function drop() { if (hold) return; rng = null; act = null; sig = ''; }
    function onEdit(root) { rng = null; var c = cellOf(root); act = c ? c.closest('table') : null; sig = ''; }
    function editCell(x, all, atEnd) { if (!x || !tagged(x)) return; startEdit(x); if (all) selectAllIn(x); else { var r = D.createRange(); r.selectNodeContents(x); r.collapse(!atEnd); var s = getSelection(); s.removeAllRanges(); s.addRange(r); } }
    function qNow() { // 现在说的是哪一块：框选的那块，或者正在改的那个格子
      if (rng && ok(rng.t)) { var G = grid(rng.t); return { t: rng.t, G: G, q: rect(G, rng.a, rng.b), kind: rng.kind }; }
      var c = edit && cellOf(edit.root.closest('td,th')); if (!c) return null; var t = c.closest('table'), G2 = grid(t), p = pos(G2, c); return p ? { t: t, G: G2, q: rect(G2, p, p), kind: 'cell', cell: idOf(c) } : null;
    }
    function cmd(what) {
      var n = qNow(); if (!n) return; var t = n.t, q = n.q, G = n.G, i, to = null, kind = n.kind;
      if (what === 'row-' && q.r1 - q.r0 + 1 >= G.R) return toast('至少留一行；要删整张表，点左上角的小方块再按 Delete');
      if (what === 'col-' && q.c1 - q.c0 + 1 >= G.C) return toast('至少留一列；要删整张表，点左上角的小方块再按 Delete');
      batch('改表格', function () {
        if (what === 'row+') { insRow(t, q.r1 + 1); to = [[q.r1 + 1, q.c0], [q.r1 + 1, q.c1]]; if (kind === 'row') to[1][1] = G.C - 1; }
        else if (what === 'rowA') { insRow(t, q.r0); to = [[q.r0, q.c0], [q.r0, q.c1]]; }
        else if (what === 'col+') { insCol(t, q.c1 + 1); to = [[q.r0, q.c1 + 1], [q.r1, q.c1 + 1]]; }
        else if (what === 'colL') { insCol(t, q.c0); to = [[q.r0, q.c0], [q.r1, q.c0]]; }
        else if (what === 'row-') { for (i = q.r1; i >= q.r0; i--) delRow(t, i); to = [[q.r0, q.c0], [q.r0, q.c1]]; kind = 'cell'; }
        else if (what === 'col-') { for (i = q.c1; i >= q.c0; i--) delCol(t, i); to = [[q.r0, q.c0], [q.r1, q.c0]]; kind = 'cell'; }
        else if (what === 'mg') { merge(t, q); to = [[q.r0, q.c0], [q.r0, q.c0]]; kind = 'cell'; }
        else if (what === 'sp') { split(t, q); to = [[q.r0, q.c0], [q.r1, q.c1]]; }
        else if (what === 'x') clear(t, q);
        else if (/^a[lcr]$/.test(what)) styleCells(t, q, { 'text-align': { al: 'left', ac: 'center', ar: 'right' }[what] }, '对齐');
      });
      if (!ok(t)) return;
      if (n.cell && liveOf(n.cell) && /^(row\+|rowA|col\+|colL|a[lcr])$/.test(what)) return editCell(liveOf(n.cell), false, true); // 正在打字的那一格：加完行列接着打
      var G2 = grid(t); if (!to) to = [[q.r0, q.c0], [q.r1, q.c1]];
      setRange(t, [Math.min(to[0][0], G2.R - 1), Math.min(to[0][1], G2.C - 1)], [Math.min(to[1][0], G2.R - 1), Math.min(to[1][1], G2.C - 1)], /^(row|col)[+AL]$/.test(what) ? what.slice(0, 3) : kind);
    }
    function fill(c) { var n = qNow(); if (!n) return; batch('底色', function () { styleCells(n.t, n.q, { background: c || '' }, '底色'); }); if (!n.cell) redraw(); }
    function barList() {
      var n = qNow(), L = []; if (!n) return L; var many = cells(n.G, n.q).length > 1;
      if (many) L.push(['tb:mg', '合并', '合并成一个格子']); if (hasSpan(n.G, n.q)) L.push(['tb:sp', '拆开', '把合并的格子拆回去']);
      L.push(['pal:tbg', '底色', '格子的底色'], ['tb:al', '左', '靠左'], ['tb:ac', '中', '居中'], ['tb:ar', '右', '靠右'], ['|'], ['tb:row+', '＋行', '下面加一行'], ['tb:col+', '＋列', '右边加一列'], ['tb:row-', '－行', '删掉选中的行'], ['tb:col-', '－列', '删掉选中的列'], ['|'], ['tb:x', '清空', '清空内容 Delete']);
      return L;
    }
    function barRect(t) { t = t || (rng && rng.t); var r = rectOf(t), top = Math.max(r.top - 20, 58); return { left: r.left, right: r.right, top: top, bottom: r.bottom, width: r.width, height: r.bottom - top }; }
    function menu(t, q, G) {
      var nr = q.r1 - q.r0 + 1, nc = q.c1 - q.c0 + 1, it = [['上面插入一行', '', function () { cmd('rowA'); }], ['下面插入一行', '', function () { cmd('row+'); }], ['左边插入一列', '', function () { cmd('colL'); }], ['右边插入一列', '', function () { cmd('col+'); }], ['-'],
        ['删除' + (nr > 1 ? '这 ' + nr + ' 行' : '这一行'), '', function () { cmd('row-'); }], ['删除' + (nc > 1 ? '这 ' + nc + ' 列' : '这一列'), '', function () { cmd('col-'); }], ['-']];
      if (cells(G, q).length > 1) it.push(['合并格子', '', function () { cmd('mg'); }]); if (hasSpan(G, q)) it.push(['拆开格子', '', function () { cmd('sp'); }]);
      it.push(['清空内容', 'Delete', function () { cmd('x'); }], ['-'], ['删除整张表', '', function () { removeEl(t); }]);
      return it;
    }

    /* 画把手 */
    function at(t, x, y) { // 鼠标在表格的第几行第几列；离哪条边线很近
      var G = grid(t), E = edges(t, G), c = 0, r = 0, i, N = 6, line = null;
      for (i = 0; i < G.C; i++) if (x >= E.xs[i]) c = i; for (i = 0; i < G.R; i++) if (y >= E.ys[i]) r = i;
      if (x - E.xs[c] < N) line = { v: 1, k: c }; else if (E.xs[c + 1] - x < N) line = { v: 1, k: c + 1 }; else if (y - E.ys[r] < N) line = { v: 0, k: r }; else if (E.ys[r + 1] - y < N) line = { v: 0, k: r + 1 };
      return { t: t, r: r, c: c, line: line };
    }
    function px(o) { var s = ''; for (var k in o) s += k + ':' + (Math.round(o[k] * 2) / 2) + 'px;'; return s; }
    function draw() {
      if (rng && !ok(rng.t)) rng = null; if (act && !ok(act)) act = null; if (hv && (!ok(hv.t) || (freeAt(hv.t) && act !== hv.t))) hv = null;
      var h = '', G, E, q = null, dragging = press && press.on;
      if (!presenting && !(drag && drag.moved)) {
        if (rng) { G = grid(rng.t); E = edges(rng.t, G); q = rect(G, rng.a, rng.b);
          h += '<i class="rg" style="' + px({ left: E.xs[q.c0], top: E.ys[q.r0], width: E.xs[q.c1 + 1] - E.xs[q.c0], height: E.ys[q.r1 + 1] - E.ys[q.r0] }) + '"></i>';
          if (!busy && !dragging && !rng.quiet) { var bs = [], many = cells(G, q).length > 1, B = function (a, t, red) { bs.push('<u data-a="g:' + a + '" title="' + t + '"' + (red ? ' class="red"' : '') + '>' + IC[a === 'col-' || a === 'row-' ? 'del' : a] + '</u>'); };
            if (rng.kind === 'cell' && many) B('mg', '合并成一个格子'); if (hasSpan(G, q)) B('sp', '把合并的格子拆回去'); if (bs.length) bs.push('<s></s>');
            if (rng.kind !== 'row') { B('al', '靠左'); B('ac', '居中'); B('ar', '靠右'); } B('bg', '底色');
            if (rng.kind === 'col') { bs.push('<s></s>'); B('col-', '删掉这一列', 1); } if (rng.kind === 'row') { bs.push('<s></s>'); B('row-', '删掉这一行', 1); }
            var gy = E.ys[q.r0] - (rng.kind === 'col' ? 56 : 46); if (gy < 6) gy = Math.min(innerHeight - 44, E.ys[q.r1 + 1] + 10);
            h += '<i class="grp" style="' + px({ left: Math.max(90, Math.min(innerWidth - 90, (E.xs[q.c0] + E.xs[q.c1 + 1]) / 2)), top: gy }) + '">' + bs.join('') + '</i>'; }
        }
        if (busy && busy.line) { var Eb = edges(busy.t, grid(busy.t)); h += '<i class="ln now" style="' + (busy.line.v ? px({ left: busy.line.at - 1, top: Eb.t, width: 2, height: Eb.b - Eb.t }) : px({ left: Eb.l, top: busy.line.at - 1, height: 2, width: Eb.r - Eb.l })) + '"></i>'; }
        else if (hv && !busy && !dragging) { var G2 = grid(hv.t), E2 = edges(hv.t, G2), L = hv.line, r = Math.min(hv.r, G2.R - 1), c = Math.min(hv.c, G2.C - 1), same = rng && rng.t === hv.t;
          if (L && L.k <= (L.v ? G2.C : G2.R)) {
            if (L.v) { h += '<i class="ln" style="' + px({ left: E2.xs[L.k] - .5, top: E2.t, width: 1, height: E2.b - E2.t }) + '"></i>' + (L.k > 0 && L.k < G2.C ? '<i class="cw" data-a="cw" data-k="' + L.k + '" title="拖着改列宽" style="' + px({ left: E2.xs[L.k] - 4.5, top: E2.t, height: E2.b - E2.t }) + '"></i>' : '') + '<i class="pd pc" data-a="pc" data-k="' + L.k + '" title="在这里加一列" style="' + px({ left: E2.xs[L.k] - 14, top: E2.t - 8 }) + '">' + IC.plus + '</i>'; }
            else h += '<i class="ln" style="' + px({ left: E2.l, top: E2.ys[L.k] - .5, height: 1, width: E2.r - E2.l }) + '"></i><i class="pd pr" data-a="pr" data-k="' + L.k + '" title="在这里加一行" style="' + px({ left: E2.l - 8, top: E2.ys[L.k] - 14 }) + '">' + IC.plus + '</i>';
          } else if (G2.R && G2.C) {
            h += '<i class="hd hc' + (same && rng.kind === 'col' && c >= q.c0 && c <= q.c1 ? ' on' : '') + '" data-a="hc" data-i="' + c + '" title="点一下选中这一列，拖着挪位置" style="' + px({ left: (E2.xs[c] + E2.xs[c + 1]) / 2 - 14, top: E2.t - 8 }) + '">' + IC.grip + '</i>' +
              '<i class="hd hr' + (same && rng.kind === 'row' && r >= q.r0 && r <= q.r1 ? ' on' : '') + '" data-a="hr" data-i="' + r + '" title="点一下选中这一行，拖着挪位置" style="' + px({ left: E2.l - 8, top: (E2.ys[r] + E2.ys[r + 1]) / 2 - 14 }) + '">' + IC.grip + '</i>';
          }
        }
      }
      if (h !== sig || (!h && box.firstChild)) { box.innerHTML = h; } sig = h;
    }
    function redraw() { sig = ''; ui.draw(); ui.bar(); }

    /* 把手上的操作 */
    box.addEventListener('pointerdown', function (e) {
      var x = e.target.closest ? e.target.closest('[data-a]') : null; if (!x || e.button !== 0) return; e.preventDefault(); e.stopPropagation();
      var a = x.dataset.a, k = +x.dataset.k, t = a.indexOf('g:') === 0 ? rng && rng.t : hv && hv.t; if (!ok(t)) return;
      if (a === 'g:bg') return ui.pal('tbg', x);
      if (a.indexOf('g:') === 0) return cmd(a.slice(2));
      if (a === 'pc') { batch('加一列', function () { insCol(t, k); }); hv = null; return setRange(t, [0, k], [grid(t).R - 1, k], 'col'); }
      if (a === 'pr') { batch('加一行', function () { insRow(t, k); }); hv = null; return setRange(t, [k, 0], [k, grid(t).C - 1], 'row'); }
      if (a === 'hc' || a === 'hr') busy = { kind: a === 'hc' ? 'col' : 'row', i: +x.dataset.i, t: t, x: e.clientX, y: e.clientY, shift: e.shiftKey };
      else if (a === 'cw') { commitEdit(); busy = { kind: 'w', k: k, t: t, E: edges(t, grid(t)) }; }
    });
    function near(list, v) { var best = 0; list.forEach(function (p, i) { if (Math.abs(p - v) < Math.abs(list[best] - v)) best = i; }); return best; }
    function busyMove(e) {
      var b = busy, E;
      if (b.kind === 'w') { b.line = { v: 1, at: Math.max(b.E.xs[b.k - 1] + 28, Math.min(b.E.xs[b.k + 1] - 28, e.clientX)) }; return draw(); }
      if (!b.moved && Math.abs(e.clientX - b.x) + Math.abs(e.clientY - b.y) < 6) return;
      b.moved = true; E = edges(b.t, grid(b.t));
      if (b.kind === 'col') { b.k = near(E.xs, e.clientX); b.line = { v: 1, at: E.xs[b.k] }; } else { b.k = near(E.ys, e.clientY); b.line = { v: 0, at: E.ys[b.k] }; }
      draw();
    }
    function busyUp() {
      var b = busy, t = b.t, G = grid(t); busy = null; sig = '';
      if (b.kind === 'w') { if (b.line) { var ws = [], i; for (i = 0; i < G.C; i++) ws.push(b.E.xs[i + 1] - b.E.xs[i]); var d = b.line.at - b.E.xs[b.k]; if (Math.abs(d) >= 1) { ws[b.k - 1] += d; ws[b.k] -= d; batch('改列宽', function () { setWidths(t, ws); }); } } return ui.draw(); }
      var col = b.kind === 'col', n = col ? G.C : G.R, to = b.i;
      if (b.moved) { if (b.k !== b.i && b.k !== b.i + 1) batch(col ? '挪一列' : '挪一行', function () { to = col ? moveCol(t, b.i, b.k) : moveRow(t, b.i, b.k); }); if (to < 0) return ui.draw(); G = grid(t); }
      var from = b.shift && rng && rng.t === t && rng.kind === b.kind ? (col ? rng.a[1] : rng.a[0]) : to;
      if (col) setRange(t, [0, from], [G.R - 1, to], 'col'); else setRange(t, [from, 0], [to, G.C - 1], 'row');
    }

    /* 鼠标：按住从一个格子拖到另一个格子就是框选；移到表格上出把手 */
    W.addEventListener('pointerdown', function (e) {
      press = null; if (e.button !== 0 || inUI(e) || presenting || e.pointerType === 'touch') return;
      var c = cellOf(e.target.nodeType === 1 ? e.target : e.target.parentNode); if (c && edit && edit.root === c) press = { c: c, t: c.closest('table') };
    }, true);
    W.addEventListener('pointermove', function (e) {
      if (busy) return busyMove(e);
      if (!press) return; if (!(e.buttons & 1)) { press = null; return; }
      var c = cellOf(D.elementFromPoint(e.clientX, e.clientY)); if (!c || c.closest('table') !== press.t || (!press.on && c === press.c)) return;
      var G = grid(press.t), a = pos(G, press.c), b = pos(G, c); if (!a || !b) return;
      if (!press.on) { press.on = true; press.t.style.userSelect = 'none'; }
      setRange(press.t, a, b); e.preventDefault();
    }, true);
    function endPress() { if (press && press.on) { press.t.style.userSelect = ''; if (!press.t.getAttribute('style')) press.t.removeAttribute('style'); } press = null; }
    W.addEventListener('pointerup', function () { if (busy) return busyUp(); endPress(); }, true);
    W.addEventListener('pointercancel', function () { busy = null; endPress(); sig = ''; draw(); }, true);
    D.addEventListener('mousemove', function (e) {
      if (busy || presenting || (press && press.on) || inUI(e)) return; // 在把手、按钮上：保持原样
      var x = e.target && e.target.nodeType === 1 ? e.target : null, c = cellOf(x), t = c && c.closest('table'), n = null;
      if (t && (!freeAt(t) || act === t)) n = at(t, e.clientX, e.clientY);
      else if (hv && ok(hv.t)) { var r = rectOf(hv.t); if (e.clientX > r.left - 14 && e.clientX < r.right + 14 && e.clientY > r.top - 14 && e.clientY < r.bottom + 14) n = hv; } // 刚出边一点点：把手有一半在外面，先不收
      if (JSON.stringify(n && [n.r, n.c, n.line]) !== JSON.stringify(hv && [hv.r, hv.c, hv.line]) || (n && n.t) !== (hv && hv.t)) { hv = n; draw(); }
    }, true);
    W.addEventListener('contextmenu', function (e) {
      if (!wants(e)) return; var c = cellOf(e.target.nodeType === 1 ? e.target : e.target.parentNode), t = c.closest('table');
      e.preventDefault(); e.stopPropagation();
      var G = grid(t), p = pos(G, c), q = rng && rng.t === t ? rect(G, rng.a, rng.b) : null;
      if (!q || p[0] < q.r0 || p[0] > q.r1 || p[1] < q.c0 || p[1] > q.c1) { setRange(t, p, p); q = rect(G, p, p); }
      if (rng) rng.quiet = true; sig = ''; draw();
      ui.ctx(e.clientX, e.clientY, menu(t, q, G));
    }, true);
    function wants(e) { // 这一下右键归表格管吗：文档里的表格都归；画布上的表格只有正在里面干活时才归
      if (presenting || inUI(e)) return false; var c = cellOf(e.target && (e.target.nodeType === 1 ? e.target : e.target.parentNode)); if (!c) return false;
      var t = c.closest('table'); return !freeAt(t) || act === t;
    }

    /* 键盘 */
    function key(e) { // 选中一块格子时
      if (!rng || edit || presenting || typingIn(e.target)) return false; var t = rng.t; if (!ok(t)) { rng = null; return false; }
      var mod = e.ctrlKey || e.metaKey, G = grid(t), q = rect(G, rng.a, rng.b), K = e.key;
      if (K === 'Escape') { e.preventDefault(); kbSel = !freeAt(t) ? t : null; select(t); return true; }
      if (K === 'Delete' || K === 'Backspace') { e.preventDefault(); batch('清空格子', function () { clear(t, q); }); redraw(); return true; }
      if (/^Arrow/.test(K) && !mod && !e.altKey) {
        e.preventDefault(); var d = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[K], p = e.shiftKey ? rng.b : [d[0] > 0 ? q.r1 : q.r0, d[1] > 0 ? q.c1 : q.c0];
        var n = [Math.max(0, Math.min(G.R - 1, p[0] + d[0])), Math.max(0, Math.min(G.C - 1, p[1] + d[1]))];
        setRange(t, e.shiftKey ? rng.a : n, n); var x = G.g[n[0]][n[1]]; if (x && x.scrollIntoView) x.scrollIntoView({ block: 'nearest', inline: 'nearest' }); return true;
      }
      if (K === 'Enter' || K === 'F2') { e.preventDefault(); editCell(G.g[q.r0][q.c0], false, true); return true; }
      if (K === 'Tab') { e.preventDefault(); var all = cells(G, { r0: 0, r1: G.R - 1, c0: 0, c1: G.C - 1 }), nx = all[all.indexOf(G.g[q.r0][q.c0]) + (e.shiftKey ? -1 : 1)]; if (nx) editCell(nx, true); return true; }
      if (mod && K.toLowerCase() === 'a') { e.preventDefault(); setRange(t, [0, 0], [G.R - 1, G.C - 1]); return true; }
      if (!mod && !e.altKey && K.length === 1 && !e.isComposing) { editCell(G.g[q.r0][q.c0], true); return false; } // 直接打字：换掉这一格的内容
      return false;
    }
    function editKey(e) { // 正在改一个格子时：光标到头了再按左右，去旁边那一格
      var root = edit && edit.root; if (!root || !/^(TD|TH)$/.test(root.tagName) || !cellOf(root)) return false;
      if ((e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') || e.shiftKey || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return false;
      var s = getSelection(); if (!s.rangeCount || !s.isCollapsed || !root.contains(s.anchorNode)) return false;
      var left = e.key === 'ArrowLeft', r = s.getRangeAt(0), pre = D.createRange(); pre.selectNodeContents(root);
      if (left) pre.setEnd(r.startContainer, r.startOffset); else pre.setStart(r.endContainer, r.endOffset);
      if (pre.toString().replace(/[\u200b\n]/g, '') || pre.cloneContents().querySelector('img,input,br + *')) return false;
      var t = root.closest('table'), G = grid(t), all = cells(G, { r0: 0, r1: G.R - 1, c0: 0, c1: G.C - 1 }), nx = all[all.indexOf(root) + (left ? -1 : 1)]; if (!nx || !tagged(nx)) return false;
      e.preventDefault(); e.stopPropagation(); editCell(nx, false, left); return true;
    }
    function tabNew(cell) { // 最后一格再按 Tab：加一行接着填
      var c = cellOf(cell); if (!c) return false; var t = c.closest('table'), G = grid(t); batch('加一行', function () { insRow(t, G.R); }); var g = grid(t); editCell(g.g[g.R - 1][0]); return true;
    }
    function shift(c) { // 按着 Shift 点另一个格子：从刚才那格选到这一格
      var t = c.closest('table'); if (act !== t) return false; var G = grid(t), a = rng ? rng.a : (edit && cellOf(edit.root) ? pos(G, edit.root) : null), b = pos(G, c); if (!a || !b) return false;
      setRange(t, a, b); return true;
    }

    /* 复制、粘贴一块 */
    function copy(e, cut) {
      if (!rng || edit || !ok(rng.t) || !e.clipboardData) return false; var t = rng.t, G = grid(t), q = rect(G, rng.a, rng.b), lines = [], h = '<table>';
      for (var r = q.r0; r <= q.r1; r++) { var line = []; h += '<tr>';
        for (var c = q.c0; c <= q.c1; c++) { var x = G.g[r][c], p = x && pos(G, x), first = !!x && p[0] === r && p[1] === c; line.push(first ? (x.innerText || '').replace(/\s*\n\s*/g, ' ').trim() : '');
          if (first) { var m = modelOf(x), w = span(x, 'colspan'), hh = span(x, 'rowspan'); h += '<td' + (w > 1 ? ' colspan="' + w + '"' : '') + (hh > 1 ? ' rowspan="' + hh + '"' : '') + '>' + (m ? m.innerHTML.replace(/ data-oe="\d+"/g, '') : esc(x.textContent)) + '</td>'; } else if (!x) h += '<td></td>'; }
        lines.push(line.join('\t')); h += '</tr>'; }
      e.clipboardData.setData('text/plain', lines.join('\n')); e.clipboardData.setData('text/html', h + '</table>'); e.preventDefault();
      if (cut) { batch('剪切', function () { clear(t, q); }); redraw(); }
      return true;
    }
    function paste(e) {
      var cd = e.clipboardData, c0 = !rng && edit && /^(TD|TH)$/.test(edit.root.tagName) ? cellOf(edit.root) : null; if (!cd || !(rng && ok(rng.t)) && !c0) return false;
      var data = null, h = cd.getData('text/html'), tx = cd.getData('text/plain');
      if (h && /<table[\s>]/i.test(h)) { var tb = new DOMParser().parseFromString(h, 'text/html').querySelector('table'); if (tb) data = [].map.call(tb.rows, function (r) { return [].map.call(r.cells, function (x) { return x.textContent.replace(/\s+/g, ' ').trim(); }); }); }
      if (!data && tx && (rng || /\t/.test(tx))) data = tx.replace(/\r/g, '').replace(/\n+$/, '').split('\n').map(function (l) { return l.split('\t'); });
      if (!data || !data.length) return false; var wd = Math.max.apply(null, data.map(function (l) { return l.length; }));
      if (!rng && data.length === 1 && wd === 1) return false; // 就一个值：改字时照平常那样贴
      e.preventDefault(); e.stopPropagation();
      var t = rng ? rng.t : c0.closest('table'), G0 = grid(t), q = rng ? rect(G0, rng.a, rng.b) : null, at = q ? [q.r0, q.c0] : pos(G0, c0);
      if (q && data.length === 1 && wd === 1) { var v = data[0][0]; data = []; for (var i = q.r0; i <= q.r1; i++) { var ln = []; for (var j = q.c0; j <= q.c1; j++) ln.push(v); data.push(ln); } wd = q.c1 - q.c0 + 1; } // 一个值贴进一块：每格都填上
      batch('粘贴', function () {
        var G = grid(modelOf(t)); while (G.R < at[0] + data.length) { insRow(t, G.R); G = grid(modelOf(t)); } while (G.C < at[1] + wd) { insCol(t, G.C); G = grid(modelOf(t)); }
        var ops = [], seen = []; data.forEach(function (line, r) { line.forEach(function (val, c) { var x = G.g[at[0] + r][at[1] + c]; if (!x || seen.indexOf(x) >= 0) return; seen.push(x); if (x.innerHTML !== esc(val)) ops.push({ t: 'inner', id: idOf(x), val: esc(val) }); }); });
        if (ops.length) run(ops, '粘贴');
      });
      setRange(t, at, [at[0] + data.length - 1, at[1] + wd - 1]); return true;
    }
    D.addEventListener('oe:change', function () { sig = ''; });

    return { busy: function () { return !!(act || rng || press || hv); }, draw: draw, drop: drop, onEdit: onEdit, key: key, editKey: editKey, tabNew: tabNew, cellOf: cellOf, shift: shift, active: function (c) { return !!act && c.closest('table') === act; }, rng: function () { return rng && ok(rng.t) ? rng : null; },
      barList: barList, barRect: barRect, cmd: cmd, fill: fill, copy: copy, paste: paste, wants: wants };
  })();
  /* ---------- 文档里的「/」菜单、空段落的提示字、块左边的加号（行为照 BlockNote / Notion）。
     菜单里除了通用的几样，还列出这个网页自己声明的块：<template data-oe-block="名字" data-desc="说明">…</template> ---------- */
  var SL = (function () {
    var sroot = ui.host.shadowRoot, css = el(D, 'style'), menu = el(D, 'div', { class: 'slash', hidden: '' }), ph = el(D, 'div', { class: 'ph', hidden: '' }), plus = el(D, 'div', { class: 'gplus', hidden: '', title: '在下面加一块' });
    css.textContent = '.slash{position:fixed;width:286px;max-height:340px;overflow:auto;padding:4px;background:#fff;border:1px solid #eceef1;border-radius:8px;box-shadow:0 6px 24px rgba(15,23,42,.16);pointer-events:auto;scrollbar-width:thin}' +
      '.slash h6{margin:6px 10px 3px;font-size:11.5px;font-weight:500;color:#8a909b}.slash button{all:unset;box-sizing:border-box;display:flex;align-items:center;gap:10px;width:100%;padding:5px 8px;border-radius:6px;cursor:pointer}' +
      '.slash button.on{background:#f1f2f4}.slash button i{flex:none;width:32px;height:32px;border-radius:6px;background:#f6f7f8;border:1px solid #eceef1;display:grid;place-items:center;font:600 12px/1 system-ui,sans-serif;font-style:normal;color:#4b5563}' +
      '.slash button b{display:block;font-size:13.5px;font-weight:500;color:#1f2328;line-height:19px}.slash button span{display:block;font-size:11.5px;color:#8a909b;line-height:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:215px}.slash p{margin:10px;font-size:12.5px;color:#8a909b}' +
      '.ph{position:fixed;pointer-events:none;color:rgba(110,118,130,.5);white-space:nowrap;overflow:hidden;box-sizing:border-box}' +
      '.gplus{position:fixed;width:20px;height:22px;display:grid;place-items:center;color:#9ca3af;cursor:pointer;border-radius:4px;pointer-events:auto;user-select:none}.gplus:hover{background:#eef0f3;color:#374151}.gplus svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round}';
    plus.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 3.5v9M3.5 8h9"/></svg>';
    sroot.appendChild(css); sroot.appendChild(ph); sroot.appendChild(plus); sroot.appendChild(menu);
    var st = null;
    var BASE = [['基础', '正文', '普通的一段', 'p text zhengwen', 'T', { md: '' }], ['基础', '大标题', '一级标题', 'h1 # biaoti title', 'H1', { md: '#' }], ['基础', '中标题', '二级标题', 'h2 ## biaoti', 'H2', { md: '##' }], ['基础', '小标题', '三级标题', 'h3 ### biaoti', 'H3', { md: '###' }],
      ['基础', '列表', '带圆点的列表', 'ul list - liebiao', '•', { md: '-' }], ['基础', '编号列表', '1. 2. 3. 往下排', 'ol 1. list bianhao', '1.', { md: '1.' }], ['基础', '待办', '带勾选框的清单', 'todo [] check daiban', '☐', { md: '[]' }],
      ['基础', '引用', '引用一段话', 'quote > yinyong', '”', { md: '>' }], ['基础', '代码块', '等宽字体的代码', 'code ``` daima', '{ }', { key: '```' }],
      ['高亮块', '高亮块', '带底色的一块，用来强调', 'callout gaoliang gaoliangkuai highlight huang yellow', '💡', { html: '<div data-callout style="display:flex;gap:10px;margin:12px 0;padding:12px 16px;background:#fff7d6;border:1px solid #f3dc8a;border-radius:8px"><span>💡</span><div style="flex:1;min-width:0"><p style="margin:0">写要强调的内容</p></div></div>' }], ['高亮块', '高亮块 · 蓝', '带底色的一块，用来强调', 'callout gaoliang gaoliangkuai highlight lan blue', '📌', { html: '<div data-callout style="display:flex;gap:10px;margin:12px 0;padding:12px 16px;background:#e8f1fd;border:1px solid #b9d3f7;border-radius:8px"><span>📌</span><div style="flex:1;min-width:0"><p style="margin:0">写要强调的内容</p></div></div>' }], ['高亮块', '高亮块 · 绿', '带底色的一块，用来强调', 'callout gaoliang gaoliangkuai highlight lv green', '✅', { html: '<div data-callout style="display:flex;gap:10px;margin:12px 0;padding:12px 16px;background:#e6f6ea;border:1px solid #b5e0c0;border-radius:8px"><span>✅</span><div style="flex:1;min-width:0"><p style="margin:0">写要强调的内容</p></div></div>' }], ['高亮块', '高亮块 · 红', '带底色的一块，用来强调', 'callout gaoliang gaoliangkuai highlight hong red', '⚠️', { html: '<div data-callout style="display:flex;gap:10px;margin:12px 0;padding:12px 16px;background:#fdecea;border:1px solid #f5c1bb;border-radius:8px"><span>⚠️</span><div style="flex:1;min-width:0"><p style="margin:0">写要强调的内容</p></div></div>' }], ['基础', '分割线', '一条横线', 'hr --- divider line fengexian', '—', { ins: 'hr' }],
      ['插入', '表格', '三行三列，行列随时加', 'table biaoge', '▦', { ins: 'table' }], ['插入', '图片', '从电脑里选一张图', 'image img picture tupian', '▣', { ins: 'img' }]];
    function own() { return [].map.call(D.querySelectorAll('template[data-oe-block]'), function (t) { var n = t.getAttribute('data-oe-block') || '块'; return [t.getAttribute('data-group') || '这个网页的', n, t.getAttribute('data-desc') || '', (t.getAttribute('data-keys') || '') + ' ' + n, t.getAttribute('data-icon') || n.slice(0, 1), { html: t.innerHTML.trim() }]; }).filter(function (x) { return x[5].html; }); }
    function okHere() { // 只在文档里、普通的段落里管用
      if (!edit || presenting || !D.contains(edit.root) || /^(TD|TH|PRE)$/.test(edit.root.tagName) || freeAt(edit.root)) return false;
      var n = caretEl(); return !!n && !n.closest('pre,code,td,th,figure,[data-oe-live]');
    }
    function query() {
      if (!st || !edit) return null; var s = getSelection(); if (!s.rangeCount || !s.isCollapsed) return null;
      if (st.manual) return D.contains(st.block) && st.block.contains(s.anchorNode) ? st.block.textContent.replace(/[​\n]/g, '') : null;
      if (s.anchorNode !== st.node || s.anchorOffset <= st.off || !/[\/／、]/.test(st.node.data.charAt(st.off))) return null;
      return st.node.data.slice(st.off + 1, s.anchorOffset);
    }
    function tryOpen() {
      if (st || !okHere()) return; var s = getSelection(); if (!s.rangeCount || !s.isCollapsed) return; var n = s.anchorNode, o = s.anchorOffset;
      if (!n || n.nodeType !== 3 || o < 1) return; var ch = n.data.charAt(o - 1), prev = n.data.charAt(o - 2);
      if (ch === '、') { if (textBefore(blockIn(n, edit.root), s.getRangeAt(0)) !== '、') return; } // 顿号只在一行的最前面算
      else if (ch !== '/' && ch !== '／') return; else if (prev && /[A-Za-z0-9:\/.<]/.test(prev)) return; // 网址、分数里的斜杠不算
      st = { node: n, off: o - 1, all: own().concat(BASE), hit: 0, idx: 0 }; update();
    }
    function openFor(block) { st = { manual: true, block: block, all: own().concat(BASE), hit: 0, idx: 0 }; update(); }
    function close() { if (!st) return; st = null; menu.hidden = true; phDraw(); }
    function update() {
      var q = query(); if (q == null) return close(); var k = q.trim().toLowerCase();
      st.list = st.all.filter(function (it) { return !k || it[1].toLowerCase().indexOf(k) >= 0 || it[3].toLowerCase().indexOf(k) >= 0; });
      if (st.list.length) st.hit = q.length; else if (q.length > st.hit + 3 || /\s$/.test(q)) return close(); // 一直对不上：当成普通的字
      if (st.q !== k) st.idx = 0; st.q = k; render();
    }
    function render() {
      var h = '', g = null; st.list.forEach(function (it, i) { if (it[0] !== g) { g = it[0]; h += '<h6>' + esc(g) + '</h6>'; } h += '<button data-i="' + i + '"' + (i === st.idx ? ' class="on"' : '') + '><i>' + esc(it[4]) + '</i><div><b>' + esc(it[1]) + '</b><span>' + esc(it[2]) + '</span></div></button>'; });
      menu.innerHTML = h || '<p>没有对得上的</p>'; menu.hidden = false; ph.hidden = true;
      var s = getSelection(), r = s.rangeCount ? s.getRangeAt(0).getBoundingClientRect() : null; if (!r || (!r.width && !r.height && !r.top)) r = rectOf(st.manual ? st.block : blockIn(s.anchorNode, edit.root));
      if (st.up == null) st.up = innerHeight - r.bottom < 300 && r.top > innerHeight - r.bottom;
      menu.style.left = Math.max(8, Math.min(innerWidth - 294, r.left)) + 'px';
      if (st.up) { menu.style.top = ''; menu.style.bottom = (innerHeight - r.top + 8) + 'px'; menu.style.maxHeight = Math.min(340, r.top - 16) + 'px'; } else { menu.style.bottom = ''; menu.style.top = (r.bottom + 8) + 'px'; menu.style.maxHeight = Math.min(340, innerHeight - r.bottom - 16) + 'px'; }
      var on = menu.querySelector('.on'); if (on) on.scrollIntoView({ block: 'nearest' });
    }
    function caretTo(n, end) { var c = D.createRange(); c.selectNodeContents(n); c.collapse(!end); var s = getSelection(); s.removeAllRanges(); s.addRange(c); }
    function merged(label, fn) { var n0 = undoStack.length; fn(); if (undoStack.length > n0 + 1) { var parts = undoStack.splice(n0), re = [], un = []; parts.forEach(function (p) { re = re.concat(p.redo); }); parts.reverse().forEach(function (p) { un = un.concat(p.undo); }); undoStack.push({ redo: re, undo: un, label: label }); } }
    function apply(it) {
      if (!st || !edit) return close(); var s = getSelection(), root = edit.root, block, A = it[5];
      if (st.manual) { block = st.block; block.innerHTML = '<br>'; caretTo(block); }
      else { var r = D.createRange(); r.setStart(st.node, st.off); r.setEnd(s.anchorNode, s.anchorOffset); r.deleteContents(); block = blockIn(s.anchorNode, root); }
      close();
      var empty = !block.textContent.replace(/[​\s]/g, '') && !block.querySelector('img,input,table,hr');
      if (empty && block !== root && !block.querySelector('br')) block.appendChild(D.createElement('br'));
      if (A.md != null || A.key) {
        if (block === root) return;
        var fake = function (k) { return { key: k, preventDefault: function () {}, stopPropagation: function () {} }; };
        if (block.tagName === 'LI' && A.md !== '[]') { caretTo(block); mdKey(fake('Backspace')); block = blockIn(getSelection().anchorNode, root); if (block === root || block.tagName === 'LI') return; } // 列表里的一条：先退回普通的一段
        if (A.md === '') { caretTo(block, true); fmtText('p'); }
        else { caretTo(block); D.execCommand('insertText', false, A.key || (A.md + ' ')); if (A.key) mdKey(fake('Enter')); else mdBlock(); }
        var s2 = getSelection(), b2 = s2.rangeCount && root.contains(s2.anchorNode) ? blockIn(s2.anchorNode, root) : null; if (b2 && b2 !== root && !A.key) caretTo(b2, true);
        histPush(); ui.draw(); return phDraw();
      }
      if (A.ins === 'img') return ui.pickImg();
      var mark = empty && block !== root ? block : null, made = null;
      merged('插入', function () {
        insertThing(A.html ? 'html' : A.ins, A.html); made = sel;
        if (mark && D.contains(mark) && modelOf(mark) && !mark.textContent.replace(/[​\s]/g, '')) run([{ t: 'remove', id: idOf(mark) }], '插入');
      });
      if (made && D.contains(made) && A.html) { // 放进去以后光标落在里面第一处字上，直接打字就换掉示例文字
        var leaf = [made].concat([].slice.call(made.querySelectorAll('*'))).filter(function (x) { return tagged(x) && isTextLeaf(x) && x.textContent.trim() && !x.closest('figure,[data-chart],svg'); }); leaf = leaf.filter(function (x) { return /^(P|H[1-6]|LI|SUMMARY|TD|TH)$/.test(x.tagName); })[0] || leaf[0];
        if (leaf) { startEdit(editRootFor(leaf, false)); selectAllIn(leaf); }
      }
    }
    function key(e) {
      if (!st || menu.hidden) return false; var n = st.list.length;
      if (e.key === 'Escape') { close(); e.preventDefault(); e.stopPropagation(); return true; }
      if (!n || e.isComposing || e.keyCode === 229) return false;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { st.idx = (st.idx + (e.key === 'ArrowDown' ? 1 : n - 1)) % n; render(); e.preventDefault(); e.stopPropagation(); return true; }
      if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); e.stopPropagation(); apply(st.list[st.idx]); return true; }
      return false;
    }
    menu.addEventListener('pointerdown', function (e) { e.preventDefault(); });
    menu.addEventListener('click', function (e) { var b = e.target.closest('button'); if (b && st) apply(st.list[+b.dataset.i]); });
    menu.addEventListener('mousemove', function (e) { var b = e.target.closest('button'); if (b && st && +b.dataset.i !== st.idx) { st.idx = +b.dataset.i; [].forEach.call(menu.querySelectorAll('button'), function (x) { x.classList.toggle('on', x === b); }); } });
    D.addEventListener('input', function (e) { if (!edit || e.target !== edit.root) return; if (st) update(); else if (!e.isComposing && /[\/／、]$/.test(e.data || '')) tryOpen(); phDraw(); }, true);
    D.addEventListener('compositionend', function () { setTimeout(function () { if (st) update(); else tryOpen(); phDraw(); }, 0); }, true);
    D.addEventListener('selectionchange', function () { if (st) update(); phDraw(); });
    W.addEventListener('pointerdown', function (e) { if (st && !inUI(e)) close(); }, true);
    W.addEventListener('scroll', function () { if (st) render(); phDraw(); }, { passive: true, capture: true });

    function phDraw() { // 光标所在的空段落里：淡淡地提示能打什么
      var b = null;
      if (edit && !st && !presenting && D.contains(edit.root) && !/^(TD|TH)$/.test(edit.root.tagName) && !freeAt(edit.root)) {
        var s = getSelection();
        if (s.rangeCount && s.isCollapsed && edit.root.contains(s.anchorNode)) { var x = blockIn(s.anchorNode, edit.root);
          if (x !== edit.root && /^(P|DIV|H[1-6])$/.test(x.tagName) && !x.closest('td,th,li,blockquote,pre,figure') && !x.textContent.replace(/[​\n]/g, '') && !x.querySelector('img,input,hr,table')) b = x; }
      }
      if (!b) { ph.hidden = true; return; }
      var r = rectOf(b), c = cs(b); ph.hidden = false; ph.textContent = /^H/.test(b.tagName) ? '标题' : '输入文字，或者打「/」插入标题、表格、图片…';
      ph.style.cssText = 'left:' + r.left + 'px;top:' + r.top + 'px;width:' + r.width + 'px;height:' + r.height + 'px;padding:' + c.paddingTop + ' ' + c.paddingRight + ' ' + c.paddingBottom + ' ' + c.paddingLeft + ';font:' + c.font + ';line-height:' + c.lineHeight + ';letter-spacing:' + c.letterSpacing + ';text-align:' + c.textAlign;
    }
    function draw() { // 加号跟着块左边的把手走
      var g = ui.gripEl, gb = sroot.querySelector('.grip'), top = g && D.contains(g) && !gb.hidden && !presenting && !freeAt(g) ? g : null;
      if (!top) { plus.hidden = true; return; }
      plus.hidden = false; plus.style.left = (parseFloat(gb.style.left) - 21) + 'px'; plus.style.top = gb.style.top;
    }
    plus.addEventListener('pointerdown', function (e) { e.preventDefault(); e.stopPropagation(); });
    plus.addEventListener('click', function () {
      var g = ui.gripEl; if (!g || !D.contains(g) || !modelOf(g)) return; commitEdit();
      var doc = g.closest(DOC_SEL), b = g; while (doc && b.parentElement && b.parentElement !== doc && tagged(b.parentElement) && !isFlowBox(b.parentElement)) b = b.parentElement;
      var blank = /^(P|DIV)$/.test(b.tagName) && !b.textContent.replace(/[​\s]/g, '') && !b.children.length, target = b;
      if (!blank) { var mb = modelOf(b), n = parseIn(M, '<p><br></p>'); freshIds(n); run([{ t: 'insert', html: n.outerHTML, pid: idOf(mb.parentNode), nid: nextTaggedId(mb) }], '加一段'); target = liveOf(idOf(n)); }
      if (!target) return; startEdit(editRootFor(target, false)); caretTo(target); openFor(target);
    });
    function exitKey(e) { // 高亮块里：在最后的空行上再按回车，出到下面（像飞书）
      if (!edit || e.key !== 'Enter' || e.shiftKey || e.isComposing || e.keyCode === 229) return false; var s = getSelection(); if (!s.rangeCount || !s.isCollapsed) return false;
      var b = blockIn(s.anchorNode, edit.root), box = b.closest ? b.closest('[data-callout]') : null; if (!box || box === b) return false; var inside = !edit.root.contains(box) || box === edit.root; // 正在改的就是这个高亮块里面
      if (b.textContent.replace(/[\u200b\s]/g, '') || b.querySelector('img,input') || b.nextElementSibling || !b.previousElementSibling) return false;
      if (inside) { e.preventDefault(); e.stopPropagation(); b.remove(); commitEdit(); var mb = modelOf(box); if (!mb) return true; var n = parseIn(M, '<p><br></p>'); freshIds(n);
        run([{ t: 'insert', html: n.outerHTML, pid: idOf(mb.parentNode), nid: nextTaggedId(mb) }], '加一段'); var l = liveOf(idOf(n)); if (l) { startEdit(editRootFor(l, false)); caretTo(l); } phDraw(); return true; }
      var p = el(D, 'p'); p.appendChild(D.createElement('br')); box.after(p); b.remove(); caretTo(p); e.preventDefault(); e.stopPropagation(); histPush(); ui.draw(); phDraw(); return true;
    }
    function isFlowBox(p) { return p.matches(DOC_SEL) || /^(SECTION|ARTICLE|MAIN|BODY)$/.test(p.tagName); }
    function layouts() { return [].map.call(D.querySelectorAll('template[data-oe-page]'), function (t) { return { name: t.getAttribute('data-oe-page') || '版式', html: t.innerHTML.trim() }; }).filter(function (x) { return x.html; }); }
    return { key: key, exitKey: exitKey, draw: draw, close: close, layouts: layouts, open: function () { return !!st; } };
  })();
  function refreshAll() { drawLinks(); ui.draw(); ui.bar(); }

  /* ---------- 启动 ---------- */
  function boot() {
    D.documentElement.appendChild(ui.host);
    var css = el(D, 'style', { 'data-oe-gen': '' });
    css.textContent =
      'html.oe-present,html.oe-present body{overflow:hidden!important;background:#000!important}' +
      'html.oe-present body{visibility:hidden}' +
      'html.oe-present .oe-cur{visibility:visible;position:fixed!important;left:50%!important;top:50%!important;margin:0!important;translate:none!important;transform:translate(-50%,-50%) scale(var(--oe-pk,1))!important;transform-origin:center!important;z-index:2147483000}' +
      'html:not(.oe-present) [data-oe] img{-webkit-user-drag:none}' +
      'svg[data-from][data-to]{pointer-events:none}' +
      'html.oe-present [data-at]{transition:opacity .8s cubic-bezier(.2,.8,.2,1),scale 1s cubic-bezier(.2,.8,.2,1),filter .8s}' +
      'html.oe-present [data-play~=drag],html.oe-present [data-demo^=drag]{cursor:grab;touch-action:none;user-select:none}html.oe-present .oe-hold{cursor:grabbing}' +
      'html.oe-present [data-play~=edit],html.oe-present [data-demo^=type]{cursor:text}' +
      'html.oe-present .oe-typing,html.oe-present [contenteditable]:focus{outline:2px solid var(--accent,#2563eb);outline-offset:4px;border-radius:4px}' +
      'html.oe-present .oe-wait{opacity:0!important;scale:.94;filter:blur(12px);pointer-events:none}' +
      '[data-click],[role=button]{cursor:pointer}' +
      '::highlight(oe-find){background:#fde047;color:#111}::highlight(oe-find-cur){background:#fb923c;color:#111}[data-notes]{display:none!important}' +
      '[data-oe]:is(td,th):empty::after{content:"\\200b"}' +
      '.oe-film{position:fixed;left:0;top:0;bottom:0;width:176px;overflow-y:auto;overflow-x:hidden;background:rgba(246,247,249,.94);backdrop-filter:blur(10px);border-right:1px solid rgba(0,0,0,.08);z-index:2147482000;padding:12px 0 80px;box-sizing:border-box;font:12px/1.3 system-ui,sans-serif;color:#6b7280;user-select:none;-webkit-user-select:none;text-align:left}' +
      '.oe-thc,.oe-thc *{animation:none!important;transition:none!important}' +
      '.oe-th{display:flex;gap:7px;padding:5px 10px 5px 6px;cursor:pointer;align-items:flex-start;border-radius:8px;margin:0 4px}.oe-th:hover{background:rgba(0,0,0,.05)}' +
      '.oe-thn{width:18px;flex:none;text-align:right;padding-top:2px;font-variant-numeric:tabular-nums}.oe-thb{position:relative;overflow:hidden;border-radius:4px;box-shadow:0 0 0 1px rgba(0,0,0,.14);background:#fff;flex:none;pointer-events:none}' +
      '.oe-th.on{background:rgba(37,99,235,.1)}.oe-th.on .oe-thb{box-shadow:0 0 0 2px #2563eb}.oe-th.on .oe-thn{color:#2563eb;font-weight:700}.oe-th.dropb{box-shadow:0 -2px 0 #2563eb}.oe-th.dropa{box-shadow:0 2px 0 #2563eb}' +
      '.oe-fadd{all:unset;display:block;box-sizing:border-box;margin:10px 12px 0 35px;padding:7px 0;width:130px;text-align:center;border:1px dashed rgba(0,0,0,.25);border-radius:6px;cursor:pointer;color:#6b7280;font-size:12px}.oe-fadd:hover{border-color:#2563eb;color:#2563eb}' +
      'html.oe-present .oe-film{display:none}html.oe-present.oe-black .oe-cur,html.oe-present.oe-white .oe-cur{visibility:hidden!important}html.oe-present.oe-white,html.oe-present.oe-white body{background:#fff!important}html.oe-still .oe-cur,html.oe-still .oe-cur *,html.oe-still .oe-cur *::before,html.oe-still .oe-cur *::after{animation-duration:.001s!important;animation-delay:0s!important;animation-iteration-count:1!important;transition-duration:.001s!important;transition-delay:0s!important}' +
      '[data-oe][contenteditable=true]{outline:none}';
    D.head.appendChild(css);
    claimAll(); fitPages(); drawLinks(); ui.status();
    if (/^https?:$/.test(location.protocol)) fetch(location.pathname + '?oe-rev=1').then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { if (j && j.oeRev) ST.rev = j.oeRev; }).catch(function () {}); // 记下打开时是哪一版，保存时好知道有没有被别人改过
    W.addEventListener('resize', function () { filmSync(); drawLinks(); ui.draw(); docSync(); });
    filmSync(); docSync(); setTimeout(filmLater, 900); setTimeout(filmLater, 2600);
    var hasLinks = !!D.querySelector('svg[data-from][data-to]');
    var tkKey = '', tkN = 0, rk = function (e) { if (!e || !e.getBoundingClientRect) return ''; var r = e.getBoundingClientRect(); return (r.left | 0) + ',' + (r.top | 0) + ',' + (r.width | 0) + ',' + (r.height | 0); };
    var tick = function () { // 选中的东西、正在改的字、悬停的块：位置变了才重画（以前是每帧都画）
      if (sel || edit || hover || ui.gripEl || (TB && TB.busy())) {
        var k = [rk(sel), edit ? rk(edit.root) : '', rk(hover), rk(ui.gripEl), multi.length, scrollX, scrollY, innerWidth, innerHeight, lastXY ? lastXY.join() : ''].join('|');
        if (edit) { var sg = getSelection(); if (sg.rangeCount) k += '|' + rk(sg.getRangeAt(0)); }
        if (multi.length > 1) k += '|' + multi.map(rk).join(';');
        if (drag || (TB && TB.busy())) k += '|' + Math.random(); // 正在拖、表格把手在场：每帧都画
        if (k !== tkKey || ++tkN > 30) { tkKey = k; tkN = 0; ui.draw(); }
      } if (hasLinks && !D.hidden) drawLinks(); requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
    setTimeout(drawLinks, 300); setTimeout(drawLinks, 1200);
    if (D.fonts && D.fonts.ready) D.fonts.ready.then(drawLinks);
    // 给「整块交还给网页」的区域用：网页自己的程序把那一块改好了，告诉编辑功能「以页面上现在的样子为准」，记进文件、能撤销
    function commitLive(elm, label) {
      if (!tagged(elm)) return false; var m = modelOf(elm); if (!m) return false;
      var seen = {};
      [].slice.call(elm.querySelectorAll('*')).forEach(function (c) { if (c.closest('[data-oe-gen]')) return; var id = idOf(c); if (!id || seen[id]) c.setAttribute('data-oe', id = String(++ST.next)); seen[id] = 1; REG[id] = c; });
      var tmp = elm.cloneNode(true); cleanForModel(tmp);
      var after = tmp.innerHTML, before = m.innerHTML; if (after === before) return false;
      m.innerHTML = after;
      record([{ t: 'inner', id: idOf(elm), val: after }], [{ t: 'inner', id: idOf(elm), val: before }], label || '改内容');
      return true;
    }
    W.__oe.api = { commit: commitLive, isDirty: function () { return dirty || !!edit; }, serialize: serialize, model: M, undo: undo, redo: redo, select: function (e) { select(e); }, save: save };
  }
  if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', boot); else boot();
})();
