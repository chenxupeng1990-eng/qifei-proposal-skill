# 旗舰形态：连续空间叙事大卷（Continuous Spatial Gallery）

本文件是 `qifei-proposal-v2` 面向高端品牌画册、视觉表现型提案（`visual_showcase`）与旗舰交互讲解台的**可选高阶动效规范**。只在 Owner 明确选用「连续空间大卷 / 一镜穿行画廊」（对标 Shopify Editions Winter '26）时按需加载；常规提案无需预读。

---

## 1. 核心建筑原则：真物理视差，零模糊转场

实战验证（Somatoline 暗调文艺复兴艺术馆 + BONDI WASH 亮调悉尼邦迪海岸画廊）确立以下第一性原则：

1. **禁止拿彼此割裂的房间靠「模糊 + 缩放 + 叠化」假装连续空间**：后期 2D 模糊转场在人眼里仍是剪辑拼贴，缺乏摄影机在真实建筑里穿行、绕墙、推进的近大远小 3D 视差（Parallax）。
2. **主推架构｜路线 A「空间连通 2K 锚点 + 首尾帧真物理视差桥接」**：
   - 将整场空间漫游拆为 **N 张在建筑透视上 100% 物理连通的原生 2K 锚点图**（Anchor 01 → Anchor 02 → … → Anchor N）；
   - **空间连通铁律**：Anchor K 的画面中必须物理可见通往 Anchor K+1 的真实门洞、拱门、长廊或展墙转角，且**门洞内直接透出 Anchor K+1 的局部空间结构**；前景物体置于画面左右两侧形成强视差参照，中轴通行路径 100% 让开；
   - 生成 Anchor K+1 时，**必须把 Anchor K 作为参考图（`reference_images`）**，声明摄影机沿门洞/转角直行进入里厅，锁死建筑材质、木作、光向、窗外景致与色温 1:1 一致；
   - **终局空台红线**：用于摆放真实官方产品的终局展台（白缟玛瑙台面 / 石质底座）生图与生视频全程必须保持 **100% 空无一物**，严禁让视频模型乱生成假瓶子；真瓶一律由官方原图自动光融后经针孔 Match-Move 锁死上台。
   - **首尾帧真视差桥接**：将 Anchor K（首帧）+ Anchor K+1（尾帧）送入支持高质量首尾帧过渡的视频模型（首选 **Google Flow `Omni 1.2 Flash`**，模式选「视频 → 帧 → 16:9」，可通过 `ego-browser` 或官方 `gemini-omni-1.2-flash` API 调用），让摄影机真正穿门/绕墙走完真实 3D 视差并像素级落停于 Anchor K+1；
   - **零模糊直连拼接**：相邻两段共享同一张原生 2K 锚点图，使用 `scripts/build_spatial_gallery.py stitch --mode zero-blur` 直接在锚点处做 2 帧（0.08s）微对齐吸收编码差，**0 模糊转场、0 画质逐代衰减、支持 N-1 段全并行出片并无限延展至 4–10+ 幕**。
3. **降级兜底路径（仅在无首尾帧通道且 Owner 书面确认后启用）**：
   - **串行末帧 2K 复原接力**：在同一建筑内推进，每段末帧经 2K 图像编辑锁死透视只修清晰度后作下段首帧，0 模糊硬接；
   - **物理遮挡门洞焊接（`--mode portal-glass / portal-wipe`）**：前段穿入玻璃器皿或前景叶片遮挡再融接下段，仅作无首尾帧能力时的降级方案，必须在配置单中明示其属于镜头转场而非真连续空间视差。

---

## 2. 跨品牌四维自动自适应

开工前必须先从项目 `brand.md`、`DESIGN.md` 与 `design-tokens.json` 提取四维参数，严禁跨品牌套模板：

| 维度 | 暗调奢华线示例（如 Somatoline） | 高调极简线示例（如 BONDI WASH） |
|---|---|---|
| **地域与建筑母题** | 佛罗伦萨文艺复兴石柱廊、蛇纹石、螺旋雕塑圣殿 | 悉尼邦迪海滩暖白灰泥 `#F4F2EE`、浅枫木竖格栅、白缟玛瑙、洞石圆徽、海景圆拱门 |
| **品牌真源符号** | 经典衬线排印、细铜金发丝指引线 | 官方原生黑字 SVG 锁定右上角、点线 `····` 与实心黑圆香型编号、禁用黑底/壕金/强阴影 |
| **光影与 LUT** | 暗部黑场统一 + 圣光柱暖金滚降 | 高调肩部高光保护（保白墙层次不死白）+ 自然摇曳植物树影 |
| **胶片微颗粒** | 统一 35mm 颗粒 `σ = 3.0` | 轻盈日光 35mm 颗粒 `σ = 2.0` |

