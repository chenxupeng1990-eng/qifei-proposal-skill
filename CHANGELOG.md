# Changelog

## 未发布（0.3.3 待改清单）

- 新增场景字体套（`references/font-sets.md`、`assets/font-sets/font-sets.json`）：五套免费可商用字体，按场景选——A 奢品时尚（思源宋 + Bodoni Moda）、B 东方雅致（站酷小薇竖排 + 思源宋 + Cormorant）、C 商业理性（HarmonyOS Sans + Inter Tight + IBM Plex Mono）、D 生活种草（马善政毛笔楷书标题 + 霞鹜文楷正文 + Instrument Serif）、E 潮流冲击（得意黑 + Unbounded）；品牌有官方字体时用品牌的。`scripts/font_sets.py`：`fetch` 取字体到本机缓存（已装的不下载，字体文件不进仓库）、`apply` 写进 `design-tokens.json`、`embed` 按页面实际用字做 woff2 子集并嵌入 `components.css`（报出标题字体缺的字）、`pack` 给可编辑 PPTX 收件人打包字体与许可（HarmonyOS 只给下载地址）。`build_components.py` 输出 `--q-font-latin/numeric/mono` 与 `.q-num`、`.q-latin`、`.q-mono`；英文字体栈自动接本套中文正文字体。`compile_editable_pptx.mjs` 按每个字重在 PowerPoint 里的字体名写（如 `HarmonyOS Sans SC Medium`）。阶段 05、06、08 加入口；`DESIGN.md` 模板加字体套一栏。新增 `tests/test_font_sets.py`。
- 测试数：加入字体套后共 295 项通过（macOS，0 跳过）；README 测试徽章同步为 295。
- 新增储备动效「D 穿行」（`references/spatial-motion-reserve.md` 第 7 节）：讲者每按一次走一幕，2–4 幕实景用门柱这类实体遮挡物扫过换场，不叠化；定位为封面后的品牌来处或关键章节之间，与 Flow 真视差视频分工。`scripts/build_walkthrough.py`：`key` 绿幕抠层（可只留半边、可用整图补回玻璃瓶身等封闭空洞）、`sky` 天空/地景分层、`pack` 打包成讲解台动效包和单独预览页、`qa` 算文字对比度和露底；`scripts/walkthrough_qa.mjs` 截边界帧、文字背景，`--cast` 在有头 GPU 浏览器里按实际屏幕录帧查露底。引擎 `assets/spatial-motion/walkthrough-engine.js` 只用 2D canvas 渲染（一层一个 DOM 元素在 2 倍大屏上会超出图块显存，快速翻动时露底，已实测）。
- 讲解台支持页内步进：`window.__qifeiPresenter.registerStepper(slide_key, {steps, setStep})`；→ 先走完本页各步再翻页，← 回到上一页的最后一步，页码显示步数，双屏同步带步数。「沉浸动效」按钮和 V 键原先没有接逻辑，现在能切换，关掉后按键直接到每一步终态。新增 `tests/test_walkthrough.py` 与 `tests/walkthrough-presenter.e2e.mjs`。
- 测试数：加入「D 穿行」后 `python3 -m unittest discover -s tests` 共 284 项通过（macOS，0 跳过）；README 测试徽章同步为 284。
- 新增可改版 HTML 交付（`scripts/build_editable_deck.py`）：最终拼装批准后，按最终页序把审定 HTML 页（文字可改）和审定 PNG 页放进一个单文件 HTML，图片字体内嵌、讲稿随页，不同来源页面的样式用 `@scope` 隔离；内嵌开源编辑器 web-office（`assets/web-office/`，MIT，commit 819c3aa），双击改字、拖动、Ctrl+S 存回，右上角「▶ 放映」「从当前页」按钮放映（不依赖会被浏览器当成刷新的 F5）、S 叠讲稿、C 演讲者窗口。`diff` 对照交付基线逐页列出文字、讲稿、版式和增删换序改动，供 Agent 同步回母稿与源 HTML。阶段 08、HTML 校稿合同和讲解台规范加入口；Windows：读文件兼容 BOM 与 CRLF，图片路径认反斜杠、`%20` 转义和 `file://`，输出按字节写入不被改成 CRLF，GBK 控制台下输出不乱码；页面依赖 Mac 专有字体时 `build` 提示 Windows 上会换字体。新增 `tests/test_editable_deck.py`（含 Windows 条件回归）。
- 邀请 GitHub star：交付完成后，Agent 运行 `star_prompt.py --project` 在汇报末尾附一句邀请（每个项目只提一次，`star_prompt.py off` 关闭，记录存在本机，不写进项目和交付物）；新手导览结尾加一行开源说明；工作台顶栏加低调的“★ GitHub”链接（打印时隐藏）；README 中英文第一屏加 star 数徽章和一句邀请。
- Windows 兼容性加固（连续空间叙事大卷）：`build_spatial_gallery.py` 启动时将 `stdout` / `stderr` 强制为 UTF-8，Windows 默认 GBK 控制台下中文提示与中文路径不再乱码，父进程按 UTF-8 解码子进程输出不再报 `UnicodeDecodeError`；`test_continuous_spatial_gallery.py` 的子进程捕获统一补 `errors="replace"`，并新增回归测试 `test_child_stdout_is_utf8_decodable_on_legacy_console_encodings` 锁住该行为。图片与视频的字节级读写、ffmpeg 流式管道与中文路径行为保持不变。

