# short-drama-craft

AI 真人短剧制作与抖音/竖屏精华剪辑实战技能包（Agent Skill）。

本仓库基于两部完整真人古装历史短剧的实战打磨——**《兴教门之变》**（后唐洛阳 · 10 分钟后期配音翻车复盘 → 3 分钟原生音画同出 + 抖音 9:16 精华版 v1–v8）与**《明光殿伏刀》**（北魏洛阳 · v1–v6 建筑/器物考据、定制纯器乐余弦闪避混音与双层光流去抖）——把踩过的真实深坑、场景化提示词规则、自动化检查脚本与 FFmpeg 工程模板沉淀为一份可直接给 AI Agent（Claude Code / Codex / Antigravity / OpenClaw 等）加载执行的标准 Skill。

## 双片成片总览（同一套 Skill · 两种朝代气质）

**《明光殿伏刀》抖音 9:16 竖屏精华版（v6 · 北魏洛阳 · 四幕定制纯器乐 + 动态闪避 + 双层光流去抖）**

![《明光殿伏刀》抖音 9:16 竖屏精华版成片实拍](./assets/mingguangdian-vertical-showcase.jpg)

**《兴教门之变》抖音 9:16 竖屏精华版（v8 · 后唐洛阳 · 原生音画同出 + 1.6m 强弓比例锁 + 三拍时空过渡）**

![《兴教门之变》抖音 9:16 竖屏精华版成片实拍抽帧](./assets/hero-vertical-showcase.jpg)

## 这个 Skill 在各个场景能解决什么

以下全部剧照均直接抽自两部实战成片、历史 `.bak.mp4` 翻车备份、实测光流曲线及内置脚本真实输出（无任何后期美化）：

### 场景一：皇家建筑规制大景 & 室内器物暗流文戏
解决泛写 `ancient door / board game` 导致的“灰木破庙门”、现代红骰子穿越与反打光向跳戏；通过 `LOC-*` 形制材质词锁、冷暖双光轴线、`same_pass` 音画同出与旁观者闭口锁立住历史正剧质感：

![场景一：皇家建筑规制大景与室内器物暗流文戏](./assets/scenario-1-architecture-and-chamber.jpg)

### 场景二：冷兵器近身爆发、长武器出画锁 & 小群像纵深对峙
解决长弓/横刀在近景特写缩成玩具、跨镜掉甲、千军万马融脸弯刀；用“两端出画”几何锁 + 英雄帧 `reference_image` 锚定 + `<=5` 人高低台阶与铜火盆浓烟纵深分割保住每一张脸与武器比例：

![场景二：冷兵器近身爆发与小群像纵深对峙](./assets/scenario-2-action-and-ensemble.jpg)

### 场景三：风雪/战火时空过渡 & 零旁白道具宿命终章
拒绝激战硬切室内重伤与画外音念历史背景；用“行动离场 → 烟火/暗场过渡 → 新空间定场”三拍漏斗衔接剧烈时空转移，并以核心道具流转（旧戏袍、琵琶、素帛、战弓、残棋）保住终局情感重量：

![场景三：风雪战火时空过渡与零旁白道具终章](./assets/scenario-3-transition-and-finale.jpg)

### 场景四：三级定妆设定板 → 16:9 横屏电影母带 → 9:16 抖音竖屏双端交付
同一套角色面部板、道具板先在廉价静帧阶段锁死颜值、朝代器物与尺寸，再一键产出横屏完整版与带安全区描边字幕、双遍 `TP=-1.6` 响度合规与完整 `BT.709` 封装的 9:16 竖屏母带：

![场景四：三级定妆设定板到横竖双端交付闭环](./assets/scenario-4-lookdev-to-dual-master.jpg)

---

## 硬核质检门禁实证（翻车拦截与零成本光流去抖）

### 1. 门禁拦截前后对比（刚性笔杆折断幻觉 / 灰木破庙门 / 现代红骰子穿越）

![《明光殿伏刀》门禁修复前后对比](./assets/mingguangdian-before-after-cases.jpg)

