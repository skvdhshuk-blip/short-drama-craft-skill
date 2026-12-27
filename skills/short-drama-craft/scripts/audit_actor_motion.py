#!/usr/bin/env python3
"""Camera-compensated non-rigid actor motion auditor for AI short-drama clips and masters.

Flags low residual motion after removing approximate zoom and translation.
This is a review aid, not pose tracking. Lighting and effects can still mask a static actor.

Zero credentials required. Needs Python 3.10+ and ffmpeg/ffprobe.
Uses numpy (when installed) for fast affine grid search and falls back automatically to
pure Python stdlib. Optional Pillow enables --sheet diagnostic heatmap output.

Examples:
  python3 audit_actor_motion.py clip1.mp4 clip2.mp4 --crop-9x16 --cx 0.5
  python3 audit_actor_motion.py --master vertical.mp4 --plan vertical_plan.json --exclude D02,D15 --sheet /tmp/nonrigid.jpg --strict
"""

from __future__ import annotations

import argparse
import json
import subprocess as sp
import sys
from functools import cache
from itertools import product
from pathlib import Path

from edit_plan import FPS, PlanError, load_plan

try:
    import numpy as np  # type: ignore
except Exception:
    np = None  # type: ignore

try:
    from PIL import Image, ImageDraw, ImageFont  # type: ignore
except Exception:
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore


@cache
def probe_video_info(path: Path) -> tuple[int, int, float]:
    out = sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    doc = json.loads(out)
    st = (doc.get("streams") or [{}])[0]
    w = int(st.get("width", 0))
    h = int(st.get("height", 0))
    dur = float((doc.get("format") or {}).get("duration") or 0.0)
    return w, h, dur


def decode_rgb_frames(
    path: Path,
    t_start: float,
    dur: float,
    out_w: int,
    out_h: int,
    crop_9x16: bool = False,
    cx: float = 0.5,
    fps: int = FPS,
) -> tuple[list[bytes], int, int]:
    vf_parts = [f"fps={fps}"]
    if crop_9x16:
        sw, sh, _ = probe_video_info(path)
        if sw > sh and sh > 0:
            cw = max(2, int(round(sh * 9.0 / 16.0)))
            cw -= cw % 2
            x0 = int(round(cx * sw - cw / 2.0))
            x0 = max(0, min(sw - cw, x0))
            vf_parts.append(f"crop={cw}:{sh}:{x0}:0")
    vf_parts.append(f"scale={out_w}:{out_h}")
    vf_parts.append("format=rgb24")

    cmd = ["ffmpeg", "-v", "error"]
    if t_start > 0.0:
        cmd.extend(["-ss", f"{t_start:.4f}"])
    if dur > 0.0:
        cmd.extend(["-t", f"{dur:.4f}"])
    cmd.extend(["-i", str(path), "-vf", ",".join(vf_parts), "-f", "rawvideo", "-"])
    raw = sp.check_output(cmd)
    fsz = out_w * out_h * 3
    n = len(raw) // fsz
    return [raw[i * fsz : (i + 1) * fsz] for i in range(n)], out_w, out_h


def _warp_gray_py(gray, w, h, xs, ys, scale, dx, dy):
    # Interpolate only the sampled grid during search, then the full winning frame.
    cols = []
    for x in xs:
        sx = min(w - 1.001, max(0.0, (x - w / 2) / scale + w / 2 - dx))
        cols.append((int(sx), sx - int(sx)))
    result = []
    for y in ys:
        sy = min(h - 1.001, max(0.0, (y - h / 2) / scale + h / 2 - dy))
        row, fy = int(sy) * w, sy - int(sy)
        for col, fx in cols:
            i = row + col
            top = gray[i] + (gray[i + 1] - gray[i]) * fx
            bot = gray[i + w] + (gray[i + w + 1] - gray[i + w]) * fx
            result.append(top + (bot - top) * fy)
    return result


def _warp_gray_np(gray, w, h, xs, ys, scale, dx, dy):
    sx = np.clip((xs - w / 2) / scale + w / 2 - dx, 0.0, w - 1.001)
    sy = np.clip((ys - h / 2) / scale + h / 2 - dy, 0.0, h - 1.001)
    x, y = sx.astype(int), sy.astype(int)
    fx, fy = sx - x, sy - y
    top = gray[y, x] + (gray[y, x + 1] - gray[y, x]) * fx
    bot = gray[y + 1, x] + (gray[y + 1, x + 1] - gray[y + 1, x]) * fx
    return top + (bot - top) * fy


