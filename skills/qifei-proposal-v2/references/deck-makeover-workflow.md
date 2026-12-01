# 丑 PPT 升维重塑｜Lite 版工作流（`task_mode = deck_makeover` · v2）

本流程是 `qifei-proposal-v2` 中专为“把一份现有丑 `.pptx` / `.pdf` 升维成高定作品”设计的 **Lite 加速路线**。
核心定位：**不套任何固定风格模板，不降级配色高级感、内容载体匹配度与动效上限**；只通过「原稿全量拆包登记 + 定向 Grill Me 查漏补缺 + 快速还原母稿并重塑叙述/情绪曲线/最佳呈现载体」大幅提速前期内容定稿，从 `AGENTS.md` 往后 100% 对齐 `qifei-proposal-v2` 与 `proposal-ppt-production` 的审美与表达铁律。

> **动工视觉前必读**：[makeover-visual-taste-and-carriers.md](makeover-visual-taste-and-carriers.md)（反 AI 廉价感配色铁律 + 9 类表达对象与最佳呈现载体硬映射表 + 中英文字号与有效占版率底线）。

---

## 完整 8 步 Lite 路线图（对齐原版表达与视觉门禁）

对用户讲时合并成 6 步（与图文导览一致）：① 交原稿、拆包体检（表中 1）② 补问 4–6 个问题（2）③ 重塑叙事与母稿，Owner 确认（3、4）④ 视觉方向，Owner 选择（5）⑤ 母版校准，Owner 批准（6）⑥ 出页、对照与交付，Owner 放行（7、8）。

| 阶段 | 动作 | 核心产物 | 与 0-1 重提案的提速差异 & 对齐门禁 |
|---|---|---|---|
| **1. 拆包登记** | `ingest_ugly_pptx.py` 全量拆包源 `.pptx`/`.pdf` | `evidence/source-inventory.json`、`evidence/makeover/slides/S*.json`、`inputs/brand-official/SRC-IMG-*`、`assets/source/SRC-IMG-*`、`evidence/makeover-diagnosis.md` | 一秒落盘全部文本/表格/图/Logo/备注/数字锚点，**防长上下文必崩** |
| **2. 定向 Grill Me** | 基于丑病体检与资产缺口，向用户问清 4–6 个关键决策 | `content/proposal-brief.md`（受众、场合、学习/决策目标、语言与文案策略、禁用与必留项） | 只问原稿里缺失或冲突的问题，不做 0-1 泛泛访谈 |
| **3. 还原母稿 + 重塑叙事、情绪曲线与最佳载体** | 按章按需读取 `Sxx.json`，填写 `narrative-plan.json`（含 `expression_object`、`best_carrier`、`visual_carrier`、`visual_hammer`、`removal_test`、`belief_shift`、`next_tension`）并运行 `makeover_plan.py validate & compile` | `content/draft/proposal-draft.md`、`content/chapters/*.md`、`content/makeover/narrative-plan.md`、`deck/deck-spec.json`、`content/speaker-notes.md`、`evidence/calibration-production-check.md`（母版核验种子表） | 跳过 0-1 市场调研；**硬卡 8 道门禁**（论点、观点标题、非平坦情绪曲线、100% 原稿追溯、数字零丢失、连页防撞版、**表达对象↔最佳载体硬映射与移除测试**、认知推进） |
| **4. 确定项目 `AGENTS.md`** | 由 `makeover_plan.py compile` 写入 `AGENTS.md` 的 makeover 区块并由 Owner 确认；重新编译只更新该区块，Owner 手改过的母稿、讲稿、章节等生成文件不覆盖，新版本另存为 `*.compiled.*`（`--force` 才覆盖） | `AGENTS.md`（固化叙事主轴、情绪曲线、逐页最佳载体表、反 AI 配色纪律与资产总账） | 一键自动注入资产索引与载体契约，后续长流程零失忆 |
| **5. 定制专属视觉系统（反模板 + 反 AI 廉价配色）** | 按品牌基因 / 行业物理材质 / 演讲光环境，从零定义 3 套拉开视觉命题的方向（默认包含浅底编辑纸面为主调的呼吸方案，**严禁黑底蓝橙撞色线条**），真渲染代表页样张给 Owner 拍板 | `evidence/brand-visual-audit.md` + 3 套定制视觉方向代表页（整页生图底图 + HTML 精确层） | **不套预设皮肤**；**单一克制实体颜料强调色（60-30-10）**，杜绝赛博蓝橙/霓虹描边 |
| **6. 轻量校准母版 + 配色审计 + 固定 `DESIGN.md`** | Owner 选定方向后，产出 4–6 页关键页型母版并补全 `evidence/calibration-production-check.md`（核心内容 / 表达载体 / 排版理由 / 移除测试），运行 `check_palette_taste.py` 零 P0 后冻结 | `DESIGN.md` + `deck/design-tokens.json` + `evidence/calibration-production-check.md` | 完整保留母版生图参考、安全区、中英文字号底线与产品/Logo 铁律 |
| **7. 批量出设计 & 载体/排版双验收** | 按章出 16:9 HTML 页面（每页围绕各自最佳载体构图，**不同内容页不共用通用底图**，数据用 `chart_components.py` 精确矢量重绘），过 `check_page_layout.mjs` + `check_palette_taste.py` 清零 P0 | 定稿 HTML / PNG + `exports/makeover-before-after.html`（Before/After 对照板） | 保持高定图文融合、一页一载体与零溢出/零空盒标准 |
| **8. 补讲稿、动效打磨 & 导出交付** | 静态终稿确认后，补齐去 AI 腔终版讲稿；如需动效，严格按 [presenter-html-and-motion.md](presenter-html-and-motion.md) 执行「专属动效母题 → 《动效配置单》报 Owner 批准 → 1 页样张实机校准 → 全套动效与 12 帧视频锁底抽检 → 双屏离线讲解台」，并可选调用 `scripts/export_animated_pptx.py` 产出 1080p 翻页自动播放「会动的 PPTX」 | 离线双屏动效讲解台 HTML（`build_presenter_html.py` / `closeout_presenter.py`）+ 静态 PDF/PPTX + 可选 1080p 自动播放「会动的 PPTX」（`export_animated_pptx.py`） | 保持静态与动效双轨闭环：视频类动效须过 12 帧联络表与文字安全区锁底，HTML 与会动 PPTX 均保终帧可打印美学；交付静态 PPTX/PDF 前，和完整提案一样由独立评审 agent 对 `deck/assembly-ready` 定稿 PNG 做视觉评审（`visual_review`），`validate_project.py` 会拦截 |

