---
name: short-drama-craft
description: >-
  Battle-tested production methodology, continuity gates, and 16:9-to-9:16 Douyin/TikTok
  vertical mastering runbook for AI live-action short dramas. Use when planning, generating,
  reviewing, fixing, or cutting AI short dramas (native joint audio-video pipelines, prop scale
  consistency, wound/costume continuity, dialogue/audio verification, causal narrative editing,
  vertical reframing, safe-zone CJK subtitles, and EBU R128 loudness mastering), or when
  diagnosing why an AI drama feels fake, jumpy, out-of-sync, or abrupt.
license: MIT
---

# AI 真人短剧实战工艺与质检门禁（short-drama-craft）

本技能沉淀自真实多轮 AI 真人古装短剧制片与抖音竖屏精修全周期，不讲空泛理论，只执行**能直接挡住翻车的硬规则与可验证门禁**。

> 按需加载四份专项参考文档，保持上下文精炼：
> - 架构立项与防翻车路线：[制片复盘与方法论](./references/postmortem-and-methodology.md)
> - 道具比例、伤口连戏与原声勘误：[连戏与道具物理门禁](./references/continuity-and-prop-gates.md)
> - 叙事因果、时空过渡与消除跳切：[叙事剪辑与节奏门禁](./references/narrative-editing-gates.md)
> - 16:9→9:16 竖屏重构图、安全区字幕与音频母带：[竖屏精剪与母带验收](./references/vertical-mastering-and-qc.md)

---

## 核心工作流与六道强制门禁

按阶段推进；**上一道门禁未过，不得进入下一阶段烧视频额度或交付成片**。

### 门禁 1：选型与定妆先行（立项期）
1. **优先原生音画同出（`same_pass`）**：有对白的真人短剧优先使用支持参考音色 + 逐字台词的音画同出视频模型，避免“静音出片 → 后期 TTS → 强贴口型”的连锁失真。
2. **零旁白、小群像、强道具叙事**：用核心道具的状态演进与精炼对白推进剧情，避免大场面千军万马（单镜锁定 1–5 名主体人物）。
3. **静帧定妆过关再拍视频**：先固化 `角色面部板 / 角色三视图 / 核心道具板 / 场景板`，再出单镜关键帧，**在廉价静帧阶段就把武器尺寸、盔甲、袖口、左右方位修对**，绝不带着错误的静帧去抽视频。
4. **配额安全与可断点续跑**：发起异步视频任务前先落盘 `task_id` 台账防重复扣费；`--force` 重抽前必须先备份旧成片（`.bak.mp4`）；凭据只从环境变量或本机受保护配置内存读取，绝不写入日志、提示词或公开仓库。

详见 [postmortem-and-methodology.md](./references/postmortem-and-methodology.md)。

---

### 门禁 2：道具比例与物理连戏审查（出片前/出片后）
AI 视频模型在特写中极易把大型武器/道具缩成“玩具尺寸”，或混淆镜头左右与人体解剖左右。

1. **大道具“出画边界”写法**：写 1.5–1.6m 长弓、长矛、长刀等近景提示词时，除标明真实物理长度外，必须硬写几何约束——**“两端弓梢/刃端必须延伸出画面上下边缘之外，特写中严禁出现完整两端”**。
2. **同款锚定而非重绘**：同场相邻镜头直接用已验收的大道具成图作 `reference_image` 锚定比例、甲胄与袖口材质，避免跨镜“忽大忽小”或肩甲凭空消失。
3. **全片横向道具对比图（必检）**：成片锁剪前，必须用 [prop_audit_sheet.py](./scripts/prop_audit_sheet.py) 把**全片所有出现核心道具的镜头按时间顺序拼在同一张对比图里**，肉眼通查比例、服饰、护甲与持握方式。
4. **受创/互动双侧锁定**：涉及中箭、受伤、递物时，提示词必须**同时写清“人体解剖左右 + 画面左右 + 背景地标”并声明对侧完好**，并挂终态图作参考；出片后逐帧抽检 5–6 帧排查“双箭分叉（`<`形）”或“扔掉后又凭空长出”等穿帮。
5. **多镜合生拆拼优于整条报废**：合生视频若一镜好、一镜坏，用 [speech_envelope.py](./scripts/speech_envelope.py) 的 `--scene-cuts` 定位精确单帧切点，在切点前后各留 `±0.04s` 拼接两版好镜头，不盲目重抽。
6. **台词/史实错误必须连原声一起重修**：一旦发现对白用词或史实有误，严禁“只改字幕不改声音”——同步改剧本→提示词→剪辑单→重抽视频，并**实际试听提取出的 WAV 原声**确认发音、断句与口型无误。

