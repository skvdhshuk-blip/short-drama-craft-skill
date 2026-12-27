#!/usr/bin/env python3
"""Verify cut-to-audio lip-sync alignment across a rendered short-drama master.

Cross-correlates each source clip's audio against the rendered master's audio track
and compares the measured audio start time (`A_start`) against the actual decoded
visual scene-cut frame (`V_cut`). Catches cumulative multi-cut concat drift even
when container-level QC reports 0 FAIL.

Works on both 16:9 widescreen and 9:16 vertical masters sharing the same cut list.
Uses `numpy.fft` when available and falls back automatically to pure Python stdlib
(envelope coarse search + full-rate 16kHz refinement).

Examples:
  python3 verify_av_sync.py --plan vertical_plan.json --master vertical_master.mp4
  python3 verify_av_sync.py --plan vertical_plan.json --master widescreen_master.mp4 --max-drift-ms 35 --json
"""

from __future__ import annotations

import argparse
import array
import json
import math
import subprocess as sp
import sys
from pathlib import Path

from edit_plan import FPS, PlanError, load_plan

try:
    import numpy as np  # type: ignore
except Exception:
    np = None  # type: ignore

SR = 16000


def resolve_path(p: str, base_dir: Path) -> Path:
    path = Path(p)
    return path if path.is_absolute() else (base_dir / path).resolve()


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


def load_mono_16k(path: Path) -> "array.array[int] | np.ndarray":
    raw = sp.check_output([
        "ffmpeg", "-v", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-",
    ])
    if np is not None:
        return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    arr = array.array("h")
    arr.frombytes(raw)
    if sys.byteorder != "little":
        arr.byteswap()
    return arr


def pcm_rms_dbfs(samples, start: int, end: int) -> float:
    n = max(0, end - start)
    if n == 0:
        return -120.0
    if np is not None:
        seg = samples[start:end]
        rms = float(np.sqrt(np.mean(seg * seg) + 1e-12))
    else:
        acc = 0.0
        for i in range(start, end):
            v = samples[i] / 32768.0
            acc += v * v
        rms = math.sqrt(acc / n + 1e-12)
    return 20.0 * math.log10(rms)