- 新增丑 PPT 升维重塑 Lite 工作流（`task_mode = deck_makeover`，`references/deck-makeover-workflow.md`、`references/makeover-visual-taste-and-carriers.md`）与「会动的 PPTX」导出闭环：新增 `scripts/ingest_ugly_pptx.py`（原稿全量拆包与事实/数字/资产登记）、`scripts/makeover_plan.py`（8 道叙事/载体/三不护栏/`visual_tier` 门禁与一键编译母稿及校准表）、`scripts/check_palette_taste.py`（HSL 反 AI 廉价配色 5 禁令、纯文字退化、高阅读负荷、共享底图与强视觉页硬贴产品图自动审计）、`scripts/makeover_compare.py`（Before/After 并排对照板）以及 `scripts/export_animated_pptx.py`（1080p 合成动效 MP4 原生嵌入 + 终帧 poster 兜底 + 标准 OOXML 自动播放校验）；同步在 `references/presenter-html-and-motion.md` 第 7 节补齐「会动的 PPTX」与视频文字安全区锁底规范，新增 `tests/test_deck_makeover.py`（全量 265 项测试通过）。
- 新增储备动效「空间分层」（`references/spatial-motion-reserve.md`）：Owner 要空间感、立体感时可选的四种做法——开花视频加逐帧遮罩穿插标题、景深舞台、横向长廊、立体数据；写清分工（视频负责"发生"，分层负责穿插和讲者控制的镜头）、空场底图与同一支撑面规则、字体和冻帧检查。`presenter-html-and-motion.md` 第 4.4 节加入口。配套 `scripts/build_spatial_layers.py`（`still` 拆空场底图/物体层/深度图，`video` 输出彩色加遮罩的上下叠放视频；可选依赖 numpy、opencv-python、Pillow，`video` 另需 ffmpeg），参考实现 `assets/spatial-motion/reference-demo.html`（案例数据已去除）。跨平台：图片按字节读取再解码，Windows 中文路径可用；子进程输出按 UTF-8 解码；旧控制台打印中文不报错；页面字体补 Windows / Linux 中文回退。新增 `tests/test_spatial_layers.py`（含中文路径回归）。
- 新增新手图文导览 `assets/guide/onboarding.html`（单文件、中英双语）：8 个阶段各自写清 Agent 做什么、Owner 拍板什么，界面按真实工作台、设计评审和讲解台绘制，视觉示例为真实生图（虚构品牌）。`SKILL.md` 增加“第一次使用”：没有项目或用户问怎么用时，先讲 8 步，再打开导览。README 中英文加入口。
- 新增动效示范案例 `references/motion-worked-example.md`：一份 73 页真实提案里，Owner 逐页判断要不要动、动成什么样、为什么挪页或否掉；写《动效配置单》前先读，学判断，不照抄做法。
- Windows 兼容性加固：`check_environment.mjs`、`check_page_layout.mjs`、`check_draft_studio.mjs`、`draft-studio-*.e2e.mjs`、`doctor.py` 统一补全 Windows `PROGRAMFILES` / `PROGRAMFILES(X86)` / `LOCALAPPDATA` 浏览器探测与 `npm.cmd` 适配；`draft_studio.py`（`build_model` / `sync_external`）、`validate_project.py` 与 `validate_feishu_draft.py` 统一规范化 LF 哈希并向后兼容旧版原始 CRLF 字节基线；`draft_studio.py` 与 `memory_box.py` 的 `--detach` 强制子进程 UTF-8 输出、Windows 独立进程组脱离作业对象并输出 `taskkill /PID <pid> /F` 停止命令；子进程捕获统一 `encoding="utf-8", errors="replace"`；`test_environment_check.py` 无符号链接权限时回退 `copytree`；消除硬编码 `python3` 并在 `SKILL.md` 通用命令上方补 Windows `py -3` 说明；`bootstrap.py` 自动检查安装 `Pillow`，`build_presenter_html.py` 缺失 WebP 能力时输出告警；新增回归测试 `tests/test_windows_compat.py`；同步修正 README 的 `build_presenter_html.py` 参数示例与 `install_v2.ps1` 宿主提示。
- 新增离线 HTML 讲解台与分层沉浸式动效增强（`references/presenter-html-and-motion.md`、`scripts/build_presenter_html.py`）：作为阶段 08 终稿与讲稿核对通过后的可选交付分支，默认打包为单文件 100% 离线 HTML，支持单语/中英双语切换、讲稿在线编辑与导出、原生 `file://` 双屏投屏模式（观众端 16:9 强锁比零视差、演讲者端下一页预告/计时器/讲稿遥控，以及鼠标停留在左屏按钮区或拓展大屏时触控板双指仍可实时跨屏滚动讲稿）、按母稿情绪曲线分档配置动效（基础 Hero/Ending/章节过渡/切换 + 增强 A/B/C 三档）、连续静页节奏检查（12–19 页提示、≥20 页强制建议补位）以及 6 条防低能力模型翻车约束与一键回退静态稿兜底；同步更新 `phase-packs/08-speaker-export.md`、`schemas/project-state.schema.json` 与单元测试 `tests/test_presenter_html_and_motion.py`。
- 新增参考 `references/marketing-planning-context.md`（营销前置理解）：方案涉及人群切入、内容种草、达人投放或效果验证时，按题目选读，用来整理策略假设和待验证问题；`phase-packs/02-strategy-outline.md` 加了“按题目选读”入口。
- 草稿工作台的“PPT上屏内容”预览不再丢列：之前字段里的所有表格行都被当成一张“字段｜内容”两列表，三列以上的数据表只剩前两列，多张表被拼成一张。现在只有单张、写明是页面描述的两列表（表头为“元素/字段/项目/要素”或含“标题”行）沿用键值卡片；其他两列数据表也完整显示表头；有更宽的表或多张表时按 Markdown 显示，每张表列和行完整、各在原位，表前说明和表后来源保留，“标题：…”仍是卡片标题。
- 工作台不再"丢功能"：`render` 生成的页面顶部标明"只读预览"，命令输出提醒给 Owner 审阅只用 `serve` 地址；母稿里某页落到别的章节标题下（插页时标题层级写错）时，`check` 报错，工作台写出具体原因，不再静默藏掉确认按钮；Owner 可以撤回章节或页面确认，留撤回记录。
- `review_hooks.py`：正式页 HTML 的校稿编辑器由脚本接入（加载编辑器、给文字补 `data-edit-id`），`check` 查出重写页面时漏掉的挂钩。
- `doctor.py` 列缺口前先让 Agent 自查自己的生图、看图工具；同一项目声明过的能力记在 `project-state.json`，换阶段不再报缺口。
- 设计校准：样张用 `data-sample-page` 标明取自哪一页，只能出现这一页的上屏文字；不同样张不能共用一张底图；`calibration-production-check.md` 每张写核心内容、表达载体、排版理由。
- 页面上叠的 Logo 要登记透明文件（`brand_visual.logo_overlay`，SVG 或透明 PNG）；`design-tokens.json` 必须有字号表 `type_scale` 和 Logo 槽位 `logo.slot`；`check_page_layout.mjs` 报出字号表以外的字号、偏离槽位的 Logo、压住人脸或产品保护区（`data-keepout`）的文字和图形。
- 出图记录写 `references`、`products`、`edit_rounds`：画面有产品就要有官方产品参考图；同一底图局部编辑超过 2 轮改为整页重生成。HTML 文字层默认不加填充底色。
- 换阶段写了记忆候选后，`proposal_memory.py pending` 列出待审候选，Agent 转告 Owner 并给出记忆库地址；`memory_box.py --detach` 让记忆库常驻。
- `export_deck.mjs` 另出 `exports/proposal-vector.pdf`：HTML 页从审定的 HTML 直接打印，文字可选中、放大不糊。
- 工作台新增"线框"视图：Agent 写 `content/draft/wireframes.json`，每页画成 16:9 灰阶线框，按内容选表达形态、只给设计留位置；`draft_studio.py wireframes` 检查线框和上屏文字是否一致。
- 新路线 `render_route: html_only`（纯 HTML/SVG 页），每页需要 Owner 批准，不是默认；默认走不走、比例多少由 Owner 定。
- `build_components.py`：把字号表和 Logo 槽位编译成 `deck/components.css`，页面共用，改 tokens 全部页面一起变。