---

## 3. 红蓝创意对抗门禁（Devil's Advocate Gate）

为防止产出“小红书前 3 页样板间安全牌”，**任何连续空间大卷在生图前必跑一轮红蓝对抗**：

1. **蓝方（Brand Spatial Architect）**：基于品牌四维拉开 **3 条完全不同的创意轴**（必须是空间隐喻、叙事结构与动线差异，严禁同一方案三种配色）：
   - 轴 1：典雅实景建筑轴（安全基准线）；
   - 轴 2：超现实尺度反转 / 光学奇观轴；
   - 轴 3：艺术装置 / 材质冲突轴。
2. **红方（独立反方评审，盲审不看蓝方辩解）**：强制用 **4 把刀** 逐一拷打并给出 `KILL / REVISE / PASS` 裁决：
   - **刀 1 · 样板间测试**：是不是搜品牌关键词前 3 页随处可见的常规民宿/专柜图？是则打回；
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
| **Gate 4｜零模糊直连 + 针孔 Match-Move + 统一颗粒** | 后处理 | ① `stitch --mode zero-blur` 零模糊直连 + 锚点连接帧 QA；② `relight` 自动采样终帧环境光融真瓶；③ `track` 提取拱门/展台针孔缩放曲线锁定真瓶零滑步；④ 无框排印 + `compose` 合成 1080p 24fps MP4 与离线滚轮 HTML | 终局展台纹丝不动（仅局部自然呼吸如海浪）、产品与台面严丝合缝、全片无矩形半透明底痕 |
| **Gate 5｜双端成品验收与独立盲审** | 交付前 | ① 滚轮交互 HTML（母片编码 `-g 8 -keyint_min 8 -bf 0` 保障正倒带丝滑，浏览器 `CONSOLE_ERRORS: 0`）；② 1080p 24fps MP4；③ 肉眼复核全片 12 帧总览 + 锚点直连帧 + 终局 1080p 英雄帧；高风险对外交付追加独立盲审 | 所有 P0 瑕疵清零，留存 ≤ 10 张 QA 证据至 `_work/keep/` 并清理临时帧 |

---

## 5. 排版与合成硬约束

1. **纯无框杂志排印（零卡片感）**：严禁在建筑墙面上给文字块套半透明矩形卡片或可见边缘的方形渐变底；在浅色纹理墙面上仅使用极宽整屏边缘柔光或克制文字柔光 `text-shadow` 保障对比度，穿门/绕墙运动高峰期文字自动干净退场，把真 3D 视差完整让给画面。
2. **终局真瓶尺度与针孔 Match-Move**：
   - 落台真实产品高度硬限制在 **22%–28% 屏高**（严禁硕大电商详情图比例）；
   - 双瓶/单瓶、双层接触阴影（锐利暗缝 + 柔扩散）与台面微倒影统一置于同一容器，将 `transform-origin` 锁在 1 点透视灭点，按 `build_spatial_gallery.py track` 实测的逐帧光学缩放曲线驱动 `scale(s(t))`，确保推进过程零漂移、零滑步。
3. **官方 Logo 与包装不可近似**：品牌 Logo 一律叠用官方原生 SVG（复杂枝叶背景时加无边径向柔光微晕保可读）；产品包装一律使用官方高清实拍原图经 `relight` 光融合成，绝不让 AI 重绘瓶身文字。

---

## 6. 标准工具命令（`scripts/build_spatial_gallery.py`）

```bash
# 1. Gate 1 故事板与红蓝对抗门禁校验
python3 scripts/build_spatial_gallery.py validate-storyboard gallery-storyboard.json

# 2. Gate 4 零模糊直连多段首尾帧视频（同时输出高清母片 + 滚轮密集关键帧母片 + 连接帧 QA 图）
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

# 4. 终局段针孔相机缩放曲线实测（输出逐帧 scale JSON 供 Match-Move）
python3 scripts/build_spatial_gallery.py track \
  --video seg3.mp4 --start-frame 80 --out _work/finale_track.json

# 5. 1080p 24fps 透明前景 Alpha 合成 + 统一 35mm 胶片颗粒 + 12 帧 QA 联络表
python3 scripts/build_spatial_gallery.py compose \
  --master assets/processed/master_hq.mp4 \
  --overlays-dir _work/overlay_frames \
  --tone light --out deliverables/Gallery_Film_1080p.mp4 \
  --qa-grid _work/qa/film_12f_qa.jpg
```
