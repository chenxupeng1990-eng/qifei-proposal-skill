# 旗舰形态：连续空间叙事大卷（Continuous Spatial Gallery）

本文件是 `qifei-proposal-v2` 面向高端品牌画册、视觉表现型提案（`visual_showcase`）与旗舰交互讲解台的**可选高阶动效规范**。只在 Owner 明确选用「连续空间大卷 / 一镜穿行画廊」（对标头部品牌沉浸式交互年鉴）时按需加载；常规提案无需预读。

---

## 1. 核心建筑原则：真物理视差，零模糊转场

跨暗调奢华线与高调极简线双类品牌压测确立以下第一性原则：

1. **禁止拿彼此割裂的房间靠「模糊 + 缩放 + 叠化」假装连续空间**：后期 2D 模糊转场在人眼里仍是剪辑拼贴，缺乏摄影机在真实建筑里穿行、绕墙、推进的近大远小 3D 视差（Parallax）。
2. **主推架构｜路线 A「空间连通 2K 锚点 + 首尾帧真物理视差桥接」**：
   - 将整场空间漫游拆为 **N 张在建筑透视上 100% 物理连通的原生 2K 锚点图**（Anchor 01 → Anchor 02 → … → Anchor N）；
   - **空间连通铁律**：Anchor K 的画面中必须物理可见通往 Anchor K+1 的真实门洞、拱门、长廊或展墙转角，且**门洞内直接透出 Anchor K+1 的局部空间结构**；前景物体置于画面左右两侧形成强视差参照，中轴通行路径 100% 让开；
   - 生成 Anchor K+1 时，**必须把 Anchor K 作为参考图（`reference_images`）**，声明摄影机沿门洞/转角直行进入里厅，锁死建筑材质、木作、光向、窗外景致与色温 1:1 一致；
   - **终局空台红线**：用于摆放真实官方产品的终局展台（如玉石台面 / 石质雕塑底座）生图与生视频全程必须保持 **100% 空无一物**，严禁让视频模型乱生成假瓶子；真瓶一律由官方原图自动光融后经针孔 Match-Move 锁死上台。
   - **首尾帧真视差桥接**：将 Anchor K（首帧）+ Anchor K+1（尾帧）送入**支持首尾帧过渡（First-to-Last Frame）的视频生成通道**（16:9 横屏），让摄影机真正穿门/绕墙走完真实 3D 视差并像素级落停于 Anchor K+1；
   - **零模糊直连拼接**：相邻两段共享同一张原生 2K 锚点图，使用 `scripts/build_spatial_gallery.py stitch --mode zero-blur` 流式拼接，在锚点处做 2 帧（0.08s）微像素对齐吸收编码差，**高清母片默认保持输入视频原生分辨率（不降采样到 720p），0 模糊转场、0 画质逐代衰减、支持 N-1 段全并行出片并无限延展至 4–10+ 幕**。
3. **降级兜底路径（仅在无首尾帧通道且 Owner 书面确认后启用）**：
   - **串行末帧 2K 复原接力**：在同一建筑内推进，每段末帧经 2K 图像编辑锁死透视只修清晰度后作下段首帧，0 模糊硬接；
   - **物理遮挡门洞焊接（`--mode portal-glass` 或 `--mode portal-wipe`）**：前段穿入玻璃器皿折射或前景植物叶片掠过再融接下段，仅作无首尾帧能力时的降级方案，必须在配置单中明示其属于镜头转场而非真连续空间视差。

---

## 2. 跨品牌四维自动自适应

开工前必须先从项目的品牌视觉审计（`evidence/brand-visual-audit.md`）、`DESIGN.md` 与 `design-tokens.json` 提取四维参数，严禁跨品牌套模板：

| 维度 | 暗调奢华线示例（如欧洲雕塑艺术馆） | 高调极简线示例（如自然植物海岸画廊） |
|---|---|---|
| **地域与建筑母题** | 深色建筑石材柱廊、深绿纹石、聚光穹顶雕塑圣殿 | 暖白灰泥素墙、浅色原木竖格栅、白玉石展台、洞石圆徽、采光圆拱门 |
| **品牌真源符号** | 经典衬线排印、细金属发丝指引线 | 官方原生原色 SVG 锁定规范槽位、点线与序号圆徽、禁用整页黑底/强阴影 |
| **光影与 LUT** | 暗部黑场统一 + 聚光柱高光滚降（`--tone dark`） | 高调肩部高光保护保白墙层次（`--tone light`）+ 自然摇曳植物树影 |
| **胶片微颗粒** | 统一 35mm 颗粒 `σ = 3.0` | 轻盈日光 35mm 颗粒 `σ = 2.0` |

