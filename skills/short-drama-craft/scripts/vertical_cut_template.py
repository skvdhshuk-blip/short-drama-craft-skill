#!/usr/bin/env python3
"""Reusable 16:9 -> 1080x1920 9:16 Douyin/TikTok vertical mastering pipeline.

Key engineering defaults baked in from real production lessons:
- Per-shot subject-tracked animated crop (`cx0 -> cx1`, optional `zoom >= 1.12` punch-in)
- Frame-exact & sample-locked `.mkv` intermediate segments (`24fps × 48kHz = 2,000 stereo samples/frame`, `tpad + trim=end_frame` + `apad + atrim=end_sample`) eliminating cumulative multi-cut concat A/V drift
- Optional per-clip `audio_offset_ms` micro-trim (`>0` delays audio relative to video, `<0` advances)
- Douyin/TikTok UI safe zone: x in [60..960] (cx=510), y in [150..1480], subtitle baseline y=1430
- Pillow RGBA overlays for crisp CJK titles/subtitles (works even without ffmpeg libass/drawtext)
- FFmpeg 9.x compliant (`-fps_mode cfr`, never deprecated `-vsync`)
- Two-pass EBU R128 loudnorm targeting I=-14 LUFS / TP=-1.6 dBTP so post-AAC true peak stays <= -1.0 dBTP
- Multi-act underscore music with optional silent finale act + companion `.srt`

Example config (`vertical_plan.json`):
{
  "fps": 24,
  "hook_card": {
    "duration": 1.82,
    "fade_start": 1.42,
    "tag": "公元926年 · 示例副标",
    "title": "主 标 题",
    "subtitle": "一句话钩子副标题"
  },
  "music": {
    "1": {"file": "music/act1.mp3", "start": 0.0, "gain_db": -14.0},
    "2": {"file": "music/act2.mp3", "start": 12.0, "gain_db": -14.5},
    "3": {"file": "music/act3.mp3", "start": 0.0, "gain_db": -7.5}
  },
  "clips": [
    {
      "id": "D01",
      "file": "videos/shot01.mp4",
      "in": 0.0,
      "out": 2.5,
      "audio_offset_ms": 0.0,
      "cx0": 0.50,
      "cx1": 0.50,
      "zoom": 1.0,
      "act": 1,
      "fade_in": 0.0,
      "fade_out": 0.0,
      "cues": [
        {"rel_start": 0.4, "rel_end": 2.3, "lines": ["第一行台词", "第二行台词"]}
      ]
    }
  ]
}
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess as sp
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
SR = 48000
SAFE_CX = 510       # midpoint of Douyin safe horizontal span [60..960]
SUB_MAX_W = 820     # keeps text strictly inside [100..920]
SUB_BASELINE_Y = 1430


def load_font(size: int, style: str = "bold", custom_font: str | None = None) -> ImageFont.FreeTypeFont:
    if custom_font and Path(custom_font).is_file():
        return ImageFont.truetype(custom_font, size)
    if style == "serif":
        for p, idx in [
            ("/System/Library/Fonts/Supplemental/Songti.ttc", 6),
            ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 0),
        ]:
            if Path(p).is_file():
                try:
                    return ImageFont.truetype(p, size, index=idx)
                except Exception:
                    return ImageFont.truetype(p, size)
    for p, idx in [
        ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2 if style == "bold" else 0),
        ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
    ]:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size, index=idx)
            except Exception:
                return ImageFont.truetype(p, size)
    raise RuntimeError("No usable TrueType font found; pass --font /path/to/font.ttf")


def probe_media_info(path: Path) -> tuple[int, int, float, bool, tuple[str, str, str]]:
    raw = sp.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_format", "-show_streams",
            "-of", "json",
            str(path),
        ],
        text=True,
    )
    info = json.loads(raw)
    streams = info.get("streams", [])
    vs = next((s for s in streams if s.get("codec_type") == "video"), None)
    if vs is None:
        raise ValueError(f"No video stream found in {path}")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    dur_s = info.get("format", {}).get("duration") or vs.get("duration")
    dur = float(dur_s) if dur_s and dur_s != "N/A" else 0.0
    color = (
        str(vs.get("color_space", "")),
        str(vs.get("color_transfer", "")),
        str(vs.get("color_primaries", "")),
    )
    return int(vs["width"]), int(vs["height"]), dur, has_audio, color


def probe_audio_duration(path: Path) -> float:
    out = sp.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out) if out and out != "N/A" else 0.0


def count_cjk_chars(text: str) -> int:
    return sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")


def render_hook_card(card: dict, out_path: Path, custom_font: str | None = None) -> None:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for y in range(150, 440):
        alpha = int(125 * (1.0 - abs(y - 285) / 155.0))
        if alpha > 0:
            draw.line([(0, y), (W, y)], fill=(8, 10, 14, alpha))

    f_tag = load_font(30, "regular", custom_font)
    f_title = load_font(74, "serif", custom_font)
    f_sub = load_font(36, "bold", custom_font)

    def draw_centered(y: int, txt: str, font, fill, stroke_w=3) -> int:
        bb = draw.textbbox((0, 0), txt, font=font, stroke_width=stroke_w)
        tw = bb[2] - bb[0]
        x = SAFE_CX - tw // 2 - bb[0]
        draw.text((x + 2, y + 3), txt, font=font, fill=(0, 0, 0, 150), stroke_width=stroke_w, stroke_fill=(0, 0, 0, 130))
        draw.text((x, y), txt, font=font, fill=fill, stroke_width=stroke_w, stroke_fill=(10, 10, 14, 235))
        return bb[3] - bb[1]

    y = 195
    if card.get("tag"):
        y += draw_centered(y, card["tag"], f_tag, (238, 206, 138, 250), stroke_w=2) + 14
    if card.get("title"):
        y += draw_centered(y, card["title"], f_title, (255, 255, 255, 255), stroke_w=4) + 18
    draw.rectangle([SAFE_CX - 190, y, SAFE_CX + 190, y + 2], fill=(232, 194, 118, 220))
    y += 16
    if card.get("subtitle"):
        draw_centered(y, card["subtitle"], f_sub, (248, 236, 210, 255), stroke_w=3)
    img.save(out_path)


def render_sub_png(lines: list[str], out_path: Path, custom_font: str | None = None) -> None:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = load_font(54, "bold", custom_font)
    stroke_w, line_gap = 4, 16

    boxes = [draw.textbbox((0, 0), ln, font=font, stroke_width=stroke_w) for ln in lines]
    widths = [b[2] - b[0] for b in boxes]
    heights = [b[3] - b[1] for b in boxes]
    if max(widths) > SUB_MAX_W:
        font = load_font(max(38, int(54 * SUB_MAX_W / max(widths))), "bold", custom_font)
        boxes = [draw.textbbox((0, 0), ln, font=font, stroke_width=stroke_w) for ln in lines]
        widths = [b[2] - b[0] for b in boxes]
        heights = [b[3] - b[1] for b in boxes]

    total_h = sum(heights) + line_gap * (len(lines) - 1)
    cur_y = SUB_BASELINE_Y - total_h
    for ln, lw, lh, box in zip(lines, widths, heights, boxes):
        x = SAFE_CX - lw // 2 - box[0]
        y = cur_y - box[1]
        draw.text((x + 2, y + 4), ln, font=font, fill=(0, 0, 0, 155), stroke_width=stroke_w, stroke_fill=(0, 0, 0, 130))
        draw.text((x, y), ln, font=font, fill=(255, 255, 255, 255), stroke_width=stroke_w, stroke_fill=(14, 14, 18, 245))
        cur_y += lh + line_gap
    img.save(out_path)


def fmt_srt(sec: float) -> str:
    ms = max(0, int(round(sec * 1000)))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def resolve_path(p: str, base_dir: Path) -> Path:
    path = Path(p)
    return path if path.is_absolute() else (base_dir / path).resolve()


def main() -> int:
    ap = argparse.ArgumentParser(description="Build 1080x1920 9:16 Douyin/TikTok master + .srt from JSON plan.")
    ap.add_argument("--config", type=Path, required=True, help="JSON edit plan path.")
    ap.add_argument("--out", type=Path, required=True, help="Output MP4 path (companion .srt written alongside).")
    ap.add_argument("--base-dir", type=Path, default=None, help="Base dir for relative media paths (default: config parent).")
    ap.add_argument("--font", help="Optional custom TrueType font path.")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    base_dir = args.base_dir.resolve() if args.base_dir else args.config.resolve().parent
    fps = int(cfg.get("fps", 24))
    clips = cfg.get("clips", [])
    if not clips:
        raise ValueError("Config 'clips' list is empty; add at least one clip.")
    music_cfg = cfg.get("music", {})
    hook_card = cfg.get("hook_card")

    # Pre-flight validation across all clips and active music tracks before encoding
    resolved_clips: list[dict] = []
    pre_spans: dict[str, list[float]] = {}
    pre_cues: list[tuple[float, float, list[str]]] = []
    pre_cum_frames = 0
    for idx, cl in enumerate(clips):
        cid = cl.get("id", f"S{idx + 1:02d}")
        src = resolve_path(cl["file"], base_dir)
        if not src.is_file():
            raise ValueError(f"Clip {cid} source file not found: {src}")
        src_w, src_h, src_dur, has_audio, (c_space, c_trc, c_prim) = probe_media_info(src)
        if c_trc in ("smpte2084", "arib-std-b67") or c_prim.startswith("bt2020") or c_space.startswith("bt2020"):
            print(
                f"WARN: Clip {cid} ({src.name}) is HDR/BT.2020 ({c_space}/{c_trc}/{c_prim}); "
                "tone-map to SDR BT.709 before mixing with SDR AI clips to avoid washed-out colors.",
                file=sys.stderr,
            )
        t0, t1 = float(cl["in"]), float(cl["out"])
        if t0 < 0 or t0 >= t1:
            raise ValueError(f"Clip {cid} has invalid range: in={t0}, out={t1}")
        if src_dur > 0:
            if t1 > src_dur + 0.08:
                raise ValueError(f"Clip {cid} out={t1:.3f}s exceeds {src.name} duration ({src_dur:.3f}s)")
            if t1 > src_dur:
                clamped_t1 = round(max(t0 + 0.04, src_dur - 0.02), 3)
                print(f"WARN: Clip {cid} out={t1:.3f}s slightly exceeds {src_dur:.3f}s; clamped to {clamped_t1:.3f}s", file=sys.stderr)
                t1 = clamped_t1
        n_frames = max(1, int(round((t1 - t0) * fps)))
        dur = n_frames / float(fps)
        s0_idx = int(round(pre_cum_frames * SR / float(fps)))
        s1_idx = int(round((pre_cum_frames + n_frames) * SR / float(fps)))
        n_samples = max(1, s1_idx - s0_idx)
        pre_cursor = pre_cum_frames / float(fps)
        next_pre_cursor = (pre_cum_frames + n_frames) / float(fps)
        act_key = str(cl.get("act", "1"))
        if act_key not in pre_spans:
            pre_spans[act_key] = [pre_cursor, next_pre_cursor]
        else:
            pre_spans[act_key][1] = next_pre_cursor

        valid_cues: list[dict] = []
        for cue in cl.get("cues", []):
            lines = [ln for ln in cue.get("lines", []) if str(ln).strip()]
            if not lines:
                print(f"WARN: Clip {cid} skipped empty subtitle cue.", file=sys.stderr)
                continue
            for ln in lines:
                if count_cjk_chars(ln) > 12:
                    print(f"WARN: Clip {cid} subtitle line exceeds 12 CJK chars: {ln}", file=sys.stderr)
            cs = round(pre_cursor + float(cue["rel_start"]), 3)
            ce = round(min(next_pre_cursor, pre_cursor + float(cue["rel_end"])), 3)
            pre_cues.append((cs, ce, lines))
            valid_cues.append({"rel_start": float(cue["rel_start"]), "rel_end": float(cue["rel_end"]), "lines": lines})

        resolved_clips.append({
            "raw": cl,
            "id": cid,
            "src": src,
            "src_w": src_w,
            "src_h": src_h,
            "has_audio": has_audio,
            "t0": t0,
            "t1": t1,
            "n_frames": n_frames,
            "n_samples": n_samples,
            "dur": dur,
            "audio_offset_ms": float(cl.get("audio_offset_ms", 0.0)),
            "act_key": act_key,
            "cues": valid_cues,
        })
        pre_cum_frames += n_frames

    if hook_card and pre_cues:
        hdur = float(hook_card.get("duration", 1.82))
        if hdur > pre_cues[0][0]:
            print(f"WARN: hook_card duration ({hdur:.2f}s) overlaps first cue ({pre_cues[0][0]:.2f}s)", file=sys.stderr)

    for act_k, m_spec in sorted(music_cfg.items()):
        if act_k not in pre_spans:
            continue
        m_file = resolve_path(m_spec["file"], base_dir)
        if not m_file.is_file():
            raise ValueError(f"Music track for act {act_k} not found: {m_file}")
        m_dur = probe_audio_duration(m_file)
        m_start = float(m_spec.get("start", 0.0))
        act_span = pre_spans[act_k][1] - pre_spans[act_k][0]
        if m_dur > 0 and m_start + act_span > m_dur + 0.05:
            raise ValueError(
                f"Music track {m_file.name} for act {act_k} too short: start={m_start:.2f}s + span={act_span:.2f}s > duration={m_dur:.2f}s"
            )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    out_srt = args.out.with_suffix(".srt")

    with tempfile.TemporaryDirectory(prefix="vertical_cut_") as td:
        tmp = Path(td)
        seg_files: list[Path] = []
        cues: list[tuple[float, float, list[str]]] = []
        act_spans: dict[str, list[float]] = {}
        cum_frames = 0

        print(f"=== 1. Per-shot 9:16 reframing ({W}x{H} @ {fps}fps CFR, frame/sample-locked) ===", flush=True)
        for idx, rc in enumerate(resolved_clips):
            cl = rc["raw"]
            cid = rc["id"]
            src = rc["src"]
            src_w, src_h, has_audio = rc["src_w"], rc["src_h"], rc["has_audio"]
            t0, dur = rc["t0"], rc["dur"]
            n_frames, n_samples = rc["n_frames"], rc["n_samples"]
            cursor = cum_frames / float(fps)
            next_cursor = (cum_frames + n_frames) / float(fps)
            off_s = rc["audio_offset_ms"] / 1000.0
            raw_a_t0 = max(0.0, t0 - off_s)
            extra_delay_ms = int(round((off_s - t0) * 1000.0)) if (off_s > 0 and t0 < off_s) else 0
            min_t0 = min(t0, raw_a_t0)
            pre_ss = max(0.0, min_t0 - 1.0) if min_t0 > 1.5 else 0.0
            v_start = t0 - pre_ss
            a_start = raw_a_t0 - pre_ss
            cx0, cx1 = float(cl.get("cx0", 0.5)), float(cl.get("cx1", cl.get("cx0", 0.5)))
            zoom = max(1.0, float(cl.get("zoom", 1.0)))

            # True inscribed 9:16 crop window (supports 16:9, 4:3, 1:1, 9:16, and narrower-than-9:16 sources)
            if src_w * 16 >= src_h * 9:
                base_ch = float(src_h)
                base_cw = src_h * 9.0 / 16.0
            else:
                base_cw = float(src_w)
                base_ch = src_w * 16.0 / 9.0
            max_even_w = max(2, (src_w // 2) * 2)
            max_even_h = max(2, (src_h // 2) * 2)
            cw = max(2, min(max_even_w, int(math.floor((base_cw / zoom) / 2.0) * 2)))
            ch = max(2, min(max_even_h, int(math.floor((base_ch / zoom) / 2.0) * 2)))
            cy = max(0, min(src_h - ch, int(round((src_h - ch) * float(cl.get("cy", 0.32))))))
            max_x = max(0.0, src_w - cw)

            fades = []
            if float(cl.get("fade_in", 0.0)) > 0:
                fades.append(f"fade=t=in:st=0:d={float(cl['fade_in']):.6f}")
            if float(cl.get("fade_out", 0.0)) > 0:
                fo = float(cl["fade_out"])
                fades.append(f"fade=t=out:st={max(0.0, dur - fo):.6f}:d={fo:.6f}")
            fade_tail = ("," + ",".join(fades)) if fades else ""

            afade_out = max(0.02, float(cl.get("audio_fade_out", 0.02)))
            v_trim = f"trim=start={v_start:.6f}:duration={dur + 0.25:.6f},setpts=PTS-STARTPTS,"
            v_lock = f"fps={fps},tpad=stop_mode=clone:stop_duration=0.25,trim=end_frame={n_frames},setpts=N/({fps}*TB),format=yuv420p{fade_tail}"
            if abs(cx1 - cx0) < 0.05:
                # Lock static / single-subject shots to an even-pixel crop center to eliminate
                # yuv420p 2px quantization jerks amplified by 2.5x-2.8x upscaling.
                cx_mid = 0.5 * (cx0 + cx1)
                x0_fixed = max(0, min(int(max_x), int(round((cx_mid * src_w - cw / 2.0) / 2.0) * 2)))
                x0 = x1 = float(x0_fixed)
                mode_tag = "static"
                vf = (
                    f"{v_trim}"
                    f"crop={cw}:{ch}:{x0_fixed}:{cy},"
                    f"scale={W}:{H}:flags=lanczos:out_color_matrix=bt709,"
                    f"unsharp=5:5:0.38:3:3:0.0,"
                    f"noise=alls=4:allf=t+u,"
                    f"{v_lock}"
                )
            else:
                # Supersample wide motivated pans in 2x yuv444p (1px chroma step -> 0.5px effective
                # step at target resolution) with cosine ease-in-out.
                if src_w * 16 >= src_h * 9:
                    up_h = int(math.ceil((H * 2 * zoom) / 2.0) * 2)
                    up_w = max(W * 2, int(math.ceil((up_h * src_w / src_h) / 2.0) * 2))
                else:
                    up_w = int(math.ceil((W * 2 * zoom) / 2.0) * 2)
                    up_h = max(H * 2, int(math.ceil((up_w * src_h / src_w) / 2.0) * 2))
                crop_w_up = W * 2
                crop_h_up = H * 2
                cy_up = max(0, min(up_h - crop_h_up, int(round((up_h - crop_h_up) * float(cl.get("cy", 0.32))))))
                max_xu = max(0.0, up_w - crop_w_up)
                xu0 = max(0.0, min(max_xu, cx0 * up_w - crop_w_up / 2.0))
                xu1 = max(0.0, min(max_xu, cx1 * up_w - crop_w_up / 2.0))
                x0 = max(0.0, min(max_x, cx0 * src_w - cw / 2.0))
                x1 = max(0.0, min(max_x, cx1 * src_w - cw / 2.0))
                x_expr = f"{xu0:.1f}+({xu1 - xu0:.1f})*0.5*(1-cos(PI*min(1\\,t/{dur:.6f})))"
                mode_tag = "pan2x"
                vf = (
                    f"{v_trim}"
                    f"format=yuv444p,"
                    f"scale={up_w}:{up_h}:flags=lanczos,"
                    f"crop={crop_w_up}:{crop_h_up}:{x_expr}:{cy_up},"
                    f"scale={W}:{H}:flags=lanczos:out_color_matrix=bt709,"
                    f"unsharp=5:5:0.38:3:3:0.0,"
                    f"noise=alls=4:allf=t+u,"
                    f"{v_lock}"
                )
            seg_out = tmp / f"{idx:03d}_{cid}.mkv"
            input_args = (["-ss", f"{pre_ss:.6f}"] if pre_ss > 0 else []) + ["-i", str(src)]
            if has_audio:
                delay_part = f"adelay=delays={extra_delay_ms}:all=1," if extra_delay_ms > 0 else ""
                af = (
                    f"atrim=start={a_start:.6f}:duration={dur + 0.35:.6f},asetpts=PTS-STARTPTS,"
                    f"aresample={SR},aformat=sample_fmts=s16:channel_layouts=stereo,{delay_part}"
                    f"apad=pad_dur=0.35,atrim=end_sample={n_samples},asetpts=N/({SR}*TB),"
                    f"afade=t=in:st=0:d=0.015,afade=t=out:st={max(0.0, dur - afade_out):.6f}:d={afade_out:.6f}"
                )
                seg_cmd = [
                    "ffmpeg", "-y", "-v", "error",
                    *input_args,
                    "-vf", vf, "-af", af,
                ]
            else:
                print(f"  WARN: Clip {cid} has no audio stream; padding silent stereo track.", file=sys.stderr)
                seg_cmd = [
                    "ffmpeg", "-y", "-v", "error",
                    *input_args,
                    "-f", "lavfi", "-t", f"{dur + 0.35:.6f}", "-i", f"anullsrc=r={SR}:cl=stereo",
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", vf, "-af", f"atrim=end_sample={n_samples},asetpts=N/({SR}*TB)",
                ]
            seg_cmd.extend([
                "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-fps_mode", "cfr", "-pix_fmt", "yuv420p",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                "-c:a", "pcm_s16le", "-ar", str(SR), "-ac", "2",
                str(seg_out),
            ])
            sp.run(seg_cmd, check=True)
            seg_files.append(seg_out)

            act_key = rc["act_key"]
            if act_key not in act_spans:
                act_spans[act_key] = [cursor, next_cursor]
            else:
                act_spans[act_key][1] = next_cursor

            for cue in rc["cues"]:
                cs = round(cursor + float(cue["rel_start"]), 3)
                ce = round(min(next_cursor, cursor + float(cue["rel_end"])), 3)
                cues.append((cs, ce, list(cue["lines"])))

            print(f"  {cid:8s} {dur:5.3f}s ({n_frames:3d}f/{n_samples:6d}s) @ {cursor:6.3f}s (crop={cw}x{ch}, x={x0:.0f}->{x1:.0f}, z={zoom:.2f}, {mode_tag})", flush=True)
            cum_frames += n_frames

        cursor = cum_frames / float(fps)
        print(f"=== 2. Concatenating {len(seg_files)} clips ({cum_frames}f = {cursor:.3f}s) ===", flush=True)
        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p}'" for p in seg_files), encoding="utf-8")
        joined_mkv = tmp / "joined.mkv"
        sp.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:v", "copy", "-c:a", "pcm_s16le", str(joined_mkv)],
            check=True,
        )

        print("=== 3. Multi-act music mix & two-pass -14.0 LUFS / -1.6 dBTP mastering ===", flush=True)
        mixed_wav = tmp / "mixed.wav"
        active_acts = [(k, music_cfg[k], act_spans[k]) for k in sorted(music_cfg.keys()) if k in act_spans]
        if active_acts:
            m_cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(joined_mkv)]
            fc_parts = []
            mix_tags = ["[0:a]"]
            for m_idx, (act_k, m_spec, (a_s, a_e)) in enumerate(active_acts, 1):
                m_file = resolve_path(m_spec["file"], base_dir)
                m_cmd.extend(["-i", str(m_file)])
                span = max(0.2, a_e - a_s)
                m_start = float(m_spec.get("start", 0.0))
                gain_db = float(m_spec.get("gain_db", -14.0))
                tag = f"[m{m_idx}]"
                fc_parts.append(
                    f"[{m_idx}:a]atrim=start={m_start:.3f}:duration={span:.3f},asetpts=PTS-STARTPTS,"
                    f"volume={gain_db}dB,afade=t=in:st=0:d=0.35,afade=t=out:st={max(0.0, span - 0.35):.3f}:d=0.35,"
                    f"adelay={int(round(a_s * 1000.0))}|{int(round(a_s * 1000.0))}{tag}"
                )
                mix_tags.append(tag)
            fc_parts.append(f"{''.join(mix_tags)}amix=inputs={len(mix_tags)}:duration=first:dropout_transition=0:normalize=0[mix]")
            m_cmd.extend(["-filter_complex", ";".join(fc_parts), "-map", "[mix]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(mixed_wav)])
            sp.run(m_cmd, check=True)
        else:
            sp.run(["ffmpeg", "-y", "-v", "error", "-i", str(joined_mkv), "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(mixed_wav)], check=True)

        # TP=-1.6 keeps post-AAC true peak safely <= -1.0 dBTP on TikTok/Douyin checks!
        p1 = sp.run(
            ["ffmpeg", "-hide_banner", "-i", str(mixed_wav), "-af", "loudnorm=I=-14:TP=-1.6:LRA=11:print_format=json", "-f", "null", "-"],
            capture_output=True,
            text=True,
            check=True,
        )
        jm = re.search(r"\{\s*\"input_i\".*?\}", p1.stderr, re.S)
        stats = json.loads(jm.group(0))
        norm_wav = tmp / "norm.wav"
        try:
            input_i = float(stats["input_i"])
        except (KeyError, ValueError):
            input_i = float("-inf")
        if not math.isfinite(input_i) or input_i <= -70.0:
            print("WARN: mixed audio is silent (<= -70 LUFS); skipping loudnorm.", file=sys.stderr)
            shutil.copy2(mixed_wav, norm_wav)
        else:
            ln_filter = (
                f"loudnorm=I=-14:TP=-1.6:LRA=11:linear=true:"
                f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
                f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
                f"offset={stats['target_offset']}"
            )
            sp.run(["ffmpeg", "-y", "-v", "error", "-i", str(mixed_wav), "-af", ln_filter, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav)], check=True)

        print(f"=== 4. Burning overlays ({len(cues)} vertical cues) & final encode ===", flush=True)
        srt_blocks = [f"{i}\n{fmt_srt(s)} --> {fmt_srt(e)}\n" + "\n".join(lines) + "\n" for i, (s, e, lines) in enumerate(cues, 1)]
        out_srt.write_text("\n".join(srt_blocks), encoding="utf-8")

        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(joined_mkv), "-i", str(norm_wav)]
        filters: list[str] = []
        last_v = "[0:v]"
        next_in = 2

        if hook_card:
            hook_png = tmp / "hook.png"
            render_hook_card(hook_card, hook_png, args.font)
            hdur = float(hook_card.get("duration", 1.82))
            hfade = float(hook_card.get("fade_start", max(0.0, hdur - 0.38)))
            cmd.extend(["-loop", "1", "-t", f"{hdur:.3f}", "-i", str(hook_png)])
            filters.append(f"[{next_in}:v]format=rgba,fade=t=out:st={hfade:.3f}:d={max(0.05, hdur - hfade):.3f}:alpha=1[hfade]")
            filters.append(f"{last_v}[hfade]overlay=0:0:shortest=0:enable='between(t,0.000,{hdur:.3f})'[vhook]")
            last_v = "[vhook]"
            next_in += 1

        for i, (s, e, lines) in enumerate(cues):
            png = tmp / f"sub_{i:03d}.png"
            render_sub_png(lines, png, args.font)
            cmd.extend(["-i", str(png)])
            out_v = f"[v{i}]"
            filters.append(f"{last_v}[{next_in}:v]overlay=0:0:enable='between(t,{s:.3f},{e:.3f})'{out_v}")
            last_v = out_v
            next_in += 1

        tmp_mp4 = args.out.with_suffix(".tmp.mp4")
        bt709_tag = "format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"
        if filters:
            filters.append(f"{last_v}{bt709_tag}[vout]")
            cmd.extend(["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "1:a"])
        else:
            cmd.extend(["-vf", bt709_tag, "-map", "0:v", "-map", "1:a"])

        cmd.extend([
            "-r", str(fps), "-fps_mode", "cfr",
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
            "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
            "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            str(tmp_mp4),
        ])
        sp.run(cmd, check=True)
        tmp_mp4.replace(args.out)
        print(f"DONE: {args.out} ({args.out.stat().st_size} bytes)", flush=True)
        print(f"DONE: {out_srt} ({out_srt.stat().st_size} bytes)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
