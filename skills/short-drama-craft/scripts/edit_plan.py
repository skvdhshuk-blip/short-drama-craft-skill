"""Validate an edit plan before touching media and build the shared frame clock."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

FPS = 24
SAMPLE_RATE = 48000
PAN_THRESHOLD = 0.05
SOURCE_TOLERANCE = 0.08
MUSIC_TOLERANCE = 0.05
CLIP_FIELDS = ("id", "file", "in", "out", "cx0", "cx1", "zoom", "act", "cues")


def fmt_srt(sec: float) -> str:
    ms = max(0, int(round(sec * 1000)))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


class PlanError(ValueError):
    def __init__(self, code: str, target: str, message: str):
        self.code, self.target, self.message = code, target, message
        super().__init__(f"{code} ({target}): {message}")


@dataclass(frozen=True)
class Cut:
    clip: dict
    start_frame: int
    frames: int
    cues: list[tuple[float, float, list[str]]]

    @property
    def start(self) -> float:
        return self.start_frame / FPS

    @property
    def duration(self) -> float:
        return self.frames / FPS

    @property
    def pans(self) -> bool:
        return abs(self.clip["cx1"] - self.clip["cx0"]) >= PAN_THRESHOLD


@dataclass(frozen=True)
class EditPlan:
    cuts: list[Cut]
    frames: int
    act_spans: dict[str, list[float]]
    music: dict
    hook_card: dict | None


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def spoken_text(text: str) -> str:
    # Ignore speaker labels, language tags, whitespace and punctuation.
    text = re.sub(r"【[^】]+】|\[[A-Za-z-]+\]", "", text)
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def _numbers(obj: dict, fields: tuple[str, ...], target: str) -> None:
    for field in fields:
        value = obj.get(field, 0)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise PlanError("PLAN_VALUE_TYPE", target, f"Use a finite JSON number for {field}.")


def _cues(clip: dict, start: float, end: float) -> list[tuple[float, float, list[str]]]:
    cid = clip["id"]
    if not isinstance(clip["cues"], list):
        raise PlanError("PLAN_CUE_CONTRACT", cid, "Use a cues array, or [] for a silent cut.")
    result = []
    for i, cue in enumerate(clip["cues"], 1):
        target = f"{cid}:cue{i}"
        if not isinstance(cue, dict) or not {"rel_start", "rel_end", "lines"} <= cue.keys():
            raise PlanError("PLAN_CUE_CONTRACT", target, "Supply rel_start, rel_end and lines.")
        lines = cue["lines"]
        if not isinstance(lines, list) or not lines or not all(_text(line) for line in lines):
            raise PlanError("PLAN_CUE_CONTRACT", target, "Use a non-empty list of non-blank strings for lines.")
        _numbers(cue, ("rel_start", "rel_end"), target)
        t0, t1 = cue["rel_start"], cue["rel_end"]
        cs, ce = round(start + t0, 3), round(min(end, start + t1), 3)
        if t0 < 0 or cs >= ce or t1 > max(end - start, clip["out"] - clip["in"]) + 1e-9:
            raise PlanError("PLAN_CUE_RANGE", target, f"Keep 0 <= rel_start < rel_end within the {end-start:.3f}s cut.")
        if result and cs < result[-1][1]:
            raise PlanError("PLAN_CUE_OVERLAP", target, "Order cues and merge simultaneous lines into one cue.")
        result.append((cs, ce, lines))
    return result


def _check_source_marks(cut: Cut) -> None:
    """Protect observed beats in source seconds when the editor moves a cut."""
    clip = cut.clip
    marks = clip.get("source_marks", [])
    if not isinstance(marks, list):
        raise PlanError("SOURCE_MARK_FORMAT", clip["id"], "source_marks 应为数组，每项标记一个原片时刻。")
    for i, mark in enumerate(marks, 1):
        target = f"{clip['id']}:mark{i}"
        if (not isinstance(mark, dict) or "at" not in mark or ("text" in mark) == ("action" in mark)
                or not _text(mark.get("text", mark.get("action")))):
            raise PlanError("SOURCE_MARK_FORMAT", target, "填写原片秒数 at，并选填一项台词 text 或动作 action。")
        _numbers(mark, ("at",), target)
        word = spoken_text(mark["text"]) if "text" in mark else None
        if mark["at"] < 0 or word == "":
            raise PlanError("SOURCE_MARK_FORMAT", target, "原片秒数须非负，台词须含实际说出的字。")
        offset = clip.get("audio_offset_ms", 0) / 1000 if word else 0
        rel = round(mark["at"] - clip["in"] + offset, 9)
        if not 0 <= rel < cut.duration:
            raise PlanError("SOURCE_MARK_TRIMMED", target,
                            f"原片 {mark['at']:g}s 的「{word or mark['action']}」被剪掉。调整切点或核对所用拍次。")
        at = round(cut.start + rel, 3)
        if word and not any(s <= at < e and word in spoken_text("".join(lines)) for s, e, lines in cut.cues):
            raise PlanError("SOURCE_MARK_CAPTION", target,
                            f"「{word}」发声时没有对应字幕。检查段内 {rel:.3f}s（成片 {at:.3f}s），按停顿拆分或调整字幕。")


def load_plan(path: Path) -> EditPlan:
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PlanError("PLAN_READ", path.name, f"Check the file and JSON syntax: {exc}") from exc
    if not isinstance(cfg, dict):
        raise PlanError("PLAN_CONTRACT", path.name, "Use a JSON object with fps and clips.")
    if cfg.get("fps") != FPS:
        raise PlanError("PLAN_FPS", path.name, f"Set fps to {FPS} for the frame-locked pipeline.")
    if not isinstance(cfg.get("clips"), list) or not cfg["clips"]:
        raise PlanError("EMPTY_CLIPS", path.name, "Add at least one cut to the clips array.")

    cuts = []
    ids = set()
    spans = {}
    frame = 0
    for i, clip in enumerate(cfg["clips"], 1):
        target = f"clip:{i:02d}"
        if not isinstance(clip, dict):
            raise PlanError("PLAN_CLIP_CONTRACT", target, "Use one JSON object per cut.")
        cid = clip.get("id")
        missing = [field for field in CLIP_FIELDS if field not in clip]
        if missing:
            raise PlanError("PLAN_CLIP_CONTRACT", cid or target, "Add missing fields: " + ", ".join(missing))
        if not _text(cid) or not _text(clip["file"]):
            raise PlanError("PLAN_CLIP_CONTRACT", target, "Supply non-empty strings for id and file.")
        if cid in ids:
            raise PlanError("DUPLICATE_CLIP_ID", cid, "Give each cut a unique id, even when reusing a source.")
        ids.add(cid)
        if not (_text(clip["act"]) or type(clip["act"]) is int):
            raise PlanError("PLAN_CLIP_CONTRACT", cid, "Use an integer or non-blank act name.")
        _numbers(clip, ("in", "out", "cx0", "cx1", "cy", "zoom", "fade_in", "fade_out",
                        "audio_fade_out", "audio_offset_ms"), cid)
        if not 0 <= clip["in"] < clip["out"]:
            raise PlanError("CLIP_TIME_RANGE", cid, "Use source seconds with 0 <= in < out.")
        if any(not 0 <= clip.get(k, 0) <= 1 for k in ("cx0", "cx1", "cy")):
            raise PlanError("PLAN_CROP_RANGE", cid, "Set cx0, cx1 and cy between 0 and 1.")
        if clip["zoom"] < 1:
            raise PlanError("PLAN_ZOOM_RANGE", cid, "Set zoom to 1 or higher.")

        frames = max(1, round((clip["out"] - clip["in"]) * FPS))
        for key, value in (("start_frame", frame), ("frames", frames)):
            if key in clip and (type(clip[key]) is not int or clip[key] != value):
                raise PlanError("STALE_FRAME_CLOCK", cid,
                                f"Rebuild {key} from the cut list (expected {value}) or omit the cached field.")
        start, end = frame / FPS, (frame + frames) / FPS
        cut = Cut(clip, frame, frames, _cues(clip, start, end))
        _check_source_marks(cut)
        cuts.append(cut)
        spans.setdefault(str(clip["act"]), [start, end])[1] = end
        frame += frames

    music = cfg.get("music", {})
    if not isinstance(music, dict):
        raise PlanError("PLAN_MUSIC", path.name, "Use an object keyed by act for music.")
    for act, spec in music.items():
        if not isinstance(spec, dict) or not _text(spec.get("file")):
            raise PlanError("PLAN_MUSIC", f"act:{act}", "Supply a music file or omit the silent act.")
        _numbers(spec, ("start", "gain_db"), f"act:{act}")
        if spec.get("start", 0) < 0:
            raise PlanError("PLAN_MUSIC", f"act:{act}", "Use a non-negative music start time.")
    card = cfg.get("hook_card")
    if card is not None and not isinstance(card, dict):
        raise PlanError("PLAN_HOOK", path.name, "Use an object for hook_card or omit it.")
    if card:
        if any(not isinstance(card.get(k, ""), str) for k in ("tag", "title", "subtitle")):
            raise PlanError("PLAN_HOOK", path.name, "Use strings for tag, title and subtitle.")
        card.setdefault("duration", 1.82)
        _numbers(card, ("duration", "fade_start"), "hook_card")
        if not 0 <= card.get("fade_start", 0) < card["duration"]:
            raise PlanError("PLAN_HOOK", path.name, "Set 0 <= fade_start < duration.")
    return EditPlan(cuts, frame, spans, music, card)
