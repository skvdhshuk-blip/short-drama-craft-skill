#!/usr/bin/env python3
"""Run the checks for the available episode artifacts, without changing the project."""

from __future__ import annotations

import argparse
import json
import re
import subprocess as sp
import sys
from itertools import zip_longest
from pathlib import Path

from audit_drama_plan import count_cjk
from edit_plan import EditPlan, fmt_srt, load_plan, spoken_text

SCRIPTS = Path(__file__).resolve().parent
ESTIMATOR = SCRIPTS.parents[1] / "short-drama-script" / "scripts" / "estimate_script.py"


def full_dialogue(script: list[str], sources: list[dict], units: dict, tracks: dict, plan: EditPlan) -> dict:
    """Compare the complete spoken sequence, independent of shot and subtitle boundaries."""
    findings = []

    def error(code: str, target: str, message: str) -> None:
        findings.append({"severity": "ERROR", "code": code, "target": target, "message": message})

    turns = [spoken_text(line) for line in script]
    expected = [(n, ch) for n, text in enumerate(turns, 1) for ch in text]

    def compare(stage: str, parts: list[tuple[str, str]]) -> None:
        actual = ((target, ch) for target, text in parts for ch in text)
        for (n, want), (target, got) in zip_longest(expected, actual, fillvalue=(None, None)):
            if want == got:
                continue
            if n is None:
                error(stage, target, "Extra dialogue after the last script turn. Check for a repeated line.")
            else:
                error(stage, target or "end", f"Check L{n:02} (剧本.md:{sources[n-1]['line']}) '{turns[n-1][:24]}'. "
                      "Restore missing words or fix the order.")
            break

    compare("PROMPT_SEQUENCE", [(uid, "".join(lines)) for uid, lines in units.items()])
    compare("CAPTION_SEQUENCE", [(c.clip["id"], spoken_text("".join("".join(lines) for _, _, lines in c.cues)))
                                 for c in plan.cuts])
    scheduled = {}
    for cut in plan.cuts:
        radio = cut.clip.get("radio", [])
        if not isinstance(radio, list):
            error("TRACK_CUE", cut.clip["id"], "Use a radio array of [line number, relative seconds].")
            continue
        previous = -1
        for pair in radio:
            if (not isinstance(pair, list) or len(pair) != 2 or type(pair[0]) is not int
                    or type(pair[1]) not in (int, float) or not 0 <= pair[1] < cut.duration or pair[1] < previous):
                error("TRACK_CUE", cut.clip["id"], "Place [line number, relative seconds] in time order inside the trimmed cut.")
                continue
            previous = pair[1]
            scheduled.setdefault(Path(cut.clip["file"]).stem, []).append(pair[0])

    seen = set()
    for uid, entries in tracks.items():
        for track in entries:
            n = track["id"]
            if (n in seen or not 1 <= n <= len(turns) or track["text"] != turns[n-1]
                    or track["speaker"] != sources[n-1]["speaker"]):
                error("TRACK_SOURCE", uid, f"Check L{n:02}. Match the script turn, speaker and words once.")
            seen.add(n)
    for uid in dict.fromkeys([*tracks, *scheduled]):
        declared = [t["id"] for t in tracks.get(uid, [])]
        placed = scheduled.get(uid, [])
        if placed != declared:
            error("TRACK_HANDOFF", uid, f"Expected radio lines {declared}, got {placed}. Check the take and cue order.")
    return {"ok": not findings, "dialogues_checked": len(turns), "tracks_checked": len(seen),
            "cues_checked": sum(len(c.cues) for c in plan.cuts), "findings": findings}


