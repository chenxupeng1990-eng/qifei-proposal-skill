# 场景字体套

一份提案用一套字体，按「这份提案在什么场景、给谁看」选，不按个人喜好挑字。五套都是免费可商用的现成字体，字体套定的是搭配、字重、字距和用在哪类页面。清单在 `assets/font-sets/font-sets.json`。

## 1. 先看品牌

品牌有官方字体（`brand-visual-audit.md` 里是 `official_explicit`）时，用品牌字体，不套字体套。品牌只规定了英文字体时，中文按场景从下表选，英文保留品牌的。字体套是 `proposal_choice`，写进审计时照此标注。

## 2. 五套和适用场景

| 字体套 | 中文 | 英文与数字 | 适合 | 不适合 |
|---|---|---|---|---|
| `luxe` A 奢品时尚 | 思源宋体 200–300 | Bodoni Moda | 高端美妆、香氛、奢品；发布封面、品牌宣言页 | 数据页、长正文、表格 |
| `oriental` B 东方雅致 | 标题站酷小薇（竖排）；正文思源宋 300 | Cormorant Garamond | 中式审美、茶、非遗；品牌起源、章节页 | 信息密集页、数据表 |
| `business` C 商业理性 | HarmonyOS Sans SC | Inter Tight；口径与标签 IBM Plex Mono | 商业测算、经营复盘、渠道策略、平台运营 | 品牌情绪页、封面主视觉 |
| `lifestyle` D 生活种草 | 标题马善政毛笔楷书；正文霞鹜文楷 | Instrument Serif 斜体 | 种草、达人内容、用户证言、生活方式与天然成分 | 正式商务页、测算页 |
| `impact` E 潮流冲击 | 标题得意黑；正文 HarmonyOS Sans SC | Unbounded | 大促、年轻化品牌、发布会开场、活动 KV 页 | 高端品牌主叙事、长正文 |

一份提案通常是「主叙事一套」。品牌叙事为主、后半有测算的提案，主套选 A/B/D，测算页仍用主套的正文字体排数字，不换成 C；整份以测算为主才选 C。要在一份提案里混两套，由 Owner 在视觉方向阶段决定。

各套的排版规则（字重、字距、行高、竖排、出血）写在清单的 `rules` 字段，`apply` 时会打印出来，写进 `DESIGN.md` 第 4 节。

## 3. 在流程里的位置

- **视觉方向样张**（`visual-direction.md`）：每个方向写明用哪套字体；样张页实际用这套字体排，Owner 选方向时同时定字体套。
- **DESIGN.md 与 tokens**（`design-system-contract.md`）：方向批准后运行

  ```bash
  python3 scripts/font_sets.py fetch <set>            # 取字体到本机缓存；本机已装的不下载
  python3 scripts/font_sets.py apply <项目目录> <set>  # 写 design-tokens.json 的 font_set 与 fonts
  python3 scripts/build_components.py <项目目录>
  ```

  `fonts` 里有 `display`、`body`、`latin`、`numeric`（C 套另有 `mono`），编译成 `--q-font-*` 变量；页面用 `.q-num`（等宽对齐的数字）、`.q-latin`、`.q-mono`，不自己写字体名。英文字体的栈后面自动接本套的中文正文字体，标签里夹中文也不会掉到系统字体。
- **页面定稿后、导出前**：

  ```bash
  python3 scripts/font_sets.py embed <项目目录>        # 需要 pip install fonttools brotli
  ```

  它扫描 `deck/` 下的页面 HTML，按实际用到的字（再加数字、英文和常用标点）给每款字体做 woff2 子集，写到 `deck/fonts/`，并重新编译 `components.css`。一整份提案通常一共 1–3MB。页面文字改了要重跑。中文标题字体缺字时（毛笔、LOGO 类字体收字较少）它会列出缺的字，这些字会用后备字体显示：改字或换写法，不要放着。

## 4. 各交付物里的字体

- **审定 PNG、矢量 PDF、讲解台**：浏览器从 `deck/fonts/` 加载子集，和本机装没装这些字体无关。矢量 PDF 里，Chrome 会把可变字体和 CFF 字体转成矢量字形（Type3），文字仍可选中、可搜索，放大不糊。
- **可改版 HTML**（`build_editable_deck.py`）：子集随 `components.css` 内嵌进单文件，换电脑打开字体不变。
- **可编辑 PPTX**：PowerPoint 和 WPS 不读网页字体，文字层用的是收件人电脑上安装的字体。`embed` 记下每个字重在 PowerPoint 里的字体名（如 HarmonyOS 的 Medium 在 PowerPoint 里叫 `HarmonyOS Sans SC Medium`），`compile_editable_pptx.mjs` 按这个名字写。随 PPTX 一起交付：

  ```bash
  python3 scripts/font_sets.py pack <项目目录>         # exports/fonts/：完整字体文件、许可文本、安装说明
  ```

  HarmonyOS Sans 的许可不允许单独分发字体文件，`pack` 不打包它，只在说明里写下载地址。收件人没装字体时，PowerPoint 会换成系统字体，换行可能变化；要处处一致的场合给矢量 PDF。

## 5. 检查

- `font_sets.py status <set>` 列出每款字体在本机找没找到；
- `embed` 的输出（`deck/fonts/fonts.json`）记录子集文件、字数、缺字和总大小，超过 12MB 会提示，一般是字重选多了；
- 渲染全案后抽查：标题有没有缺字被后备字体顶替；竖排标题里的「一」读起来是不是一道横线（B 套竖排避开「一」）；英文和数字是不是本套的字体。
