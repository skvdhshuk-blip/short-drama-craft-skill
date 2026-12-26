#!/usr/bin/env python3
"""Automated linter for AI short-drama prompts (Gates 2) and vertical edit plans (Gates 3-4).

Zero credentials, stdlib-only (+ ffprobe when checking real media durations).

Examples:
  python3 audit_drama_plan.py --prompts prompts.md
  python3 audit_drama_plan.py --plan vertical_plan.json --base-dir ./EP001
  python3 audit_drama_plan.py --prompts prompts.md --plan vertical_plan.json --strict --json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess as sp
import sys
from pathlib import Path

LONG_PROP_RE = re.compile(
    r"\b(?:bow|war\s+bow|longbow|recurve\s+bow|spear|halberd|lance|staff(?!\s+(?:id\b|badge\b|card\b|lanyard\b|member\b))|pike)\b|战弓|硬弓|强弓|长弓|角弓|长枪|长矛|长戟",
    re.I,
)
CLOSEUP_RE = re.compile(
    r"\b(?:close-up|closeup|medium\s+close-up|tight\s+shot|macro)\b|特写|近景|大特写",
    re.I,
)
EDGE_BLEED_RE = re.compile(
    r"off[- ]screen|off[- ]frame|off\s+the\s+top|beyond\s+the\s+(?:top|bottom)|extend(?:s|ing)?\s+far|neither\s+(?:bow\s+)?tip|tips?\s+not\s+visible|出画|画外|延伸出",
    re.I,
)

ASYM_BODY_RE = re.compile(
    r"\b(?:left|right)\s+(?:shoulder|chest|arm|rib|cheek|collarbone)\b|左肩|右肩|左胸|右胸|左臂|右臂",
    re.I,
)
SCREEN_SIDE_RE = re.compile(
    r"viewer[- ]left|viewer[- ]right|frame\s+left|frame\s+right|screen\s+left|screen\s+right|anatomical|画面左|画面右|画左|画右|解剖",
    re.I,
)

MULTI_SUBJ_RE = re.compile(
    r"<Subject\s+2>|\b(?:two|three|both)\s+(?:men|women|soldiers|guards|mutineers|people|figures|subjects)\b|双人|两人|三人|二人",
    re.I,
)
DIALOGUE_RE = re.compile(r"<d>|\[Chinese\]|\[English\]|口型|对白")
BYSTANDER_LOCK_RE = re.compile(
    r"\bsilent\b|lips?\s+(?:are\s+|stay[s]?\s+|remain[s]?\s+)?(?:firmly\s+|tightly\s+)?(?:closed|shut|sealed)|zero\s+dialogue|闭口|不开口|保持沉默|闭嘴",
    re.I,
)

FRACTURE_ACTION_RE = re.compile(
    r"\b(?:snaps?|snapping|snapped|breaks?|breaking|broke|broken|cracks?|cracking|cracked|splits?|splitting)\b[^.\n]{0,40}\b(?:in\s+half|in\s+two|into\s+two)\b|折断|掰断|对半(?:弄断|掰开|折断)",
    re.I,
)
RIGID_PROP_RE = re.compile(
    r"\b(?:brush|pen|arrow|shaft|sword|blade|saber|spear|staff(?!\s+(?:id\b|badge\b|card\b|lanyard\b|member\b)))\b|毛笔|笔杆|箭杆|横刀|长剑|木棍",
    re.I,
)

DURATION_LINE_RE = re.compile(r"(?:-\s*时长：\s*|duration:\s*)(\d+)\s*s\b", re.I)
DIALOGUE_TAG_RE = re.compile(r"<d>(.*?)</d>", re.S)
LAUGH_MOD_RE = re.compile(r"\b(?:chuckl\w*|laugh\w*|giggl\w*)\b", re.I)

GATE_RE = re.compile(r"\bgate\b|铁门|栅门", re.I)
GATE_CLOSE_RE = re.compile(r"\b(?:slam\w*|shut|clos\w*|lock\w*)\b|关上|推合|落锁|锁死", re.I)
GATE_BOLT_RE = re.compile(r"\b(?:bolt|latch|deadbolt)\b|门栓|插销", re.I)
GATE_SAFE_RE = re.compile(
    r"\b(?:slid(?:e|es|ing)|track|rail|unobstructed|open\s+\d*\s*cm\s+gap|zero\s+floating)\b|推拉|滑轨|底轨|导轨|空旷|门缝",
    re.I,
)

AERIAL_VIEW_RE = re.compile(
    r"\b(?:top-down|overhead\s+(?:view|shot|angle|drone|satellite|camera|feed|map|close-?up)|aerial|satellite|drone)\b|俯拍|航拍|卫星",
    re.I,
)
POOL_RE = re.compile(r"\b(?:swimming\s+pool|pool)\b|泳池", re.I)
PATIO_FURNITURE_RE = re.compile(r"\b(?:chair\w*|armchair\w*|rattan\s+table|coffee\s+table)\b|藤椅|藤桌|茶几", re.I)
DRY_DECK_LOCK_RE = re.compile(
    r"\b(?:dry\b|not\s+inside\s+the\s+(?:swimming\s+)?pool|not\s+in\s+water|no\s+chairs\s+in\s+water|outside\s+the\s+water)\b|干爽|严禁落入水中|不在水里",
    re.I,
)

ORPHAN_LEAD_RE = re.compile(r"^[—\-，。！？、；：,\.!?;:]")
CALLBACK_PATTERNS = [
    (re.compile(r"^赏\s*[？?]"), ("赏",), "Callback question '赏？' lacks prior '赏' setup in earlier cues."),
    (re.compile(r"^(?:这一碗|那碗)"), ("碗", "水", "酪"), "Deictic '这一碗/那碗' lacks prior bowl/water/curd setup."),
    (re.compile(r"^(?:那块|这块)"), ("鱼袋", "令牌", "玉", "银鱼"), "Deictic '那块/这块' lacks prior prop setup."),
    (re.compile(r"^还有[…\.，,\s]|^不仅如此"), (), "Continuation opener '还有…/不仅如此' lacks an earlier statement cue."),
]


def count_cjk(text: str) -> int:
    return sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")


def probe_duration(path: Path) -> float | None:
    try:
        out = sp.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
            text=True,
            stderr=sp.DEVNULL,
        ).strip()
        return float(out) if out and out != "N/A" else None
    except Exception:
        return None


def add_finding(findings: list[dict], severity: str, code: str, target: str, message: str) -> None:
    findings.append({"severity": severity, "code": code, "target": target, "message": message})


def audit_prompts_file(path: Path, findings: list[dict]) -> int:
    text = path.read_text(encoding="utf-8")
    sections = re.split(r"(?=^## )", text, flags=re.M)
    checked = 0
    for sec in sections:
        first_line = sec.splitlines()[0].strip() if sec.splitlines() else ""
        m = re.match(r"^##\s+((?:SHOT|MOTION|GROUP)-[A-Za-z0-9_-]+)", first_line)
        if not m:
            continue
        uid = m.group(1)
        checked += 1

        # 1. Toy-weapon risk: long prop + close-up without off-frame/edge-bleed constraint
        if LONG_PROP_RE.search(sec) and CLOSEUP_RE.search(sec) and not EDGE_BLEED_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "PROP_SCALE_EDGE_BLEED",
                uid,
                "Close-up references a long weapon/prop without explicit off-frame/edge-bleed constraint (risks shrinking to toy scale).",
            )

        # 2. Wound / asymmetric body-side ambiguity
        if ASYM_BODY_RE.search(sec) and not SCREEN_SIDE_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "ANATOMICAL_SCREEN_SIDE",
                uid,
                "Mentions left/right body side without viewer/frame-side disambiguation (risks anatomical vs screen-side mismatch).",
            )

        # 3. Multi-person dialogue without bystander lip lock
        if MULTI_SUBJ_RE.search(sec) and DIALOGUE_RE.search(sec) and not BYSTANDER_LOCK_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "BYSTANDER_LIP_LOCK",
                uid,
                "Multi-subject dialogue shot lacks an explicit silent/closed-lips lock for non-speaking bystanders.",
            )

        # 4. Thin rigid prop mid-shot fracture hallucination risk
        if FRACTURE_ACTION_RE.search(sec) and RIGID_PROP_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "RIGID_PROP_FRACTURE",
                uid,
                "Snapping a thin rigid prop in half mid-shot often hallucinates twin tips/extra hands; prefer intact release/drop + crisp foley or a cutaway to separated halves.",
            )

        # 5. Excessive same_pass Mandarin speech rate / chuckle modifier before <d>
        dur_m = DURATION_LINE_RE.search(sec)
        dlg_m = DIALOGUE_TAG_RE.search(sec)
        if dur_m and dlg_m:
            dur = int(dur_m.group(1))
            spoken = dlg_m.group(1)
            cjk = count_cjk(spoken)
            if dur > 0 and cjk > 0:
                rate = cjk / dur
                pre_dlg = sec[: dlg_m.start()]
                has_laugh = bool(LAUGH_MOD_RE.search(pre_dlg))
                if rate > 7.25 or (rate > 6.5 and has_laugh):
                    laugh_note = " with laugh/chuckle modifier before <d>" if has_laugh else ""
                    add_finding(
                        findings,
                        "WARN",
                        "DIALOGUE_SPEECH_RATE",
                        uid,
                        f"Dense dialogue ({cjk} CJK chars in {dur}s = {rate:.2f} chars/s{laugh_note}) risks fluent pseudo-phonetic gibberish in same_pass audio; tighten to <= 6.2 chars/s, remove laugh modifiers before <d>, and audition full-film WAV.",
                    )

        # 6. Double-hinged gate closing + bolt hallucination risk
        if GATE_RE.search(sec) and GATE_CLOSE_RE.search(sec) and GATE_BOLT_RE.search(sec) and not GATE_SAFE_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "GATE_MECHANISM_HALLUCINATION",
                uid,
                "Gate closing prompt references a bolt/latch without 1D sliding track or clear open-gap constraint (risks V-angled leaves and floating/shrinking bolts); use a flat 1D ground-rail sliding gate with unobstructed open gap.",
            )

        # 7. Aerial/overhead pool + patio furniture bleed risk
        if AERIAL_VIEW_RE.search(sec) and POOL_RE.search(sec) and PATIO_FURNITURE_RE.search(sec) and not DRY_DECK_LOCK_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "AERIAL_WATER_FURNITURE_BLEED",
                uid,
                "Aerial/overhead pool shot with chairs/tables lacks an explicit dry-deck / not-in-water partition (risks placing furniture and people inside the pool water).",
            )
    return checked


def audit_vertical_plan(plan_path: Path, base_dir: Path | None, skip_media: bool, findings: list[dict]) -> int:
    cfg = json.loads(plan_path.read_text(encoding="utf-8"))
    root = base_dir.resolve() if base_dir else plan_path.resolve().parent
    fps = int(cfg.get("fps", 24))
    clips = cfg.get("clips", [])
    music_cfg = cfg.get("music", {})
    hook_card = cfg.get("hook_card")

    if not clips:
        add_finding(findings, "ERROR", "EMPTY_CLIPS", str(plan_path.name), "Plan contains no clips.")
        return 0

    act_spans: dict[str, list[float]] = {}
    all_cues: list[tuple[float, float, list[str], str]] = []
    cum_frames = 0
    prev_file: str | None = None
    prev_zoom = 1.0

    for idx, cl in enumerate(clips):
        cid = cl.get("id", f"S{idx + 1:02d}")
        t0, t1 = float(cl.get("in", 0.0)), float(cl.get("out", 0.0))
        if t0 < 0 or t0 >= t1:
            add_finding(findings, "ERROR", "CLIP_TIME_RANGE", cid, f"Invalid clip time range: in={t0}, out={t1}.")
            continue
        n_frames = max(1, int(round((t1 - t0) * fps)))
        dur = n_frames / float(fps)
        cursor = cum_frames / float(fps)
        next_cursor = (cum_frames + n_frames) / float(fps)

        rel_file = str(cl.get("file", ""))
        src = Path(rel_file)
        if not src.is_absolute():
            src = (root / src).resolve()
        if not skip_media:
            if not src.is_file():
                add_finding(findings, "ERROR", "CLIP_MISSING", cid, f"Clip file not found: {rel_file}")
            else:
                src_dur = probe_duration(src)
                if src_dur is not None and t1 > src_dur + 0.08:
                    add_finding(
                        findings,
                        "ERROR",
                        "CLIP_OVERRUN",
                        cid,
                        f"out={t1:.3f}s exceeds source duration {src_dur:.3f}s ({src.name}).",
                    )

        zoom = max(1.0, float(cl.get("zoom", 1.0)))
        cx0 = float(cl.get("cx0", 0.5))
        cx1 = float(cl.get("cx1", cx0))
        if 0.001 < abs(cx1 - cx0) < 0.05:
            add_finding(
                findings,
                "WARN",
                "MICRO_PAN_JITTER_RISK",
                cid,
                f"Micro-pan ({cx0:.3f}->{cx1:.3f}, delta={abs(cx1 - cx0):.3f}) risks yuv420p quantization jitter or residual drift; lock cx0==cx1 for single-subject shots or use >= 0.05 for motivated pans.",
            )
        if prev_file is not None and str(src) == prev_file:
            ratio = max(zoom, prev_zoom) / min(zoom, prev_zoom)
            if ratio < 1.10:
                add_finding(
                    findings,
                    "WARN",
                    "SAME_SOURCE_JUMP_CUT",
                    cid,
                    f"Adjacent clips share source {src.name} with zoom ratio {ratio:.2f} (< 1.10); insert a cutaway or punch in >= 1.12x.",
                )
        prev_file = str(src)
        prev_zoom = zoom

        act_key = str(cl.get("act", "1"))
        if act_key not in act_spans:
            act_spans[act_key] = [cursor, next_cursor]
        else:
            act_spans[act_key][1] = next_cursor

        for cue in cl.get("cues", []):
            lines = [str(ln) for ln in cue.get("lines", []) if str(ln).strip()]
            cs = round(cursor + float(cue.get("rel_start", 0.0)), 3)
            ce = round(min(next_cursor, cursor + float(cue.get("rel_end", 0.0))), 3)
            cdur = ce - cs
            if not lines:
                add_finding(findings, "WARN", "SUBTITLE_FORMAT", cid, f"Empty subtitle cue at {cs:.2f}s.")
                continue
            if len(lines) > 2:
                add_finding(findings, "WARN", "SUBTITLE_FORMAT", cid, f"Cue at {cs:.2f}s has {len(lines)} lines (> 2).")
            if cdur < 0.50:
                add_finding(findings, "WARN", "SUBTITLE_FORMAT", cid, f"Cue at {cs:.2f}s is too short ({cdur:.2f}s < 0.50s).")
            for ln in lines:
                cjk = count_cjk(ln)
                if cjk > 12:
                    add_finding(findings, "WARN", "SUBTITLE_FORMAT", cid, f"Line has {cjk} CJK chars (> 12): '{ln}'")
                if ORPHAN_LEAD_RE.search(ln.strip()):
                    add_finding(findings, "WARN", "SUBTITLE_FORMAT", cid, f"Line starts with orphan dash/punctuation: '{ln}'")
            all_cues.append((cs, ce, lines, cid))

        cum_frames += n_frames

    # Check music overrun
    for act_k, m_spec in sorted(music_cfg.items()):
        if act_k not in act_spans:
            continue
        m_path = Path(str(m_spec.get("file", "")))
        if not m_path.is_absolute():
            m_path = (root / m_path).resolve()
        if not skip_media:
            if not m_path.is_file():
                add_finding(findings, "ERROR", "MUSIC_MISSING", f"act:{act_k}", f"Music track not found: {m_spec.get('file')}")
            else:
                m_dur = probe_duration(m_path)
                m_start = float(m_spec.get("start", 0.0))
                act_span = act_spans[act_k][1] - act_spans[act_k][0]
                if m_dur is not None and m_start + act_span > m_dur + 0.05:
                    add_finding(
                        findings,
                        "ERROR",
                        "MUSIC_OVERRUN",
                        f"act:{act_k}",
                        f"Music {m_path.name} too short: start {m_start:.2f}s + span {act_span:.2f}s > {m_dur:.2f}s.",
                    )

    # Check hook_card overlap with first cue
    if hook_card and all_cues:
        hdur = float(hook_card.get("duration", 1.82))
        first_cs = all_cues[0][0]
        if hdur > first_cs:
            add_finding(
                findings,
                "WARN",
                "HOOK_CUE_OVERLAP",
                all_cues[0][3],
                f"hook_card duration ({hdur:.2f}s) overlaps first subtitle cue ({first_cs:.2f}s).",
            )

    # Check callback / deictic dependencies across cues in order
    prior_texts: list[str] = []
    for cs, _, lines, cid in all_cues:
        joined = "".join(lines).strip()
        prior_blob = "".join(prior_texts)
        for pat, req_keywords, msg in CALLBACK_PATTERNS:
            if pat.search(joined):
                if not prior_texts:
                    add_finding(findings, "WARN", "CALLBACK_DEPENDENCY", cid, f"[{cs:.2f}s] {msg} Text: '{joined}'")
                elif req_keywords and not any(kw in prior_blob for kw in req_keywords):
                    add_finding(findings, "WARN", "CALLBACK_DEPENDENCY", cid, f"[{cs:.2f}s] {msg} Text: '{joined}'")
        prior_texts.append(joined)

    return len(clips)


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint AI short-drama prompts and vertical edit plans for continuity & QC traps.")
    ap.add_argument("--prompts", type=Path, action="append", default=[], help="Prompt Markdown file(s) to audit.")
    ap.add_argument("--plan", type=Path, help="Vertical edit plan JSON file to audit.")
    ap.add_argument("--base-dir", type=Path, default=None, help="Base directory for relative paths inside --plan.")
    ap.add_argument("--skip-media", action="store_true", help="Skip filesystem/ffprobe checks for --plan (lint structure/text only).")
    ap.add_argument("--strict", action="store_true", help="Return non-zero exit code on WARN as well as ERROR.")
    ap.add_argument("--json", action="store_true", help="Output structured JSON report.")
    args = ap.parse_args()

    if not args.prompts and not args.plan:
        ap.error("Provide at least one of --prompts or --plan.")

    findings: list[dict] = []
    prompt_count = 0
    clip_count = 0
    for p in args.prompts:
        prompt_count += audit_prompts_file(p, findings)
    if args.plan:
        clip_count = audit_vertical_plan(args.plan, args.base_dir, args.skip_media, findings)

    errors = sum(1 for f in findings if f["severity"] == "ERROR")
    warns = sum(1 for f in findings if f["severity"] == "WARN")
    ok = errors == 0 and (warns == 0 if args.strict else True)

    if args.json:
        print(json.dumps({
            "ok": ok,
            "prompts_checked": prompt_count,
            "clips_checked": clip_count,
            "errors": errors,
            "warnings": warns,
            "findings": findings,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"AUDITED: prompts={prompt_count} clips={clip_count} | errors={errors} warnings={warns}")
        for f in findings:
            print(f"  [{f['severity']}] {f['code']} ({f['target']}): {f['message']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
