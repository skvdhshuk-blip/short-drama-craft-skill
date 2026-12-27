#!/usr/bin/env python3
"""Standalone delivery QC gate for rendered AI short-drama MP4 masters.

Pure Python 3.10+ stdlib (optional numpy fast-path) + ffmpeg/ffprobe. Zero cloud or
third-party skill dependencies.

Checks performed:
  1. ISO BMFF faststart (`moov` before `mdat`) & platform file-size cap
  2. Resolution, aspect ratio, and duration limits (`douyin` 9:16 or `widescreen` 16:9)
  3. Video/audio codecs, `yuv420p` pixel format, stereo 44.1/48 kHz AAC
  4. Full BT.709 color tags (`color_primaries`, `color_transfer`, `color_space`)
  5. Constant frame rate (CFR), `r_frame_rate` vs `avg_frame_rate`, presentation-order frame gaps/duplicates
  6. EBU R128 integrated loudness (`-14 ± 2 LUFS`) and true peak (`<= -1.0 dBTP` + 0.1 dB tol)
  7. Visual content: non-flat first frame, black-frame ratio, longest frozen span, 1-frame flash spikes
  8. Audio content: silence ratio & mid-stream digital-zero dropout warnings
  9. Optional `--plan` integration: runs sibling `verify_av_sync.py` cross-correlation sync check

Examples:
  python3 check_delivery_qc.py vertical_master.mp4 --profile douyin --plan vertical_plan.json
  python3 check_delivery_qc.py widescreen_master.mp4 --profile widescreen --plan vertical_plan.json --json
"""

from __future__ import annotations

import argparse
import array
import json
import math
import re
import statistics
import struct
import subprocess as sp
import sys
from itertools import chain
from pathlib import Path

try:
    import numpy as np  # type: ignore
except Exception:
    np = None  # type: ignore


def parse_ratio(r: str | None) -> float:
    if not r or "/" not in r:
        return float(r) if r and r not in ("N/A", "0") else 0.0
    a, b = r.split("/", 1)
    af, bf = float(a), float(b)
    return (af / bf) if bf else 0.0


def inspect_faststart(path: Path) -> tuple[bool, int | None, int | None]:
    file_size = path.stat().st_size
    moov_off: int | None = None
    mdat_off: int | None = None
    offset = 0
    with path.open("rb") as f:
        while offset + 8 <= file_size:
            f.seek(offset)
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            size32, btype = struct.unpack(">I4s", hdr)
            name = btype.decode("ascii", errors="ignore")
            if size32 == 1:
                ext = f.read(8)
                if len(ext) < 8:
                    break
                box_size = struct.unpack(">Q", ext)[0]
            elif size32 == 0:
                box_size = file_size - offset
            else:
                box_size = size32
            if box_size < 8:
                break
            if name == "moov" and moov_off is None:
                moov_off = offset
            elif name == "mdat" and mdat_off is None:
                mdat_off = offset
            if moov_off is not None and mdat_off is not None:
                break
            offset += box_size
    ok = moov_off is not None and mdat_off is not None and moov_off < mdat_off
    return ok, moov_off, mdat_off


def probe_streams(path: Path) -> dict:
    raw = sp.check_output([
        "ffprobe", "-v", "error",
        "-show_format", "-show_streams",
        "-of", "json", str(path),
    ], text=True)
    return json.loads(raw)


def check_cfr_timing(path: Path, r_fps: float) -> tuple[int, int, int, float]:
    raw = sp.check_output([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "packet=pts_time",
        "-of", "csv=p=0", str(path),
    ], text=True)
    ts: list[float] = []
    for line in raw.splitlines():
        tok = line.strip().rstrip(",")
        if not tok or tok == "N/A":
            continue
        ts.append(float(tok))
    ts.sort()
    if len(ts) < 2:
        return len(ts), 0, 0, (1000.0 / r_fps if r_fps > 0 else 0.0)
    dts = [ts[i + 1] - ts[i] for i in range(len(ts) - 1)]
    med = statistics.median(dts)
    if med <= 0:
        med = (1.0 / r_fps) if r_fps > 0 else (1.0 / 24.0)
    dups = sum(1 for d in dts if d <= med * 0.25)
    gaps = sum(1 for d in dts if d > med * 1.50)
    return len(ts), dups, gaps, med * 1000.0


