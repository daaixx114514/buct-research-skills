"""Resolve a limited editable text profile; never infer approval from an OS fallback.

Fontconfig coverage is a local preflight, not proof of final shaping. For complex
shaping, unsupported clusters and inaccessible fonts, use reviewed native layers.
"""
from bisect import bisect_right
from collections import Counter
from functools import lru_cache
import shutil
import subprocess
import unicodedata


@lru_cache(maxsize=32)
def _face(family):
    if shutil.which("fc-match"):
        try:
            result = subprocess.run(["fc-match", "-f", "%{family}\\n%{charset}", "--", family],
                                    capture_output=True, check=True, timeout=5)
            name, raw = result.stdout.decode("utf-8").split("\n", 1)
            if name and raw.strip():
                ranges = sorted(tuple(int(v, 16) for v in part.split("-")) for part in raw.split())
                starts = [r[0] for r in ranges]
                exact = family.casefold() in {a.strip().casefold() for a in name.split(",")}
                return name, exact, starts, [r[-1] for r in ranges]
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return None, False, [], []


def _covers(face, point):
    _, exact, starts, ends = face
    index = bisect_right(starts, point) - 1
    return exact and index >= 0 and point <= ends[index]


def _clusters(text):
    # No normalization: source combining marks must survive the entire round trip.
    # Group a base with all its marks. Keep continuous superscripts/subscripts in
    # one face so the minus and exponent cannot be split across unlike metrics.
    start = 0
    for i, c in enumerate(text):
        if i and not (unicodedata.category(c).startswith("M") or
                      (_script(c) and _script(c) == _script(text[i-1]))):
            yield text[start:i]
            start = i
    if text:
        yield text[start:]


def _script(c):
    if 0x2070 <= ord(c) <= 0x207F or c in "¹²³":
        return 1
    if 0x2080 <= ord(c) <= 0x209F:
        return 2
    return 0


def _complex(c):
    n = ord(c)
    return (unicodedata.category(c) in {"Cf", "Cc", "Cs", "Cn", "Co"} or
            0xFE00 <= n <= 0xFE0F or 0xE0100 <= n <= 0xE01EF or
            0x1F3FB <= n <= 0x1F3FF or 0x1F1E6 <= n <= 0x1F1FF or
            0x1100 <= n <= 0x11FF or n in (0x034F, 0x20E3, 0xFFFD) or
            unicodedata.combining(c) == 9 or unicodedata.bidirectional(c) in {"R", "AL", "AN"})


def _resolve(text, families, faces):
    for chunk in _clusters(text):
        invalid = (unicodedata.category(chunk[0]).startswith("M") or
                   any(_complex(c) for c in chunk))
        index = None if invalid else next((i for i, face in enumerate(faces)
                                           if all(_covers(face, ord(c)) for c in chunk)), None)
        yield chunk, index, invalid


def _chain(style):
    return (style["font_family"], *style.get("font_fallbacks", []))


def runs(text, style):
    """Return explicit full-label runs when fallback is needed, else empty."""
    families = _chain(style)
    if len(families) == 1:
        return []
    faces = list(map(_face, families))
    result = []
    for chunk, index, _ in _resolve(text, families, faces):
        family = families[index or 0]  # unresolved draft remains in primary
        if result and result[-1][0] == family:
            result[-1][1].append(chunk)
        else:
            result.append((family, [chunk]))
    if len(result) > 512:
        raise ValueError("font: more than 512 runs in one label; use native editing")
    return ([(f, "".join(parts)) for f, parts in result]
            if any(f != families[0] for f, _ in result) else [])


def advisory(plan):
    families = _chain(plan["style"])
    faces = list(map(_face, families))
    missing, primary_missing, unsupported = set(), set(), set()
    usage = Counter()
    for fig in plan["figures"]:
        for node in fig["nodes"]:
            for chunk, index, invalid in _resolve(node["label"], families, faces):
                primary_missing.update(ord(c) for c in chunk if not _covers(faces[0], ord(c)))
                if invalid:
                    unsupported.update(ord(c) for c in chunk)
                if index is None:
                    missing.update(ord(c) for c in chunk)
                elif index:
                    usage[families[index]] += 1
    def sample(points):
        return [f"U+{n:04X}" for n in sorted(points)[:16]]
    errors = [f"unapproved substitution or missing fallback: {fam!r} resolved to {face[0]!r}"
              for fam, face in zip(families[1:], faces[1:]) if not face[1]]
    return dict(requested=families[0], local_primary=faces[0][0],
                primary_missing_count=len(primary_missing), primary_missing_sample=sample(primary_missing),
                missing_count=len(missing) if faces[0][0] else None, missing_sample=sample(missing),
                unsupported_sample=sample(unsupported), fallback_usage=dict(usage),
                fallback_chain=[dict(requested=f, local=face[0], exact=face[1])
                                for f, face in zip(families[1:], faces[1:])],
                fallback_errors=errors,
                review="Missing counts denote unresolved cluster code points after explicit fallbacks. "
                       "Check actual shaping and viewer fonts; no font is embedded.")
