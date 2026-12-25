#!/usr/bin/env python3
"""Scan and fix 18fps->24fps 3:4-pulldown cadence stutter in AI-generated videos.

Pure Python 3.10+ stdlib + ffmpeg/ffprobe (no numpy, no credentials, no hardcoded paths).

Why this happens:
  Some AI video generators internally synthesize 18 fps and pad to 24 fps via
  deterministic 3:4 pulldown (every 4th frame n % 4 == 3 duplicates the previous frame),
  causing a noticeable 6 Hz micro-stutter even when horizontal reframing is locked.

Examples:
  # Scan a directory or file(s) for 3:4 pulldown cadence
  python3 dejudder_pulldown.py --scan ./videos/

  # Fix affected clips safely (idempotent backup + hard-cut isolation + exact frame/audio preservation)
  python3 dejudder_pulldown.py --fix ./videos/clipA.mp4 ./videos/groupB.mp4 --backup-dir ./videos/orig_pre_of
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess as sp
import sys
import tempfile
from operator import sub
from pathlib import Path

SCAN_W, SCAN_H = 336, 192
SCENE_CUT_MAD = 20.0

MODES = {
    "aobmc": "minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=fdiff",
    "obmc": "minterpolate=fps=24:mi_mode=mci:mc_mode=obmc:me_mode=bilat:mb_size=16:search_param=32:scd=fdiff",
}


def probe_nb_frames(path: Path) -> int:
    out = sp.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=nb_frames", "-of", "csv=p=0", str(path),
        ],
        text=True,
    ).strip()
    if out.isdigit() and int(out) > 0:
        return int(out)
    out2 = sp.check_output(
        [
            "ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
            "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path),
        ],
        text=True,
    ).strip()
    return int(out2)


def has_audio_stream(path: Path) -> bool:
    out = sp.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=index", "-of", "csv=p=0", str(path),
        ],
        text=True,
    ).strip()
    return bool(out)


def analyze_cadence(path: Path, dup_phase: int = 3) -> dict:
    raw = sp.check_output(
        [
            "ffmpeg", "-v", "error", "-i", str(path),
            "-vf", f"scale={SCAN_W}:{SCAN_H},format=gray",
            "-f", "rawvideo", "-pix_fmt", "gray", "-",
        ]
    )
    frame_size = SCAN_W * SCAN_H
    n_frames = len(raw) // frame_size
    if n_frames < 8:
        return {"n": n_frames, "phases": [0.0] * 4, "min_idx": 0, "ratio": 1.0, "cons": 0.0, "cuts": [], "flagged": False}

    # Subsample stride 4 (16,128 pixels/frame) for fast stdlib MAD computation.
    prev = raw[0:frame_size:4]
    n_px = len(prev)
    mads: list[float] = []
    for i in range(1, n_frames):
        off = i * frame_size
        cur = raw[off:off + frame_size:4]
        mad = sum(map(abs, map(sub, cur, prev))) / n_px
        mads.append(mad)
        prev = cur

    cuts = [i for i, v in enumerate(mads) if v >= SCENE_CUT_MAD]
    phases: list[float] = []
    for k in range(4):
        vals = [v for i, v in enumerate(mads) if i % 4 == k and v < SCENE_CUT_MAD]
        phases.append(sum(vals) / len(vals) if vals else 0.0)

    min_idx = min(range(4), key=lambda k: phases[k])
    max_val = max(phases) if phases else 0.0
    ratio = phases[min_idx] / (max_val + 1e-6)

    n_grp = len(mads) // 4
    valid_grp = 0
    consistent = 0
    for g in range(n_grp):
        blk = mads[4 * g:4 * g + 4]
        if max(blk) >= SCENE_CUT_MAD:
            continue
        valid_grp += 1
        if min(range(4), key=lambda k: blk[k]) == min_idx:
            consistent += 1
    cons = (100.0 * consistent / valid_grp) if valid_grp else 0.0

    expected_diff_idx = (dup_phase - 1) % 4
    flagged = (min_idx == expected_diff_idx) and (ratio < 0.72 or cons >= 68.0)
    return {
        "n": n_frames,
        "phases": [round(x, 2) for x in phases],
        "min_idx": min_idx,
        "ratio": round(ratio, 2),
        "cons": round(cons, 1),
        "cuts": cuts,
        "flagged": flagged,
    }


def collapse_cut_boundaries(cuts: list[int], n_frames: int) -> list[int]:
    """Convert diff indices (frame i -> i+1) into clean sub-shot split frame indices (min 8 frames/segment)."""
    if not cuts:
        return []
    grouped: list[int] = []
    for c in cuts:
        # diff index c separates frame c and frame c+1 -> new shot starts at c+1
        sf = c + 1
        if sf < 8 or sf > n_frames - 8:
            continue
        if not grouped or sf - grouped[-1] >= 8:
            grouped.append(sf)
    return grouped


def expand_targets(items: list[Path]) -> list[Path]:
    out: list[Path] = []
    for item in items:
        if item.is_dir():
            out.extend(sorted(p for p in item.glob("*.mp4") if not p.name.endswith(".bak.mp4")))
        elif item.is_file():
            out.append(item)
        else:
            print(f"WARN: skipping missing path {item}", file=sys.stderr)
    return out


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_backup(src: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    bak = backup_dir / src.name
    if not bak.exists():
        shutil.copy2(src, bak)
        print(f"  [BACKUP] {src.name} -> {bak}", flush=True)
    return bak


def fix_clip(src: Path, backup_dir: Path, dup_phase: int, mode: str, cut_arg: str, crf: int, reprocess: bool = False) -> None:
    backup_dir.mkdir(parents=True, exist_ok=True)
    bak = backup_dir / src.name
    sha_marker = backup_dir / f"{src.name}.out_sha256"
    src_sha = file_sha256(src)

    already_fixed = bak.exists() and sha_marker.is_file() and src_sha == sha_marker.read_text(encoding="utf-8").strip()
    if already_fixed and not reprocess:
        print(f"  [SKIP] {src.name}: already de-juddered (pass --reprocess to re-encode from backup)", flush=True)
        return

    if not (reprocess and bak.exists()):
        if bak.exists():
            bak_sha = file_sha256(bak)
            if bak_sha != src_sha:
                prev = backup_dir / f"{src.stem}.prev-{bak_sha[:8]}{src.suffix}"
                if not prev.exists():
                    shutil.move(str(bak), str(prev))
                shutil.copy2(src, bak)
                print(f"  [BACKUP-REFRESH] {src.name} -> {bak} (archived old backup to {prev.name})", flush=True)
        else:
            shutil.copy2(src, bak)
            print(f"  [BACKUP] {src.name} -> {bak}", flush=True)

    n_frames = probe_nb_frames(bak)
    has_audio = has_audio_stream(bak)
    mi_filter = MODES[mode]

    if cut_arg == "auto":
        info = analyze_cadence(bak, dup_phase=dup_phase)
        cut_frames = collapse_cut_boundaries(info["cuts"], n_frames)
    elif cut_arg.lower() in ("none", ""):
        cut_frames = []
    else:
        cut_frames = sorted({int(x.strip()) for x in cut_arg.split(",") if x.strip() and 0 < int(x.strip()) < n_frames})

    bounds = [0, *cut_frames, n_frames]
    segments = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]

    with tempfile.NamedTemporaryFile(dir=src.parent, prefix=".of_", suffix=".mp4", delete=False) as tf:
        tmp_out = Path(tf.name)
    try:
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(bak)]
        if len(segments) == 1:
            vf = (
                f"select='not(eq(mod(n\\,4)\\,{dup_phase}))',setpts=N/(18*TB),"
                f"{mi_filter},"
                f"unsharp=3:3:0.35:3:3:0.0:enable='gt(mod(n\\,4)\\,0)',"
                f"tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame={n_frames},setpts=N/(24*TB),format=yuv420p"
            )
            cmd.extend(["-vf", vf, "-map", "0:v:0"])
        else:
            split_tags = "".join(f"[s{i}]" for i in range(len(segments)))
            fc_parts = [f"[0:v]split={len(segments)}{split_tags}"]
            out_tags = []
            for i, (a, b) in enumerate(segments):
                seg_len = b - a
                tag = f"[v{i}]"
                out_tags.append(tag)
                fc_parts.append(
                    f"[s{i}]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS,"
                    f"select='not(eq(mod(n+{a}\\,4)\\,{dup_phase}))',setpts=N/(18*TB),"
                    f"{mi_filter},"
                    f"unsharp=3:3:0.35:3:3:0.0:enable='gt(mod(n\\,4)\\,0)',"
                    f"tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame={seg_len},setpts=N/(24*TB),format=yuv420p{tag}"
                )
            fc_parts.append(f"{''.join(out_tags)}concat=n={len(segments)}:v=1:a=0[vout]")
            cmd.extend(["-filter_complex", ";".join(fc_parts), "-map", "[vout]"])

        if has_audio:
            cmd.extend(["-map", "0:a:0", "-c:a", "copy"])
        cmd.extend([
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-fps_mode", "cfr", "-r", "24",
            "-movflags", "+faststart", str(tmp_out),
        ])
        sp.run(cmd, check=True)
        n_out = probe_nb_frames(tmp_out)
        if n_out != n_frames:
            raise RuntimeError(f"{src.name}: frame count mismatch {n_frames} -> {n_out}")
        os.replace(tmp_out, src)
        sha_marker.write_text(file_sha256(src) + "\n", encoding="utf-8")
        seg_desc = "single" if len(segments) == 1 else f"cuts={cut_frames}"
        print(f"  [OK] {src.name}: {n_frames} -> {n_out} frames (mode={mode}, {seg_desc})", flush=True)
    finally:
        if tmp_out.exists():
            tmp_out.unlink()


def main() -> int:
    ap = argparse.ArgumentParser(description="Scan and optical-flow de-judder 18->24fps 3:4-pulldown clips.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--scan", nargs="+", type=Path, help="File(s) or directory(ies) to audit for 3:4 pulldown.")
    g.add_argument("--fix", nargs="+", type=Path, help="File(s) to de-judder in place (backed up first).")
    ap.add_argument("--backup-dir", type=Path, default=None, help="Backup directory for --fix (default: <parent>/orig_pre_of).")
    ap.add_argument("--dup-phase", type=int, default=3, choices=[0, 1, 2, 3], help="Duplicated frame index mod 4 (default: 3).")
    ap.add_argument("--mode", choices=sorted(MODES.keys()), default="aobmc", help="minterpolate preset (default: aobmc).")
    ap.add_argument("--cut-frames", default="auto", help="Hard-cut start frame indices (comma-separated), 'auto', or 'none'.")
    ap.add_argument("--crf", type=int, default=14, help="x264 CRF for re-encoded video (default: 14).")
    ap.add_argument("--reprocess", action="store_true", help="Re-encode from existing backup even if target was already de-juddered (e.g. when changing --mode or --cut-frames).")
    args = ap.parse_args()

    if args.scan:
        targets = expand_targets(args.scan)
        flagged_count = 0
        for p in targets:
            st = analyze_cadence(p, dup_phase=args.dup_phase)
            tag = " <-- 3:4 PULLDOWN" if st["flagged"] else ""
            if st["flagged"]:
                flagged_count += 1
            print(
                f"{p.name:28s} (n={st['n']:3d}): mod4={st['phases']} min={st['min_idx']} "
                f"ratio={st['ratio']:.2f} cons={st['cons']:5.1f}% cuts={st['cuts']}{tag}"
            )
        print(f"SCANNED: {len(targets)} clip(s), flagged={flagged_count}")
        return 0

    targets = expand_targets(args.fix)
    for p in targets:
        bdir = args.backup_dir if args.backup_dir is not None else (p.parent / "orig_pre_of")
        fix_clip(p, bdir, dup_phase=args.dup_phase, mode=args.mode, cut_arg=args.cut_frames, crf=args.crf, reprocess=args.reprocess)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