def measure_loudness(path: Path) -> tuple[float | None, float | None]:
    p = sp.run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
        "-af", "ebur128=peak=true", "-f", "null", "-",
    ], capture_output=True, text=True)
    txt = p.stderr
    # Grab the Summary block at the tail of ebur128 output
    tail = txt[txt.rfind("Summary:"):] if "Summary:" in txt else txt
    mi = re.search(r"\bI:\s*([+-]?\d+(?:\.\d+)?|-inf)\s*LUFS", tail)
    mp = re.search(r"True peak:\s*(?:\n\s*)?Peak:\s*([+-]?\d+(?:\.\d+)?|-inf)\s*dBFS", tail)
    if not mp:
        mp = re.search(r"\bPeak:\s*([+-]?\d+(?:\.\d+)?|-inf)\s*dBFS", tail)
    lufs = None if (not mi or mi.group(1) == "-inf") else float(mi.group(1))
    tp = None if (not mp or mp.group(1) == "-inf") else float(mp.group(1))
    return lufs, tp


def analyze_video_content(path: Path, fps: float) -> dict:
    w, h = 64, 36
    fsz = w * h
    raw = sp.check_output([
        "ffmpeg", "-v", "error", "-i", str(path),
        "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-",
    ])
    n = len(raw) // fsz
    if n == 0:
        return {"frames": 0, "first_luma": 0.0, "first_std": 0.0, "black_pct": 100.0, "frozen_s": 0.0, "low_motion": [], "flashes": 0}

    if np is not None:
        arr = np.frombuffer(raw[: n * fsz], dtype=np.uint8).reshape(n, fsz).astype(np.float32)
        first_luma = float(np.mean(arr[0]))
        first_std = float(np.std(arr[0]))
        means = np.mean(arr, axis=1)
        black_pct = float(np.sum(means < 18.0)) * 100.0 / n
        diffs = np.mean(np.abs(arr[1:] - arr[:-1]), axis=1) if n > 1 else np.zeros(0, dtype=np.float32)
        flashes = 0
        if n > 2:
            d2 = np.mean(np.abs(arr[2:] - arr[:-2]), axis=1)
            for i in range(n - 2):
                if diffs[i] > 35.0 and diffs[i + 1] > 35.0 and d2[i] < 10.0:
                    flashes += 1
    else:
        mv = memoryview(raw)
        # Subsample every 4th pixel for fast stdlib traversal
        idx_step = 4
        cnt = fsz // idx_step
        f0 = [mv[k] for k in range(0, fsz, idx_step)]
        first_luma = sum(f0) / float(cnt)
        first_std = math.sqrt(sum((x - first_luma) ** 2 for x in f0) / float(cnt))
        black = 0
        prev: list[int] | None = None
        prev2: list[int] | None = None
        prev_d = 0.0
        diffs = []
        flashes = 0
        for i in range(n):
            base = i * fsz
            cur = [mv[base + k] for k in range(0, fsz, idx_step)]
            if (sum(cur) / float(cnt)) < 18.0:
                black += 1
            if prev is not None:
                d = sum(abs(a - b) for a, b in zip(cur, prev)) / float(cnt)
                diffs.append(d)
                if prev2 is not None and prev_d > 35.0 and d > 35.0:
                    d2 = sum(abs(a - b) for a, b in zip(cur, prev2)) / float(cnt)
                    if d2 < 10.0:
                        flashes += 1
                prev_d = d
            prev2 = prev
            prev = cur
        black_pct = black * 100.0 / n

    # Each difference spans two frames. Flush a low-motion run at EOF too.
    low_motion = []
    start = max_f = 0
    for end, diff in enumerate(chain(diffs, [math.inf])):
        if diff < 0.8:
            continue
        max_f = max(max_f, end - start)
        if fps > 0 and end - start > 4 * fps:
            low_motion.append(f"{start / fps:.3f}–{end / fps:.3f}s")
        start = end + 1
    return {
        "frames": n,
        "first_luma": first_luma,
        "first_std": first_std,
        "black_pct": black_pct,
        "frozen_s": (max_f / fps) if fps > 0 else 0.0,
        "low_motion": low_motion,
        "flashes": flashes,
    }