## 0.3.2（2026-10-30）

- 只改格式不再让已确认的章节退回待确认：确认指纹升到第 3 版，比对前抹掉加粗、全角半角冒号和空白差异；旧版本的确认记录从 `revisions/` 取出当时的版本按同样规则比较。全稿审查的章节字段同时接受 `本章回答：` 和 `**本章回答：**` 两种写法，与母稿格式说明一致。
- 工作台可以逐页确认：每页有"确认本页"，一章的页面全部确认后自动生成整章确认；改某一页只撤回这一页。
- 评论可以删除（母稿工作台和设计评审页）：删除后不再显示、不进导出，但保留在评论文件里作为记录。
- 设计校准样张可以评论：`capture_calibration_pngs.mjs` 截取样张，在设计评审页拉框评论；校准页有未解决的评论时不能放行。
- 设计校准加门禁：样张上不能出现母稿字段名和内部审慎用语；放行前要有 `evidence/calibration-production-check.md`，逐张对照正式生产要求；阶段包 06 要求先读正式生产规则再做样张。
- 产品图规则给出标准写法：官方产品图作为参考图进入生图，包装和包装上的 Logo 保持原样；页面上单独放的品牌 Logo 不让生图模型画，出图后用官方文件叠上去；`DESIGN.md` 和品牌视觉审计里出现"产品图只能后期贴回""生成图只承担场景"这类写法会被拦下。
- 新增任务性质 `task_nature`：`persuasive`（提案，默认）和 `visual_showcase`（品牌手册、视觉画册）。视觉表现型默认整页直接生图（`render_route: image_full`），文字一并画入，不要求章节说服字段；生成后把图上读出的文字写进 `deck/review/image-text/<页面>.json`，拼装和终检按它逐行比对母稿，出错的字局部重生成；doctor 为它增加 `image_edit`（局部编辑）能力项。
- 启动时检查更新：`doctor.py` 每天最多一次查看 GitHub 最新版本，有新版本时输出一行大白话提示，由 Agent 转告用户；用户说"更新提案 skill"时运行 `update_skill.py run`。安装时写入版本记录（`.install.json`），安装后自检失败自动恢复旧版本；`update_skill.py off` 关闭检查；由 magpie 管理的副本提示用 magpie 更新。
- 能力缺失不再默认降级：`doctor.py --project` 把可补齐的缺口（图像生成、看图、本地 Node/浏览器）逐项列成 `GAP`，每项带问题和补齐办法，记入 `project-state.json` 的 `runtime`；Agent 先问用户能否补齐，用户明确选择暂不补齐时用 `--accept-gap <缺口> --by <Owner>` 记录。项目离开需求阶段时，`validate_project.py` 要求每个缺口已补齐或有 Owner 的接受记录。飞书和原生浏览器评论有内置等价方案，不算缺口。
- `doctor.py` 不再把 Agent 自己的能力误判为没有：Python 脚本看不到 Agent 的工具，之前只认环境变量，导致有生图、看图能力的 Agent 也被报"没有已登记的图像生成适配器 / 视觉理解适配器 / Codex 原生评论"。现在由 Agent 声明：`--image-provider <名称>`、`--visual-understanding`、`--native-comments`；`--remember` 保存到本机 `~/.qifei-proposal/runtime.json`，`--forget` 清除；优先级为本次声明、环境变量、已保存的声明。自动识别宿主（Claude Code、Codex），报告里注明每项能力的来源。声明不放松任何门禁。