### 2. 门禁拦截前后对比（玩具弓比例漂移 / 跨镜掉甲 / 9:16 前景断弦穿帮）

![《兴教门之变》门禁修复前后对比](./assets/before-after-cases.jpg)

### 3. 双层抖动光流诊断与零成本修复（`yuv420p` 裁切回跳 + `18→24fps` 3:4 抽帧死帧）

![双层抖动光流诊断与修复曲线及插值帧目检](./assets/motion-jitter-and-pulldown-qc.jpg)

### 4. 全片核心道具横向一致性通检（1.05m 鎏金环首横刀 & 1.6m 黑角强弓）

![《明光殿伏刀》全片横刀一致性横向审计](./assets/mingguangdian-hengdao-prop-audit.jpg)

![《兴教门之变》全片弓比例一致性横向审计](./assets/full-film-prop-audit.jpg)

### 5. 16:9 → 9:16 绿框标尺预检与双人有动机横摇（`prop_audit_sheet.py --crop-9x16` 实出）

![16:9 转 9:16 动态裁切与标尺预检](./assets/crop-9x16-pan-precheck.jpg)

### 6. 激战 → 室内重伤“三拍时空过渡”与因果补链实拍

![三拍时空过渡与因果补链实拍](./assets/narrative-transition-funnel.jpg)

---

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
├── assets/                                          # 双片剧照、场景能力对照、前后对比与光流曲线（无 EXIF）
│   ├── mingguangdian-vertical-showcase.jpg
│   ├── hero-vertical-showcase.jpg
│   ├── scenario-1-architecture-and-chamber.jpg
│   ├── scenario-2-action-and-ensemble.jpg
│   ├── scenario-3-transition-and-finale.jpg
│   ├── scenario-4-lookdev-to-dual-master.jpg
│   ├── mingguangdian-before-after-cases.jpg
│   ├── before-after-cases.jpg
│   ├── motion-jitter-and-pulldown-qc.jpg
│   ├── mingguangdian-hengdao-prop-audit.jpg
│   ├── full-film-prop-audit.jpg
│   ├── crop-9x16-pan-precheck.jpg
│   └── narrative-transition-funnel.jpg
└── skills/
    └── short-drama-craft/
        ├── SKILL.md                                 # 场景化执行手册与六道强制门禁（纯文本，适合 Agent 加载）
        ├── references/
        │   ├── postmortem-and-methodology.md        # 音画同出复盘、0%旁白、小群像、建筑/器物考据与配乐避审
        │   ├── continuity-and-prop-gates.md         # 道具比例锁、刚体折断幻觉、四元受创锚定、拆拼与原声勘误
        │   ├── narrative-editing-gates.md           # 因果台词依赖审计、时空三拍过渡、情感收束与消除跳切
        │   └── vertical-mastering-and-qc.md         # 双层抖动光流修复、余弦闪避、安全区字幕、FFmpeg 9.x与双轨验收
        └── scripts/
            ├── audit_drama_plan.py                  # 自动检查提示词连戏风险与竖屏计划（含折断幻觉、微摇抖动）
            ├── dejudder_pulldown.py                 # 扫描并分段光流修复 AI 视频 18→24fps 3:4 抽帧死帧
            ├── prop_audit_sheet.py                  # 生成全片道具/构图横向对比图（含 9:16 裁切框与标尺预览）
            ├── speech_envelope.py                   # 输出 0.25s 音频 RMS 包络、对白起止点与合生视频单帧切点
            └── vertical_cut_template.py             # 16:9→1080×1920 竖屏锁中心/2×yuv444p余弦横摇与 -14 LUFS 母带模板
```

## 内置脚本快速预览

依赖：Python 3.10+、`ffmpeg` / `ffprobe`、`Pillow`。

```bash
# 1. 检测对白起止时间与多镜合生视频的精确切点（兼容无音轨静音镜头）
python3 skills/short-drama-craft/scripts/speech_envelope.py clip.mp4 --scene-cuts

# 2. 批量体检提示词与竖屏剪辑计划（拦截玩具武器、折断幻觉、闭口锁、微摇抖动、跳切与悬空句）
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
