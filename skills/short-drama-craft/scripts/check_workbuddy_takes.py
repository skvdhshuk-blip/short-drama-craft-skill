#!/usr/bin/env python3
"""Reconcile WorkBuddy's video request table with local takes. Never submit a job."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess as sp
from collections import Counter, defaultdict
from pathlib import Path


def read_requests(log: str) -> dict[str, Counter]:
    requests = defaultdict(Counter)
    seen = set()
    columns = []
    for n, line in enumerate(log.splitlines(), 1):
        cells = [cell.strip(" *\t") for cell in line.strip().strip("|").split("|")]
        if cells[0] == "序号":
            columns = cells
        if not re.fullmatch(r"V\d+", cells[0]):
            continue
        row = dict(zip(columns, cells))
        shot = row.get("镜号", "")
        if cells[0] in seen or not shot.isdigit() or not row.get("结果"):
            raise ValueError(f"制作记录.md 第 {n} 行请核对唯一序号 V1、数字镜号和结果。")
        seen.add(cells[0])
        requests[shot][row["结果"]] += 1
    if not seen:
        raise ValueError("未找到视频记录。请核对工作台任务列表，勿据此重发。")
    return requests


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-dir", type=Path, required=True)
    root = ap.parse_args().project_dir
    try:
        requests = read_requests((root / "制作记录.md").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        ap.error(str(exc))
    videos = root / "制作成果/videos"
    if not shutil.which("ffmpeg"):
        ap.error("需要 FFmpeg 核对本地原片。无法检查时请先查原任务，勿重发。")
    total = Counter()
    pending = 0
    for shot, counts in sorted(requests.items()):
        total.update(counts)
        ready = False
        paths = [p for p in videos.glob(f"MOTION-*-{shot}*.mp4")
                 if re.fullmatch(rf"MOTION-.+-{shot}(?:-t\d+)?", p.stem)]
        if counts.keys() - {"成功", "失败"}:
            action = "查原任务，仍有进行中或状态未明的请求"
        elif paths and (len(paths) != 1 or counts["成功"] != 1):
            action = "核对成功记录、镜号与本地拍次"
        elif paths:
            result = sp.run(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-abort_on", "empty_output",
                             "-i", str(paths[0]),
                             "-map", "0:v:0", "-map", "0:a:0?", "-f", "null", "-"])
            ready = result.returncode == 0
            action = "核对输入后复用" if ready else "原片解码失败，先恢复文件"
        elif counts["成功"]:
            action = "已成功，查原任务补下载"
        elif counts["失败"] >= 2:
            action = "停止原样重试，核实失败原因和用量后单镜试拍"
        else:
            action = "核实受理和计费记录"
        if not ready:
            pending += 1
        print(f"{shot}  {counts.total()} 次，成功 {counts['成功']}，失败 {counts['失败']}  {action}")
    print(f"已记录 {len(requests)} 镜，{total.total()} 次请求，成功 {total['成功']}，失败 {total['失败']}，待处理 {pending} 镜")
    return int(pending > 0)


if __name__ == "__main__":
    raise SystemExit(main())
