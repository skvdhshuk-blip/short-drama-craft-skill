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
from pathlib import Path

from edit_plan import FPS, MUSIC_TOLERANCE, PAN_THRESHOLD, SOURCE_TOLERANCE, Cut, EditPlan, PlanError, load_plan, spoken_text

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
DIALOGUE_RE = re.compile(r"<d>|\[Chinese\]|\[English\]|口型|(?<!无)(?<!没有)对白")
BYSTANDER_LOCK_RE = re.compile(
    r"\bsilent\b|lips?\s+(?:are\s+|stay[s]?\s+|remain[s]?\s+)?(?:firmly\s+|tightly\s+)?(?:closed|shut|sealed)|zero\s+dialogue|闭口|不开口|不说话|保持沉默|闭嘴",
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

DURATION_LINE_RE = re.compile(r"^(?:-[ \t]*)?(?:时长：|duration:)[ \t]*(\d+(?:\.\d+)?)[ \t]*s\b", re.I | re.M)
FRAME_MODE_RE = re.compile(r"^-[ \t]*(?:模式：|mode:)[ \t]*first_(?:last_)?frame\b", re.I | re.M)
DIALOGUE_TAG_RE = re.compile(r"<d>(.*?)</d>", re.S)
CHINESE_PROMPT_RE = re.compile(
    r"^(?:###[ \t]+可复制提示词|实际提交提示词（逐字）：)[ \t]*\n(?:[ \t]*\n)*>[ \t]*(.+)$", re.M
)
TRACK_RE = re.compile(r"-\s*独立音轨\s+L(\d+)\s*·\s*([^｜|]+?)\s*[｜|]\s*<d>(.+?)</d>")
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

NO_PEOPLE_RE = re.compile(r"\b(?:zero|no)\s+people\b|无人|空镜", re.I)
FROZEN_POSE_RE = re.compile(
    r"\bstanding\s+completely\s+(?:still|stationary)\b|\bstationary\s+\d+\s*mm\b|\bstays?\s+anchored\b|\bclosing\s+(?:gently\s+)?into\s+(?:a\s+quiet\s+\w+\s+)?stillness\b",
    re.I,
)
NEG_TEXT_STAMP_RE = re.compile(
    r'\bZERO\s+(?:printed\s+)?(?:text|letters|lettering|words)\b|\b(?:ZERO|NO)\s+["\'][A-Za-z0-9_-]{2,}["\']\s+label\b',
    re.I,
)
PREPAINTED_BEAM_RE = re.compile(
    r"\bfiring\s+(?:one\s+|a\s+)?blazing\b[^.\n]{0,60}\b(?:railgun|laser|beam|bolt)\b|\bblazing\s+[\w-]+\s+(?:beam|bolt)\s+slams\b",
    re.I,
)

PROMPT_REQUIRED_FIELDS = (
    "subject_definitions:",
    "summary:",
    "retention_analysis:",
    "detailed_description:",
    "overall_soundscape:",
    "non_diegetic_music:",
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


def probe_duration(path: Path, stream: str = "v:0") -> float | None:
    try:
        report = json.loads(sp.check_output(
            ["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries",
             "stream=index,duration:format=duration", "-of", "json", str(path)],
            text=True, stderr=sp.DEVNULL,
        ))
        if not report.get("streams"):
            return None
        return float(report["streams"][0].get("duration") or report.get("format", {}).get("duration"))
    except (OSError, sp.CalledProcessError, TypeError, ValueError):
        return None


def add_finding(findings: list[dict], severity: str, code: str, target: str, message: str) -> None:
    findings.append({"severity": severity, "code": code, "target": target, "message": message})


def normalize_prompt(sec: str, uid: str, findings: list[dict]) -> tuple[str, bool]:
    """Read a single Chinese submission in place, preserving independent track order."""
    match = CHINESE_PROMPT_RE.search(sec)
    if not match or match[1].lstrip().startswith(PROMPT_REQUIRED_FIELDS):
        return sec, False
    body = match[1]
    tagged = re.sub(r"“([^“”]*)”", r"<d>\1</d>", body)
    lines = [spoken_text(s) for s in DIALOGUE_TAG_RE.findall(tagged)]
    if ("<d>" in body or "</d>" in body or "“" in tagged or "”" in tagged or "" in lines
            or not count_cjk(DIALOGUE_TAG_RE.sub("", tagged))
            or (not lines and not re.search(r"无对白|没有对白|不说话|不开口|无人声", body))):
        add_finding(findings, "ERROR", "CHINESE_PROMPT_FORMAT", uid,
                    "写明画面和动作。同期台词用成对的“”标出，物件文字用「」。没有同期对白时写明无对白。")
    model_text = re.sub(r"^-[ \t]*独立音轨.*$", "", sec, flags=re.M)
    if match[0].startswith("实际提交") and any(
            line.lstrip().startswith(PROMPT_REQUIRED_FIELDS) for line in re.findall(r"^>(.*)$", sec, re.M)):
        # Older projects recorded a parallel tagged transcript. Never count it twice.
        if "".join(lines) != "".join(map(spoken_text, DIALOGUE_TAG_RE.findall(model_text))):
            add_finding(findings, "ERROR", "PROMPT_TRANSCRIPT_MISMATCH", uid,
                        "实际提交的台词与另记的 <d> 台词不同。按原声核对后只保留一份中文提示词。")
        return sec, False
    if len(re.findall(r"^>", sec, re.M)) != 1 or "<d>" in model_text:
        add_finding(findings, "ERROR", "CHINESE_PROMPT_FORMAT", uid,
                    "只用一行 > 写实际提交的中文提示词。独立音轨另列，勿重复录入台词或混用结构字段。")
    return sec[:match.start(1)] + tagged + sec[match.end(1):], True


def audit_prompts_file(path: Path, findings: list[dict], units: dict[str, list[str]], tracks: dict) -> int:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        add_finding(findings, "ERROR", "PROMPT_READ", path.name, f"Check file and UTF-8 encoding: {exc}")
        return 0
    checked = 0
    for sec in re.split(r"(?=^##[ \t])", text, flags=re.M):
        m = re.match(r"^##[ \t]+((?:SHOT|MOTION|GROUP)-[A-Za-z0-9_-]+)(?=\s|$)", sec)
        if not m:
            continue
        uid = m.group(1)
        checked += 1
        if uid in units:
            add_finding(findings, "ERROR", "DUPLICATE_PROMPT_ID", uid, "Give each prompt a unique unit ID.")
            continue

        is_still = uid.startswith("SHOT-")
        if not is_still:
            sec, native = normalize_prompt(sec, uid, findings)
        dur_m = DURATION_LINE_RE.search(sec)
        units[uid] = [] if is_still else [spoken_text(s) for s in DIALOGUE_TAG_RE.findall(sec)]
        # Keep existing prompt checks, excluding dialogue added in the separate mix.
        model_text = re.sub(r"^-[ \t]*独立音轨.*$", "", sec, flags=re.M)
        dialogues = list(DIALOGUE_TAG_RE.finditer(model_text))
        for line in re.findall(r"^-[ \t]*独立音轨.*$", sec, re.M):
            track = TRACK_RE.fullmatch(line.strip())
            if not track or not spoken_text(track[3]):
                add_finding(findings, "ERROR", "TRACK_FORMAT", uid,
                            "Use - 独立音轨 L01 · 说话人 ｜ <d>[Chinese] 台词</d> outside the model prompt.")
                continue
            tracks.setdefault(uid, []).append({"id": int(track[1]), "speaker": track[2].strip(),
                                                "text": spoken_text(track[3])})
        if is_still:
            if not re.search(r"^>[ \t]*\S", sec, re.M):
                add_finding(findings, "ERROR", "PROMPT_CONTRACT_MISSING", uid, "Add a non-empty > first-frame prompt.")
        else:
            frame_mode = FRAME_MODE_RE.search(sec)
            fields = () if native else PROMPT_REQUIRED_FIELDS
            if frame_mode:
                fields = fields[-3:]
                audio = re.findall(r"^-[ \t]*(?:参考音频：|reference_audio:)(.*)$", sec, re.M)
                if any(a.strip().casefold() not in ("", "无", "n/a", "none") for a in audio):
                    add_finding(findings, "ERROR", "PROMPT_MODE_CONFLICT", uid,
                                "Remove reference audio in first-frame mode or use the six-field full-reference template.")
            missing = []
            for field in fields:
                values = re.findall(rf"^>[ \t]*{field}(.*)$", sec, re.M)
                if len(values) != 1 or not values[0].strip():
                    missing.append(field)
            if not dur_m or float(dur_m.group(1)) <= 0:
                missing.append("时长 (> 0s)")
            if not re.search(r"^-[ \t]*输入参考图：[ \t]*\S", sec, re.M):
                missing.append("输入参考图")
            if missing:
                add_finding(findings, "ERROR", "PROMPT_CONTRACT_MISSING", uid,
                            "Provide one non-empty value per field: " + ", ".join(missing))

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
        if MULTI_SUBJ_RE.search(sec) and DIALOGUE_RE.search(model_text) and not BYSTANDER_LOCK_RE.search(sec):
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
        if dur_m and dialogues:
            dur = float(dur_m.group(1))
            cjk = sum(count_cjk(d.group(1)) for d in dialogues)
            rate = cjk / dur if dur else 0.0
            has_laugh = bool(LAUGH_MOD_RE.search(model_text[:dialogues[0].start()]))
            if rate > 7.25 or (rate > 6.5 and has_laugh):
                add_finding(
                    findings, "WARN", "DIALOGUE_SPEECH_RATE", uid,
                    f"{cjk} CJK chars in {dur:g}s ({rate:.2f}/s). Split the line or extend the shot "
                    "to reach <= 6.2 chars/s and remove prespeech laugh instructions.",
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

        # 8. Freeze words causing breathless wax-statue / Ken-Burns performances
        if uid.startswith(("MOTION-", "GROUP-")) and not NO_PEOPLE_RE.search(sec) and FROZEN_POSE_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "FROZEN_POSE_PROMPT_RISK",
                uid,
                "Prompt uses freeze wording (e.g. 'Stationary 50mm', 'standing completely still', 'stays anchored', 'closing into stillness'); replace with handheld breathing sway, blinking, and active posture/limb motion.",
            )

        # 9. Negative printed-text phrasing causing image models to stamp "ZERO"
        if uid.startswith("SHOT-") and NEG_TEXT_STAMP_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "NEGATIVE_TEXT_STAMP_RISK",
                uid,
                "Negative phrasing like 'ZERO printed text' or 'ZERO \"LABEL\"' can make image models stamp 'ZERO' onto props; describe plain smooth blank unlabelled surfaces positively instead.",
            )

        # 10. Pre-painted laser/railgun beam in t=0 keyframe triggering I2V rapid-fire loops
        if uid.startswith("SHOT-") and PREPAINTED_BEAM_RE.search(sec):
            add_finding(
                findings,
                "WARN",
                "PREPAINTED_BEAM_RAPIDFIRE_RISK",
                uid,
                "Keyframes depicting an active mid-shot beam/bolt at t=0 cause I2V models to loop 5-10 rapid-fire bursts; keep single-shot weapon keyframes un-fired and trigger the shot once in the video prompt.",
            )
    if not checked:
        add_finding(findings, "ERROR", "EMPTY_PROMPTS", path.name,
                    "Add a Markdown unit headed ## SHOT-..., ## MOTION-... or ## GROUP-....")
    return checked


def audit_reaction(cut: Cut, plan: EditPlan, root: Path, skip_media: bool, findings: list[dict]) -> None:
    """A picture-only insert borrows unused source frames without extending the cut."""
    cid, insert = cut.clip["id"], cut.clip["reaction"]
    if (not isinstance(insert, dict)
            or any(type(insert.get(k)) is not int or insert[k] < 0
                   for k in ("shot", "first_frame", "at_frame", "frames"))
            or not isinstance(insert.get("half_speed", False), bool)
            or not insert["frames"] or insert["at_frame"] + insert["frames"] > cut.frames):
        add_finding(findings, "ERROR", "REACTION_RANGE", cid,
                    f"Use nonnegative frame indices and fit the entire reaction inside {cut.frames} frames.")
        return
    donors = [c for c in plan.cuts if c.clip.get("shot") == insert["shot"]]
    if len(donors) != 1:
        add_finding(findings, "ERROR", "REACTION_SOURCE", cid, "Reference a unique source shot number.")
        return
    donor = donors[0]
    first, length = insert["first_frame"], insert["frames"]
    end = first + ((length + 1) // 2 if insert.get("half_speed") else length)
    used = round(donor.clip["in"] * FPS)
    if first < used + donor.frames and end > used:
        add_finding(findings, "WARN", "REACTION_REPLAY", cid,
                    f"Source [{first},{end}) repeats frames from {donor.clip['id']}. Use unused frames or verify the replay.")
    if not skip_media:
        source = donor.clip.get("source", donor.clip["file"])
        duration = probe_duration(root / source) if isinstance(source, str) else None
        if duration is None or end > round(duration * FPS):
            add_finding(findings, "ERROR", "REACTION_OVERRUN", cid,
                        f"Check {donor.clip['id']} source and shorten the insert. It needs frames [{first},{end}).")


def audit_vertical_plan(plan_path: Path, base_dir: Path | None, skip_media: bool,
                        findings: list[dict], units: dict[str, list[str]]) -> tuple[int, int, list[str]]:
    try:
        plan = load_plan(plan_path)
    except PlanError as exc:
        add_finding(findings, "ERROR", exc.code, exc.target, exc.message)
        return 0, 0, []
    captions_checked = 0
    unmatched_captions = []
    root = base_dir.resolve() if base_dir else plan_path.resolve().parent
    act_spans = plan.act_spans
    hook_card = plan.hook_card
    all_cues: list[tuple[float, float, list[str], str]] = []
    prev_file: str | None = None
    prev_zoom = 1.0

    for cut in plan.cuts:
        cl = cut.clip
        cid, rel_file, t1 = cl["id"], cl["file"], cl["out"]
        src = (root / rel_file).resolve()
        if "reaction" in cl:
            audit_reaction(cut, plan, root, skip_media, findings)
        # One source can supply several trimmed cuts. Compare only the surviving words.
        captions = spoken_text("".join("".join(lines) for _, _, lines in cut.cues))
        if count_cjk(captions):
            unit = Path(rel_file).stem
            dialogue = "".join(units.get(unit, []))
            if not count_cjk(dialogue):
                unmatched_captions.append(cid)
            else:
                captions_checked += 1
                if captions not in dialogue:
                    add_finding(findings, "WARN", "DIALOGUE_TEXT_MISMATCH", cid,
                                f"Check subtitles against {unit} dialogue and the source audio. "
                                "Fix the earliest changed line or confirm an intentional adaptation.")
        if not skip_media:
            if not src.is_file():
                add_finding(findings, "ERROR", "CLIP_MISSING", cid, f"Clip file not found: {rel_file}")
            else:
                src_dur = probe_duration(src)
                if src_dur is None:
                    add_finding(findings, "ERROR", "CLIP_PROBE", cid, f"Check ffprobe and the video stream of {src.name}.")
                elif cl["in"] >= src_dur or t1 > src_dur + SOURCE_TOLERANCE:
                    add_finding(
                        findings,
                        "ERROR",
                        "CLIP_OVERRUN",
                        cid,
                        f"Keep in/out within {src.name} ({src_dur:.3f}s), got {cl['in']:.3f}..{t1:.3f}s.",
                    )

        zoom, cx0, cx1 = cl["zoom"], cl["cx0"], cl["cx1"]
        if not cut.pans and abs(cx1 - cx0) > 0.001:
            add_finding(
                findings,
                "WARN",
                "MICRO_PAN_JITTER_RISK",
                cid,
                f"Micro-pan ({cx0:.3f}->{cx1:.3f}, delta={abs(cx1 - cx0):.3f}) risks yuv420p quantization jitter or residual drift; lock cx0==cx1 for single-subject shots or use >= {PAN_THRESHOLD} for motivated pans.",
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

        for cs, ce, lines in cut.cues:
            cdur = ce - cs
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

    # Check music overrun
    for act_k, m_spec in sorted(plan.music.items()):
        if act_k not in act_spans:
            continue
        m_path = Path(str(m_spec.get("file", "")))
        if not m_path.is_absolute():
            m_path = (root / m_path).resolve()
        if not skip_media:
            if not m_path.is_file():
                add_finding(findings, "ERROR", "MUSIC_MISSING", f"act:{act_k}", f"Music track not found: {m_spec.get('file')}")
            else:
                m_dur = probe_duration(m_path, "a:0")
                m_start = float(m_spec.get("start", 0.0))
                act_span = act_spans[act_k][1] - act_spans[act_k][0]
                if m_dur is None:
                    add_finding(findings, "ERROR", "MUSIC_PROBE", f"act:{act_k}", f"Check ffprobe and the audio stream of {m_path.name}.")
                elif m_start + act_span > m_dur + MUSIC_TOLERANCE:
                    add_finding(
                        findings,
                        "ERROR",
                        "MUSIC_OVERRUN",
                        f"act:{act_k}",
                        f"Music {m_path.name} too short: start {m_start:.2f}s + span {act_span:.2f}s > {m_dur:.2f}s.",
                    )

    # Check hook_card overlap with first cue
    if hook_card and all_cues:
        hdur = hook_card["duration"]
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

    return len(plan.cuts), captions_checked, unmatched_captions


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
    units: dict[str, list[str]] = {}
    tracks: dict[str, list[dict]] = {}
    prompt_count = 0
    clip_count = captions_checked = 0
    unmatched_captions = []
    for p in args.prompts:
        prompt_count += audit_prompts_file(p, findings, units, tracks)
    if args.plan:
        clip_count, captions_checked, unmatched_captions = audit_vertical_plan(
            args.plan, args.base_dir, args.skip_media, findings, units
        )

    errors = sum(1 for f in findings if f["severity"] == "ERROR")
    warns = sum(1 for f in findings if f["severity"] == "WARN")
    ok = errors == 0 and (warns == 0 if args.strict else True)

    if args.json:
        print(json.dumps({
            "ok": ok,
            "prompts_checked": prompt_count,
            "dialogue": {uid: text for uid, text in units.items() if text},
            "tracks": tracks,
            "clips_checked": clip_count,
            "caption_cuts_checked": captions_checked,
            "unmatched_captions": unmatched_captions,
            "errors": errors,
            "warnings": warns,
            "findings": findings,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"AUDITED: prompts={prompt_count} clips={clip_count} | errors={errors} warnings={warns}")
        if unmatched_captions:
            print(f"  [SKIP] No matching Chinese <d> for captions: {', '.join(unmatched_captions)}")
        for f in findings:
            print(f"  [{f['severity']}] {f['code']} ({f['target']}): {f['message']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
