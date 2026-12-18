"""Separate content changes from template/layout changes. Paths can be paired across slide order."""

from deck import inspect
from contract import load, save
import sys


def compare(old, new, pairs=None):
    a, b = inspect(old), inspect(new)
    changes = []
    if pairs is None:
        pairs = [[i, i] for i in range(1, min(len(a["slides"]), len(b["slides"])) + 1)]
    for i, j in pairs:
        if i < 1 or j < 1:
            raise ValueError("one based slide indices")
        x = a["slides"][i - 1]
        y = b["slides"][j - 1]
        l = {v["id"]: v for v in x["objects"]}
        r = {v["id"]: v for v in y["objects"]}
        diffs = []
        for key in sorted(set(l) | set(r)):
            if l.get(key) != r.get(key):
                diffs.append(dict(id=key, before=l.get(key), after=r.get(key)))

        def texts(slide):
            return [s["text"] for s in slide["objects"] if s.get("text")]

        changes.append(
            dict(
                before=i,
                after=j,
                layout_changed=x["layout_hash"] != y["layout_hash"],
                master_changed=x["master_hash"] != y["master_hash"],
                notes_changed=x["notes"] != y["notes"],
                before_text=texts(x),
                after_text=texts(y),
                shape_changes_by_id=diffs,
            )
        )
    return dict(
        before=a["sha256"],
        after=b["sha256"],
        changes=changes,
        unmatched_before=sorted(
            set(range(1, len(a["slides"]) + 1)) - {i for i, j in pairs}
        ),
        unmatched_after=sorted(
            set(range(1, len(b["slides"]) + 1)) - {j for i, j in pairs}
        ),
    )


if __name__ == "__main__":
    save(
        sys.argv[3],
        compare(
            sys.argv[1], sys.argv[2], load(sys.argv[4]) if len(sys.argv) > 4 else None
        ),
    )