## 0.3.1（2026-10-26）

- 提案记忆可以全局关闭：`proposal_memory.py off` / `on` / `status`，或在记忆库顶部勾选"启用记忆"；设置存在记忆目录的 `settings.json`，环境变量 `QIFEI_MEMORY=on|off` 可临时覆盖。关闭后 `doctor.py` 不输出记忆，`load`、`signals`、`advance`、`note` 不读不写，`validate_project.py` 跳过信号门禁和读取检查；已有记忆原样保留。

## 0.3.0（2026-10-26）

- 记忆流程收成一个命令：换阶段时运行 `proposal_memory.py advance --project <项目目录> --to <新阶段>`，一次完成汇总离开阶段的信号、提示写候选、读取新阶段记忆并留下回执；总控规则里 Agent 只需记住 `note` 和 `advance` 两个命令。
- 新拉下来的仓库：自检发现没装 Node 依赖时，直接提示先运行 `bootstrap.py`；HTML 编辑器的浏览器测试在自身没有 `playwright-core` 时，自动使用 qifei-proposal-v2 已安装的那份，不再必须设置 `CODEX_NODE_MODULES`。

- 新增提案母稿工作台 M1：`draft_studio.py render` 把母稿渲染成可离线打开的富格式阅读页（章节目录与状态、标题链、上屏画面示意、流程、视觉网格、内部字段折叠，以及完整、客户、标题链三种视图），`export-md` 导出完整版或简洁版 Markdown；同时兼容飞书回读快照和章节文件两种写法；
- 新增三层提案记忆 R1：项目记忆、Owner 偏好、方法论共用一套条目格式，`proposal_memory.py load` 按阶段加载、有条数和字数上限，`check` 校验格式与取代关系，只有 Owner 确认的条目才能写入；
- 总控每个阶段开始时加载记忆；新建项目自带 `memory/decisions.md`。
- 新增母稿工作台 M2：`draft_studio.py serve` 启动本地工作台，在页面上直接编辑字段、标题和章节说明；保存时原子写盘，revision 加 1，记录 SHA256、整份快照和修改日志；用哈希检测冲突；不允许借编辑增删页面；Agent 直接改母稿文件时，约 0.5 秒内记为外部版本并实时推送到所有打开的页面；接口用一次性令牌和 Host 校验防止跨站修改。
- 新增母稿工作台 M3：像飞书一样框选文字评论，原文高亮，右侧评论卡片对齐原文，支持回复、解决、重新打开、在评论间跳转，页面和目录显示未解决评论数；评论存在母稿同目录的 `comments.json`，新增 `comments`、`reply` 命令供 Agent 读取和回复，网页和 Agent 的评论变化都会实时推送。
- 已解决的评论作为决策记录保留可见：原文绿色虚线标注，卡片折叠显示问题和结论，可按"全部 / 未解决 / 已决定"筛选；完整版 Markdown 导出在每页末尾附"评审记录"。展开的卡片可以用"收起"、Esc 或点空白处折回；长消息先显示 5 行，可以"展开全文"。别人回复后可以一键"同意并解决"或"同意"；评论栏收起后，右侧边缘有一个展开标签。
- 母稿只保留一种写法（`proposal-draft-v2`）：`# 章`、`## P01｜标题`、七个固定的 `### 字段`。`draft_studio.py check` 逐页检查，成稿阶段必须通过；`normalize` 把旧写法（加粗标签、别名字段、早期提案框架、错误的标题层级）一次性转换，先出预览，写入时保留备份。旧的 v1 项目仍按原规则校验。工作台遇到非标准母稿会给出提示，并把认不出的内容按正文显示，不再折叠隐藏。
- 母稿工作台 M4：工作台成为完整提案默认的内容权威源（`content_authority: "studio"`），飞书改为可选。
  - Owner 在工作台上逐章确认，确认记录绑定每一页的内容指纹；之后无论在页面上改还是 Agent 直接改文件，被改到的章节都会自动退回待确认。
  - 登记（页面按钮或 `draft_studio.py register`）把当前版本记为已核验版本。
  - 两个校验脚本都接受 studio 凭证：登记的版本和哈希要能在修订日志里对上，登记后不能再有修改，已确认章节的页面指纹要和确认时一致。
  - `init_project` 和 `doctor` 默认使用工作台，缺少飞书不再阻塞完整提案。
  - 阶段包 03、格式规范、环境降级说明和 README 已同步更新。
