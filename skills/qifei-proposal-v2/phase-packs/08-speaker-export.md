# 阶段包 08｜最终讲稿、QA与拼装

## 当前目标

基于最终批准页面生成逐页讲稿，完成全案QA并一次性拼装交付。

## 必须读取

- [../references/content-and-speaker.md](../references/content-and-speaker.md)
- 导出时读取 [../references/html-editor-and-editable-pptx.md](../references/html-editor-and-editable-pptx.md)；项目用了字体套时另读 [../references/font-sets.md](../references/font-sets.md) 第 4 节，导出前运行 `font_sets.py embed`，交付可编辑 PPTX 时附 `font_sets.py pack` 的字体包。
- 导出或拼装时再读取 [../references/workflow.md](../references/workflow.md) 的页面确认与交付部分。
- 当 Owner 选择交付 **HTML 离线讲解台**或开启**分层动效增强**时，读取 [../references/presenter-html-and-motion.md](../references/presenter-html-and-motion.md)。
- 当 Owner 选择交付**连续空间叙事大卷（真物理视差一镜画廊）**时，读取 [../references/continuous-spatial-gallery.md](../references/continuous-spatial-gallery.md) 并调用 `scripts/build_spatial_gallery.py`。
- 需要口径守门、双语一致性校验、财务一源多出或商业图表组件时，按需读取 [../references/v04-automation-tools.md](../references/v04-automation-tools.md)。

## 讲稿门禁

- 全部正式页面已确认。
- 最终页序、页数、标题和批准PNG已锁定。
- 一次性按最终顺序生成全案讲稿并写入飞书。
- 每页讲稿对应最终页码、slide_id、标题和画面。
- 页面换序、拆合或核心内容变化使对应讲稿和相邻转场失效。
- 模块任务仅在 `deliverable_level=export` 且Owner明确要求时生成模块讲稿；否则不为满足流程而生成。

## 最终核对（只查低级错误）

内容质量由全稿审查和 Owner 逐页确认负责，视觉质量由逐页生产检查、独立视觉审查和 Owner 页面确认负责，这里不再重做全面的内容 QA 和视觉 QA。讲稿之后只做一次低级错误核对：

1. 运行 `node scripts/check_page_layout.mjs <项目目录> <最终页面HTML>`：按 P0/P2 分级检测——P0 阻断项（孤字尾行、越界、省略号截断、容器溢出、破图、压保护区、Logo 偏移）必须清零；P2 建议项（非纯色卡片区的底图压纹理、字号表偏差、左缘微偏）写入报告供人工判断（传 `--strict` 时一并阻断）。
2. 若项目维护了口径守门表（`content/term-guard.json`）或中英双语版本，运行 `python3 scripts/check_terms_and_bilingual.py --project <项目目录> --term-guard content/term-guard.json`（及 `--bilingual-check` 或 `--en-project <英文目录>`），确认禁词清零、核心数字锚点对齐、英文版零未翻译汉字残留。
3. 通读全部页面查错别字，然后运行 `python3 scripts/final_check.py <项目目录> --proofread "<通读结果>"`：页数与页序、拼装准备库与讲稿页序一致、每页上屏文字与冻结母稿逐行一致（缺字、多字都报错）、版面测量结果（仅以 P0 阻断）。
4. 导出后运行 `python3 scripts/final_check.py <项目目录> --pptx exports/<可编辑PPTX>`，确认 PPTX 原生文字与母稿逐行一致。

核对不通过就回到对应页面修改；`final_check` 不是 Owner 批准，最终拼装仍需 Owner 明确批准。

## 导出

只有Owner明确确认“全部内容确认，开始拼装”后，才一次性输出PNG、PDF和图片型PPTX；增强型可编辑PPTX需额外坐标与渲染QA。

- 基础交付：PNG、PDF、图片型PPTX。`export_deck.mjs` 同时输出 `exports/proposal-vector.pdf`：HTML 页从审定时的 HTML 直接打印，文字是矢量、可选中，放大不糊；整页生图页和审定后 HTML 有改动的页用审定 PNG。对外发送优先给矢量版。
- 增强交付：基础交付加原生文字层的半可编辑PPTX。
- 讲解台交付（与 PPTX 并列的一等闭环路径；Owner 选定 HTML 为最终演示版本时启用）：按 [../references/presenter-html-and-motion.md](../references/presenter-html-and-motion.md) 运行 `python3 scripts/build_presenter_html.py` 输出单文件离线讲解台 HTML；若不再导出 PPTX，可设置 `deliverable_format="presenter_html"` 并运行 `python3 scripts/closeout_presenter.py --project <项目目录> --html exports/<讲解台>.html --approved-by <Owner> --record-id <ID> --advance-to-export` 直接在 `validate_project.py` 中闭环。
- 可改版 HTML（Owner 或客户要在交付后自己改字、直接放映时）：运行 `python3 scripts/build_editable_deck.py build <项目目录>`，输出 `exports/proposal-editable.html`，带讲稿和放映。别人改过的文件拿回来，先运行 `build_editable_deck.py diff <项目目录> <文件>`，把改动同步回母稿和源 HTML 再重新核对。规则见 `html-editor-and-editable-pptx.md`「可改版HTML」。
- 不承诺：图表、复杂SVG、场景主视觉和Image2图像全部转为PowerPoint原生可编辑对象。

交付完成、向 Owner 汇报文件位置时，运行 `python3 scripts/star_prompt.py --project <项目目录>`：有输出就把这一句原样附在汇报末尾，没有输出就什么都不说（每个项目只提一次）。用户说“别再提 star”时运行 `star_prompt.py off`。这句话只出现在对话里，不写进任何交付物。

增强交付必须依次完成布局捕获、PPTX编译和PPTX验证；验证报告为 `PASS` 后才可交付。PPTX只作为交付副本，正式改版仍回到HTML生产源。
