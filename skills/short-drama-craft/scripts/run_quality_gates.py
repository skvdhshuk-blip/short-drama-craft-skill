#!/usr/bin/env python3
"""Run the checks for the available episode artifacts, without changing the project."""

from __future__ import annotations

import argparse
import json
import subprocess as sp
import sys
from pathlib import Path

from audit_drama_plan import count_cjk, spoken_text

SCRIPTS = Path(__file__).resolve().parent
ESTIMATOR = SCRIPTS.parents[1] / "short-drama-script" / "scripts" / "estimate_script.py"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-dir", type=Path, required=True, help="Episode directory.")
    ap.add_argument("--master", type=Path, action="append", default=[], help="MP4 relative to the episode or absolute. Repeat for both masters.")
    ap.add_argument("--profile", choices=("auto", "douyin", "widescreen"), default="auto", help="Default: detect each master's orientation.")
    ap.add_argument("--motion-exclude", default="", help="Comma-separated object-only clip IDs to skip.")
    ap.add_argument("--target-seconds", type=float, help="Optional screenplay target for the estimator.")
    ap.add_argument("--skip-media", action="store_true", help="Skip source probing in the plan audit.")
    ap.add_argument("--skip-motion", action="store_true", help="Skip motion screening.")
    ap.add_argument("--strict", action="store_true", help="Fail on warnings.")
    ap.add_argument("--json", action="store_true", help="Include each check's structured report.")
    args = ap.parse_args()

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
        for key in ("prompts_checked", "clips_checked", "dialogues_checked", "caption_cuts_checked", "checks_total", "excluded"):
            if key in report:
                print(f"  {key}={report[key]}")
        for f in report.get("findings", []):
            target = f["target"] if "target" in f else f"L{f['line']}"
            print(f"  [{f['severity']}] {f['code']} ({target}): {f['message']}")
        for c in report.get("checks", []):
            if c["status"] != "PASS" or c["check"] in ("av_sync", "loudness", "true_peak"):
                print(f"  [{c['status']}] {c['check']}: {c['value']} ({c['detail']})")

    def check(name: str, script: Path, *params: str) -> dict:
        cmd = [sys.executable, str(script), *params, "--json"]
        if args.strict:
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

    screenplay = None
    if (project / "剧本.md").is_file():
        target = [] if args.target_seconds is None else ["--target-seconds", str(args.target_seconds)]
        if ESTIMATOR.is_file():
            screenplay = check("screenplay", ESTIMATOR, "剧本.md", *target).pop("dialogue", None)
        else:
            skipped["screenplay"] = "Install short-drama-script alongside short-drama-craft to check 剧本.md."

    candidates = [p for p in ("视频提示词.md", "prompts.md", "分镜.md") if (project / p).is_file()]
    prompts = candidates[0] if candidates else None
    for other in candidates[1:]:
        skipped[other] = f"Checked {prompts}. Run audit_drama_plan.py --prompts {other} --strict separately."
    plan = ["--plan", "vertical_plan.json"] if (project / "vertical_plan.json").is_file() else []
    if prompts or plan:
        inputs = ["--prompts", prompts] if prompts else []
        if plan and (args.skip_media or any(not gate["ok"] for gate in gates)):
            inputs.append("--skip-media")
            skipped["source-probe"] = "Source media not probed."
        audit = check("static-plan", SCRIPTS / "audit_drama_plan.py", *inputs, *plan)
        if audit.get("unmatched_captions"):
            skipped["caption-match"] = "No matching Chinese <d> for: " + ", ".join(audit["unmatched_captions"])
        units = audit.pop("dialogue", {})
        phrases = [(uid, text) for uid, lines in units.items() for text in lines if count_cjk(text)]
        if screenplay is not None and phrases:
            script = "\n".join(spoken_text(line) for line in screenplay)
            findings = [
                {"severity": "WARN", "code": "SCRIPT_DIALOGUE_MISMATCH", "target": uid,
                 "message": f"Check <d> '{text[:28]}' against 剧本.md. Apply the approved wording before regenerating."}
                for uid, text in phrases if text not in script
            ]
            ok = not findings or not args.strict
            record("dialogue-handoff", {"ok": ok, "dialogues_checked": len(phrases),
                                        "findings": findings, "warnings": len(findings)}, int(not ok))

    ready = "screenplay" not in skipped and all(g["ok"] for g in gates)
    for master in args.master:
        if not ready:
            skipped[f"delivery:{master}"] = "Fix the script or plan before checking masters."
            continue
        delivery = check(f"delivery:{master}", SCRIPTS / "check_delivery_qc.py",
                         str(master), "--profile", args.profile, *plan)
        passed = delivery["ok"]
        if not plan:
            skipped[f"sync:{master}"] = "No vertical_plan.json."
        if not passed or not plan or args.skip_motion:
            skipped[f"motion:{master}"] = ("Delivery failed." if not passed else
                                           "No vertical_plan.json." if not plan else "--skip-motion")
            continue
        check(f"motion:{master}", SCRIPTS / "audit_actor_motion.py", "--master", str(master),
              *plan, "--crop-9x16", "--exclude", args.motion_exclude)

    if not gates:
        skipped["discovery"] = "No checks ran. Supply 剧本.md, prompts, vertical_plan.json or --master."
    ok = bool(gates) and all(g["ok"] for g in gates) and "screenplay" not in skipped
    if args.json:
        print(json.dumps({"ok": ok, "gates": gates, "skipped": skipped}, ensure_ascii=False, indent=2))
    else:
        for name, reason in skipped.items():
            print(f"[SKIP] {name}: {reason}")
        print(f"QUALITY GATES: {len(gates)} run, {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
