#!/usr/bin/env python3
"""In-memory duration estimator and AI-shootability linter for `剧本.md`.

Pure Python 3.10+ stdlib. Read-only on the script file; writes zero temp index files.
Bridges screenwriting directly into `same_pass` AI video generation limits (e.g., flagging
single dialogue turns > 44 voiced CJK chars that risk > 6.2 chars/s audio collapse).

Examples:
  python3 estimate_script.py 剧集/EP001/剧本.md
  python3 estimate_script.py 剧集/EP001/剧本.md --target-seconds 150 --strict
  python3 estimate_script.py 剧集/EP001/剧本.md --extra-speaker "Dr. Lin" --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
EP_HEAD_RE = re.compile(r"^#\s+(EP\d+)\s*(.*)$")
SCENE_HEAD_RE = re.compile(r"^##\s+(EP\d+-SC\d{3,})\s+(内|外|内外)\s*·\s*([^·]+?)\s*·\s*(.+?)\s*$")
CAST_LINE_RE = re.compile(r"^(?:人物|角色|出场人物)\s*[：:]\s*(.+)$")
AMMO_DISPLAY_RE = re.compile(r"^([^：:]*?)剩余(?:电容|子弹|弹药)\s*[：:]\s*(-?\d+)\s*/\s*(\d+)")
AMMO_LINE_RE = re.compile(r"(?:还有|还剩下?|只剩下?|只有)\s*(\d+|[零一二两三四五六七八九十])\s*发(?=$|[，。！？、…\s,.!?])")
TAG_RE = re.compile(r"^\[(VO|OS|SFX|画面文字|连续性|转场)\]\s*(.*)$")
STAGE_NOTE_RE = re.compile(r"^\[[^\]\n]{1,40}\]$")
SPEAKER_LINE_RE = re.compile(r"^([^：\n:（()）]{1,40}?)(?:[（(]([^）)\n]*)[）)])?\s*([：:])\s*(.+)$")
CAST_SPLIT_RE = re.compile(r"[、，,；;｜|/]+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
PUNCT_DROP_RE = re.compile(r"[\s，。！？；：、“”‘’（）()\[\]【】《》—…·,.;:!?\"'`~<>-]")
SENT_SPLIT_RE = re.compile(r"[。！？!?]+")

BAD_SPEAKER_LABEL_RE = re.compile(
    r"^(?:画面|镜头|注意|备注|字幕|时间|说明|提示|场景|道具|音效|配乐|背景|第一|第二|第三|第四|手机屏幕|屏幕|名条|字卡)"
)
CAMERA_JARGON_RE = re.compile(
    r"<Subject\s*\d*>|\breference_image\b|\bfirst_frame\b|\b\d{2,3}mm\b|\bclose[- ]?up\b|\bmedium\s+shot\b|特写镜头|中景镜头|全景镜头|推镜头|拉镜头|摇镜头|移镜头",
    re.I,
)
UNSHOOTABLE_PSYCH_RE = re.compile(
    r"心里暗暗|心中暗暗|内心深处明白|意识到事情|脑海中浮现|心下暗自|心里默默发誓|暗自盘算着"
)
RIGID_FRACTURE_RE = re.compile(
    r"(?:对半(?:弄断|掰开|折断)|掰断|折断).{0,10}(?:毛笔|笔杆|箭杆|筷子|长剑|横刀|木棍)|(?:毛笔|笔杆|箭杆|筷子|长剑|横刀|木棍).{0,10}(?:对半(?:弄断|掰开|折断)|掰断|折断)"
)


def strip_parens(text: str) -> str:
    return re.sub(r"[（(][^）)]*[）)]", "", text)


def count_voiced_units(text: str) -> tuple[int, int, int]:
    """Return (dialogue_chars_incl_punct, voiced_cjk_chars, latin_words)."""
    clean = strip_parens(text).strip()
    incl_punct = len(re.sub(r"\s+", "", clean))
    cjk = len(CJK_RE.findall(PUNCT_DROP_RE.sub("", clean)))
    words = len(LATIN_WORD_RE.findall(clean))
    return incl_punct, cjk, words


def add_finding(findings: list[dict], severity: str, code: str, line_no: int, message: str) -> None:
    findings.append({"severity": severity, "code": code, "line": line_no, "message": message})


def estimate_action_sec(text: str, base_sec: float) -> float:
    sents = [s for s in SENT_SPLIT_RE.split(text) if s.strip()]
    n = max(1, len(sents))
    return base_sec * (1.0 + 0.35 * max(0, min(3, n - 1)))


def parse_script(
    path: Path,
    cps: float,
    wps: float,
    sec_per_action: float,
    max_turn_chars: int,
    max_vo_share: float,
    extra_speakers: list[str],
) -> dict:
    raw_text = path.read_text(encoding="utf-8")
    # Preserve line numbering when stripping HTML comments
    text = COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), raw_text)
    lines = text.splitlines()

    declared_speakers: set[str] = {s.strip() for s in extra_speakers if s.strip()}
    has_cast_decl = False
    for line in lines:
        m = CAST_LINE_RE.match(line.strip())
        if m:
            has_cast_decl = True
            for tok in CAST_SPLIT_RE.split(m.group(1)):
                name = strip_parens(tok).strip()
                if name:
                    declared_speakers.add(name)

    # First pass for recurring speaker auto-discovery when no 人物： header is present
    auto_counts: Counter[str] = Counter()
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("[") or CAST_LINE_RE.match(s):
            continue
        m = SPEAKER_LINE_RE.match(s)
        if m and m.group(3) == "：":
            cand = m.group(1).strip()
            if not BAD_SPEAKER_LABEL_RE.match(cand) and not re.search(r"[，。、；！？]", cand):
                auto_counts[cand] += 1
    auto_speakers = {k for k, v in auto_counts.items() if v >= 1} if not has_cast_decl else set()

    episode_id = ""
    episode_title = ""
    scenes: list[dict] = []
    seen_scene_ids: set[str] = set()
    ammo: dict[str, int] = {}
    current_scene: dict | None = None
    findings: list[dict] = []
    tag_counts: Counter[str] = Counter()
    speaker_stats: dict[str, dict[str, int]] = {}
    dialogue: list[str] = []
    dialogue_sources: list[dict] = []

    total_dialogue_chars_incl = 0
    total_vo_chars_incl = 0
    total_voiced_cjk = 0
    total_voiced_words = 0
    total_speech_sec = 0.0
    total_action_sec = 0.0
    action_paragraphs = 0
    action_buf: list[tuple[int, str]] = []

    def ensure_scene(line_no: int) -> dict:
        nonlocal current_scene
        if current_scene is None:
            current_scene = {
                "id": "PREAMBLE",
                "space": "",
                "location": "",
                "time": "",
                "speech_sec": 0.0,
                "action_sec": 0.0,
                "dialogue_turns": 0,
                "action_paras": 0,
            }
            scenes.append(current_scene)
            add_finding(findings, "WARN", "CONTENT_BEFORE_SCENE", line_no, "Dialogue or action appears before the first scene heading.")
        return current_scene

    def flush_action() -> None:
        nonlocal total_action_sec, action_paragraphs
        if not action_buf:
            return
        start_ln = action_buf[0][0]
        joined = " ".join(t for _, t in action_buf).strip()
        action_buf.clear()
        if not joined:
            return
        sc = ensure_scene(start_ln)
        sec = estimate_action_sec(joined, sec_per_action)
        sc["action_sec"] += sec
        sc["action_paras"] += 1
        total_action_sec += sec
        action_paragraphs += 1
        if CAMERA_JARGON_RE.search(joined):
            add_finding(findings, "WARN", "CAMERA_JARGON_IN_SCRIPT", start_ln, f"Camera/prompt jargon leaked into script action: '{joined[:48]}…'")
        if UNSHOOTABLE_PSYCH_RE.search(joined):
            add_finding(findings, "WARN", "UNSHOOTABLE_PSYCHOLOGY", start_ln, f"Unshootable mental exposition (externalize as action or [VO]): '{joined[:48]}…'")
        if RIGID_FRACTURE_RE.search(joined):
            add_finding(findings, "WARN", "RIGID_FRACTURE_IN_SCRIPT", start_ln, f"Mid-shot rigid thin-prop snapping risks topology hallucination; drop intact or hard-cut to broken end-state: '{joined[:48]}…'")

    def record_speech(line_no: int, kind: str, speaker: str, utterance: str) -> None:
        nonlocal total_dialogue_chars_incl, total_vo_chars_incl, total_voiced_cjk, total_voiced_words, total_speech_sec
        sc = ensure_scene(line_no)
        dialogue.append(strip_parens(utterance))
        dialogue_sources.append({"line": line_no, "speaker": speaker, "kind": kind})
        # Only suggest a comparison when the scene has one identified counter.
        claim = AMMO_LINE_RE.search(dialogue[-1])
        if claim and len(ammo) == 1:
            token = claim.group(1).replace("两", "二")
            count = int(token) if token.isdecimal() else "零一二三四五六七八九十".index(token)
            remaining = next(iter(ammo.values()))
            if count != remaining:
                add_finding(findings, "WARN", "REMAINING_COUNT_MISMATCH", line_no,
                            f"Dialogue says {count} rounds, latest [画面文字] shows {remaining}. "
                            "Check which weapon is meant and update the display or the spoken count.")
        incl_punct, cjk, words = count_voiced_units(utterance)
        sec = (cjk / cps) + (words / wps)
        total_dialogue_chars_incl += incl_punct
        if kind == "VO":
            total_vo_chars_incl += incl_punct
        total_voiced_cjk += cjk
        total_voiced_words += words
        total_speech_sec += sec
        sc["speech_sec"] += sec
        sc["dialogue_turns"] += 1
        sp_entry = speaker_stats.setdefault(speaker, {"turns": 0, "cjk_chars": 0, "latin_words": 0})
        sp_entry["turns"] += 1
        sp_entry["cjk_chars"] += cjk
        sp_entry["latin_words"] += words
        if cjk > max_turn_chars:
            est_turn_sec = cjk / cps
            add_finding(
                findings,
                "WARN",
                "LONG_TURN_SPEECH_RISK",
                line_no,
                f"{speaker} turn has {cjk} voiced CJK chars (~{est_turn_sec:.1f}s @ {cps:.1f} cps, > {max_turn_chars}); risks exceeding 7s same_pass <=6.2 chars/s cap. Insert a 1-beat action break at the tactical turn.",
            )
        elif words > 26:
            add_finding(
                findings,
                "WARN",
                "LONG_TURN_SPEECH_RISK",
                line_no,
                f"{speaker} turn has {words} Latin words (> 26); split with a visible action beat to stay inside a single generation clip.",
            )

    for idx, raw_line in enumerate(lines, 1):
        s = raw_line.strip()
        if not s:
            flush_action()
            continue

        if s.startswith("# "):
            flush_action()
            em = EP_HEAD_RE.match(s)
            if em:
                episode_id, episode_title = em.group(1), em.group(2).strip()
            continue

        if s.startswith("## "):
            flush_action()
            ammo.clear()
            sm = SCENE_HEAD_RE.match(s)
            if not sm:
                add_finding(findings, "WARN", "SCENE_HEADING_FORMAT", idx, f"Scene heading does not match '## EPxxx-SCxxx 内|外|内外 · 地点 · 时间': '{s}'")
                current_scene = {
                    "id": s[3:].strip()[:24],
                    "space": "",
                    "location": s[3:].strip(),
                    "time": "",
                    "speech_sec": 0.0,
                    "action_sec": 0.0,
                    "dialogue_turns": 0,
                    "action_paras": 0,
                }
                scenes.append(current_scene)
            else:
                sc_id = sm.group(1)
                if episode_id and not sc_id.startswith(episode_id + "-"):
                    add_finding(findings, "ERROR", "SCENE_EPISODE_MISMATCH", idx,
                                f"Use the episode prefix {episode_id} for scene {sc_id}.")
                if sc_id in seen_scene_ids:
                    add_finding(findings, "ERROR", "DUPLICATE_SCENE_ID", idx, f"Duplicate scene ID: {sc_id}")
                seen_scene_ids.add(sc_id)
                current_scene = {
                    "id": sc_id,
                    "space": sm.group(2),
                    "location": sm.group(3).strip(),
                    "time": sm.group(4).strip(),
                    "speech_sec": 0.0,
                    "action_sec": 0.0,
                    "dialogue_turns": 0,
                    "action_paras": 0,
                }
                scenes.append(current_scene)
            continue

        if CAST_LINE_RE.match(s):
            flush_action()
            continue

        tm = TAG_RE.match(s)
        if tm:
            flush_action()
            tag, body = tm.group(1), tm.group(2).strip()
            tag_counts[tag] += 1
            if tag in ("VO", "OS"):
                sm_in = SPEAKER_LINE_RE.match(body)
                if sm_in and not BAD_SPEAKER_LABEL_RE.match(sm_in.group(1).strip()):
                    record_speech(idx, tag, sm_in.group(1).strip(), sm_in.group(4).strip())
                else:
                    record_speech(idx, tag, f"[{tag}]", body)
            elif tag == "画面文字" and (display := AMMO_DISPLAY_RE.match(body)):
                name, left, capacity = display.groups()
                if not 0 <= int(left) <= int(capacity) or int(capacity) == 0:
                    add_finding(findings, "ERROR", "COUNTER_RANGE", idx,
                                "Use 0 <= remaining <= capacity and a positive capacity.")
                if not name and len(ammo) == 1:
                    name = next(iter(ammo))
                ammo[name] = int(left)
            elif tag == "SFX":
                total_action_sec += 0.6
                if current_scene is not None:
                    current_scene["action_sec"] += 0.6
            continue

        if STAGE_NOTE_RE.match(s):
            flush_action()
            tag_counts["NOTE"] += 1
            continue

        dm = SPEAKER_LINE_RE.match(s)
        if dm:
            cand = dm.group(1).strip()
            colon = dm.group(3)
            utterance = dm.group(4).strip()
            if BAD_SPEAKER_LABEL_RE.match(cand):
                add_finding(findings, "WARN", "AMBIGUOUS_ACTION_COLON", idx, f"Action line starts with '{cand}{colon}' (looks like dialogue); replace leading colon with dash/comma.")
                action_buf.append((idx, s))
                continue
            known = cand in declared_speakers or cand in auto_speakers
            looks_like_name = (not re.search(r"[，。、；！？]", cand)) and len(cand) <= 18
            if colon == "：" and (known or (not has_cast_decl and looks_like_name)):
                flush_action()
                record_speech(idx, "DLG", cand, utterance)
                continue
            if colon == ":" and known:
                flush_action()
                record_speech(idx, "DLG", cand, utterance)
                continue
            if colon == "：" and has_cast_decl and looks_like_name:
                add_finding(findings, "WARN", "UNDECLARED_SPEAKER", idx, f"Speaker '{cand}' not listed in 人物： header; add to 人物： or pass --extra-speaker if intentional.")
                flush_action()
                record_speech(idx, "DLG", cand, utterance)
                continue

        action_buf.append((idx, s))

    flush_action()

    if not action_paragraphs and not speaker_stats and not tag_counts["SFX"]:
        add_finding(findings, "ERROR", "EMPTY_SCRIPT", 0,
                    "Add a scene with a playable action, dialogue or sound cue.")
    if not episode_id:
        add_finding(findings, "WARN", "EPISODE_HEADING_FORMAT", 1, "Start the shooting script with # EP001 集名.")

    vo_share = (total_vo_chars_incl / total_dialogue_chars_incl) if total_dialogue_chars_incl > 0 else 0.0
    if total_dialogue_chars_incl > 0 and vo_share > max_vo_share:
        add_finding(
            findings,
            "WARN",
            "VO_SHARE_HIGH",
            0,
            f"[VO] share is {vo_share * 100:.1f}% (> {max_vo_share * 100:.1f}%); convert exposition into playable action or conflict dialogue.",
        )

    total_sec = total_speech_sec + total_action_sec
    speech_share = (total_speech_sec / total_sec) if total_sec > 0 else 0.0
    return {
        "file": str(path),
        "episode_id": episode_id,
        "episode_title": episode_title,
        "has_cast_declaration": has_cast_decl,
        "declared_speakers": sorted(declared_speakers),
        "auto_discovered_speakers": sorted(auto_speakers),
        "scenes": [
            {
                **sc,
                "speech_sec": round(sc["speech_sec"], 2),
                "action_sec": round(sc["action_sec"], 2),
                "total_sec": round(sc["speech_sec"] + sc["action_sec"], 2),
            }
            for sc in scenes
        ],
        "totals": {
            "scene_count": len(scenes),
            "action_paragraphs": action_paragraphs,
            "dialogue_turns": sum(v["turns"] for v in speaker_stats.values()),
            "dialogue_chars_incl_punct": total_dialogue_chars_incl,
            "vo_chars_incl_punct": total_vo_chars_incl,
            "vo_share": round(vo_share, 4),
            "voiced_cjk_chars": total_voiced_cjk,
            "voiced_latin_words": total_voiced_words,
            "speech_sec": round(total_speech_sec, 2),
            "action_sec": round(total_action_sec, 2),
            "estimated_total_sec": round(total_sec, 2),
            "speech_share": round(speech_share, 4),
        },
        "tags": dict(tag_counts),
        "speakers": speaker_stats,
        "dialogue": dialogue,
        "dialogue_sources": dialogue_sources,
        "findings": findings,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Estimate short-drama script duration and lint AI shootability.")
    ap.add_argument("script", type=Path, help="Path to 剧本.md.")
    ap.add_argument("--target-seconds", type=float, default=None, help="Optional target runtime in seconds.")
    ap.add_argument("--cps", type=float, default=4.2, help="Spoken CJK chars/sec for runtime estimation (default: 4.2).")
    ap.add_argument("--wps", type=float, default=2.8, help="Spoken Latin words/sec for runtime estimation (default: 2.8).")
    ap.add_argument("--sec-per-action", type=float, default=2.4, help="Base seconds per 1-sentence action paragraph (default: 2.4).")
    ap.add_argument("--max-turn-chars", type=int, default=44, help="Warn if a single dialogue turn exceeds this many voiced CJK chars (default: 44).")
    ap.add_argument("--max-vo-share", type=float, default=0.25, help="Warn if [VO] share exceeds this ratio (default: 0.25).")
    ap.add_argument("--extra-speaker", action="append", default=[], help="Additional valid speaker name (repeatable).")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on WARN as well as ERROR.")
    ap.add_argument("--json", action="store_true", help="Output structured JSON report.")
    args = ap.parse_args()

    if not args.script.is_file():
        ap.error(f"Script file not found: {args.script}")

    report = parse_script(
        args.script,
        cps=args.cps,
        wps=args.wps,
        sec_per_action=args.sec_per_action,
        max_turn_chars=args.max_turn_chars,
        max_vo_share=args.max_vo_share,
        extra_speakers=args.extra_speaker,
    )
    if args.target_seconds is not None:
        report["totals"]["target_seconds"] = args.target_seconds
        report["totals"]["delta_seconds"] = round(report["totals"]["estimated_total_sec"] - args.target_seconds, 2)

    errors = sum(1 for f in report["findings"] if f["severity"] == "ERROR")
    warns = sum(1 for f in report["findings"] if f["severity"] == "WARN")
    ok = errors == 0 and (warns == 0 if args.strict else True)
    report["ok"] = ok

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        t = report["totals"]
        head = f"{report['episode_id']} {report['episode_title']}".strip() or args.script.name
        print(f"SCRIPT ESTIMATE: {head}")
        delta = ""
        if args.target_seconds is not None:
            delta = f" (target={args.target_seconds:.0f}s, delta={t['delta_seconds']:+.1f}s)"
        print(
            f"  Est. runtime : {t['estimated_total_sec']:.1f}s{delta}  "
            f"[speech={t['speech_sec']:.1f}s ({t['speech_share']*100:.0f}%), action={t['action_sec']:.1f}s]"
        )
        print(
            f"  Volume       : scenes={t['scene_count']}, turns={t['dialogue_turns']}, "
            f"voiced_cjk={t['voiced_cjk_chars']}, latin_words={t['voiced_latin_words']}, "
            f"action_paras={t['action_paragraphs']}, VO_share={t['vo_share']*100:.1f}%"
        )
        if report["tags"]:
            print("  Tags         : " + ", ".join(f"[{k}]={v}" for k, v in sorted(report["tags"].items())))
        if not report["has_cast_declaration"] and report["auto_discovered_speakers"]:
            print("  Auto-cast    : " + "、".join(report["auto_discovered_speakers"]))
        print("  Scenes:")
        for sc in report["scenes"]:
            loc = f"{sc['space']} · {sc['location']}" if sc["space"] else sc["location"]
            print(
                f"    - {sc['id']:13s} {sc['total_sec']:5.1f}s "
                f"(speech={sc['speech_sec']:4.1f}s/{sc['dialogue_turns']}t, action={sc['action_sec']:4.1f}s/{sc['action_paras']}p) | {loc}"
            )
        if report["speakers"]:
            print("  Speakers:")
            for name, st in sorted(report["speakers"].items(), key=lambda kv: -kv[1]["cjk_chars"]):
                print(f"    - {name}: {st['turns']} turns, {st['cjk_chars']} CJK chars" + (f", {st['latin_words']} words" if st["latin_words"] else ""))
        print(f"  Lints        : errors={errors} warnings={warns}")
        for f in report["findings"]:
            ln = f"L{f['line']}" if f["line"] else "ALL"
            print(f"    [{f['severity']:4s}] {f['code']} ({ln}): {f['message']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