---

## 3. 红蓝创意对抗门禁（Devil's Advocate Gate）

为防止产出“常规样板间安全牌”，**任何连续空间大卷在生图前必跑一轮红蓝对抗**：

1. **蓝方（Brand Spatial Architect）**：基于品牌四维拉开 **3 条完全不同的创意轴**（必须是空间隐喻、叙事结构与动线差异，严禁同一方案三种配色）：
   - 轴 1：典雅实景建筑轴（安全基准线）；
   - 轴 2：超现实尺度反转 / 光学奇观轴；
   - 轴 3：艺术装置 / 材质冲突轴。
2. **红方（独立反方评审，盲审不看蓝方辩解）**：强制用 **4 把刀** 逐一拷打并给出 `KILL / REVISE / PASS` 裁决：
   - **刀 1 · 样板间测试**：是不是搜品类关键词前 3 页随处可见的常规民宿/专柜图？是则打回；
   - **刀 2 · 遮 Logo 专属度测试**：遮掉品牌 Logo 换成同类竞品是否依然成立？成立则打回；
   - **刀 3 · 瞳孔放大测试**：全片是否至少有 2 处令人屏息的真物理穿门/绕墙视差奇观或尺度反转？
   - **刀 4 · 商业落点测试**：落到真实官方产品与核心商业数据/论点时是自然凝结还是生硬硬贴？
3. **收敛报批**：蓝方吸收红方手术意见重塑方案后，将带**红方质疑、删改项与推荐理由**的 3 方向（附建筑连通草图或首张概念锚点）交 Owner 拍板。

---

## 4. 「先静后动、先排后拍」5 道硬门禁

| 门禁 | 阶段与成本 | 必须交付与机检 | 放行条件 |
|---|---|---|---|
| **Gate 1｜连续故事板 + 红蓝对抗** | 0 视频费用 | `gallery-storyboard.json`（含 `red_team_verdicts`、每幕 `spatial_connection`、空台与产品屏高红线），通过 `build_spatial_gallery.py validate-storyboard` | Owner 书面拍板最终创意方向与幕数动线 |
| **Gate 2｜2K 连通锚点 + 带排版静态门禁** | 0 视频费用（核心止损） | ① 全套 16:9 2K 连通锚点图肉眼核验（门洞连通 + 终局 100% 空台）；② 叠加真实无框 HTML/CSS 排版、官方 Logo 槽位、真实比例光融产品（**严格 22%–28% 屏高**），输出静态带排版 16:9 样张并过 `check_palette_taste.py` | 零卡片方框感、零孤字、零压柱/压徽、Logo 清晰可读，**Owner 签字后才允许生视频** |
| **Gate 3｜首段穿门试拍门禁** | 仅 1 段（6s） | 只先跑 Segment 1（Anchor 01 → Anchor 02）首尾帧视频，抽 8 帧肉眼核验真 3D 视差、穿门无变形、0 模糊落停 Anchor 02 | 确认视差与速度成立后，才并行放量生成 Segment 2..N-1 |
| **Gate 4｜零模糊直连 + 针孔 Match-Move + 统一颗粒** | 后处理 | ① `stitch --mode zero-blur` 流式直连（HQ 保持原分辨率）+ 锚点连接帧 QA；② `relight` 自动采样终帧环境光融真瓶；③ `track` 从 `--start-frame` 起测算缩放曲线锁定真瓶零滑步；④ 无框排印 + `compose` 流式合成 1080p 24fps MP4 与离线滚轮 HTML | 终局展台纹丝不动（仅局部自然呼吸）、产品与台面严丝合缝、全片无矩形半透明底痕、叠加帧数与母片严格一致 |
| **Gate 5｜双端成品验收与独立盲审** | 交付前 | ① 滚轮交互 HTML（web 母片编码 `-g 8 -keyint_min 8 -bf 0` 保障正倒带丝滑，浏览器 `CONSOLE_ERRORS: 0`）；② 1080p 24fps MP4；③ 肉眼复核全片 12 帧总览 + 锚点直连帧 + 终局 1080p 英雄帧；高风险对外交付追加独立盲审 | 所有 P0 瑕疵清零，留存 ≤ 10 张 QA 证据至 `_work/keep/` 并清理临时帧 |