---

## 与原版 `qifei-proposal-v2` 对齐的 5 条核心硬杠杠

0. **丑 PPT 改造「三不硬护栏」（由 `makeover_plan.py` + `check_palette_taste.py` 双重拦截）**：
   - **不丢核心信息**：数字、原生图表、关键平台图标、业务流节点与真实分类归属不得静默丢失；
   - **不脱离原视觉展示逻辑**：每页在 `narrative-plan.json` 声明 `source_visual_logic`，升维而非抛弃原稿有效心智模型（如上升阶梯轴、资金/货物流闭环、三层赋能架构）；
   - **不增加阅读压力（严禁退化为纯文字页）**：每页除页角 Logo 外必须拥有真实图像或结构化 SVG 图解/数据可视化载体（自动拦截 `TEXT_ONLY_SLIDE_REGRESSION`），上屏文字量严格压缩、扫描成本低于原稿。
1. **防 AI 廉价感配色铁律（由 `scripts/check_palette_taste.py` 自动拦截）**：
   - 严禁“深黑/深灰底 + 青/蓝 × 橙/铜”互补撞色线条、严禁霓虹紫青与发光阴影、严禁满屏 `1px` 彩框与胶囊标签；
   - 默认以**实体纸面/暖石膏浅底（65%–75%）+ 深色章节/高潮/收官（25%–35%）**建立明暗呼吸；
   - 全案只保留 **1 个**实体颜料级克制强调色，辅助数据用同色相明度阶 + 中性墨灰承担（客户官方 VI 明确双色时须登记 `official_brand_override: true`）。
2. **内容先匹配最佳呈现载体，再谈版式与视觉（由 `scripts/makeover_plan.py` 自动拦截）**：
   - 先定 9 类 `expression_object`（数据/比较/趋势/流程/系统/机制/场景/工作件/宣示），再按映射表选出唯一 `best_carrier` 与 `visual_hammer`，并写明具体 `removal_test`（拦截“让画面更好看/更有氛围”等装饰借口）；
   - 数据、对比、趋势严禁退化为纯文字卡片；场景严禁退化为表格；工作件必须展示真实样张；`statement` KV 占比严禁超过 35%；不同内容页严禁反复复用同一张通用氛围底图。
3. **长上下文绝不崩 & 事实零静默丢失**：
   - 原稿第一时间拆为单页 JSON + 稳定 ID（`SRC-IMG-*`、`SRC-TBL-*`、`SRC-FACT-*`），重塑与出页按 ID 按需调取，100% 原稿页与数字锚点可追溯，冗长背景优雅下沉进讲稿。
- **强视觉页必须带原素材参考融合生图**：凡是 T3 颠覆页及以产品/实物为核心视觉锤的页面，必须把拆包登记的真实产品/核心原素材（`SRC-IMG-*`）直接作为参考图送入生图，与场景一次性同光、同透视、带真实接触阴影与倒影融合生成，**严禁生成空底图后用 HTML 方框硬贴产品图**；出图后放大逐字核对包装文字与结构。
4. **字号与有效占版率硬底线**：
   - 中文正文 ≥ 22px（标题 ≥ 46px）、英文正文 ≥ 19–20px（标题 ≥ 44–46px）；信息页有效占版率 68–82%、混合页 62–78%，禁止单一连续无意义空白 > 8% 画布，禁止 `height: 100%` 空盒子套短文案。

---

## 运行依赖（macOS / Windows / Linux 通用）

- 必需：Python ≥ 3.9。`ingest_ugly_pptx.py`（拆 PPTX）、`makeover_plan.py`、`check_palette_taste.py`、`makeover_compare.py` 只用标准库。
- 按需安装（`python -m pip install <包名>`，Windows 也可用 `py -3 -m pip`）：
  - `python-pptx`：`export_animated_pptx.py` 必需（自带 lxml）；缺少时脚本报错退出并提示安装命令。
  - `Pillow`：登记图片宽高与透明通道；缺少时照常拆包，只是尺寸记为空。
  - PDF 原稿：`PyMuPDF`、`pypdf`、poppler 的 `pdftotext` 三者有一个即可；要连图一起拆，用 PyMuPDF 或 poppler 的 `pdfimages`。
  - Before 对照图：PPTX 原稿需要 LibreOffice（`soffice`）转 PDF，再由 poppler 的 `pdftoppm` 出图；Windows 需把两者加入 PATH，缺少时跳过对照图，不影响拆包。