详见 [continuity-and-prop-gates.md](./references/continuity-and-prop-gates.md)。

---

### 门禁 3：叙事因果与剪辑连贯审计（粗剪 / 精华版剪辑期）
把长片压缩成 1–2 分钟竖屏精华版时，最常见的失误是“为了省时长砍掉铺垫，剪成散装高燃 MV”。

1. **台词依赖审计（零悬空句）**：凡保留的对白里出现反问、承接词、代词或道具指代（如“赏？”“还有……”“这一碗”），向前 1–2 镜内**必须存在对应的视觉或语言触发点**。
2. **时空三拍过渡（零瞬移）**：从激烈户外打斗切入安静室内重伤状态时，严禁硬切瞬移，必须保留三拍漏斗：**撤离动作镜 → 烟雾/遮挡暗场过渡（约 `0.2s` 压黑不触发黑帧）→ 室内定场镜**。
3. **保住情绪核心人物与收尾**：宁可片长从 75 秒放宽到 115 秒，也绝不为了凑短时长删掉承载情感收束的关键人物或尾声意象。
4. **消灭同机位跳切**：同一角色连续两镜景别与机位过近时，必须插入动作/反应切出镜（cutaway），或对后一镜施加 `>= 1.12x` 的刻意推近（punch-in）形成明确景别反差。
5. **9:16 放大穿帮复查**：横屏缩略图里不起眼的细节（如横跨面部的粗绳/断弦、边缘杂物）在手机竖屏放大后会极其出戏，一旦发现立刻替换为干净的反应镜（如镜面凝视、眼神特写）。

详见 [narrative-editing-gates.md](./references/narrative-editing-gates.md)。

---

### 门禁 4：16:9 → 9:16 动态跟拍与安全区排版（竖屏精剪期）
1. **禁止无脑居中裁切**：先用 [prop_audit_sheet.py](./scripts/prop_audit_sheet.py) 的 `--crop-9x16` 在 16:9 原帧上叠加绿色 `9:16` 裁切框与 `0.3–0.7` 横向标尺，**逐镜肉眼确认人脸、冠饰、武器不贴边不截断后再渲染**。
2. **双人宽镜与横向动作改用有动机的横摇（Pan）**：两人间距超过 16:9 画宽 `32%` 时，绝不把两张脸卡在左右边缘削半边头；改为随说话人/动作轨迹从 `cx0` 线性横摇到 `cx1`（如从呼喊的副将摇到被架撤的主角，或顺拉弓发力轨迹从弓身摇到眼神）。
3. **抖音/短视频平台安全区**：`1080×1920` 画布下，片头钩子标题与硬字幕全部约束在 **`x ∈ [60, 960]`（中心 `cx = 510` 避让右侧互动栏）** 与 **`y ∈ [150, 1480]`（字幕底基线 `y = 1430` 避让底部文案区）**；片头标题必须在首句对白出现前淡出（`<= 1.85s`）。
4. **中文竖屏字幕语义断行 + RMS 精对齐**：先用 [speech_envelope.py](./scripts/speech_envelope.py) 读取 `0.25s` 音频能量包络定死对白起止点；每行 `<= 12` 个汉字、最多 2 行、禁止正则硬拆词语或孤立破折号，必须按语义停顿手工断句，并同步输出外挂 `.srt`。

