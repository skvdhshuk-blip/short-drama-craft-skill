#!/usr/bin/env python3
"""Compare dialogue cues per character, producing listening notes, not speaker IDs."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess as sp
import sys
from collections import defaultdict
from pathlib import Path

RATE = 32000
FIELDS = "speaker cue start end guide baseline".split()
LEVELS = "low_db mid_db delta_low_db delta_mid_db".split()


def balance(mono, start: float, end: float):
    import numpy as np

    clip = mono[round(start * RATE):round(end * RATE)]
    if len(clip) < 0.30 * RATE:
        return None, "过短"
    # 32 ms windows, 50% overlap. Exclude quiet gaps, not background effects.
    frames = np.lib.stride_tricks.sliding_window_view(clip, 1024)[::512]
    power = np.mean(frames ** 2, axis=1)
    active = frames[power >= max(1e-6, power.max() * 0.01)]
    if len(active) < 8:
        return None, "有效声音不足"
    spectrum = (abs(np.fft.rfft(active * np.hanning(1024))) ** 2).sum(axis=0)
    hz = np.fft.rfftfreq(1024, 1 / RATE)

    def band(lo, hi):
        return spectrum[(hz >= lo) & (hz < hi)].sum()

    low, body, presence = band(140, 450), band(450, 945), band(1100, 3650)
    if min(low, body, presence) <= spectrum.sum() * 1e-6:
        return None, "频段信息不足"
    return 10 * np.log10([low / body, presence / (low + body)]), ""


def check_voice(media: Path, cues: Path) -> dict:
    import numpy as np

    if not media.is_file() or not cues.is_file():
        raise ValueError("请提供本地媒体文件和回听表。")
    with cues.open(encoding="utf-8-sig", newline="") as f:
        data = csv.DictReader(f, delimiter="\t")
        if not set(FIELDS).issubset(data.fieldnames or []):
            raise ValueError("回听表需要以下列 " + " ".join(FIELDS))
        rows = [{k: (r[k] or "").strip() for k in FIELDS} for r in data]
    if not rows:
        raise ValueError("回听表没有台词。")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file",
           "-i", str(media.resolve()), "-map", "0:a:0", "-ar", str(RATE),
           "-ac", "2", "-f", "s16le", "pipe:1"]
    result = sp.run(cmd, capture_output=True)
    if result.returncode or not result.stdout:
        raise ValueError("无法读取第一条音轨。" + result.stderr.decode(errors="replace")[:300])
    mono = np.frombuffer(result.stdout, dtype="<i2").reshape(-1, 2).mean(axis=1) / 32768
    anchors = defaultdict(list)
    measured = []
    for line, row in enumerate(rows, 2):
        row["guide"] = row["guide"] or "?"
        if not row["speaker"] or not row["cue"] or row["baseline"] not in ("0", "1"):
            raise ValueError(f"第 {line} 行需填写 speaker、cue 和 baseline (0/1)。")
        try:
            start, end = float(row["start"]), float(row["end"])
        except ValueError:
            raise ValueError(f"第 {line} 行的 start 和 end 需为秒数。") from None
        if not 0 <= start < end <= len(mono) / RATE:
            raise ValueError(f"第 {line} 行超出音轨或起止顺序有误。请核对剪辑版本。")
        value, reason = balance(mono, start, end)
        if row["baseline"] == "1" and value is not None:
            anchors[row["speaker"]].append(value)
        measured.append((start, row, value, reason))

    refs = {k: np.median(v, axis=0) for k, v in anchors.items()}
    previous, findings, output = {}, [], []
    for start, row, value, reason in sorted(measured, key=lambda x: x[0]):
        speaker, guide = row["speaker"], row["guide"]
        notes = []
        if guide == "?":
            notes.append("参考未知")
        else:
            if speaker in previous and previous[speaker] != guide:
                notes.append(f"参考变化 {previous[speaker]}→{guide}")
            previous[speaker] = guide
        if reason:
            notes.append(reason)
        else:
            row.update(zip(LEVELS[:2], value.round(2).tolist()))
            if speaker not in refs:
                notes.append("缺同角色基准")
            else:
                delta = value - refs[speaker]
                row.update(zip(LEVELS[2:], delta.round(2).tolist()))
                if np.max(abs(delta)) >= 3:
                    notes.append("频段差异")
        row["review"] = " / ".join(notes)
        if notes:
            findings.append({"severity": "REVIEW", "code": "VOICE_REVIEW",
                             "target": f"{speaker} {row['cue']} @ {start:.2f}s", "message": row["review"]})
        output.append(row)
    return {"ok": True, "cues_checked": len(output), "findings": findings, "cues": output}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("media", type=Path, help="Local master or aligned audio file.")
    ap.add_argument("cues", type=Path, help="UTF-8 TSV with columns: " + ", ".join(FIELDS))
    ap.add_argument("--json", action="store_true", help="Include structured review notes.")
    args = ap.parse_args()
    try:
        report = check_voice(args.media, args.cues)
    except (ValueError, OSError, ImportError, csv.Error) as exc:
        report = {"ok": False, "error": str(exc)}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif report["ok"]:
        writer = csv.DictWriter(sys.stdout, FIELDS + LEVELS + ["review"], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(report["cues"])
    else:
        print(report["error"], file=sys.stderr)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