def align_and_residual(rgb0: bytes, rgb1: bytes, w: int, h: int):
    # Ignore title and subtitle bands. All backends use the same grid and objective.
    y0, y1 = int(h * 0.14), int(h * 0.74)
    x0, x1 = int(w * 0.08), int(w * 0.92)
    xs, ys = range(x0, x1, 3), range(y0, y1, 3)
    if np is not None:
        g0, g1 = [np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 3).mean(axis=2) for buf in (rgb0, rgb1)]
        xs, ys = np.array(xs), np.array(ys)[:, None]
        ref = g0[ys, xs]

        def score(params):
            return np.abs(_warp_gray_np(g1, w, h, xs, ys, *params) - ref).mean()

    else:
        g0, g1 = [[sum(buf[i:i + 3]) / 3 for i in range(0, len(buf), 3)] for buf in (rgb0, rgb1)]
        ref = [g0[y * w + x] for y in ys for x in xs]

        def score(params):
            warp = _warp_gray_py(g1, w, h, xs, ys, *params)
            return sum(abs(a - b) for a, b in zip(warp, ref)) / len(ref)

    s, dx, dy = min(product(
        (0.96, 0.975, 0.988, 1.0, 1.012, 1.025, 1.04),
        (-8.0, -4.0, -2.0, 0.0, 2.0, 4.0, 8.0),
        (-5.0, -2.5, -1.0, 0.0, 1.0, 2.5, 5.0),
    ), key=score)
    best = min(product(
        (s - 0.005, s, s + 0.005),
        (dx - 0.8, dx, dx + 0.8),
        (dy - 0.6, dy, dy + 0.6),
    ), key=score)

    if np is not None:
        aligned = _warp_gray_np(g1, w, h, np.arange(w), np.arange(h)[:, None], *best)
        raw, residual = np.abs(g1 - g0), np.abs(aligned - g0)

        def mean_region(values):
            return float(values[y0:y1, x0:x1].mean())
    else:
        aligned = _warp_gray_py(g1, w, h, range(w), range(h), *best)
        raw = [abs(a - b) for a, b in zip(g1, g0)]
        residual = [abs(a - b) for a, b in zip(aligned, g0)]

        def mean_region(values):
            return sum(sum(values[y * w + x0:y * w + x1]) for y in range(y0, y1)) / ((y1 - y0) * (x1 - x0))

    raw_mad, aligned_mad = mean_region(raw), mean_region(residual)
    if aligned_mad >= raw_mad:
        return raw_mad, raw_mad, raw, (1.0, 0.0, 0.0)
    return raw_mad, aligned_mad, residual, best