def analyze_audio_content(path: Path) -> dict:
    sr = 16000
    hop = 320  # 20 ms
    raw = sp.check_output([
        "ffmpeg", "-v", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-",
    ])
    if not raw:
        return {"duration_s": 0.0, "silence_pct": 100.0, "dropouts": []}
    if np is not None:
        pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        n_bins = len(pcm) // hop
        blocks = pcm[: n_bins * hop].reshape(n_bins, hop)
        rms = np.sqrt(np.mean(blocks * blocks, axis=1) + 1e-12)
        dbs = (20.0 * np.log10(rms)).tolist()
        dur_s = len(pcm) / float(sr)
    else:
        arr = array.array("h")
        arr.frombytes(raw)
        if sys.byteorder != "little":
            arr.byteswap()
        n_bins = len(arr) // hop
        dbs = []
        for b in range(n_bins):
            i0 = b * hop
            acc = 0.0
            for i in range(i0, i0 + hop):
                v = arr[i] / 32768.0
                acc += v * v
            dbs.append(20.0 * math.log10(math.sqrt(acc / hop + 1e-12)))
        dur_s = len(arr) / float(sr)

    silent_bins = sum(1 for d in dbs if d < -50.0)
    silence_pct = (silent_bins * 100.0 / n_bins) if n_bins else 100.0

    # Detect short digital-silence gaps (< -85 dBFS, 40..800 ms) flanked by active audio (> -32 dBFS within 200 ms)
    dropouts: list[dict] = []
    i = 0
    while i < n_bins:
        if dbs[i] < -85.0:
            j = i
            while j < n_bins and dbs[j] < -85.0:
                j += 1
            run_len = j - i
            if 2 <= run_len <= 40:
                left_hi = max(dbs[max(0, i - 10):i], default=-120.0)
                right_hi = max(dbs[j:min(n_bins, j + 10)], default=-120.0)
                if left_hi > -32.0 and right_hi > -32.0:
                    dropouts.append({"at_s": round(i * 0.02, 2), "dur_ms": run_len * 20})
            i = j
        else:
            i += 1

    return {"duration_s": dur_s, "silence_pct": silence_pct, "dropouts": dropouts}