- 提案记忆 R2：记忆单独成库，并从母稿工作台的决策里提炼。
  - 三层记忆都放在 `~/.qifei-proposal/memory/`，项目记忆按 `project_id` 分目录，不再放在项目文件夹里。
  - 新增记忆库 `memory_box.py`：一个本地页面集中查看所有层级和所有项目的记忆，审核候选，编辑、停用或恢复条目。
  - `proposal_memory.py signals` 汇总已决定的评论、Owner 的修改（含改前改后）和章节确认，已被引用过的信号不再重复出现。
  - Agent 在阶段放行时把可复用的判断写成候选（每次最多 8 条，来源必须写信号编号），由 Owner 在记忆库采纳或丢弃；命令行也有 `accept`、`reject`。`check` 同时校验候选文件。
  - 读取记忆不再只靠提示词：`doctor.py --project` 开工时一并输出记忆；`load` 和 `doctor` 留下读取回执；`validate_project.py` 发现记忆未读或读后有更新时不放行，并把当前记忆附在输出里。
  - 加载范围改为当前阶段加上之前的各阶段，后期回头改前面的内容时不再漏掉记忆。

- 全流程模拟测试后的门禁加固（Agent 全程执行、人扮演 Owner，按测试暴露的问题逐条修）：
  - 门禁批准人必须是 Owner；`validation_waivers` 只认 Owner 的批准记录，Agent 不能自己豁免校验错误。
  - 离开阶段前没有运行 `proposal_memory.py signals` 不放行；`proposal_memory.py note` 记下 Owner 在对话里的更正，进入候选。
  - `DESIGN.md` 做内容级校验：网格与安全区、字号表、字号下限与拆页、文字区比例、文字层组件、分批规则、母版清单、视觉 QA 清单都要有具体值。
  - 设计路线默认"整页 Image2 底图 + HTML 文字层"，每页按内容选最佳载体、按母版生图；其他路线只能由 Owner 针对具体页面批准。
  - 新增 `check_page_layout.mjs`：在真实渲染上测孤字尾行、溢出越界、文字压纹理、左缘差 3–14px；新增 `visual_review` 门禁，要求独立 Agent 逐页审查并绑定截图哈希。
  - 新增 `screen_text.py`：页面和 PPTX 的上屏文字与冻结母稿逐行比对，进拼装准备库前和导出后各查一次。
  - 新增 `final_check.py`：导出前只查低级错误，替代讲稿后的全面内容/视觉 QA 批准。
  - `draft_studio.py check` 拦截上屏内部审慎用语；写母稿阶段加载说服力门禁；全稿审查新增审慎语言外露、必答题证据、关键数字推导和能力证明。
  - 工作台 `serve --detach` 常驻；章节说明计入确认指纹（旧确认记录仍按原指纹核对）。
  - 新增设计评审页（工作台 `/design`）和 `design_review.py`：在渲染页面上框选评论，Agent 读取和回复，Owner 解决；未解决的设计评论挡住该页进入拼装准备库。

## 0.2.0-rc.2

- 统一 Python 与 JavaScript 的跨语言构建身份协议，支持中文路径、全量与单章节构建；
- 增加套件依赖清单、启动依赖检查和四个 Skill 的原子安装；
- 环境检查改为真实解析 Node 依赖并启动 Chromium；
- 收紧当前章节红队门禁，并把设计循环明确放在 review 阶段完成；
- 增加中文路径下的两页真实 PNG、PDF、PPTX 端到端导出测试；
- 明确基础交付、增强半可编辑交付及不可完全原生编辑的边界。

## 0.2.0-rc.1

- 将提案系统与具体客户项目、公司履历和案例事实解耦；
- 增加轻量 `grill-me-lite` 决策访谈；
- 增加设计语言校准、页面生产路由、逐页批准和一次性组装门禁；
- 增加跨页语义 QA、去 AI 腔规则和视觉中心审查；
- 增加 HTML 全稿编辑、页面合同校验和可编辑 PPTX 编译桥；
- 增加跨平台安装、自检与干净副本冒烟测试入口。
