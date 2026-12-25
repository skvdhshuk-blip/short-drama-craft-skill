# short-drama-craft

AI 真人短剧制作与抖音/竖屏精华剪辑实战技能包（Agent Skill）。

本仓库把从零制作两部真人古装历史短剧（**《兴教门之变》** 10 分钟后期配音翻车复盘 → 3 分钟音画同出与抖音 9:16 精华版 v1–v8，以及 **《明光殿伏刀》** v1–v6 建筑/器物考据、定制纯器乐闪避混音与双层光流去抖实战）过程中踩过的真实深坑、可量化质量门禁与 FFmpeg 工程模板，沉淀为一份可直接给 AI Agent（Claude Code / Codex / Antigravity / OpenClaw 等）加载执行的标准 Skill。

![《兴教门之变》抖音 9:16 竖屏精华版成片实拍抽帧](./assets/hero-vertical-showcase.jpg)

## 它解决什么问题

很多 AI 短剧工作流在纸面上很完整，但一进真片制作就会反复翻车：

- 静音视频 + 后期 TTS / 对口型导致**张口没声、音色漂移、BGM 底噪**；
- 特写里武器/核心道具**忽大忽小**（例如 1.6 米战弓在近景缩成 70 厘米玩具弓）；
- 镜头剪成竖屏精华时**砍掉铺垫导致台词悬空、时空瞬移、高潮人物消失**；
- 同机位跳切、解剖左右肩伤口穿帮、前景细绳在 9:16 放大穿帮；
- `loudnorm` 按 `TP=-1.0` 压完经 AAC 编码回弹到 `-0.8 dBTP` 导致平台合规失败；
- 中文竖屏字幕被正则硬拆断词、撞抖音右侧按钮或底部文案区；
- 刚性细道具单镜对半折断幻化**双笔毫**、宫门退化为**灰木破庙门**、古代博弈冒出**现代红骰子**；
- 竖屏微摇触发 `yuv420p` 2px 量化回跳（5–6px 周期横跳）或源片 `18→24fps` 3:4 抽帧导致**人一直在抖**；
- 音乐生成接口因剧情暴力词拒审，或固定音量 BGM 在台词与气口之间失衡。

`short-drama-craft` 针对以上每一类问题提供**可执行门禁、提示词硬规则与即用检查脚本**，可独立使用，也可与 `short-drama` / `ffmpeg-skill` 组合使用。

## 实战效果与门禁前后对比

以下全部截图直接抽自实战成片、历史备份素材与内置脚本真实输出（无任何后期美化）：

### 1. 门禁拦截前后对比（玩具弓比例漂移 / 跨镜掉甲 / 9:16 前景断弦穿帮）

![门禁修复前后对比](./assets/before-after-cases.jpg)

### 2. 全片核心道具横向一致性通检（`prop_audit_sheet.py` 实出）

把全片 8 处持弓/拉弓/崩弦镜头按时间顺序并排核验，确保武器尺寸、铜箍与银狮肩甲从头到尾不忽大忽小：

![全片弓比例一致性横向审计](./assets/full-film-prop-audit.jpg)

### 3. 16:9 → 9:16 绿框标尺预检与双人有动机横摇（`prop_audit_sheet.py --crop-9x16` 实出）

渲染前在横屏原帧叠加 `9:16` 绿色裁切框与 `3–7` 横向百分比标尺，避免双人削半边脸或发冠截断：

![16:9 转 9:16 动态裁切与标尺预检](./assets/crop-9x16-pan-precheck.jpg)

### 4. 激战 → 室内重伤“三拍时空过渡”与因果补链实拍

拒绝从城门激战硬切室内要水；通过「行动离场 → 烟盾暗场 → 空廊定场 → 近景求水 → 枯囊无水 → 最后期盼」逐拍落定情绪：

![三拍时空过渡与因果补链实拍](./assets/narrative-transition-funnel.jpg)

---

## 实战剧目二：《明光殿伏刀》（v1–v6 全流程检验与双层光流去抖）

全部截图抽自《明光殿伏刀》v6 交付成片、原始 `.bak.mp4` 翻车备份及实测光流曲线：

### 5. 《明光殿伏刀》9:16 竖屏版成片实拍（v6 · 四幕定制纯器乐 + 动态闪避 + 双层去抖）

![《明光殿伏刀》抖音 9:16 竖屏精华版成片实拍](./assets/mingguangdian-vertical-showcase.jpg)

### 6. 门禁拦截前后对比（刚性笔杆折断幻觉 / 灰木破庙门 / 现代红骰子穿越）

![《明光殿伏刀》门禁修复前后对比](./assets/mingguangdian-before-after-cases.jpg)

### 7. 全片 1.05m 鎏金环首横刀一致性横向审计

![《明光殿伏刀》全片横刀一致性横向审计](./assets/mingguangdian-hengdao-prop-audit.jpg)

