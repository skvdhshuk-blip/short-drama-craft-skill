---
name: short-drama-craft
description: >-
  从一句创意、剧本或已有素材制作 AI 短剧。衔接故事创作、分镜定妆、中文提示词、WorkBuddy 试拍和续拍、
  视频 API 接入引导和剪辑交付，也能返修动作、连戏、字幕和跨镜声线。Use for short-drama production from an idea through editing, or repair an existing cut.
license: MIT
metadata:
  version: "1.3.0"
---

# 短剧场记 · 从创意到成片

一句话就能开始。只给创意时，用 `short-drama-script` 写出第一场戏，然后按[从创意到成片](references/idea-to-film.md)继续到用户要求的阶段。没有视频 API 也照常写剧本、定妆说明、分镜和逐镜提示词。已有素材就从用户指定的阶段接手。

拍摄前按[视频接入指南](references/video-access.md)区分已有素材、网页生成和已授权工具或 API。先说清外部服务、素材去向和费用，不索要明文密钥。可执行时实际出片，缺能力时交付可用文件和下一步。台词、道具状态或站位改变，先改最早出错的文件，只重做受影响的镜头。重抽前保留好版本，先查已有任务编号，避免重复付费。

## 按任务选择工具

| 当前任务 | 先做什么 |
|---|---|
| 从零开拍、试用 | 从[三镜练习](templates/first-cut/分镜.md)看首帧、画外音与剪辑结果的关系。只做脚本时用 `--skip-media` |
| WorkBuddy 内置拍摄、中文直投或断点续拍 | 按[工作台实拍流程](references/workbuddy.md)先试一镜有对白和道具的戏。重试前核对在途任务与本地原片 |
| 拿到剧本、接手已有项目 | 查看[文件分工与剪辑单格式](references/production-contract.md)。先确认用户要交付的版本 |
| 多场单集、电话交叉剪辑、仪表动画 | 按[《请转人工》复盘](references/postmortem-and-methodology.md)安排表演、独立声音和图形。按原序保留全部对白时加 `--full-dialogue` |
| 定妆、首帧、视频提示词 | 按[参考图与提示词模板](references/script-keyframe-and-prompt-craft.md)区分静帧和视频。先核对静帧，再生成视频 |
| 轴线、比例、持物、战损、弹药 | 按[连戏与道具](references/continuity-and-prop-gates.md)核对前镜结果和后镜起点。用 `prop_audit_sheet.py` 看相邻画面 |
| 切镜、节奏、台词接不上 | 用 `speech_envelope.py --scene-cuts` 找切点，在[剪辑单](references/production-contract.md)标记关键字和动作的原片时刻，按[叙事剪辑](references/narrative-editing-gates.md)决定取舍 |
| 抖动、人物僵硬、声音漂移、横竖交付 | 按[母带与验收](references/vertical-mastering-and-qc.md)区分源片问题和拼接问题。竖屏用 `vertical_cut_template.py` |
| 同角色变声、发薄、电话感或电流声 | 依[声线回听](references/voice-continuity.md)核对参考和原片。用 [voice_check.py](scripts/voice_check.py) 列出回听点。保留指定原声 |
| 考据、重试或配额 | 查[制片复盘](references/postmortem-and-methodology.md) |
| 反复出现同类错误 | 按[纠错顺序](references/quality-pyramid.md)优先改输入或检查脚本 |

## 验证当前阶段

从本技能目录运行，`EP` 指向单集目录。出首帧前单查 `分镜.md`。已有视频提示词时从第二条开始。验收时 `--master` 使用相对单集目录的路径，按实际版本传入。

```bash
python3 scripts/audit_drama_plan.py --prompts "$EP/分镜.md" --strict
python3 scripts/run_quality_gates.py --project-dir "$EP" --skip-media --strict
python3 scripts/run_quality_gates.py --project-dir "$EP" --strict \
  --master 制作成果/成片/横屏版.mp4 --master 制作成果/成片/竖屏版.mp4
```

同一时间轴有角色回听表时，给带 `--master` 的命令加 `--voice-cues 声线回听.tsv`。此项另需 NumPy。

纯物件镜头按实际编号加 `--motion-exclude`。用 `--json` 查看 `skipped` 未测项和 `motion_review` 跨版待复核镜号。交付前对最终 MP4 抽看改动镜和接缝，实听对白。音画切点对齐不能证明嘴型正确，画面有变化也不能证明人在动。