---

### 门禁 5：FFmpeg 9.x 渲染与双遍 EBU R128 母带（合成期）
可直接使用 [vertical_cut_template.py](./scripts/vertical_cut_template.py) 跑完整管线：

1. **FFmpeg 兼容**：使用 `-fps_mode cfr`（勿用已废弃的 `-vsync cfr`）；环境缺少 `libass`/`drawtext` 时，统一用 Pillow 渲染抗锯齿描边 RGBA PNG 通过 `overlay` 叠字。
2. **三幕配乐 + 终局留静**：按情绪分段独立配平配乐增益，并在最后一句核心收尾台词与标志性音效前将配乐干脆归零留静。
3. **防 AAC 真峰值回弹（True-Peak Overshoot）**：面向抖音/TikTok `-14 LUFS / <= -1.0 dBTP` 规范做双遍 `loudnorm` 时，**目标真峰值设 `TP=-1.6` 而非 `-1.0`**，避免有损 AAC 编码后真峰值冲到 `-0.8 dBTP` 触发平台核检失败。
4. **封装规范**：`1080×1920`、`24fps CFR`、`H.264 High@4.1`、`yuv420p`、`bt709`、`-movflags +faststart`、`AAC 192k 48kHz stereo`。

---

### 门禁 6：双轨交付验收（发布前）
宣称交付前，**必须同时满足机检 + 肉眼/耳检两本账**：

1. **机检合规**：校验时长、分辨率、恒定帧率无丢帧、`-14 ± 2 LUFS`、`<= -1.0 dBTP`、`0` 静帧/`0` 闪帧/`0` 音频断档/`0%` 异常黑帧（若环境已装 `ffmpeg-skill`，直接跑 `check.py <out.mp4> --platform tiktok --content` 确保 `0 FAIL`）。
2. **成片抽帧与试听复核**：绝不只看命令退出码——必须从**最终渲染出的成片 MP4** 抽取改动镜头与关键过渡帧的拼接图目检，并对重抽过的对白镜头实际试听。
3. **私有对象存储外链验证**：上传后用 `stat` 核对远端字节数与本地完全一致；对 `GET` 预签名临时链接用 `curl -r 0-15` 实测返回 `HTTP/1.1 206 Partial Content`（勿用 `curl -I`，`HEAD` 请求在仅签 `GET` 的链接上会返回 `403`）。

详见 [vertical-mastering-and-qc.md](./references/vertical-mastering-and-qc.md)。

---

## 执行禁令速查表

| 绝对不要做 | 正确做法 |
|---|---|
| 静音生成 60 镜真人对白后再全片补 TTS + 对口型 | 立项直接走原生音画同出（`same_pass`），配角色音色参考 + 旁观者闭口约束 |
| 静帧里的武器已经小了，指望视频模型自己变大 | 先修静帧（明确两端出画），再重抽视频 |
| 发现念错词（如史实称谓错误）只改字幕糊弄 | 改剧本与提示词重抽原声视频，提取 WAV 实际试听确认 |
| 剪竖屏精华版时直接砍掉前因和撤退过渡镜 | 做台词依赖审计 + 三拍时空过渡 + 保住核心情绪收尾 |
| 16:9 转 9:16 直接 `crop=ih*9/16:ih` 硬裁 | 先叠绿色裁切框预检，双人/横向动作走平滑横摇 `cx0 -> cx1` |
| 双遍 `loudnorm` 直接设 `TP=-1.0` 后转 AAC | 设 `TP=-1.6`，确保 AAC 编码后稳定落在 `-1.1 ~ -1.5 dBTP` |
| 用 `curl -I` 测预签名下载链接 | 用 `curl -sS -D - -o /dev/null -r 0-15 "$URL"` 验 `206 Partial Content` |
| 把密钥、本机用户名路径或私有桶名写进提示词/仓库 | 凭据仅走环境变量/本机忽略文件，公开前跑全仓脱敏扫描 |
