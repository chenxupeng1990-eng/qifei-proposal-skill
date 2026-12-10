# v0.4 工程化自动化工具参考

本文件汇总 `qifei-proposal-v2` 新增的 5 套实用工程脚本，按需调用，不增加前序阶段的常驻上下文负担。

## 1. 语义 `slide_key` 与 DOM 动效锚点提取

- **脚本**：`scripts/extract_motion_anchors.mjs` + `scripts/build_presenter_html.py`
- **用途**：解耦展示页码（`P28`）与业务逻辑标识（`slide_key`），并自动从 HTML 页面中的 `[data-motion-anchor]` 元素提取 1920×1080 精确坐标，避免删插页或改文案后动效定位偏移。
- **用法**：
  ```bash
  node scripts/extract_motion_anchors.mjs <项目目录> deck/chapters/*.html --out exports/motion-anchors.json
  python3 scripts/build_presenter_html.py --project <项目目录> --manifest exports/manifest.json --anchors-json exports/motion-anchors.json --out exports/presenter.html
  ```
- **运行时钩子**：`window.__qifeiPresenter` 提供 `currentSlide()`、`isKey(k)`、`getAnchor(name)`、`goToKey(k)`、`onSlideChange(fn)`；页内分步用 `registerStepper(k, {steps, setStep})`、`currentStep()`；动效开关用 `isMotionOn()`、`onMotionToggle(fn)`。

## 2. 离线 HTML 讲解台一等闭环

- **脚本**：`scripts/closeout_presenter.py`（配合 `init_project.py --deliverable-format presenter_html` 与 `validate_project.py`）
- **用途**：当 Owner 确认仅以离线 HTML 讲解台交付（不导出 PPTX）时，无需凑 PPTX `assembly-ready` 与飞书讲稿链接即可完成 `export` 阶段门禁闭环，同时严格保留 Owner `final_assembly` 审批权威。
- **用法**：
  ```bash
  python3 scripts/closeout_presenter.py \
    --project <项目目录> \
    --html exports/demo_presenter.html \
    --notes content/speaker-notes.md \
    --layout-report reviews/visual/LAYOUT-CHECK.json \
    --term-guard content/term-guard.json \
    --approved-by "<Owner>" --record-id "<APPROVAL-ID>" --advance-to-export
  ```

## 3. P0 / P2 分级版面与破图检测

- **脚本**：`scripts/check_page_layout.mjs`
- **分级规则**：
  - **P0（阻断，`problems` & `p0`）**：越界、省略号截断（`text-overflow: ellipsis`）、容器溢出裁切、破图（`naturalWidth === 0`）、压住保护区、孤字尾行、Logo 槽位偏移。
  - **P2（建议，`p2`）**：非纯色卡片/徽章/SVG 区域的底图压纹理、字号不在字号表、左缘微偏（3–14px）。纯色不透明卡片及 SVG 图表标签自动豁免压纹理误报。
- **严格模式**：加 `--strict` 参数时，P2 同样返回非零退出码。

## 4. 全案口径守门表与单源双语校验

- **脚本**：`scripts/check_terms_and_bilingual.py`
- **用法**：
  ```bash
  # 口径守门（禁词 / 必含词 / 指定页数字锚点）
  python3 scripts/check_terms_and_bilingual.py --project <项目目录> --term-guard content/term-guard.json

  # 单源双语校验 + 编译双语讲解台 manifest
  python3 scripts/check_terms_and_bilingual.py --project <项目目录> --bilingual-check --emit-presenter-manifest exports/bilingual-manifest.json

  # 双目录镜像中/英一致性校验（页数、页序、slide_key、英文零残留汉字）
  python3 scripts/check_terms_and_bilingual.py --project <中文项目目录> --en-project <英文项目目录>
  ```

## 5. 财务单真源一源多出 & 祈飞 6 套商业图表组件

- **财务单真源**：`scripts/financial_sync.py`
  - 读取 `content/financial-model.json`，自动将法定销项增值税率换算为含税售价占比（`vat / (1 + vat)`），确定性计算各渠道 GP1 / GP2 / GP3 / EBT，一次同步输出计算 JSON、三渠道 GP 漏斗 HTML/SVG、讲稿数字摘要块及活公式 Excel（`--out-excel`，需 `openpyxl`）。
  ```bash
  python3 scripts/financial_sync.py \
    --model content/financial-model.json \
    --out-json content/financial-computed.json \
    --out-html deck/components/gp-funnel.html \
    --out-notes content/financial-notes-block.md \
    --out-excel exports/financial-model.xlsx
  ```
- **6 套商业图表组件**：`scripts/chart_components.py`（自动读取 `deck/design-tokens.json` 色盘，全部内置 `data-motion-anchor`）
  1. `gp_funnel_3col`：三渠道 GP1→GP2→GP3 漏斗
  2. `five_year_combo`：五年堆叠柱状 + 同比增速双轴折线
  3. `price_tier_bars`：100% 价格带堆叠对比条
  4. `imc_four_step`：节点 IMC 四步推进节奏轴
  5. `logo_matrix`：4×3 / 5×2 渠道或品牌 Logo 墙
  6. `consensus_three_cards`：三栏合作共识卡（支持高亮谈判诉求条）
