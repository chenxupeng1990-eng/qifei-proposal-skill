# DESIGN.md与设计令牌合同

设计校准通过后，将确认结果编译为 `DESIGN.md` 和 `deck/design-tokens.json`。

## 必须固定

- 品牌来源ID、Logo规则和安全区；Logo 槽位写成具体数值（位置、宽度、安全区 px），用 `brand_visual.logo_overlay` 登记的透明文件，并编译进 `design-tokens.json` 的 `logo: {file, slot: {x, y, w}}`；
- 网格（列数、列距）、安全区和页码／来源位置的具体 px；
- 字号表（封面、章节、内容标题、核心数字、正文、来源各层级的 px 与行高）和字号下限与拆页触发；同时编译进 `design-tokens.json` 的 `type_scale`（每级 `{px, line_height}`，至少 4 级，含 `title`、`body`、`source`）。`check_page_layout.mjs` 会报出不在字号表里的字号和偏离槽位的 Logo（页面上的 Logo 元素加 `data-logo`）。放不下时改写或拆页，不临时缩字；
- 受保护文字区的位置与画面占比（%），以及"先生图、后由 HTML 编排"的做法；
- 文字层组件：标题组、编号列表、数据行、信息带／遮罩、卡片、章节标记、来源，各自的样式；
- 分批生成规则（每批 3–5 页，先看单页和整章 montage）；
- 母版清单与视觉 QA 清单（孤字、对齐、文字压纹理、越界、层级）。

文字层组件由 `python3 scripts/build_components.py <项目目录>` 从 `design-tokens.json` 编译成 `deck/components.css`（每个字号层级一个 `.q-<层级>` 类，Logo 槽位为 `.q-logo`）。页面用这些类，不自己写字号和 Logo 位置；改字号或 Logo 只改 tokens 再重新编译，全部页面一起变。`review_hooks.py inject` 会自动给页面加上这份样式。

字体按 [font-sets.md](font-sets.md) 处理：品牌没有官方字体时，按场景选一套字体套，用 `font_sets.py apply` 写进 `design-tokens.json`（`font_set` 与 `fonts` 的 `display`、`body`、`latin`、`numeric`、`mono`），页面定稿后用 `font_sets.py embed` 按实际用字生成子集并嵌入 `components.css`。

以上各项必须写出具体数值或规则，`validate_project.py` 会逐项检查，只写标题不算。模板见 `assets/project-template/DESIGN.md`。

- 色彩职责、字体、字号与间距尺度；
- 图形母题、材质、光向、镜头和产品融合方式；
- 网格、安全区、组件语法与最小可读标准；
- 首页、目录、章节页、内容页和结尾页系统；
- 统一 `visual_family_id`；
- Image2使用范围、提示词去标识化和资产审批规则；
- 页面路线：全部正式页为“整页 Image2 设计底图＋HTML 文字层”，写明各类页面底图的构图、文字区和明暗规则；不得为任何页面类型开纯 HTML 或配图框例外（单页例外只能由 Owner 逐页批准）；
- 母版清单：每类页面（封面、目录、章节、数据、产品、流程、内容样张、结尾等）对应哪张已确认的校准页，正式页底图以它为 Image2 参考图生成；
- 透明PNG槽位、Alpha、锚点、边界与禁止遮挡区；
- 低／中／高密度预算和必须拆页的条件。

## 必须保留弹性

- 正文页列数与媒体比例；
- 模块组合、留白和强调方式；
- 章节属性对应的摄影、材质和构图变量；
- 内容关系决定的图表、流程、场景、工作件和Demo载体。

一致性不等于重复同一版式。所有变化必须仍可回溯到同一视觉家族和版式语法。

## 版本规则

- `DESIGN.md` 与 `design-tokens.json` 使用同一个 `design_version`；
- 公共令牌或组件改变时，全部下游页面过期；
- 单页内容修改只重建受影响页及必要转场；
- 正式页面资产必须引用当前设计版本和视觉家族。
