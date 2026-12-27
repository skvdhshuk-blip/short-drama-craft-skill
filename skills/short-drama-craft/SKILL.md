---
name: short-drama-craft
description: >-
  制作或返修 AI 真人短剧与剧情短片。从定稿剧本做定妆、首帧、视频提示词、连戏检查、
  多场单集剪辑与横竖母带，检查独立音轨、口型、动作、字幕、音画同步和成片质量。
  Use for AI short-drama production, continuity repair, vertical editing and delivery QC.
license: MIT
---

# 真人短剧制作与交付

已有素材时从出问题的阶段开始。写剧本或改故事用 `short-drama-script`。台词、道具状态或站位改变，先改最早出错的文件，只重做受影响的镜头。重抽前保留好版本，先查已有任务编号，避免重复付费。

## 按任务选择工具

| 当前任务 | 先做什么 |
|---|---|
| 拿到剧本、接手已有项目 | 查看[文件分工与剪辑单格式](references/production-contract.md)。先确认用户要交付的版本 |
| 多场单集、电话交叉剪辑、仪表动画 | 按[《请转人工》复盘](references/postmortem-and-methodology.md)安排表演、独立声音和图形。按原序保留全部对白时加 `--full-dialogue` |
| 定妆、首帧、视频提示词 | 按[参考图与提示词模板](references/script-keyframe-and-prompt-craft.md)区分静帧和视频。先核对静帧，再生成视频 |
| 轴线、比例、持物、战损、弹药 | 按[连戏与道具](references/continuity-and-prop-gates.md)核对前镜结果和后镜起点。用 `prop_audit_sheet.py` 看相邻画面 |
| 切镜、节奏、台词接不上 | 用 `speech_envelope.py --scene-cuts` 找切点，按[叙事剪辑](references/narrative-editing-gates.md)决定保留、裁切或重拍 |
| 抖动、人物僵硬、声音漂移、横竖交付 | 按[母带与验收](references/vertical-mastering-and-qc.md)区分源片问题和拼接问题。竖屏用 `vertical_cut_template.py` |
| 考据、声线、重试或配额 | 查[制片复盘](references/postmortem-and-methodology.md) |
| 反复出现同类错误 | 按[纠错顺序](references/quality-pyramid.md)优先改输入或检查脚本 |

## 验证当前阶段

从本技能目录运行，`EP` 指向单集目录。出首帧前单查 `分镜.md`。已有视频提示词时从第二条开始。验收时 `--master` 使用相对单集目录的路径，按实际版本传入。

```bash
python3 scripts/audit_drama_plan.py --prompts "$EP/分镜.md" --strict
python3 scripts/run_quality_gates.py --project-dir "$EP" --skip-media --strict
python3 scripts/run_quality_gates.py --project-dir "$EP" --strict \
  --master 制作成果/成片/横屏版.mp4 --master 制作成果/成片/竖屏版.mp4
```

纯物件镜头按实际编号加 `--motion-exclude`。用 `--json` 查看 `skipped` 未测项和 `motion_review` 跨版待复核镜号。交付前对最终 MP4 抽看改动镜和接缝，实听对白。音画切点对齐不能证明嘴型正确，画面有变化也不能证明人在动。
