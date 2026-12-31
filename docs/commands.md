# 剪辑与检查命令

[返回首页](../README.md) · [单集文件与剪辑单](../skills/short-drama-craft/references/production-contract.md) · [六部作品](cases.md)

以下命令从开源版仓库根目录运行，使用同一个终端窗口。商店版已把编剧脚本合并到制作目录，可按包内 `SKILL.md` 操作。

| 任务 | 需要的工具 |
|---|---|
| 剧本、提示词和剪辑单检查 | Python 3.10+ |
| 探测素材、核对声音 | 再安装 FFmpeg 和 ffprobe。NumPy 可加速运动与音画检查 |
| 导出竖屏片或生成对照图 | 再安装 Pillow，准备中文字体 |

## 先用三镜稿试一次

复制示例到临时目录，单独检查分镜，再核对剧本、拍摄词和字幕。只读文本，不需要视频账号。

```bash
CRAFT="skills/short-drama-craft"
TOOLS="$CRAFT/scripts"
EP="$(mktemp -d)/三镜练习"
cp -R "$CRAFT/templates/first-cut" "$EP"

python3 "$TOOLS/audit_drama_plan.py" --prompts "$EP/分镜.md" --strict
python3 "$TOOLS/run_quality_gates.py" --project-dir "$EP" --full-dialogue --skip-media --strict
```

`--full-dialogue` 适用于原序保留全部对白的正片。预告片有意删句时，去掉这个选项。换成自己的项目时，把 `EP` 改为单集目录，后面命令沿用这个路径。

## 拿到原片后

按[三镜示例的文件表](../skills/short-drama-craft/references/idea-to-film.md#跑一次三镜示例)放好带声原片，根据实际素材调整 `vertical_plan.json` 中的切点、构图和字幕。独立配音先混入对应镜头，已有原声就不要重复叠加。

```bash
python3 "$TOOLS/run_quality_gates.py" --project-dir "$EP" --full-dialogue --strict
python3 "$TOOLS/vertical_cut_template.py" --config "$EP/vertical_plan.json" --out "$EP/竖屏版.mp4"
python3 "$TOOLS/run_quality_gates.py" --project-dir "$EP" --master 竖屏版.mp4 \
  --motion-exclude D87 --full-dialogue --strict
```

模板写出竖屏 MP4 和同名 SRT 字幕。D87 是仪表特写，所以跳过这一镜的人物运动检查。其他项目只排除已确认无人出镜的镜号。检查横竖两版时，先用原画幅另行导出横版，再为同一剪辑单传入两个 `--master`。相对路径从单集目录计算。

```bash
python3 "$TOOLS/run_quality_gates.py" --project-dir "$EP" \
  --master 横屏版.mp4 --master 竖屏版.mp4 --strict --json
```

查看 `skipped` 了解未测项，按 `motion_review` 中的镜号回看。同步检查能定位声音偏移，嘴型、停顿和人物反应仍需对照片段判断。

## 检查同一角色的前后声线

将[示例表](../skills/short-drama-craft/templates/voice-cues.tsv)复制到单集目录，按成片实听填写角色、台词、起止时间和实际参考版本。把每位角色已认可的对白标成基准。以下检查另需 NumPy 1.20+。

```bash
python3 "$TOOLS/voice_check.py" "$EP/横屏版.mp4" "$EP/声线回听.tsv"
python3 "$TOOLS/run_quality_gates.py" --project-dir "$EP" --master 横屏版.mp4 \
  --master 竖屏版.mp4 --voice-cues 声线回听.tsv --json
```

只有对白时间一致时两版才共用表格。先听反馈位置和参考变化点，再看频段差异。`REVIEW` 用于[人工回听](../skills/short-drama-craft/references/voice-continuity.md)，不会自动判成换人或触发重拍。旧项目不传 `--voice-cues` 时检查项照旧。

## 只检查一个问题

下表的 `clip.mp4`、`videos/` 和 `audit.json` 需要换成自己的文件。脚本名称链接到用法和参数。

| 任务 | 命令 |
|---|---|
| [估算剧本时长](../skills/short-drama-script/scripts/estimate_script.py) | `python3 skills/short-drama-script/scripts/estimate_script.py "$EP/剧本.md" --target-seconds 90 --strict` |
| [核对 WorkBuddy 续拍记录](../skills/short-drama-craft/references/workbuddy.md) | `python3 "$TOOLS/check_workbuddy_takes.py" --project-dir "$EP"` |
| [检查切点与关键台词](../skills/short-drama-craft/scripts/audit_drama_plan.py) | `python3 "$TOOLS/audit_drama_plan.py" --prompts "$EP/视频提示词.md" --plan "$EP/vertical_plan.json" --strict` |
| [查对白起止和切镜](../skills/short-drama-craft/scripts/speech_envelope.py) | `python3 "$TOOLS/speech_envelope.py" clip.mp4 --scene-cuts` |
| [对照道具和竖屏裁切](../skills/short-drama-craft/scripts/prop_audit_sheet.py) | `python3 "$TOOLS/prop_audit_sheet.py" --spec audit.json --out prop_audit.jpg --crop-9x16` |
| [检查重复帧](../skills/short-drama-craft/scripts/dejudder_pulldown.py) | `python3 "$TOOLS/dejudder_pulldown.py" --scan videos/` |
| [排查推镜掩盖的人物僵硬](../skills/short-drama-craft/scripts/audit_actor_motion.py) | `python3 "$TOOLS/audit_actor_motion.py" clip.mp4 --sheet motion.jpg` |
| [核对音画同步](../skills/short-drama-craft/scripts/verify_av_sync.py) | `python3 "$TOOLS/verify_av_sync.py" --plan "$EP/vertical_plan.json" --master "$EP/竖屏版.mp4" --max-drift-ms 35` |
| [检查竖屏交付文件](../skills/short-drama-craft/scripts/check_delivery_qc.py) | `python3 "$TOOLS/check_delivery_qc.py" "$EP/竖屏版.mp4" --profile douyin --plan "$EP/vertical_plan.json" --strict` |

确认源片有规律地重复帧后，在副本上运行 `python3 "$TOOLS/dejudder_pulldown.py" --fix videos/clipA.mp4 --backup-dir videos/orig_pre_of`。回看切点，检查动作边缘和声音，再决定是否替换原片。
