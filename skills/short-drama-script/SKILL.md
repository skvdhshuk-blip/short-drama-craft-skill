---
name: short-drama-script
description: >-
  把点子、典故、网文或来稿写成可拍的短剧剧本，处理单集结构、分集大纲、改编、
  对白润色、拍摄稿格式与时长估算。Use for short-drama screenwriting and dialogue revision.
license: MIT
---

# 短剧编剧与交接

只处理用户要求的写作阶段。拍摄稿以 `剧本.md` 为准，保留人物说话方式、可见动作和连续性事实。定妆、机位、提示词、剪辑与成片验收交给 `short-drama-craft`。

| 任务 | 做法与参考 |
|---|---|
| 点子、单集、连载 | 用[故事结构](references/story-engine-and-episode-arc.md)找人物目标、代价与转折。短篇扩成多场单集看模式 C。多集用 `episode-map.jsonl` 记录各集结尾的现场状态 |
| 改编、对白、润色 | 按[对白与改编](references/dialogue-adaptation-and-polish.md)检查人物各自想赢什么。删掉观众已看懂的解释 |
| 整理来稿、写拍摄稿 | 按[剧本格式与范例](references/screenplay-format-and-examples.md)落场次和制作标记。只做整理时保留原稿，单列改意处 |

## 交接前

从本技能目录运行，`EP` 指向单集目录。有目标时长时加 `--target-seconds`，单位为秒。

```bash
python3 scripts/estimate_script.py "$EP/剧本.md" --strict
```

根据行号修复格式、不可拍动作、过长对白和报数矛盾。估时只用于安排节奏。最后通读人物的选择与代价，核对下一场接住的道具、伤势和剩余次数。
