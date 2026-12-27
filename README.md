# 短剧场记 · 从创意到成片

短剧场记是一套免费开源的 AI 短剧创作技能。给它一句话，就能开始写戏、设计人物、拆分镜、准备参考图和视频提示词。拿到素材后，按镜号剪辑、配音、上字幕，交付前再检查连戏。也可以从已有剧本或视频接着做。

**开源版 1.2.0**　[用中文试拍一镜](skills/short-drama-craft/references/workbuddy.md)，中断后按制作记录核对已有原片。剪短前可以[标记关键台词和动作](skills/short-drama-craft/references/production-contract.md#剪短前标记关键字和动作)，保留举杯后的停顿和迟来的回答。

[在 WorkBuddy 免费试用](https://www.workbuddy.cn/share/asset?shareCode=tWD7FUwHYxg8141Op8pWG2&sig=0jAid9LVcC0cS2lP)　·　[本地安装](#安装方式)　·　[视频接入指南](skills/short-drama-craft/references/video-access.md)

## 复制这句话试试

> 飞船失去动力，船上有一个人和他的仿生人搭档。救援队问，船上有几个人？请把它拍成一场有反转的戏。先给我剧本、三镜分镜和能直接用的提示词，暂时别花钱。

| 01　听见问题 | 02　看见读数 | 03　听到回答 |
|:---:|:---:|:---:|
| ![林曜听见接线员问被困人数](assets/first-cut-question.png) | ![舱内生命信号只有 1](assets/first-cut-signal.png) | ![陈默回答两个人](assets/first-cut-answer.png) |
| “报一下被困人数。” | 仪表显示 **1**。 | “两个人。” |

**为什么要多切一镜？** 如果接线员一问，陈默就答“两个人”，观众只听到报数。先让仪表给出答案，观众才知道，陈默把仿生人也算了进去。

三张图来自用《木星轨道：请转人工》原素材重剪的 10.67 秒短片。仓库提供拍摄稿与剪辑单，原始视频需自备。

[剧本](skills/short-drama-craft/templates/first-cut/剧本.md) → [分镜](skills/short-drama-craft/templates/first-cut/分镜.md) → [逐镜提示词](skills/short-drama-craft/templates/first-cut/视频提示词.md) → [剪辑单](skills/short-drama-craft/templates/first-cut/vertical_plan.json) → [试拍与导出步骤](skills/short-drama-craft/references/idea-to-film.md)

## 没有视频 API，也能开始吗？

可以。先把戏写出来。需要画面时，再按手头的条件选。

| 你手上有什么 | 现在能做什么 |
|---|---|
| 一句点子，无视频 API | 写故事、对白、分镜、角色与场景设定，给出逐镜拍摄说明 |
| 已有素材 | 按镜号整理片段，核对原声、字幕和画幅，缺哪镜补哪镜 |
| 助手内置的视频工具 | 先查当前账号能否生成、支持哪种画幅和声音、试一镜需要多少积分 |
| 视频生成网页 | 复制[一镜试拍卡](skills/short-drama-craft/references/video-access.md#一镜试拍卡)到网页，生成后把视频交回助手 |
| 已授权的视频工具或接口 | 按[视频接入指南](skills/short-drama-craft/references/video-access.md)确认模型、费用和素材授权，先验一镜，再拍余下镜头 |

用 WorkBuddy 时，先看「新建任务」的[生图生视频](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Design-Idea)。如果工具可用，把第一镜的拍摄词交给它，先核对[积分消耗与授权](https://www.workbuddy.cn/docs/workbuddy/Changelog-5.9.1)。选用外部接口时，可以直接这样问助手。

> 我在……设备上用……平台。请先检查有哪些可用连接，再教我在本机配置。第一镜拍 6 秒，选什么模型，会发出哪些素材，要花多少钱？先帮我算，暂时别提交。

第三方视频服务按平台计费。只告诉助手平台和设备，不要把密钥粘贴到聊天或项目里。批量检查需 Python 3.10+，媒体检查需 FFmpeg 和 ffprobe，竖屏导出另需 Pillow 和中文字体。内置模板导出竖屏 MP4 与 SRT，横屏可按同一剪辑单用已有工具另行导出。

[开源版采用 MIT 许可](./LICENSE)。开源仓库可一次安装两个技能，`short-drama-script` 负责剧本，`short-drama-craft` 接手制作与返修。见[安装方式](#安装方式)。

## 六部短剧的实际做法

**《杯酒释兵权》**　给 WorkBuddy 两张科幻角色图，从古装定妆开始，先试拍一句「坐」和半张饼的来历，再用 12 条带普通话原声的素材剪出 83 秒竖屏短剧。见[中文试拍稿、续拍记录和关键动作剪法](skills/short-drama-craft/references/workbuddy.md)。

**《木星轨道：请转人工》**　全片有 100 个镜头，涉及多场衔接、独立配音、仪表动画和中断续拍。详见[故事结构](skills/short-drama-script/references/story-engine-and-episode-arc.md)和[制作复盘](skills/short-drama-craft/references/postmortem-and-methodology.md)。

**《木星轨道：最后三发》抖音 9:16 竖屏成片（v10 · 7.8头身比例 Previs + 3.0头身盾锁 + 严格三发守恒 + 非刚性呼吸反僵硬）**

![《木星轨道：最后三发》抖音 9:16 竖屏成片实拍抽帧](./assets/kunlun7-vertical-showcase.jpg)

**《泳池边的收购案》抖音 9:16 竖屏成片（v4 · 真人原照 1:1 锁脸 + 坐姿母版 + 1D 直轨推拉门 + 航拍单锁 + 静音带货终局）**

![《泳池边的收购案》抖音 9:16 竖屏成片实拍抽帧](./assets/jinlaohu-vertical-showcase.jpg)

**《明光殿伏刀》抖音 9:16 竖屏精华版（v6 · 北魏洛阳 · 四幕定制纯器乐 + 动态闪避 + 双层光流去抖）**

![《明光殿伏刀》抖音 9:16 竖屏精华版成片实拍](./assets/mingguangdian-vertical-showcase.jpg)

**《兴教门之变》抖音 9:16 竖屏精华版（v8 · 后唐洛阳 · 原生音画同出 + 1.6m 强弓比例锁 + 三拍时空过渡）**

![《兴教门之变》抖音 9:16 竖屏精华版成片实拍抽帧](./assets/hero-vertical-showcase.jpg)

## 这个 Skill 在各个场景能解决什么

下列六个场景来自另外四部短剧的成片、历史备份、运动曲线和检查脚本输出。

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

### 场景六：硬科幻战术枪战、广角比例 Previs、台词弹药守恒与反僵硬呼吸审计
解决 `24mm` 宽景直生出 `5` 头身矮巨人、能量盾忽大忽小、写 `ZERO text` 反向印字、`0 cm` 贴胸开枪后切回远景且护盾复原、首帧预画激光束诱发 10 连发打穿“你还有两发”台词逻辑，以及冻结提示词/Ken-Burns 纯推镜造成的无呼吸蜡像：

![《木星轨道：最后三发》门禁修复前后对比](./assets/kunlun7-before-after-cases.jpg)

![去相机运动补偿的非刚性人体关节运动审计前后对比](./assets/kunlun7-nonrigid-motion-qc.jpg)

---

## 质量倒金字塔

两个 `SKILL.md` 只负责选择当前任务和检查入口。重复错误按[纠错顺序](skills/short-drama-craft/references/quality-pyramid.md)处理。

| 先后 | 实现 | 示例 |
|---|---|---|
| 1. 输入和时间轴 | [单集文件分工](skills/short-drama-craft/references/production-contract.md)与 [edit_plan.py](skills/short-drama-craft/scripts/edit_plan.py) | 同一剪辑单驱动静态检查、竖屏导出、音画与运动核验。无效切点在编码前就会被拒绝 |
| 2. 静态检查 | [编剧检查](skills/short-drama-script/scripts/estimate_script.py)与[提示词、剪辑单检查](skills/short-drama-craft/scripts/audit_drama_plan.py) | 对照显示余量与报数，沿剧本原句、视频台词、剪辑单字幕逐步核对 |
| 3. 成片验证 | [总检查](skills/short-drama-craft/scripts/run_quality_gates.py) | 汇总横竖两版的实测帧数、音画偏差、响度、运动告警和未测项 |
| 4. 人工复核 | 按镜号回看、实听 | 核对嘴型、实际开火次数、道具状态和表演。区分人物说谎与剧本错误 |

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

打开 WorkBuddy [商店页](https://www.workbuddy.cn/share/asset?shareCode=tWD7FUwHYxg8141Op8pWG2&sig=0jAid9LVcC0cS2lP)，点「在 WorkBuddy 打开」。商店版把编剧和制作合成一个入口，实际版本见详情页。下面两种方式用于安装仓库里的两个独立技能。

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
├── assets/                                          # 五部短剧的实帧、修复对比与运动检查图（无 EXIF）
│   ├── kunlun7-vertical-showcase.jpg
│   ├── kunlun7-before-after-cases.jpg
│   ├── kunlun7-nonrigid-motion-qc.jpg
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
    │   ├── SKILL.md                                 # 编剧任务索引和交接检查
    │   ├── references/
    │   │   ├── story-engine-and-episode-arc.md      # 一句话故事核、六支点、两难/巧合、微短剧五拍弧线与分集状态账
    │   │   ├── dialogue-adaptation-and-polish.md    # 对白博弈、潜台词、暗梗留白、外语语序、改编与去 AI 味清单
    │   │   └── screenplay-format-and-examples.md    # 标准 剧本.md 语法、六种制作标记、无损整理与完整范例
    │   └── scripts/
    │       └── estimate_script.py                   # 纯标准库内存估时、VO 占比统计与单句 >44 字超载/心理词预警
    └── short-drama-craft/
        ├── SKILL.md                                 # 制作任务索引和检查入口
        ├── templates/first-cut/                     # 三镜剧本、分镜、视频提示词与剪辑单
        ├── references/
        │   ├── idea-to-film.md                      # 从一句创意到第一版 MP4
        │   ├── video-access.md                      # 已有素材、网页试拍与视频 API 引导
        │   ├── workbuddy.md                         # 《杯酒释兵权》试拍、续拍与剪辑实例
        │   ├── production-contract.md               # 阶段边界、文件所有权、JSON 字段与帧采样契约
        │   ├── quality-pyramid.md                   # 质量倒金字塔与纠错升级规则
        │   ├── postmortem-and-methodology.md        # 音画同出复盘、原照锁脸、字速盲听、古建器物考据与配乐避审
        │   ├── script-keyframe-and-prompt-craft.md  # 对白博弈/暗梗、首帧五步法、换朝向左右陈设公式与 H3 六段模板
        │   ├── continuity-and-prop-gates.md         # 道具比例锁、坐姿母版、大景/画中画全员锁、1D推拉门与刚体避坑
        │   ├── narrative-editing-gates.md           # 因果台词依赖、三拍过渡、审片六档止损、呼吸余量与电话带通滤波
        │   └── vertical-mastering-and-qc.md         # 双层抖动光流修复、帧—采样硬锁、HDR/BT.601/VFR 防坑与双轨验收
        └── scripts/
            ├── edit_plan.py                         # 剪辑单校验、整数帧时间轴、字幕和幕次范围
            ├── run_quality_gates.py                 # 检查当前已有的剧本、提示词、剪辑单和指定成片
            ├── check_workbuddy_takes.py             # 只读核对工作台视频请求与本地原片
            ├── audit_drama_plan.py                  # 自动检查提示词与竖屏计划（含字速、推拉门、水陆分区、反冻结词、防ZERO印字、预画光束与跳切）
            ├── audit_actor_motion.py                # 抵消镜头缩放和平移后筛查低运动片段
            ├── check_delivery_qc.py                 # 独立零依赖交付质检（faststart/BT.709/CFR/LUFS/黑冻闪帧/联动同步）
            ├── dejudder_pulldown.py                 # 扫描并分段光流修复 AI 视频 3:4 抽帧死帧（SHA-256 防旧备份误覆盖）
            ├── prop_audit_sheet.py                  # 生成全片道具/构图横向对比图（含 9:16 裁切框与标尺预览）
            ├── speech_envelope.py                   # 输出 0.25s 音频 RMS 包络、对白起止点与合生视频单帧切点
            ├── verify_av_sync.py                    # 逐镜交叉相关 + 切镜帧检测，拦截多镜拼接累积音画漂移
            └── vertical_cut_template.py             # 16:9→1080×1920 帧—采样硬锁/BT.709矩阵转换/余弦横摇与母带模板
```

## 内置脚本快速预览

从仓库根目录运行。文本检查只需要 Python 3.10+。检查素材和成片需要 FFmpeg、ffprobe。竖屏导出和生成对照图还需要 Pillow，安装 NumPy 可加速运动与音画检查。

```bash
EP="剧集/EP001"
QC="skills/short-drama-craft/scripts/run_quality_gates.py"

# 出首帧前单查分镜，有视频提示词时可直接执行下一条
python3 skills/short-drama-craft/scripts/audit_drama_plan.py --prompts "$EP/分镜.md" --strict

# 素材未生成，先查剧本、视频提示词和剪辑单
python3 "$QC" --project-dir "$EP" --skip-media --strict

# 剧本、按放映顺序排列的拍摄单和剪辑单齐备，且要保留全部对白时
python3 "$QC" --project-dir "$EP" --skip-media --full-dialogue --strict

# 横竖同剪时分别检查两个文件。只在确认 D02 是纯物件镜头时排除它
python3 "$QC" --project-dir "$EP" --strict --json \
  --master 制作成果/成片/横屏版.mp4 \
  --master 制作成果/成片/竖屏版.mp4 \
  --motion-exclude D02
```

`--master` 相对于单集目录，文件名按项目实际替换。没有剪辑单时不会声称验证了跨镜同步或人物运动。单项工具可独立运行。

```bash
# 1. 剧本阶段内存估时、VO 占比统计与单句 44 字门禁
python3 skills/short-drama-script/scripts/estimate_script.py \
  "$EP/剧本.md" --target-seconds 150 --strict

# 2. 检测对白起止时间与多镜合生视频的精确切点（兼容无音轨静音镜头）
python3 skills/short-drama-craft/scripts/speech_envelope.py clip.mp4 --scene-cuts

# 3. 批量体检提示词与竖屏剪辑计划（拦截玩具武器、折断幻觉、超速对白、合页门悬浮栓、俯拍桌椅入水、微摇抖动与悬空句）
python3 skills/short-drama-craft/scripts/audit_drama_plan.py \
  --prompts "$EP/视频提示词.md" --plan "$EP/vertical_plan.json" --strict

# 4. 导出全片同道具/同角色横向对比图，并叠加 9:16 绿色裁切框与标尺预检
python3 skills/short-drama-craft/scripts/prop_audit_sheet.py \
  --spec audit_spec.json --out prop_audit.jpg --crop-9x16

# 5. 扫描并修复 AI 源片 18→24fps 3:4 抽帧顿挫（SHA-256 防重抽新片被旧备份覆盖、硬切点隔离、音轨无损直拷贝）
python3 skills/short-drama-craft/scripts/dejudder_pulldown.py --scan ./videos/
python3 skills/short-drama-craft/scripts/dejudder_pulldown.py --fix ./videos/clipA.mp4 --backup-dir ./videos/orig_pre_of

# 6. 基于 JSON 剪辑配置一键生成 1080×1920 抖音安全区竖屏成片 + .srt（.mkv 帧—采样硬锁 / 锁中心 / 2× yuv444p 余弦横摇）
python3 skills/short-drama-craft/scripts/vertical_cut_template.py \
  --config "$EP/vertical_plan.json" --out vertical_master.mp4

# 7. 交叉相关 + 切镜帧检测：核验横竖双版成片全部对白镜音画同步（拦截容器质检漏掉的后半段累积漂移）
python3 skills/short-drama-craft/scripts/verify_av_sync.py \
  --plan "$EP/vertical_plan.json" --master vertical_master.mp4 --max-drift-ms 35

# 8. 一站式独立交付质检（零外部 Skill 依赖：faststart / BT.709 / 真 CFR / LUFS / 黑冻闪帧 / 静音断档 + 联动同步检查）
python3 skills/short-drama-craft/scripts/check_delivery_qc.py \
  vertical_master.mp4 --profile douyin --plan "$EP/vertical_plan.json" --strict
```

## 许可协议

[MIT License](./LICENSE)
