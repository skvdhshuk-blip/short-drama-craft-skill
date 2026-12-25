#!/usr/bin/env python3
"""Generate a chronological contact sheet to audit prop scale, costume continuity, and 9:16 crops.

Examples:
  # Audit multiple shots defined in a JSON spec with 9:16 green crop boxes + 0.3..0.7 ruler ticks
  python3 prop_audit_sheet.py --spec audit.json --out prop_audit.jpg --crop-9x16

  # Audit sampled timestamps from a single rendered 9:16 or 16:9 video
  python3 prop_audit_sheet.py --video final.mp4 --times 8.5,25.0,37.8,53.0,54.8 --out check.jpg

JSON spec schema (list of objects):
  [
    {"label": "D03 Light", "video": "videos/M005.mp4", "time": 2.5, "cx": 0.31},
    {"label": "D09 Draw",  "video": "videos/G05.mp4",  "time": 1.8, "cx": 0.52, "zoom": 1.0}
  ]
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess as sp
import sys
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps


def load_font(size: int, custom_font: str | None = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [custom_font] if custom_font else []
    candidates.extend([
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ])
    for cand in candidates:
        if cand and Path(cand).is_file():
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                continue
    return ImageFont.load_default()


_MEDIA_CACHE: dict[Path, tuple[int, int, float]] = {}


def probe_media(video: Path) -> tuple[int, int, float]:
    key = video.resolve()
    if key in _MEDIA_CACHE:
        return _MEDIA_CACHE[key]
    wh_out = sp.check_output(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "csv=p=0:s=x",
            str(video),
        ],
        text=True,
    ).strip()
    w_s, h_s = wh_out.splitlines()[0].split("x")
    dur_out = sp.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1",
            str(video),
        ],
        text=True,
    ).strip()
    info = (int(w_s), int(h_s), float(dur_out) if dur_out and dur_out != "N/A" else 0.0)
    _MEDIA_CACHE[key] = info
    return info


def extract_frame(video: Path, sec: float, dur: float) -> Image.Image:
    clamped = max(0.0, min(sec, max(0.0, dur - 0.05))) if dur > 0 else max(0.0, sec)
    if dur > 0 and sec > dur:
        print(f"WARN: {video.name} requested {sec:.3f}s > duration {dur:.3f}s; clamped to {clamped:.3f}s", file=sys.stderr)

    attempts: list[float | None] = [clamped]
    if dur > 0:
        fallback = max(0.0, dur - 0.20)
        if abs(fallback - clamped) > 0.01:
            attempts.append(fallback)
    attempts.append(None)

    for ss in attempts:
        cmd = ["ffmpeg", "-v", "error"]
        if ss is not None:
            cmd.extend(["-ss", f"{ss:.3f}"])
        cmd.extend(["-i", str(video), "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "pipe:1"])
        r = sp.run(cmd, capture_output=True)
        if r.returncode == 0 and r.stdout:
            return Image.open(BytesIO(r.stdout)).convert("RGB")
    raise RuntimeError(f"Failed to decode any frame from {video} (requested {sec:.3f}s, duration {dur:.3f}s)")


def main() -> int:
    ap = argparse.ArgumentParser(description="Chronological prop/continuity & 9:16 crop audit contact sheet.")
    ap.add_argument("--spec", type=Path, help="JSON file listing {label, video, time, cx?, zoom?} items.")
    ap.add_argument("--video", type=Path, help="Single video file to sample (use with --times).")
    ap.add_argument("--times", help="Comma-separated seconds for --video mode (e.g. 1.0,2.5,4.0).")
    ap.add_argument("--base-dir", type=Path, default=Path("."), help="Base directory for relative video paths in --spec.")
    ap.add_argument("--out", type=Path, required=True, help="Output JPEG/PNG path.")
    ap.add_argument("--cols", type=int, default=4, help="Columns per row (default: 4).")
    ap.add_argument("--tile-width", type=int, default=0, help="Override tile width in px (auto from aspect if 0).")
    ap.add_argument("--crop-9x16", action="store_true", help="Overlay 9:16 green crop box and 0.3..0.7 ruler ticks on 16:9 frames.")
    ap.add_argument("--font", help="Optional path to a TTF/TTC font for labels.")
    args = ap.parse_args()

    items: list[dict] = []
    if args.spec:
        raw = json.loads(args.spec.read_text(encoding="utf-8"))
        for entry in raw:
            vp = Path(entry["video"])
            if not vp.is_absolute():
                vp = (args.base_dir / vp).resolve()
            items.append({
                "label": entry.get("label", f"{vp.stem} {entry['time']}s"),
                "video": vp,
                "time": float(entry["time"]),
                "cx": float(entry.get("cx", 0.50)),
                "zoom": float(entry.get("zoom", 1.00)),
            })
    elif args.video and args.times:
        vp = args.video.resolve()
        for tok in args.times.split(","):
            t = float(tok.strip())
            items.append({"label": f"{t:.2f}s", "video": vp, "time": t, "cx": 0.50, "zoom": 1.00})
    else:
        ap.error("Provide either --spec <audit.json> or both --video and --times.")

    if not items:
        print("ERROR: empty item list", file=sys.stderr)
        return 1

    src_w, src_h, _ = probe_media(items[0]["video"])
    is_vertical = src_h > src_w
    if args.tile_width > 0:
        tw = args.tile_width
    else:
        tw = 180 if is_vertical else 336
    th = max(64, int(round(tw * src_h / src_w)))

    cols = max(1, min(args.cols, len(items)))
    rows = math.ceil(len(items) / cols)
    pad, lh = 6, 22
    canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * (th + lh) + (rows + 1) * pad), (14, 16, 20))
    draw = ImageDraw.Draw(canvas)
    font = load_font(14 if is_vertical else 15, args.font)

    for idx, it in enumerate(items):
        _, _, item_dur = probe_media(it["video"])
        fr = extract_frame(it["video"], it["time"], item_dur)
        fw, fh = fr.size
        if args.crop_9x16 and fw > fh:
            fd = ImageDraw.Draw(fr)
            zoom = max(1.0, it["zoom"])
            if fw * 16 >= fh * 9:
                base_ch = float(fh)
                base_cw = fh * 9.0 / 16.0
            else:
                base_cw = float(fw)
                base_ch = fw * 16.0 / 9.0
            cw = base_cw / zoom
            ch = base_ch / zoom
            cy = (fh - ch) * 0.32
            x0 = max(0.0, min(fw - cw, it["cx"] * fw - cw / 2.0))
            line_w = max(2, fw // 320)
            fd.rectangle([x0, cy, x0 + cw - 1, cy + ch - 1], outline=(0, 255, 120), width=line_w)
            ruler_font = load_font(max(11, fw // 28), args.font)
            tick_h = max(12, fh // 28)
            for frac in (0.3, 0.4, 0.5, 0.6, 0.7):
                gx = int(frac * fw)
                fd.line([(gx, 0), (gx, tick_h)], fill=(255, 220, 80), width=max(1, line_w // 2))
                fd.text((gx - max(5, fw // 120), tick_h + 2), f"{int(frac * 10)}", fill=(255, 220, 80), font=ruler_font)

        tile = ImageOps.pad(fr, (tw, th), method=Image.Resampling.LANCZOS, color=(10, 12, 16))
        row, col = divmod(idx, cols)
        px = pad + col * (tw + pad)
        py = pad + row * (th + lh + pad)
        canvas.paste(tile, (px, py + lh))
        draw.text((px + 2, py + 3), it["label"], fill=(120, 240, 150), font=font)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(args.out, quality=90)
    print(f"WROTE {args.out} ({canvas.size[0]}x{canvas.size[1]}, {len(items)} tiles)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
