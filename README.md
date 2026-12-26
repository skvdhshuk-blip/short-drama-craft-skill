# short-drama-craft-skill（AI 真人短剧全链路双技能套装）

本仓库提供一套**100% 独立闭环、零外部 Skill 依赖**的 AI 真人短剧全流程双技能包（`npx skills add` 一次安装全部两个技能）：

| 技能 | 定位 | 核心产出 |
|---|---|---|
| **`short-drama-script`** | **编剧与可拍性前置** | 一句话故事核、单集五拍弧线 / 多集 `episode-map.jsonl`、去 AI 味标准 `剧本.md`、`estimate_script.py` 估时与单句 `<=44` 字预检 |
| **`short-drama-craft`** | **制作工艺与双端母带交付** | 三级定妆板、防穿帮提示词、音画同出、光流去抖、帧—采样硬锁 `16:9` / `9:16` 母带与 `check_delivery_qc.py` 一键质检 |

本套规则基于三部跨题材真人短剧的实战打磨——**《兴教门之变》**（后唐洛阳 · 10 分钟后期配音翻车复盘 → 3 分钟原生音画同出 + 抖音 9:16 精华版 v1–v8）、**《明光殿伏刀》**（北魏洛阳 · v1–v6 建筑/器物考据、定制纯器乐余弦闪避混音与双层光流去抖）与**《泳池边的收购案》**（现代热带黑色幽默商战 · v1–v5 真人原照去 UI 锁脸、多机位坐姿空间母版、1D 直轨推拉门、切出大景与实时航拍画中画全员在场锁、字速盲听门禁，以及 24 镜帧—采样硬锁将后半段 `-281.7 ms` 累积音画漂移清零至 `0.0 ms`）——可直接给 AI Agent（Claude Code / Codex / Antigravity / OpenClaw 等）加载执行。

## 三片成片总览（同一套 Skill · 横跨古装战争、宫廷权谋与真人原照现代喜剧）

**《泳池边的收购案》抖音 9:16 竖屏成片（v4 · 真人原照 1:1 锁脸 + 坐姿母版 + 1D 直轨推拉门 + 航拍单锁 + 静音带货终局）**

![《泳池边的收购案》抖音 9:16 竖屏成片实拍抽帧](./assets/jinlaohu-vertical-showcase.jpg)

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

### 场景五：真人原照 1:1 锁脸现代剧、坐姿空间母版 & 大景/画中画全员在场锁
解决手机相册截图带 UI 污染、混传 `first_frame` 与 `reference_image` 触发 `2013` 互斥报错、多轮正反打越轴坐错椅子/丢茶几、切出大景椅位变空、平板突变支架及俯拍藤椅落入泳池水中；通过原照去 UI 双裁切、`IMG-*-SEAT-MASTER` 坐姿空间母版、四人参考大景、水陆分区与 `<= 6.2` 字/秒对白甜区稳住全片连续性与清晰国语：

![场景五：真人原照 1:1 锁脸现代剧与多机位空间连续性锁定](./assets/scenario-5-modern-photo-and-spatial-lock.jpg)

---

## 硬核质检门禁实证（翻车拦截与零成本光流去抖）

### 1. 门禁拦截前后对比（坐姿越轴跳位 / 双向门悬浮门栓 / 直升机下空椅 / 航拍屏独坐）

![《泳池边的收购案》门禁修复前后对比](./assets/jinlaohu-before-after-cases.jpg)

### 2. 门禁拦截前后对比（刚性笔杆折断幻觉 / 灰木破庙门 / 现代红骰子穿越）

![《明光殿伏刀》门禁修复前后对比](./assets/mingguangdian-before-after-cases.jpg)

### 3. 门禁拦截前后对比（玩具弓比例漂移 / 跨镜掉甲 / 9:16 前景断弦穿帮）

![《兴教门之变》门禁修复前后对比](./assets/before-after-cases.jpg)

### 4. 双层抖动光流诊断与零成本修复（`yuv420p` 裁切回跳 + `18→24fps` 3:4 抽帧死帧）