### 8. 双层抖动光流诊断与零成本修复（`yuv420p` 裁切回跳 + `18→24fps` 3:4 抽帧死帧）

![双层抖动光流诊断与修复曲线及插值帧目检](./assets/motion-jitter-and-pulldown-qc.jpg)

## 安装方式

### 方式一：通过 `skills` CLI 安装

```bash
npx skills add skvdhshuk-blip/short-drama-craft-skill
```

### 方式二：手动复制到本地 Skill 目录

```bash
git clone https://github.com/skvdhshuk-blip/short-drama-craft-skill.git
# 按所用客户端复制到对应目录之一：
cp -R short-drama-craft-skill/skills/short-drama-craft ~/.gemini/config/skills/
# 或 Claude Code / 项目级目录：
cp -R short-drama-craft-skill/skills/short-drama-craft ~/.claude/skills/
# 或 .agents/skills/
```

## 目录结构

```text
short-drama-craft-skill/
├── README.md
├── LICENSE
├── assets/                                          # README 实拍效果、前后对比、光流曲线与脚本展示图（无 EXIF）
│   ├── hero-vertical-showcase.jpg
│   ├── before-after-cases.jpg
│   ├── full-film-prop-audit.jpg
│   ├── crop-9x16-pan-precheck.jpg
│   ├── narrative-transition-funnel.jpg
│   ├── mingguangdian-vertical-showcase.jpg
│   ├── mingguangdian-before-after-cases.jpg
│   ├── mingguangdian-hengdao-prop-audit.jpg
│   └── motion-jitter-and-pulldown-qc.jpg
└── skills/
    └── short-drama-craft/
        ├── SKILL.md                                 # 主运行手册与强制质量门禁
        ├── references/
        │   ├── postmortem-and-methodology.md        # 音画同出 vs 后期配音复盘、0%旁白、小群像、定妆先行与配额台账
        │   ├── continuity-and-prop-gates.md         # 道具比例锁、双镜合生拆拼、左右解剖伤口锚定、前景穿帮与原声勘误
        │   ├── narrative-editing-gates.md           # 因果台词依赖审计、时空三拍过渡、核心情绪保留与消除同机位跳切
        │   └── vertical-mastering-and-qc.md         # 16:9→9:16 动态构图预检、抖音安全区与GY/T 288字幕、FFmpeg 9.x双遍母带与验收
        └── scripts/
            ├── audit_drama_plan.py                  # 自动检查提示词连戏风险（含折断幻觉）与竖屏计划（含微摇量化抖动）
            ├── dejudder_pulldown.py                 # 扫描并分段光流修复 AI 视频 18→24fps 3:4 抽帧死帧（保原帧数/音轨）
            ├── prop_audit_sheet.py                  # 生成全片道具/构图横向对比图（支持 9:16 裁切框与 0.3–0.7 标尺预览）
            ├── speech_envelope.py                   # 输出 0.25s 音频 RMS 包络、对白起止区间与合生视频单帧切点
            └── vertical_cut_template.py             # 16:9→1080×1920 竖屏锁中心/2×yuv444p余弦横摇、安全区字幕与 -14 LUFS 母带模板
```

## 内置脚本快速预览

依赖：Python 3.10+、`ffmpeg` / `ffprobe`、`Pillow`。

```bash
# 1. 检测对白起止时间与多镜合生视频的精确切点（兼容无音轨静音镜头）
python3 skills/short-drama-craft/scripts/speech_envelope.py clip.mp4 --scene-cuts

# 2. 批量体检提示词与竖屏剪辑计划（拦截玩具武器、左右伤位歧义、漏闭口锁、跳切与悬空句）
python3 skills/short-drama-craft/scripts/audit_drama_plan.py \
  --prompts prompts.md --plan vertical_plan.json --base-dir ./EP001

# 3. 导出全片同道具/同角色横向对比图，并叠加 9:16 绿色裁切框与标尺预检
python3 skills/short-drama-craft/scripts/prop_audit_sheet.py \
  --spec audit_spec.json --out prop_audit.jpg --crop-9x16

# 4. 扫描并修复 AI 源片 18→24fps 3:4 抽帧顿挫（自动备份、按硬切点隔离、音轨无损直拷贝）
python3 skills/short-drama-craft/scripts/dejudder_pulldown.py --scan ./videos/
python3 skills/short-drama-craft/scripts/dejudder_pulldown.py --fix ./videos/clipA.mp4 --backup-dir ./videos/orig_pre_of

# 5. 基于 JSON 剪辑配置一键生成 1080×1920 抖音安全区竖屏成片 + .srt（单人锁中心 / 宽镜 2× yuv444p 余弦横摇）
python3 skills/short-drama-craft/scripts/vertical_cut_template.py \
  --config vertical_plan.json --out vertical_master.mp4
```

## 许可协议

[MIT License](./LICENSE)
