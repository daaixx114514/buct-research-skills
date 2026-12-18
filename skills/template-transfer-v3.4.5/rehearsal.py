"""Read all speaker notes and compare the stated budget to an explicit delivery-rate assumption."""

from pathlib import Path
from pptx import Presentation
from contract import save
import re, argparse

SECONDS = re.compile(
    r"(?:(?:用时|预计|时长|讲述|time|duration|建议|约|分配|共)\s*[：:]?\s*)?(\d+)\s*(?:秒|s(?:ec(?:onds?)?)?\b)",
    re.I,
)


def segment(notes):
    seconds = None
    spoken = []
    sources = []
    evidence = False
    for i, s in enumerate(notes.splitlines()):
        s = s.strip()
        if not s:
            continue
        if re.match(
            r"^(?:[【\[]?(?:证据|出处|依据|来源|引文|资料|参考|引用|sources?|references?|图源|定位|备查|页码|PDF\s*[Pp.第\d]))",
            s,
            re.I,
        ):
            evidence = True
        hit = SECONDS.search(s)
        if hit and (
            re.search(r"用时|预计|时长|讲述|time|duration|分配", s, re.I)
            or re.fullmatch(r"[\[\]【】(（)）\s:：约0-9秒s.。]+", s)
        ):
            if seconds is None:
                seconds = int(hit[1])
            s = s[hit.end() :].lstrip(" ：:，。]】）)")
            if not s:
                continue
        if re.match(r"^(?:口播|演讲|讲稿|讲述|notes|说辞)", s, re.I):
            evidence = False
        if evidence:
            sources.append(s)
        else:
            spoken.append(
                re.sub(r"^(?:口播|讲稿|讲述|Notes)\s*[：:]\s*", "", s, flags=re.I)
            )
    return seconds, " ".join(spoken), " ".join(sources)


def stats(text):
    han = len(re.findall(r"[\u3400-\u9fff]", text))
    nums = re.findall(r"[-+−]?\d+(?:\.\d+)?%?", text)
    latin = re.findall(r"[A-Za-z]+", text)
    # Report raw counts beside the estimate so speakers can choose their own pace.
    return dict(
        chinese=han,
        numbers=len(nums),
        latin_groups=len(latin),
        weight=han
        + sum(len(n) + 2 * n.endswith("%") for n in nums)
        + sum(min(5, len(w)) for w in latin),
    )


def check(path, low=3, high=4, limit=None, override=None):
    if not 0 < low <= high:
        raise ValueError("require 0 < low <= high")
    deck = Presentation(path)
    pages = []
    if override and len(override) != len(deck.slides):
        raise ValueError("provide one time per page")
    for i, s in enumerate(deck.slides, 1):
        n = s.notes_slide.notes_text_frame if s.has_notes_slide else None
        sec, body, refs = segment(n.text if n else "")
        if override:
            sec = override[i - 1]
        if sec is not None and (type(sec) != int or sec <= 0):
            raise ValueError("invalid duration on slide " + str(i))
        counts = stats(body)
        lo, hi = [round(counts["weight"] / rate, 1) for rate in (high, low)]
        note = (
            "check cues and timing manually"
            if not body or not sec
            else (
                "over at fast rate"
                if lo > sec
                else "short script or demonstration"
                if hi < 0.7 * sec
                else "rehearse aloud"
            )
        )
        pages.append(
            dict(
                page=i,
                title=s.shapes.title.text if s.shapes.title is not None else "",
                seconds=sec,
                counts=counts,
                estimated=[lo, hi],
                review=note,
                spoken=body,
                sources=refs,
            )
        )
    total = (
        sum(p["seconds"] for p in pages)
        if all(p["seconds"] is not None for p in pages)
        else None
    )
    return dict(
        slides=pages,
        planned=total,
        limit=limit,
        over_limit=total > limit if limit and total else None,
        rate=[low, high],
        estimate_range=[
            round(sum(p["estimated"][i] for p in pages), 1) for i in range(2)
        ],
        scope="Heuristic for Chinese narration, excluding separate source lines. Verify the split, units, pauses and timed read-through.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pptx", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--limit", type=int)
    p.add_argument("--speed", type=float, nargs=2, default=[3, 4])
    p.add_argument("--seconds", nargs="+", type=int)
    a = p.parse_args()
    r = check(a.pptx, *a.speed, a.limit, a.seconds)
    save(a.out, r)
    print("planned", r["planned"], "s, rough speech estimate", r["estimate_range"], "s")
    for item in r["slides"]:
        print(item["page"], item["seconds"], item["estimated"], item["review"])
    if r["over_limit"]:
        raise SystemExit("declared presentation exceeds limit")