---

## 5. 排版、Match-Move 与依赖约束

1. **纯无框杂志排印（零卡片感）**：严禁在建筑墙面上给文字块套半透明矩形卡片或可见边缘的方形渐变底；在浅色纹理墙面上仅使用极宽整屏边缘柔光或克制文字柔光 `text-shadow` 保障对比度，穿门/绕墙运动高峰期文字自动干净退场，把真 3D 视差完整让给画面。
2. **终局真瓶尺度与 `track` 适用前提**：
   - 落台真实产品高度硬限制在 **22%–28% 屏高**；双瓶/单瓶、双层接触阴影与台面微倒影统一置于同一容器，以 1 点透视灭点为 `transform-origin` 按逐帧缩放曲线驱动 `scale(s(t))`。
   - `track` 按画面结构显式选 `--cue`（**检测覆盖率低于 50% 会直接报错终止，不静默回退**）：
     - `--cue bright-opening`（默认）：适用于带明亮门洞、拱门或逆光开口的展厅；
     - `--cue sky`：适用于门洞内清晰透出晴空/海天蓝色的海岸或露天采光展厅；
     - `--cue optical-scale`：适用于无明显亮门洞/天空的暗调展厅，基于光流径向尺度比估计推进曲线。
3. **官方 Logo 与包装不可近似**：品牌 Logo 一律叠用官方原生 SVG（复杂枝叶背景时加无边径向柔光微晕保可读）；产品包装一律使用官方高清实拍原图经 `relight` 光融合成，绝不让 AI 重绘瓶身文字。
4. **运行前置依赖**：除 `validate-storyboard` 仅需标准库 Python 3 外，视频/图像子命令需本机具备 `ffmpeg` / `ffprobe` 及 `opencv-python`、`numpy`、`Pillow`；脚本已采用全流式 `ffmpeg` 管道解码与字节流图片读写（兼容 Windows 中文路径且恒定低内存），缺依赖时会友好提示安装命令并以退出码 `2` 退出。

---

## 6. 标准工具命令（`scripts/build_spatial_gallery.py`）

```bash
# 1. Gate 1 故事板与红蓝对抗门禁校验
python3 scripts/build_spatial_gallery.py validate-storyboard gallery-storyboard.json

# 2. Gate 4 流式零模糊直连（HQ 默认保持原分辨率；web 版单独输出 <=1280 密集关键帧版）
python3 scripts/build_spatial_gallery.py stitch \
  --clips seg1.mp4 seg2.mp4 seg3.mp4 \
  --mode zero-blur --tone light --hold-frames 60 \
  --out-hq assets/processed/master_hq.mp4 \
  --out-web assets/processed/master_web.mp4 \
  --qa-joins _work/qa/joins_qa.jpg

# 3. 终帧环境光采样 + 官方产品光融与台面微倒影
python3 scripts/build_spatial_gallery.py relight \
  --product official_bottle.png --scene anchor_finale.png \
  --tone light --out-dir assets/processed/relit

# 4. 终局段 Match-Move 缩放曲线实测（真正从 --start-frame 开始；暗调无门洞改用 --cue optical-scale）
python3 scripts/build_spatial_gallery.py track \
  --video seg3.mp4 --cue bright-opening --start-frame 80 --out _work/finale_track.json

# 5. 流式 1080p 24fps 透明前景 Alpha 合成 + 统一 35mm 胶片颗粒（默认严格校验帧数一致）
python3 scripts/build_spatial_gallery.py compose \
  --master assets/processed/master_hq.mp4 \
  --overlays-dir _work/overlay_frames \
  --tone light --width 1920 --height 1080 \
  --out deliverables/Gallery_Film_1080p.mp4 \
  --qa-grid _work/qa/film_12f_qa.jpg
```

> **可选首尾帧视频通道参考示例（非强绑定）**：凡支持「首帧 + 尾帧（Frames to Video / First-to-Last Frame）」16:9 生成的视频通道均可接入路线 A，例如 Google Flow 首尾帧工作台（可配合浏览器自动化操作）或支持首尾帧过渡的官方视频生成 API；通道更迭时只替换生成端，本规范与工具脚本保持不变。