def check_srt(path: Path, plan: EditPlan) -> dict:
    """Check this edit's companion SRT. Allow different line wraps and punctuation."""
    try:
        text = path.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError) as exc:
        return {"ok": False, "error": f"Check the UTF-8 SRT: {exc}"}
    blocks = re.split(r"\n[ \t]*\n+", text) if text else []
    cues = [(cut.clip["id"], *cue) for cut in plan.cuts for cue in cut.cues]
    if len(cues) != len(blocks):
        return {"ok": False, "error": f"Expected {len(cues)} cues, found {len(blocks)}. Export the current cut."}

    def visible(lines: list[str]) -> str:
        # Keep speaker labels such as 【系统广播】 when comparing two subtitle versions.
        return "".join(ch for line in lines for ch in line if ch.isalnum())

    for i, ((cid, start, end, lines), block) in enumerate(zip(cues, blocks), 1):
        rows = block.splitlines()
        timing = f"{fmt_srt(start)} --> {fmt_srt(end)}"
        if rows[:2] != [str(i), timing] or visible(rows[2:]) != visible(lines):
            return {"ok": False, "error": f"Check {cid} SRT cue {i} at {timing}. Export from the current plan."}
    return {"ok": True, "cues_checked": len(cues)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-dir", type=Path, required=True, help="Episode directory.")
    ap.add_argument("--master", type=Path, action="append", default=[], help="MP4 relative to the episode or absolute. Repeat for both masters.")
    ap.add_argument("--voice-cues", type=Path, help="Optional character cue TSV on the shared master timeline.")
    ap.add_argument("--profile", choices=("auto", "douyin", "widescreen"), default="auto", help="Default: detect each master's orientation.")
    ap.add_argument("--motion-exclude", default="", help="Comma-separated object-only clip IDs to skip.")
    ap.add_argument("--target-seconds", type=float, help="Optional screenplay target for the estimator.")
    ap.add_argument("--skip-media", action="store_true", help="Skip source probing in the plan audit.")
    ap.add_argument("--skip-motion", action="store_true", help="Skip motion screening.")
    ap.add_argument("--full-dialogue", action="store_true", help="Require all script lines in order. Check independent voice tracks, edit captions and available companion SRTs.")
    ap.add_argument("--strict", action="store_true", help="Fail on warnings.")
    ap.add_argument("--json", action="store_true", help="Include each check's structured report.")
    args = ap.parse_args()

    if args.voice_cues and (not args.master or args.skip_media):
        ap.error("--voice-cues requires --master without --skip-media.")
    project = args.project_dir.resolve()
    if not project.is_dir():
        ap.error(f"Project directory not found: {project}")
    gates = []
    skipped = {}

    def record(name: str, report: dict, returncode: int) -> None:
        ok = returncode == 0 and report["ok"]
        gates.append({"name": name, "ok": ok, "returncode": returncode, "report": report})
        if args.json:
            return
        print(f"[{'PASS' if ok else 'FAIL'}] {name}", report.get("error", ""))
        if "totals" in report:
            print(f"  Estimated duration: {report['totals']['estimated_total_sec']}s")
        for key in ("prompts_checked", "clips_checked", "dialogues_checked", "tracks_checked", "cues_checked",
                    "caption_cuts_checked", "checks_total", "excluded"):
            if key in report:
                print(f"  {key}={report[key]}")
        for f in report.get("findings", []):
            target = f["target"] if "target" in f else f"L{f['line']}"
            print(f"  [{f['severity']}] {f['code']} ({target}): {f['message']}")
        for c in report.get("checks", []):
            if c["status"] != "PASS" or c["check"] in ("av_sync", "loudness", "true_peak"):
                print(f"  [{c['status']}] {c['check']}: {c['value']} ({c['detail']})")

    def check(name: str, script: Path, *params: str, strict: bool = True) -> dict:
        cmd = [sys.executable, str(script), *params, "--json"]
        if args.strict and strict:
            cmd.append("--strict")
        if not args.json:
            print(f"[RUN] {name}", flush=True)
        proc = sp.run(cmd, cwd=project, capture_output=True, text=True)
        try:
            report = json.loads(proc.stdout)
        except ValueError:
            report = {"ok": False, "error": proc.stderr.strip() or "No report returned."}
        record(name, report, proc.returncode)
        return report

    screenplay = sources = None
    if (project / "剧本.md").is_file():
        target = [] if args.target_seconds is None else ["--target-seconds", str(args.target_seconds)]
        if ESTIMATOR.is_file():
            script_report = check("screenplay", ESTIMATOR, "剧本.md", *target)
            screenplay = script_report.pop("dialogue", None)
            sources = script_report.pop("dialogue_sources", None)
        else:
            skipped["screenplay"] = "Install short-drama-script alongside short-drama-craft to check 剧本.md."

    candidates = [p for p in ("视频提示词.md", "prompts.md", "分镜.md") if (project / p).is_file()]
    prompts = candidates[0] if candidates else None
    for other in candidates[1:]:
        skipped[other] = f"Checked {prompts}. Run audit_drama_plan.py --prompts {other} --strict separately."
    plan_path = project / "vertical_plan.json"
    plan = ["--plan", plan_path.name] if plan_path.is_file() else []
    if prompts or plan:
        inputs = ["--prompts", prompts] if prompts else []
        if plan and (args.skip_media or any(not gate["ok"] for gate in gates)):
            inputs.append("--skip-media")
            skipped["source-probe"] = "Source media not probed."
        audit = check("static-plan", SCRIPTS / "audit_drama_plan.py", *inputs, *plan)
        if audit.get("unmatched_captions"):
            skipped["caption-match"] = "No matching Chinese dialogue for: " + ", ".join(audit["unmatched_captions"])
        units = audit.pop("dialogue", {})
        phrases = [(uid, text) for uid, lines in units.items() for text in lines if count_cjk(text)]
        if not args.full_dialogue and screenplay is not None and phrases:
            script = "\n".join(spoken_text(line) for line in screenplay)
            findings = [
                {"severity": "WARN", "code": "SCRIPT_DIALOGUE_MISMATCH", "target": uid,
                 "message": f"Check dialogue '{text[:28]}' against 剧本.md. Apply the approved wording before regenerating."}
                for uid, text in phrases if text not in script
            ]
            ok = not findings or not args.strict
            record("dialogue-handoff", {"ok": ok, "dialogues_checked": len(phrases),
                                        "findings": findings, "warnings": len(findings)}, int(not ok))

    full_plan = None
    if args.full_dialogue:
        if screenplay is None or sources is None or not plan or not prompts or prompts == "分镜.md":
            record("full-dialogue", {"ok": False, "error": "Supply 剧本.md, video prompts, vertical_plan.json and the matching short-drama-script."}, 1)
        elif audit.get("errors") != 0:
            skipped["full-dialogue"] = "Fix the plan or prompt errors first."
        else:
            full_plan = load_plan(plan_path)
            result = full_dialogue(screenplay, sources, units, audit.pop("tracks"), full_plan)
            if audit["unmatched_captions"]:
                result.update(ok=False, error=skipped.pop("caption-match") + ". Check filenames and selected takes.")
            record("full-dialogue", result, int(not result["ok"]))

    ready = "screenplay" not in skipped and all(g["ok"] for g in gates)
    motion_review = {}
    for master in args.master:
        if not ready:
            skipped[f"delivery:{master}"] = "Fix the script or plan before checking masters."
            continue
        if full_plan:
            srt = master.with_suffix(".srt")
            if (project / srt).is_file():
                report = check_srt(project / srt, full_plan)
                record(f"subtitles:{srt}", report, int(not report["ok"]))
            else:
                skipped[f"subtitles:{srt}"] = "No same-name companion SRT."
        delivery = check(f"delivery:{master}", SCRIPTS / "check_delivery_qc.py",
                         str(master), "--profile", args.profile, *plan)
        if args.voice_cues:
            check(f"voice:{master}", SCRIPTS / "voice_check.py", str(master), str(args.voice_cues), strict=False)
        passed = delivery["ok"]
        if not plan:
            skipped[f"sync:{master}"] = "No vertical_plan.json."
        if not passed or not plan or args.skip_motion:
            skipped[f"motion:{master}"] = ("Delivery failed." if not passed else
                                           "No vertical_plan.json." if not plan else "--skip-motion")
            continue
        motion = check(f"motion:{master}", SCRIPTS / "audit_actor_motion.py", "--master", str(master),
                       *plan, "--crop-9x16", "--exclude", args.motion_exclude)
        for finding in motion.get("findings", []):
            by_version = motion_review.setdefault(finding["target"], {})
            by_version.setdefault(str(master), []).append(finding["code"])

    if not gates:
        skipped["discovery"] = "No checks ran. Supply 剧本.md, prompts, vertical_plan.json or --master."
    ok = bool(gates) and all(g["ok"] for g in gates) and "screenplay" not in skipped
    if args.json:
        print(json.dumps({"ok": ok, "gates": gates, "skipped": skipped, "motion_review": motion_review},
                         ensure_ascii=False, indent=2))
    else:
        if motion_review:
            print(f"[REVIEW] {len(motion_review)} motion cuts: {', '.join(motion_review)}")
        for name, reason in skipped.items():
            print(f"[SKIP] {name}: {reason}")
        print(f"QUALITY GATES: {len(gates)} run, {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
