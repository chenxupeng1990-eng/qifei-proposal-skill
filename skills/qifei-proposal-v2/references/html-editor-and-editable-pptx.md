# HTML校稿与可编辑PPTX交付合同

本文件是V2中浏览器校稿、源文件回写和半可编辑PPTX导出的唯一权威合同。它把已经存在的HTML编辑器与PPTX编译器接入正式生产链，不新增第二套页面真相。

## 生产链

> Image2资产 → HTML组版 → 浏览器校稿 → 回写HTML/CSS → 固定画布QA → 页面确认 → 捕获可编辑布局 → 编译PPTX → 验证PPTX

HTML始终是视觉生产源。浏览器暂存、校稿JSON、评审PNG和PPTX都是派生产物，不能反向覆盖飞书内容权威或已批准页面。

## 浏览器校稿

正式章节HTML接入 `$ppt-html-calibration-editor`，只开放需要人工校准的文字和图片。接入由 `scripts/review_hooks.py inject` 完成（复制编辑器到 `deck/review-editor/`、加载样式和 loader、给文字补 `data-edit-id`），Agent 不手写这些挂钩；`review_hooks.py check` 检查是否漏掉：

- 单页编辑：`?edit=1&capture=<slide-id>`；
- 全案文字校稿：`?edit=all`；
- 干净截图：`?capture=<slide-id>`，不得出现编辑器DOM；
- 编辑状态导出为JSON后，由Agent回写HTML/CSS和正式图片文件，再重新渲染。Owner 的修改意见不走导出 JSON，走工作台设计评审页的框选评论（见 draft-studio.md「设计评审」）。

浏览器本地保存只用于修改循环，不是生产源，也不等于页面确认。页面进入拼装准备库前，必须以回写后的HTML重新通过1920×1080检查。

## 可改版HTML（交付后还能改，也能直接放映）

Owner 或客户在比稿前、讲的时候临时改字，用这一份。它在最终拼装批准之后生成，不进生产链，也不替代审定页面。

```bash
python3 scripts/build_editable_deck.py build <项目目录>        # 输出 exports/proposal-editable.html
python3 scripts/build_editable_deck.py diff <项目目录> <改回来的HTML>
```

- 内容：按最终页序把每页放进一个文件。审定后没改过的 HTML 页保留为可改的文字；整页生图页和审定后 HTML 有改动的页用审定 PNG（和 `proposal-vector.pdf` 的取法一样）。图片、字体都嵌在文件里；讲稿取自 `content/speaker-notes.md`（`## <slide_id>` 开头的小节）。不同来源 HTML 的样式各自隔离，不会互相覆盖。
- 编辑器：内嵌 `assets/web-office/office.js`（开源项目 web-office，MIT）。双击改字，点选后可拖动、改大小和颜色；Ctrl+S 存回原文件（Chrome / Edge 第一次会问存到哪，其他浏览器下载一份改好的）。地址后加 `?oe=off` 打开就是不带编辑器的干净页面。
- 放映：点右上角「▶ 放映」从第一页放，「从当前页」从屏幕中间这一页放（F5 / Shift+F5 也行，但在有的浏览器里会变成刷新，交付说明里只教按钮）；按钮放映时自动隐藏，不会存进文件。S 在画面上叠出讲稿，C 打开演讲者窗口。它就是可以改字的讲解台；需要双语切换、计时器、分层动效时仍用 `build_presenter_html.py` 的讲解台（那一份的页面是审定 PNG，只能改讲稿）。
- 改回来以后：拿到别人改过的文件，先运行 `diff`。它对照交付时记下的基线（`deck/editable-html/baseline.json`），逐页列出文字、讲稿和版式改动，增删页和换序也会列出。文字和讲稿改动由 Agent 同步回母稿和页面源 HTML，再重新过页面检查和 `final_check.py`；不要拿改回来的文件直接覆盖源文件，也不能把它当成 Owner 对页面的确认。
- Windows：生成和对照在 Windows 上同样可用（带 BOM、CRLF 的文件和反斜杠图片路径都认）。可改版按文字渲染，用的是打开它那台电脑的字体：页面字体里有 Mac 专有字体（苹方、-apple-system 等）时，`build` 会提示，Windows 上会换成微软雅黑、Arial 等，换行可能变化，发给 Windows 用户前先在 Windows 上打开看一遍；需要各处完全一致的场合给矢量 PDF。
- 交付说明里写清楚：这是可改副本，正式改版仍回到母稿和源 HTML。

## 两种PPTX交付

### 图片型预览PPTX

每页使用批准PNG，视觉最稳定，适合预览、归档和不需要现场改字的交付。

### 增强型可编辑PPTX

增强型输出采用“视觉底图＋原生文字层”：

- Image2主视觉、复杂CSS、装饰、图表和场景合并在视觉底图；
- 标题、正文、指标、卡片文字、页脚来源等支持范围内的内容重建为PowerPoint原生文字层；
- 不承诺复杂图表、SVG、Image2场景和所有装饰对象原生可编辑；
- PPTX是交付副本，后续正式改版仍回到HTML生产源。

## 必跑命令

在 `skills/qifei-proposal-v2/` 目录运行：

```bash
npm run editable:capture -- <项目目录>
npm run editable:compile -- <项目目录>
npm run editable:validate -- <项目目录>
```

默认产物：

- `deck/editable-layout/editable-layout-manifest.json`
- `deck/editable-layout/backgrounds/*.png`
- `exports/proposal-editable.pptx`
- `exports/proposal-editable.report.json`
- `exports/proposal-editable.validation.json`

只有 `proposal-editable.validation.json` 为 `PASS` 时，增强型PPTX才能交付。源HTML、`deck-spec.json`、内容冻结ID、设计版本或背景哈希发生变化后，必须重新捕获、编译和验证。

## 当前原生文字范围

布局捕获器默认识别：页眉标签、主副标题、正文、项目符号、卡片、指标、步骤、引语和页脚来源。新增HTML组件如需在PPTX中可编辑，必须先扩展捕获选择器并补测试；未进入选择器的视觉内容保留在底图中。

## 交付QA

- 页数、顺序、`slide_id`、内容冻结ID和设计版本一致；
- 原生文字无缺失或篡改；
- 原生文字框与HTML测量坐标最大偏差不超过校验器阈值；
- PPTX备注包含页面锚点和冻结信息；
- 包内不泄露本地绝对路径；
- 在PowerPoint或WPS中抽查首页、章节页、密集内容页和结尾页的字体替代、换行与视觉对齐。
- 用了字体套的项目，先 `font_sets.py embed`（记下每个字重在 PowerPoint 里的字体名，编译时照写），再 `font_sets.py pack` 把字体文件、许可和安装说明放进 `exports/fonts/` 随 PPTX 交付；见 `font-sets.md` 第 4 节。
