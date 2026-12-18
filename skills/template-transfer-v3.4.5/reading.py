"""Separate a source figure's plotted quantity from an interpreted physical quantity."""

import re
from decimal import Decimal
from facts import need
from rendercheck import norm

# A trigger for review, never an autonomous reading of plot pixels.
VERBS = r"升高|上升|降低|下降|回升|回落|增加|减少|增大|减小|增高|提高|越高|越低|变大|变小|变负|变正|上移|下移|正移|负移|变得更|更负|更正|增幅|减幅|[↑↓]|(?:increas|decreas|rises?|rose|falls?|fell|higher|lower|declin|more negative|more positive)"
LINK = re.compile(
    r"(?:信号|响应|数值|频率|频移|质量|电势|电位|读数|强度|峰位|位移|纵轴|曲线|吸收|signal|response|reading|frequency|shift|trace|intensity)[^。！？；;\n]{0,18}?(?:"
    + VERBS
    + ")",
    re.I,
)


def readings(pg, row):
    outputs = []
    figures = [x for x in row["objects"] if x["role"] == "picture"]
    if not figures:
        return []
    body = "。".join(x.get("text", "") for x in row["objects"])
    notes = pg["notes"]
    prose = body + "。" + notes + "。" + pg.get("claim", "")
    warnings = []
    hits = sorted(set(m.group(0).strip() for m in LINK.finditer(prose)))
    for fig in figures:
        img = fig["image"]
        spec = img.get("reading")
        item = dict(
            id=fig["id"],
            image_sha256=img["image_hash"],
            triggers=hits,
            source=pg["source"],
        )
        outputs.append(item)
        if not spec:
            item["verification"] = "no independent axis reading supplied"
            if hits:
                warnings.append(
                    "verify signed axis and direction in slide AND notes: "
                    + ", ".join(hits[:4])
                )
            continue
        item.update(
            reading=spec,
            verification="author-supplied reading; checked consistency only",
        )
        try:
            for key in (
                "panel",
                "axis",
                "unit",
                "comparison",
                "direction",
                "phrase",
                "basis",
            ):
                need(
                    isinstance(spec.get(key), str) and spec[key].strip(),
                    "missing reading." + key,
                )
            direction = spec["direction"]
            need(
                direction in ("up", "down", "flat", "mixed", "uncertain"),
                "use up/down/flat/mixed/uncertain",
            )
            obs = norm(spec["phrase"]).lower()
            up = bool(
                re.search(r"上升|升高|增大|上移|变得更正|increas|ris(?:e|ing)", obs)
            )
            down = bool(
                re.search(r"下降|降低|减小|下移|更负|变负|decreas|morenegative", obs)
            )
            if not (up and down):
                need(
                    not (
                        up
                        and direction in ("down", "flat")
                        or down
                        and direction in ("up", "flat")
                    ),
                    "phrase direction contradicts reading",
                )
            if "values" in spec:
                a, b = map(lambda t: Decimal(str(t)), spec["values"])
                need(a.is_finite() and b.is_finite(), "nonfinite reading")
                need(
                    direction == ("up" if b > a else "down" if b < a else "flat"),
                    "sign contradicts two source readings",
                )
            need(
                norm(spec["phrase"]) in norm(body)
                and norm(spec["phrase"]) in norm(notes),
                "state the same signed observation on slide and in notes",
            )
            for token in spec.get("reject", []):
                need(
                    token and norm(token) not in norm(prose),
                    "contradictory statement " + str(token),
                )
            need(
                not (direction == "uncertain" and hits),
                "remove unsupported directional claims",
            )
        except Exception as e:
            warnings.append("figure " + str(fig["id"]) + " " + str(e))
    row["figure_readings"] = outputs
    return warnings