def main() -> int:
    ap = argparse.ArgumentParser(description="Standalone delivery QC check for rendered short-drama MP4 masters.")
    ap.add_argument("master", type=Path, help="Path to rendered MP4 file.")
    ap.add_argument("--profile", choices=("auto", "douyin", "widescreen"), default="auto", help="Delivery target profile.")
    ap.add_argument("--plan", type=Path, default=None, help="Optional edit plan JSON to run verify_av_sync.py in the same pass.")
    ap.add_argument("--base-dir", type=Path, default=None, help="Base dir for relative media paths inside --plan.")
    ap.add_argument("--max-drift-ms", type=float, default=35.0, help="Max allowed |A_start - V_cut| when --plan is passed.")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on WARN as well as FAIL.")
    ap.add_argument("--json", action="store_true", help="Output structured JSON report.")
    args = ap.parse_args()

    if not args.master.is_file():
        ap.error(f"Master file not found: {args.master}")

    checks: list[dict] = []

    def record(status: str, name: str, value: str, detail: str) -> None:
        checks.append({"status": status, "check": name, "value": value, "detail": detail})

    info = probe_streams(args.master)
    streams = info.get("streams", [])
    fmt = info.get("format", {})
    vs = next((s for s in streams if s.get("codec_type") == "video"), None)
    aus = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if vs is None:
        record("FAIL", "video_stream", "missing", "No video stream found.")
        return 1

    w = int(vs.get("width", 0))
    h = int(vs.get("height", 0))
    dur = float(fmt.get("duration") or vs.get("duration") or 0.0)
    size_mb = args.master.stat().st_size / (1024.0 * 1024.0)
    profile = args.profile
    if profile == "auto":
        profile = "douyin" if h > w else "widescreen"

    if profile == "douyin":
        exp_ar, min_short, max_dur, max_mb = 9.0 / 16.0, 1080, 600.0, 4096.0
        ar_label = "9:16"
    else:
        exp_ar, min_short, max_dur, max_mb = 16.0 / 9.0, 720, 43200.0, 262144.0
        ar_label = "16:9"

    # 1. Faststart & size
    fs_ok, moov_off, mdat_off = inspect_faststart(args.master)
    record("PASS" if fs_ok else "FAIL", "faststart", f"moov={moov_off} mdat={mdat_off}", "expected moov before mdat (-movflags +faststart)")
    record("PASS" if size_mb <= max_mb else "FAIL", "file_size", f"{size_mb:.1f} MB", f"expected <= {max_mb:.0f} MB")

    # 2. Duration, aspect & resolution
    record("PASS" if 0.5 <= dur <= max_dur else "FAIL", "duration", f"{dur:.2f}s", f"expected <= {max_dur:.0f}s")
    ar = (w / float(h)) if h else 0.0
    record("PASS" if abs(ar - exp_ar) <= 0.02 else "FAIL", "aspect", f"{w}:{h}", f"expected {ar_label}")
    record("PASS" if min(w, h) >= min_short else "FAIL", "resolution", f"{w}x{h}", f"expected short side >= {min_short}")

    # 3. Codecs & pixel format
    vcodec = str(vs.get("codec_name", ""))
    pix_fmt = str(vs.get("pix_fmt", ""))
    record("PASS" if vcodec in ("h264", "hevc") else "FAIL", "video_codec", vcodec, "expected h264/hevc")
    record("PASS" if pix_fmt == "yuv420p" else "FAIL", "pixel_format", pix_fmt, "expected yuv420p (8-bit 4:2:0)")

    # 4. BT.709 color tags
    cp = str(vs.get("color_primaries", ""))
    ct = str(vs.get("color_transfer", ""))
    cs = str(vs.get("color_space", ""))
    bt709_ok = (cp == "bt709" and ct == "bt709" and cs == "bt709")
    record("PASS" if bt709_ok else "FAIL", "color_tags", f"{cp or 'untagged'}/{ct or 'untagged'}/{cs or 'untagged'}", "expected bt709/bt709/bt709")

    # 5. CFR timing
    r_fps = parse_ratio(vs.get("r_frame_rate"))
    avg_fps = parse_ratio(vs.get("avg_frame_rate"))
    fps_skew = abs(r_fps - avg_fps) / r_fps if r_fps > 0 else 1.0
    n_pts, dups, gaps, med_ms = check_cfr_timing(args.master, r_fps)
    cfr_ok = (0 < r_fps <= 60.0 and fps_skew <= 0.005 and dups == 0 and gaps == 0)
    record(
        "PASS" if cfr_ok else "FAIL",
        "cfr_timing",
        f"{r_fps:.3f}fps (avg={avg_fps:.3f}, {n_pts}f, step={med_ms:.1f}ms, dup={dups}, gap={gaps})",
        "expected constant <= 60fps with 0 duplicates and 0 gaps",
    )

    # 6. Visual content
    vc = analyze_video_content(args.master, r_fps or 24.0)
    record("PASS" if vc["first_std"] >= 4.0 else "WARN", "first_frame", f"luma={vc['first_luma']:.0f}, std={vc['first_std']:.1f}", "expected non-flat opening frame (std >= 4.0)")
    record("PASS" if vc["black_pct"] <= 10.0 else "FAIL", "black_frames", f"{vc['black_pct']:.1f}%", "expected <= 10% black")
    detail = "expected <= 4.0s low motion"
    if vc["low_motion"]:
        detail += ". Review " + ", ".join(vc["low_motion"]) + ". Check the performance before editing. Do not add artificial zoom."
    record("PASS" if vc["frozen_s"] <= 4.0 else "FAIL", "frozen_frames", f"longest={vc['frozen_s']:.2f}s", detail)
    record("PASS" if vc["flashes"] == 0 else "WARN", "flash_frames", f"{vc['flashes']}", "expected 0 isolated single-frame spikes")

    # 7. Audio stream, loudness & content
    if aus is None:
        record("FAIL", "audio_stream", "missing", "expected stereo AAC audio stream")
    else:
        acodec = str(aus.get("codec_name", ""))
        ch = int(aus.get("channels", 0))
        asr = int(aus.get("sample_rate", 0))
        a_ok = (acodec == "aac" and ch == 2 and asr in (44100, 48000))
        record("PASS" if a_ok else "FAIL", "audio_stream", f"{acodec} {ch}ch {asr}Hz", "expected aac 2ch 44100/48000Hz")

        lufs, tp = measure_loudness(args.master)
        l_ok = lufs is not None and (-16.0 <= lufs <= -12.0)
        tp_ok = tp is not None and tp <= -0.9
        record("PASS" if l_ok else "FAIL", "loudness", f"{lufs:.1f} LUFS" if lufs is not None else "N/A", "expected -14.0 ± 2.0 LUFS")
        record("PASS" if tp_ok else "FAIL", "true_peak", f"{tp:.1f} dBTP" if tp is not None else "N/A", "expected <= -1.0 dBTP (+0.1 dB tol)")

        ac = analyze_audio_content(args.master)
        record("PASS" if ac["silence_pct"] <= 55.0 else "FAIL", "audio_silence", f"{ac['silence_pct']:.1f}%", "expected <= 55% below -50 dBFS")
        if ac["dropouts"]:
            desc = ", ".join(f"{d['at_s']:.2f}s ({d['dur_ms']}ms)" for d in ac["dropouts"][:5])
            record("WARN", "audio_dropouts", desc, "short digital silence flanked by loud sound (verify if intentional dramatic pause)")
        else:
            record("PASS", "audio_dropouts", "0", "no unexpected mid-stream digital silence gaps")

    # 8. Optional cross-correlation A/V sync gate via sibling verify_av_sync.py
    if args.plan is not None:
        sync_script = Path(__file__).resolve().parent / "verify_av_sync.py"
        cmd = [
            sys.executable, str(sync_script),
            "--plan", str(args.plan),
            "--master", str(args.master),
            "--max-drift-ms", str(args.max_drift_ms),
            "--json",
        ]
        if args.base_dir is not None:
            cmd.extend(["--base-dir", str(args.base_dir)])
        sp_res = sp.run(cmd, capture_output=True, text=True)
        if sp_res.stdout.strip().startswith("{"):
            sdata = json.loads(sp_res.stdout)
            val = (
                f"max|A-V|={sdata['max_abs_av_ms']:.1f}ms, "
                f"stream={sdata['stream_av_diff_ms']:+.3f}ms, "
                f"frames={sdata['video_frames']}/{sdata['exp_total_frames']}"
            )
            record(
                "PASS" if sdata.get("ok") else "FAIL",
                "av_sync",
                val,
                f"limit {args.max_drift_ms:.1f} ms, measured {len(sdata['clips'])} cuts"
                + (f", failed {sdata['failed_clips']}" if sdata['failed_clips'] else "")
                + (f", unverified {sdata['unverified']}" if sdata.get("unverified") else ""),
            )
        else:
            record("FAIL", "av_sync", "error", sp_res.stderr.strip()[-200:] or "verify_av_sync.py failed")

    fails = sum(1 for c in checks if c["status"] == "FAIL")
    warns = sum(1 for c in checks if c["status"] == "WARN")
    ok = fails == 0 and (warns == 0 if args.strict else True)
    if args.json:
        print(json.dumps({
            "ok": ok,
            "profile": profile,
            "master": str(args.master),
            "checks_total": len(checks),
            "failed": fails,
            "warnings": warns,
            "checks": checks,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"DELIVERY QC [{profile}]: {args.master.name}")
        for c in checks:
            print(f"  [{c['status']:4s}] {c['check']:15s} {c['value']}  ({c['detail']})")
        print(f"SUMMARY: {len(checks)} checks, {fails} failed, {warns} warnings -> {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