def reference_window(samples, start: int, duration: float) -> tuple[int, int] | None:
    """Keep the opening when usable. Otherwise find sound within this cut only."""
    end = min(len(samples), start + round((duration - 0.10) * SR))
    width = min(round(2.2 * SR), end - start)
    if width < round(0.35 * SR):
        return None

    def level(pos: int) -> float:
        return pcm_rms_dbfs(samples, pos, pos + width)

    if level(start) > -45.0:
        return start, width
    # Overlap the windows and include the tail, even for a short late reply.
    best = max(range(end - width, start, -(width // 2)), key=level, default=start)
    return (best, width) if level(best) > -45.0 else None


def detect_visual_cuts(mp4: Path, exp_frames: list[int], radius: int = 12) -> tuple[dict[int, tuple[int, float, bool]], int]:
    """Decode tiny 64x36 grayscale frames and locate max L1 cut diff near each expected cut frame."""
    w, h = 64, 36
    fsz = w * h
    raw = sp.check_output([
        "ffmpeg", "-v", "error", "-i", str(mp4),
        "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-",
    ])
    n_frames = len(raw) // fsz
    if n_frames <= 1:
        return {ef: (ef, 0.0, True) for ef in exp_frames}, n_frames

    if np is not None:
        frames = np.frombuffer(raw[: n_frames * fsz], dtype=np.uint8).reshape(n_frames, fsz).astype(np.float32)
        diffs = np.mean(np.abs(frames[1:] - frames[:-1]), axis=1)
        def get_diff(idx: int) -> float:
            return float(diffs[idx])
    else:
        mv = memoryview(raw)
        diff_cache: dict[int, float] = {}
        def get_diff(idx: int) -> float:
            if idx not in diff_cache:
                a0 = idx * fsz
                b0 = (idx + 1) * fsz
                a = mv[a0:a0 + fsz]
                b = mv[b0:b0 + fsz]
                # Sample every 4th pixel for speed while keeping full-frame spatial coverage
                s = 0
                cnt = 0
                for k in range(0, fsz, 4):
                    d = a[k] - b[k]
                    s += d if d >= 0 else -d
                    cnt += 1
                diff_cache[idx] = s / float(cnt)
            return diff_cache[idx]

    result: dict[int, tuple[int, float, bool]] = {}
    for ef in exp_frames:
        if ef <= 0:
            result[ef] = (0, 0.0, False)
            continue
        lo = max(1, ef - radius)
        hi = min(n_frames - 1, ef + radius)
        best_f = ef
        best_d = -1.0
        for f in range(lo, hi + 1):
            d = get_diff(f - 1)
            if d > best_d:
                best_d = d
                best_f = f
        weak = best_d < 2.5
        result[ef] = (ef if weak else best_f, best_d, weak)
    return result, n_frames


def correlate_offset_numpy(hay: "np.ndarray", ref: "np.ndarray") -> int:
    ref_z = ref - float(np.mean(ref))
    hay_z = hay - float(np.mean(hay))
    fft_n = 1 << (len(hay_z) + len(ref_z) - 1).bit_length()
    cc = np.fft.irfft(np.fft.rfft(hay_z, fft_n) * np.conj(np.fft.rfft(ref_z, fft_n)), fft_n)
    valid = cc[: len(hay_z) - len(ref_z) + 1]
    return int(np.argmax(valid))


def _envelope(samples: "array.array[int]", start: int, length: int, hop: int) -> list[float]:
    bins = length // hop
    out: list[float] = []
    for b in range(bins):
        i0 = start + b * hop
        acc = 0.0
        for i in range(i0, i0 + hop):
            v = samples[i] / 32768.0
            acc += v * v
        out.append(math.sqrt(acc / hop + 1e-12))
    if out:
        mu = sum(out) / len(out)
        out = [x - mu for x in out]
    return out


def correlate_offset_stdlib(hay: "array.array[int]", ref: "array.array[int]") -> int:
    """Coarse-to-fine zero-mean cross-correlation without numpy."""
    hlen = len(hay)
    rlen = len(ref)
    max_lag = hlen - rlen
    if max_lag <= 0:
        return 0

    # Stage 1: 100 Hz RMS envelope correlation (10ms resolution) to shortlist top-5 regions
    hop = 160  # 10 ms @ 16 kHz
    e_hay = _envelope(hay, 0, hlen, hop)
    e_ref = _envelope(ref, 0, rlen, hop)
    n_lags = len(e_hay) - len(e_ref) + 1
    coarse_scores: list[tuple[float, int]] = []
    for lag_b in range(max(0, n_lags)):
        s = 0.0
        for k, rv in enumerate(e_ref):
            s += e_hay[lag_b + k] * rv
        coarse_scores.append((s, lag_b * hop))
    coarse_scores.sort(key=lambda t: t[0], reverse=True)

    # Pick up to 5 well-separated candidate centers
    centers: list[int] = []
    for _score, pos in coarse_scores:
        if all(abs(pos - c) >= 480 for c in centers):
            centers.append(pos)
            if len(centers) >= 5:
                break
    if not centers:
        centers = [max_lag // 2]

    # Stage 2: refine on the most energetic 0.45s slice of ref at full 16 kHz
    sub_len = min(rlen, int(0.45 * SR))
    best_sub_s = 0
    best_sub_e = -1.0
    step_s = max(1, int(0.05 * SR))
    for off in range(0, max(1, rlen - sub_len + 1), step_s):
        acc = 0.0
        for i in range(off, off + sub_len, 4):
            v = ref[i]
            acc += v * v
        if acc > best_sub_e:
            best_sub_e = acc
            best_sub_s = off

    # Decimate dot product by 2x during ±320-sample sweep, then step=1 over ±8 samples
    sub_ref_mean = sum(ref[i] for i in range(best_sub_s, best_sub_s + sub_len)) / float(sub_len)
    sub_ref_2 = [(ref[i] - sub_ref_mean) for i in range(best_sub_s, best_sub_s + sub_len, 2)]

    best_lag = centers[0]
    best_cc = -1e30
    fine_candidates: list[tuple[float, int]] = []
    for c in centers:
        lo = max(0, c - 320)
        hi = min(max_lag, c + 320)
        c_best_lag = lo
        c_best_val = -1e30
        for lag in range(lo, hi + 1, 4):
            b0 = lag + best_sub_s
            acc = 0.0
            for k, rv in enumerate(sub_ref_2):
                acc += hay[b0 + k * 2] * rv
            if acc > c_best_val:
                c_best_val = acc
                c_best_lag = lag
        fine_candidates.append((c_best_val, c_best_lag))

    fine_candidates.sort(key=lambda t: t[0], reverse=True)
    sub_ref_1 = [(ref[i] - sub_ref_mean) for i in range(best_sub_s, best_sub_s + sub_len)]
    for _val, c_lag in fine_candidates[:2]:
        lo = max(0, c_lag - 12)
        hi = min(max_lag, c_lag + 12)
        for lag in range(lo, hi + 1):
            b0 = lag + best_sub_s
            acc = 0.0
            for k, rv in enumerate(sub_ref_1):
                acc += hay[b0 + k] * rv
            if acc > best_cc:
                best_cc = acc
                best_lag = lag
    return best_lag


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify cut-to-audio A/V sync across a rendered short-drama master.")
    ap.add_argument("--plan", type=Path, required=True, help="JSON edit plan path (e.g., vertical_plan.json).")
    ap.add_argument("--master", type=Path, required=True, help="Rendered MP4 master path (16:9 or 9:16).")
    ap.add_argument("--base-dir", type=Path, default=None, help="Base dir for relative paths in --plan (default: plan parent).")
    ap.add_argument("--max-drift-ms", type=float, default=35.0, help="Fail if any clip |A - V_cut| or stream A-V diff exceeds this (default: 35.0 ms).")
    ap.add_argument("--all-clips", action="store_true", help="Also verify non-dialogue clips whose trimmed audio RMS exceeds -45 dBFS.")
    ap.add_argument("--search-window", type=float, default=0.50, help="Half-width search window around expected cut in seconds (default: 0.50).")
    ap.add_argument("--json", action="store_true", help="Output structured JSON report.")
    args = ap.parse_args()

    try:
        plan = load_plan(args.plan)
    except PlanError as exc:
        ap.error(str(exc))
    base_dir = args.base_dir.resolve() if args.base_dir else args.plan.resolve().parent
    if not args.master.is_file():
        ap.error(f"Master file not found: {args.master}")

    fps = FPS
    exp_total_frames = plan.frames
    exp_total_dur = exp_total_frames / fps

    m_audio = load_mono_16k(args.master)
    a_dur = len(m_audio) / float(SR)
    cuts_map, v_frames = detect_visual_cuts(args.master, [cut.start_frame for cut in plan.cuts])
    v_dur = v_frames / float(fps)
    stream_av_ms = (a_dur - v_dur) * 1000.0
    frame_count_ok = v_frames == exp_total_frames
    stream_av_ok = abs(stream_av_ms) <= args.max_drift_ms

    rows: list[dict] = []
    max_abs_av = 0.0
    failed_clips: list[str] = []

    unverified = {}
    for cut in plan.cuts:
        if not cut.cues and not args.all_clips:
            continue
        cl = cut.clip
        src = resolve_path(cl["file"], base_dir)
        if not src.is_file() or not has_audio_stream(src):
            if cut.cues:
                unverified[cl["id"]] = "Missing source or audio stream"
            continue
        s_audio = load_mono_16k(src)
        off_s = cl.get("audio_offset_ms", 0.0) / 1000.0
        raw_a_t0 = max(0.0, cl["in"] - off_s)
        extra_delay_s = max(0.0, off_s - cl["in"])
        s0 = int(round(raw_a_t0 * SR))
        window = reference_window(s_audio, s0, cut.duration - extra_delay_s)
        if window is None:
            if cut.cues:
                unverified[cl["id"]] = "Source too short or quiet for correlation"
            continue

        pos, seg_len = window
        ref = s_audio[pos : pos + seg_len]
        ref_offset = extra_delay_s + (pos - s0) / SR
        exp_a = cut.start + ref_offset
        lo_s = max(0, int(round((exp_a - args.search_window) * SR)))
        hi_s = min(len(m_audio), int(round((exp_a + args.search_window) * SR)) + seg_len)
        hay = m_audio[lo_s:hi_s]
        if len(hay) <= len(ref):
            if cut.cues:
                unverified[cl["id"]] = "Not enough master audio for correlation"
            continue

        best_i = correlate_offset_numpy(hay, ref) if np is not None else correlate_offset_stdlib(hay, ref)
        a_start = (lo_s + best_i) / float(SR) - ref_offset
        v_cut_f, cut_diff, weak_cut = cuts_map[cut.start_frame]
        v_cut = v_cut_f / float(fps)
        av_ms = (a_start - v_cut) * 1000.0
        a_exp_ms = (a_start - cut.start) * 1000.0
        max_abs_av = max(max_abs_av, abs(av_ms))
        ok_clip = abs(av_ms) <= args.max_drift_ms
        if not ok_clip:
            failed_clips.append(cl["id"])
        rows.append({
            "id": cl["id"],
            "exp_frame": cut.start_frame,
            "v_cut_frame": v_cut_f,
            "v_cut_s": round(v_cut, 4),
            "a_start_s": round(a_start, 4),
            "reference_offset_s": round(ref_offset, 4),
            "av_err_ms": round(av_ms, 2),
            "a_exp_err_ms": round(a_exp_ms, 2),
            "cut_diff": round(cut_diff, 2),
            "weak_cut": weak_cut,
            "ok": ok_clip,
        })

    ok = frame_count_ok and stream_av_ok and not failed_clips and not unverified
    backend = "numpy-fft" if np is not None else "stdlib-coarse-fine"
    if args.json:
        print(json.dumps({
            "ok": ok,
            "backend": backend,
            "master": str(args.master),
            "fps": fps,
            "exp_total_frames": exp_total_frames,
            "video_frames": v_frames,
            "video_duration_s": round(v_dur, 6),
            "audio_duration_s": round(a_dur, 6),
            "stream_av_diff_ms": round(stream_av_ms, 3),
            "max_abs_av_ms": round(max_abs_av, 2),
            "max_drift_ms": args.max_drift_ms,
            "failed_clips": failed_clips,
            "unverified": unverified,
            "clips": rows,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"AV SYNC CHECK [{backend}]: {args.master.name}")
        print(
            f"  Frames: {v_frames} vs expected {exp_total_frames} ({exp_total_dur:.3f}s) | "
            f"Audio: {a_dur:.6f}s | Stream (A-V): {stream_av_ms:+.3f} ms"
        )
        for cid, reason in unverified.items():
            print(f"  [UNVERIFIED] {cid}: {reason}. Check source audio and the cut range.")
        for r in rows:
            tag = "OK" if r["ok"] else "FAIL"
            wc = " (weak-cut->exp)" if r["weak_cut"] else ""
            offset = f" | ref=+{r['reference_offset_s']:.3f}s" if r["reference_offset_s"] else ""
            print(
                f"  [{tag:4s}] {r['id']:6s} V_cut={r['v_cut_s']:7.3f}s (f={r['v_cut_frame']:4d}, exp={r['exp_frame']:4d}){wc} | "
                f"A_start={r['a_start_s']:7.3f}s | A-V={r['av_err_ms']:+6.1f} ms | A-exp={r['a_exp_err_ms']:+6.1f} ms{offset}"
            )
        print(
            f"RESULT: {'PASS' if ok else 'FAIL'} | checked={len(rows)} clips | "
            f"MAX |A-V|={max_abs_av:.1f} ms (limit <= {args.max_drift_ms:.1f} ms)"
        )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
