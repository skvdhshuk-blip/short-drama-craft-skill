#!/usr/bin/env python3
"""Measure audio RMS speech envelopes and detect exact scene-change cuts in AI video clips.

Usage:
  python3 speech_envelope.py clip.mp4
  python3 speech_envelope.py group_clip.mp4 --scene-cuts --bin 0.25 --start 3.0 --end 7.8
"""

from __future__ import annotations

import argparse
import math
import re
import struct
import subprocess as sp
from pathlib import Path


def probe_duration(path: Path) -> float:
    out = sp.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def has_audio_stream(path: Path) -> bool:
    out = sp.check_output(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "a",
            "-show_entries", "stream=index",
            "-of", "csv=p=0",
            str(path),
        ],
        text=True,
    ).strip()
    return bool(out)


def rms_bins(path: Path, t0: float, t1: float | None, bin_sec: float) -> list[tuple[float, float, float]]:
    sr = 16000
    cmd = ["ffmpeg", "-v", "error"]
    if t0 > 0:
        cmd.extend(["-ss", f"{t0:.3f}"])
    cmd.extend(["-i", str(path)])
    if t1 is not None:
        cmd.extend(["-t", f"{max(0.05, t1 - t0):.3f}"])
    cmd.extend(["-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "pipe:1"])
    raw = sp.check_output(cmd)
    n = len(raw) // 2
    if n == 0:
        return []
    samples = struct.unpack(f"<{n}h", raw)
    step = max(1, int(round(sr * bin_sec)))
    bins: list[tuple[float, float, float]] = []
    for i in range(0, n, step):
        chunk = samples[i:i + step]
        if not chunk:
            continue
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk)) / 32768.0
        db = 20.0 * math.log10(max(rms, 1e-5))
        bins.append((round(t0 + i / sr, 3), round(t0 + (i + len(chunk)) / sr, 3), round(db, 1)))
    return bins


def detect_speech_span(bins: list[tuple[float, float, float]], rel_db: float = 20.0, floor_db: float = -37.0) -> tuple[float, float] | None:
    if not bins:
        return None
    peak = max(b[2] for b in bins)
    thresh = max(floor_db, min(-26.0, peak - rel_db))
    hits = [b for b in bins if b[2] >= thresh]
    if not hits:
        return None
    clusters: list[list[tuple[float, float, float]]] = []
    for h in hits:
        if not clusters or h[0] - clusters[-1][-1][1] > 0.85:
            clusters.append([h])
        else:
            clusters[-1].append(h)
    main = [c for c in clusters if (c[-1][1] - c[0][0]) >= 0.25 or len(clusters) == 1]
    if not main:
        main = clusters
    return round(main[0][0][0], 2), round(main[-1][-1][1], 2)


def detect_scene_cuts(path: Path, threshold: float = 0.28) -> list[float]:
    r = sp.run(
        ["ffmpeg", "-i", str(path), "-vf", f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    return [round(float(m), 3) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Inspect clip duration, RMS speech envelope, and scene cuts.")
    ap.add_argument("video", type=Path, help="Input video/audio file.")
    ap.add_argument("--start", type=float, default=0.0, help="Start time in seconds (default: 0.0).")
    ap.add_argument("--end", type=float, default=None, help="Optional end time in seconds.")
    ap.add_argument("--bin", type=float, default=0.25, help="RMS bin size in seconds (default: 0.25).")
    ap.add_argument("--scene-cuts", action="store_true", help="Detect scene-change timestamps for multi-shot group clips.")
    ap.add_argument("--scene-threshold", type=float, default=0.28, help="FFmpeg scene filter threshold (default: 0.28).")
    args = ap.parse_args()

    dur = probe_duration(args.video)
    print(f"FILE: {args.video.name} | DURATION: {dur:.3f}s")

    if args.scene_cuts:
        cuts = detect_scene_cuts(args.video, args.scene_threshold)
        print(f"SCENE_CUTS (>{args.scene_threshold}): {cuts}")
        if cuts:
            c = cuts[0]
            print(f"SUGGESTED_SAFE_SPLIT: shot1=[0.00, {max(0.0, c - 0.04):.2f}]  shot2=[{c + 0.04:.2f}, {max(0.0, dur - 0.03):.2f}]")

    start = max(0.0, min(args.start, dur))
    end = min(args.end, dur) if args.end is not None else None
    if not has_audio_stream(args.video):
        print("AUDIO_STREAM: none")
        print("SPEECH_SPAN: none")
        return 0
    if start >= dur:
        print(f"WARN: start ({args.start:.3f}s) >= duration ({dur:.3f}s); no audio window to inspect.")
        print("SPEECH_SPAN: none")
        return 0

    bins = rms_bins(args.video, start, end, args.bin)
    span = detect_speech_span(bins)
    print(f"SPEECH_SPAN: {span if span else 'none'}")
    print("RMS_DB:", " ".join(f"{s:.2f}:{db:.0f}" for s, _, db in bins))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