![双层抖动光流诊断与修复曲线及插值帧目检](./assets/motion-jitter-and-pulldown-qc.jpg)

### 5. 全片坐姿空间连续性与核心道具横向通检

![《泳池边的收购案》多机位坐姿与场景地标全片横向连续性通检](./assets/jinlaohu-seating-continuity-audit.jpg)

![《明光殿伏刀》全片横刀一致性横向审计](./assets/mingguangdian-hengdao-prop-audit.jpg)

![《兴教门之变》全片弓比例一致性横向审计](./assets/full-film-prop-audit.jpg)

### 6. 16:9 → 9:16 绿框标尺预检与双人有动机横摇（`prop_audit_sheet.py --crop-9x16` 实出）

![16:9 转 9:16 动态裁切与标尺预检](./assets/crop-9x16-pan-precheck.jpg)

### 7. 激战 → 室内重伤“三拍时空过渡”与因果补链实拍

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
# 一次复制编剧 + 制作交付全部两个技能：
cp -R short-drama-craft-skill/skills/* ~/.gemini/config/skills/
# 或 Claude Code / 项目级目录：
cp -R short-drama-craft-skill/skills/* ~/.claude/skills/
# 或 .agents/skills/
```

## 目录结构

```text
short-drama-craft-skill/
├── README.md
├── LICENSE
├── assets/                                          # 三片剧照、五场景能力对照、前后对比与光流曲线（无 EXIF）
│   ├── jinlaohu-vertical-showcase.jpg
│   ├── mingguangdian-vertical-showcase.jpg
│   ├── hero-vertical-showcase.jpg
│   ├── scenario-1-architecture-and-chamber.jpg
│   ├── scenario-2-action-and-ensemble.jpg
│   ├── scenario-3-transition-and-finale.jpg
│   ├── scenario-4-lookdev-to-dual-master.jpg
│   ├── scenario-5-modern-photo-and-spatial-lock.jpg
│   ├── jinlaohu-before-after-cases.jpg
│   ├── mingguangdian-before-after-cases.jpg
│   ├── before-after-cases.jpg
│   ├── motion-jitter-and-pulldown-qc.jpg
│   ├── jinlaohu-seating-continuity-audit.jpg
│   ├── mingguangdian-hengdao-prop-audit.jpg
│   ├── full-film-prop-audit.jpg
│   ├── crop-9x16-pan-precheck.jpg
│   └── narrative-transition-funnel.jpg
└── skills/
    ├── short-drama-script/
    │   ├── SKILL.md                                 # 编剧、改编、去 AI 味润色与 AI 可拍性门禁（纯文本）
    │   ├── references/
    │   │   ├── story-engine-and-episode-arc.md      # 一句话故事核、六支点、两难/巧合、微短剧五拍弧线与分集状态账
    │   │   ├── dialogue-adaptation-and-polish.md    # 对白博弈、潜台词、暗梗留白、外语语序、改编与去 AI 味清单
    │   │   └── screenplay-format-and-examples.md    # 标准 剧本.md 语法、六种制作标记、无损整理与完整范例
    │   └── scripts/
    │       └── estimate_script.py                   # 纯标准库内存估时、VO 占比统计与单句 >44 字超载/心理词预警
    └── short-drama-craft/
        ├── SKILL.md                                 # 场景化执行手册与六道强制门禁（纯文本，适合 Agent 加载）
        ├── references/
        │   ├── postmortem-and-methodology.md        # 音画同出复盘、原照锁脸、字速盲听、古建器物考据与配乐避审
        │   ├── script-keyframe-and-prompt-craft.md  # 对白博弈/暗梗、首帧五步法、换朝向左右陈设公式与 H3 六段模板
        │   ├── continuity-and-prop-gates.md         # 道具比例锁、坐姿母版、大景/画中画全员锁、1D推拉门与刚体避坑
        │   ├── narrative-editing-gates.md           # 因果台词依赖、三拍过渡、审片六档止损、呼吸余量与电话带通滤波
        │   └── vertical-mastering-and-qc.md         # 双层抖动光流修复、帧—采样硬锁、HDR/BT.601/VFR 防坑与双轨验收
        └── scripts/
            ├── audit_drama_plan.py                  # 自动检查提示词与竖屏计划（含字速、推拉门、水陆分区、微摇与跳切）
            ├── check_delivery_qc.py                 # 独立零依赖交付质检（faststart/BT.709/CFR/LUFS/黑冻闪帧/联动同步）
            ├── dejudder_pulldown.py                 # 扫描并分段光流修复 AI 视频 3:4 抽帧死帧（SHA-256 防旧备份误覆盖）
            ├── prop_audit_sheet.py                  # 生成全片道具/构图横向对比图（含 9:16 裁切框与标尺预览）
            ├── speech_envelope.py                   # 输出 0.25s 音频 RMS 包络、对白起止点与合生视频单帧切点
            ├── verify_av_sync.py                    # 逐镜交叉相关 + 切镜帧检测，拦截多镜拼接累积音画漂移
            └── vertical_cut_template.py             # 16:9→1080×1920 帧—采样硬锁/BT.709矩阵转换/余弦横摇与母带模板
```

## 内置脚本快速预览

依赖：Python 3.10+、`ffmpeg` / `ffprobe`、`Pillow`。

```bash
# 0. 剧本阶段内存估时、VO 占比统计与单句 >44 字（same_pass 7s 字速红线）预警
python3 skills/short-drama-script/scripts/estimate_script.py \
  剧本.md --target-seconds 150

# 1. 检测对白起止时间与多镜合生视频的精确切点（兼容无音轨静音镜头）
python3 skills/short-drama-craft/scripts/speech_envelope.py clip.mp4 --scene-cuts

# 2. 批量体检提示词与竖屏剪辑计划（拦截玩具武器、折断幻觉、超速对白、合页门悬浮栓、俯拍桌椅入水、微摇抖动与悬空句）
python3 skills/short-drama-craft/scripts/audit_drama_plan.py \
  --prompts prompts.md --plan vertical_plan.json --base-dir ./EP001

# 3. 导出全片同道具/同角色横向对比图，并叠加 9:16 绿色裁切框与标尺预检
python3 skills/short-drama-craft/scripts/prop_audit_sheet.py \
  --spec audit_spec.json --out prop_audit.jpg --crop-9x16

# 4. 扫描并修复 AI 源片 18→24fps 3:4 抽帧顿挫（SHA-256 防重抽新片被旧备份覆盖、硬切点隔离、音轨无损直拷贝）
python3 skills/short-drama-craft/scripts/dejudder_pulldown.py --scan ./videos/
python3 skills/short-drama-craft/scripts/dejudder_pulldown.py --fix ./videos/clipA.mp4 --backup-dir ./videos/orig_pre_of

# 5. 基于 JSON 剪辑配置一键生成 1080×1920 抖音安全区竖屏成片 + .srt（.mkv 帧—采样硬锁 / 锁中心 / 2× yuv444p 余弦横摇）
python3 skills/short-drama-craft/scripts/vertical_cut_template.py \
  --config vertical_plan.json --out vertical_master.mp4

# 6. 交叉相关 + 切镜帧检测：核验横竖双版成片全部对白镜音画同步（拦截容器质检漏掉的后半段累积漂移）
python3 skills/short-drama-craft/scripts/verify_av_sync.py \
  --plan vertical_plan.json --master vertical_master.mp4 --max-drift-ms 35

# 7. 一站式独立交付质检（零外部 Skill 依赖：faststart / BT.709 / 真 CFR / LUFS / 黑冻闪帧 / 静音断档 + 联动同步检查）
python3 skills/short-drama-craft/scripts/check_delivery_qc.py \
  vertical_master.mp4 --profile douyin --plan vertical_plan.json --max-drift-ms 35
```

## 许可协议

[MIT License](./LICENSE)
