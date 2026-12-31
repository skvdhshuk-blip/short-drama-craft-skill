# 短剧场记 · 从创意到成片

**用一句话告诉 AI 助手你想拍什么。** 短剧场记能帮你写剧本、定角色、拆分镜，再用中文试拍。已有素材也可以直接交给它，剪成带字幕的竖屏短片。写戏和拆镜不需要视频 API。

[在 WorkBuddy 免费试用](https://www.workbuddy.cn/share/asset?shareCode=tWD7FUwHYxg8141Op8pWG2&sig=0jAid9LVcC0cS2lP) · [下载开源版](https://github.com/skvdhshuk-blip/short-drama-craft-skill/releases/latest) · [三镜示例](#三镜示例) · [视频接入](skills/short-drama-craft/references/video-access.md) · [六部作品](docs/cases.md)

## 安装方式

用 **WorkBuddy** 时，点上方试用链接，选择「在 WorkBuddy 打开」。商店版把编剧和制作放在同一个入口。

用 **命令行** 安装时，先确认已安装 Node.js。在项目目录运行下面的命令，选中[编剧](skills/short-drama-script/SKILL.md)和[制作](skills/short-drama-craft/SKILL.md)两个技能。

```bash
npx skills add skvdhshuk-blip/short-drama-craft-skill
```

<details>
<summary>手动安装</summary>

下载并解压[最新发行包](https://github.com/skvdhshuk-blip/short-drama-craft-skill/releases/latest)，把 `skills/` 下的 `short-drama-script` 和 `short-drama-craft` 两个文件夹一起复制到助手的技能目录。保留各自的 `SKILL.md` 和子目录。新开对话后试试下面的请求。

</details>

## 三镜示例

把这句话发给助手，先看它怎么写戏。

> 飞船失去动力，船上只有一名驾驶员和他的仿生人搭档。救援队问有几个人被困。请用短剧场记写一场有反转的戏，拆成三镜，给我每镜的中文拍摄词。先不花钱。

<p align="center">
  <img width="21%" src="assets/first-cut-question.png" alt="第一镜，林曜听见接线员问「报一下被困人数」">
  <img width="21%" src="assets/first-cut-signal.png" alt="第二镜，仪表显示舱内生命信号只有 1">
  <img width="21%" src="assets/first-cut-answer.png" alt="第三镜，陈默回答「两个人」">
</p>

**为什么要插入仪表特写？** 如果陈默马上回答，观众只听到一个数字。先让观众看见仪表上只有 **1** 个生命信号，再听他说 **“两个人”**，就知道他把仿生人林曜也算进去了。

这段 10.67 秒的戏由《木星轨道：请转人工》的三个镜头剪成。仓库附[剧本](skills/short-drama-craft/templates/first-cut/剧本.md)、[分镜](skills/short-drama-craft/templates/first-cut/分镜.md)、[拍摄词](skills/short-drama-craft/templates/first-cut/视频提示词.md)和[剪辑单](skills/short-drama-craft/templates/first-cut/vertical_plan.json)。原片需自备，详见[试拍与剪辑步骤](skills/short-drama-craft/references/idea-to-film.md#跑一次三镜示例)。

## 你可以这样问

| 你从哪里开始 | 直接发给助手 | 具体做法 |
|---|---|---|
| 一段小说 | 把这一章改成 90 秒短剧，结尾让主角做一个回不了头的选择。 | [故事与对白](skills/short-drama-script/references/story-engine-and-episode-arc.md) |
| 两张角色图 | 让这两个人演古装对手戏。先换装定妆，再挑最难的一镜试拍。 | [定妆与分镜](skills/short-drama-craft/references/script-keyframe-and-prompt-craft.md) |
| 还没选视频工具 | 先看内置工具能拍什么、要多少积分。用不了就给我能粘到网页的试拍稿。 | [视频工具与 API](skills/short-drama-craft/references/video-access.md) |
| 拍到一半的项目 | 上次提交超时了。对照制作记录和已有原片，告诉我还缺哪几镜，先别重发。 | [中断续拍](skills/short-drama-craft/references/workbuddy.md) |
| 同一个角色像换了声音 | 主角后半段像在打电话。找出从哪一句开始，比较原片和横竖两版，先别重拍。 | [跨镜声线回听](skills/short-drama-craft/references/voice-continuity.md) |
| 一版粗剪 | 把宴席剪短 10 秒，保留那声“坐”和举杯后的停顿，另存一版竖屏。 | [保留关键动作与台词](skills/short-drama-craft/references/production-contract.md#剪短前标记关键字和动作) |

拍新画面时，可以用已授权的内置工具、生成网页或外部视频 API。先核对要发送的素材和单镜费用，再试拍。技能免费，视频服务可能另收费。密钥留在本机或连接器里。

## 本地运行

用 Python 3.10+ 在仓库根目录检查三镜示例，无需下载视频或开通服务。

```bash
python3 skills/short-drama-craft/scripts/run_quality_gates.py \
  --project-dir skills/short-drama-craft/templates/first-cut \
  --full-dialogue --skip-media --strict
```

看到 `QUALITY GATES: 3 run, PASS`，表示剧本、拍摄计划和对白检查通过。检查实际音视频还需要 FFmpeg 和 ffprobe，导出竖屏 MP4 与 SRT 字幕另需 Pillow 和中文字体。

[剪辑与检查命令](docs/commands.md) · [连戏与道具](skills/short-drama-craft/references/continuity-and-prop-gates.md) · [纠错顺序](skills/short-drama-craft/references/quality-pyramid.md) · [MIT 许可](LICENSE)