def analyze_segment(
    label: str,
    path: Path,
    t_start: float,
    dur: float,
    crop_9x16: bool,
    cx: float,
    skip_head_s: float = 0.0,
    fps: int = FPS,
) -> dict:
    sw, sh, _ = probe_video_info(path)
    crop_9x16 = crop_9x16 and sw > sh
    is_vert = crop_9x16 or sh > sw
    region = f"9:16@{cx:.3f}" if crop_9x16 else "full"
    out_w, out_h = (135, 240) if is_vert else (160, 90)
    frames, w, h = decode_rgb_frames(path, t_start, dur, out_w, out_h, crop_9x16=crop_9x16, cx=cx, fps=fps)
    n = len(frames)
    step = 10  # ~0.42s @ 24fps
    if n < step + 3:
        return {
            "region": region,
            "id": label,
            "duration_s": round(dur, 3),
            "frames": n,
            "raw_mad": 0.0,
            "actor_nr": 0.0,
            "cam_ratio": 1.0,
            "windows_nr": [],
            "findings": [{
                "severity": "ERROR" if not n else "WARN",
                "code": "MOTION_UNMEASURED",
                "target": label,
                "message": f"Only {n} frames decoded. Check the cut range and review the short shot manually.",
            }],
            "_frames": frames,
            "_maps": [],
            "_w": w,
            "_h": h,
        }

    i_min = min(int(round(skip_head_s * fps)), max(0, n - step - 2))
    span_lo = max(1, i_min)
    span_hi = max(span_lo, n - step - 2)
    idxs = [int(round(span_lo + (span_hi - span_lo) * k / 4.0)) for k in range(5)]

    raws: list[float] = []
    nrs: list[float] = []
    maps = []
    cam_params = []
    for i0 in idxs:
        i1 = min(n - 1, i0 + step)
        rm, nm, rmap, bp = align_and_residual(frames[i0], frames[i1], w, h)
        raws.append(rm)
        nrs.append(nm)
        maps.append(rmap)
        cam_params.append({"s": round(bp[0], 3), "dx": round(bp[1], 1), "dy": round(bp[2], 1)})

    avg_raw = sum(raws) / len(raws)
    avg_nr = sum(nrs) / len(nrs)
    cam_ratio = avg_nr / max(avg_raw, 1e-4)
    min_nr = min(nrs)
    max_nr = max(nrs)

    findings: list[dict] = []
    if avg_nr < 4.5 and avg_raw < 6.0:
        findings.append(
            {
                "severity": "ERROR",
                "code": "FROZEN_STATUE",
                "target": label,
                "message": f"Near-static shot (raw_mad={avg_raw:.2f}, actor_nr={avg_nr:.2f}). Check gaze, breath and hand motion in context before a retake.",
            }
        )
    elif avg_nr < 6.5:
        findings.append(
            {
                "severity": "WARN",
                "code": "FROZEN_STATUE",
                "target": label,
                "message": f"Low actor articulation (raw_mad={avg_raw:.2f}, actor_nr={avg_nr:.2f}). Verify human posture does not look stiff/breathless.",
            }
        )
    if cam_ratio < 0.54 and avg_nr < 11.5:
        findings.append(
            {
                "severity": "WARN",
                "code": "KEN_BURNS_MANNEQUIN",
                "target": label,
                "message": f"Zoom/pan may mask a still subject (raw_mad={avg_raw:.2f}, actor_nr={avg_nr:.2f}, cam_ratio={cam_ratio:.2f}). Check the head and hands before choosing a retake.",
            }
        )
    if min_nr < 3.5 and max_nr > 10.0:
        findings.append(
            {
                "severity": "WARN",
                "code": "FROZEN_SUBWINDOW",
                "target": label,
                "message": f"Low-motion interval (min_nr={min_nr:.2f}, max_nr={max_nr:.2f}). Check for an intentional pause before trimming.",
            }
        )

    if findings:
        i = idxs[nrs.index(min_nr)]
        start, end = round(t_start + i / fps, 3), round(t_start + (i + step) / fps, 3)
        for finding in findings:
            finding["review_s"] = [start, end]
            finding["message"] += f" Least motion sampled at {start:.3f}–{end:.3f}s."

    return {
        "region": region,
        "id": label,
        "duration_s": round(dur, 3),
        "frames": n,
        "raw_mad": round(avg_raw, 2),
        "actor_nr": round(avg_nr, 2),
        "cam_ratio": round(cam_ratio, 2),
        "windows_nr": [round(v, 2) for v in nrs],
        "cam_mid": cam_params[len(cam_params) // 2],
        "findings": findings,
        "_frames": frames,
        "_maps": maps,
        "_w": w,
        "_h": h,
    }


def save_sheet(results: list[dict], out_path: Path) -> None:
    if Image is None or not results:
        return
    cell_w = max(item["_w"] for item in results)
    cell_h = max(item["_h"] for item in results)
    lh = 20
    cols = 7
    canvas = Image.new("RGB", (cols * cell_w, len(results) * (cell_h + lh)), (12, 14, 18))
    dr = ImageDraw.Draw(canvas)
    fp = "/System/Library/Fonts/Hiragino Sans GB.ttc"
    font = ImageFont.truetype(fp, 11, index=2) if Path(fp).is_file() else ImageFont.load_default()

    for r, item in enumerate(results):
        w, h = item["_w"], item["_h"]
        frames = item["_frames"]
        maps = item["_maps"]
        n = len(frames)
        if n == 0 or len(maps) < 4:
            continue
        y = r * (cell_h + lh)
        short_id = item["id"][-9:] if len(item["id"]) > 9 else item["id"]
        for c, p in enumerate((0.10, 0.32, 0.55, 0.78, 0.95)):
            idx = min(n - 1, int(n * p))
            im = Image.frombytes("RGB", (w, h), frames[idx])
            x = c * cell_w
            canvas.paste(im, (x, y + lh))
            dr.rectangle([x, y, x + w, y + lh], fill=(24, 28, 36))
            dr.text((x + 3, y + 3), f"{short_id} {int(p * 100)}%", fill=(165, 225, 255), font=font)

        bad = bool(item["findings"])
        for k, m_idx in enumerate((1, 3)):
            rmap = maps[m_idx]
            if np is not None:
                arr = np.clip(np.stack([rmap, rmap * 0.7, rmap * 0.3], axis=-1) * 7.5, 0, 255).astype(np.uint8)
                him = Image.fromarray(arr, mode="RGB")
            else:
                rgb_b = bytearray(w * h * 3)
                for i, v in enumerate(rmap):
                    sv = min(255.0, v * 7.5)
                    rgb_b[i * 3] = int(sv)
                    rgb_b[i * 3 + 1] = int(sv * 0.7)
                    rgb_b[i * 3 + 2] = int(sv * 0.3)
                him = Image.frombytes("RGB", (w, h), bytes(rgb_b))
            x = (5 + k) * cell_w
            canvas.paste(him, (x, y + lh))
            dr.rectangle([x, y, x + w, y + lh], fill=(105, 32, 32) if bad else (24, 80, 42))
            wnr = item["windows_nr"][m_idx]
            dr.text((x + 3, y + 3), f"window {m_idx + 1}: {wnr:.1f}", fill=(255, 235, 175), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=88)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Audit camera-compensated non-rigid actor motion (catches frozen statues and Ken-Burns zooms)."
    )
    ap.add_argument("clips", nargs="*", type=Path, help="Individual clip MP4 path(s) to audit.")
    ap.add_argument("--master", type=Path, default=None, help="Rendered master MP4 to audit cut-by-cut using --plan.")
    ap.add_argument("--plan", type=Path, default=None, help="Edit plan JSON used with --master.")
    ap.add_argument("--exclude", default="", help="Comma-separated clip IDs to skip (e.g. door/object-only shots: D02,D15).")
    ap.add_argument("--crop-9x16", action="store_true", help="Focus on --cx or a fixed plan center on wide inputs. Keep the full frame for planned pans.")
    ap.add_argument("--cx", type=float, default=0.5, help="Normalized horizontal center for --crop-9x16 (default: 0.5).")
    ap.add_argument("--sheet", type=Path, default=None, help="Optional output JPEG heatmap sheet (requires Pillow).")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on WARN as well as ERROR.")
    ap.add_argument("--json", action="store_true", help="Output structured JSON report.")
    args = ap.parse_args()

    if args.master and not args.plan:
        ap.error("--master requires --plan.")
    if not args.master and not args.clips:
        ap.error("Provide clip path(s) or --master with --plan.")

    excludes = {s.strip() for s in args.exclude.split(",") if s.strip()}
    results: list[dict] = []

    if args.master and args.plan:
        try:
            plan = load_plan(args.plan)
        except PlanError as exc:
            ap.error(str(exc))
        if not args.master.is_file():
            ap.error(f"Master not found: {args.master}")
        unknown = excludes - {cut.clip["id"] for cut in plan.cuts}
        if unknown:
            ap.error(f"Unknown --exclude IDs: {', '.join(sorted(unknown))}")
        hook_dur = plan.hook_card["duration"] if plan.hook_card else 0.0
        for cut in plan.cuts:
            cl = cut.clip
            if cl["id"] in excludes:
                continue
            # A fixed window at the start of a pan can miss the actor at its end.
            crop = args.crop_9x16 and not cut.pans
            cx = (cl["cx0"] + cl["cx1"]) / 2
            skip_h = max(0.0, hook_dur + 0.1 - cut.start) if hook_dur else 0.0
            results.append(analyze_segment(cl["id"], args.master, cut.start, cut.duration,
                                           crop, cx, skip_head_s=skip_h))
        if not results:
            ap.error("No cuts left to measure. Check --exclude or skip motion for an object-only project.")
    else:
        for clip in args.clips:
            if not clip.is_file():
                ap.error(f"Clip not found: {clip}")
            _, _, dur = probe_video_info(clip)
            results.append(analyze_segment(clip.stem, clip, 0.0, dur, args.crop_9x16, args.cx))

    if args.sheet:
        if Image is None:
            print("WARN: Pillow not installed; skipping --sheet output.", file=sys.stderr)
        else:
            save_sheet(results, args.sheet)

    all_findings = [f for r in results for f in r["findings"]]
    errors = sum(1 for f in all_findings if f["severity"] == "ERROR")
    warns = sum(1 for f in all_findings if f["severity"] == "WARN")
    ok = errors == 0 and (warns == 0 if args.strict else True)

    clean_rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in results]
    if args.json:
        print(
            json.dumps(
                {"ok": ok, "excluded": sorted(excludes), "clips_checked": len(clean_rows), "errors": errors, "warnings": warns, "results": clean_rows, "findings": all_findings},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"{'ID':20s} {'region':11s} {'dur':6s} {'raw_mad':8s} {'actor_nr':8s} {'ratio':6s} {'windows_nr'}")
        for r in clean_rows:
            print(f"{r['id']:20s} {r['region']:11s} {r['duration_s']:5.2f}s {r['raw_mad']:8.2f} {r['actor_nr']:8.2f} {r['cam_ratio']:6.2f} {r['windows_nr']}")
        print(f"MOTION AUDIT: clips={len(clean_rows)} | errors={errors} warnings={warns}")
        for f in all_findings:
            print(f"  [{f['severity']}] {f['code']} ({f['target']}): {f['message']}")
        if args.sheet and Image is not None:
            print(f"SHEET: {args.sheet}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
