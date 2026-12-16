"""Dictionary-driven aggregate cleaning. Operates on strings and preserves input grain."""

import re
import unicodedata as ud
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from decimal import Inexact, InvalidOperation, localcontext
from itertools import pairwise

WIDTH = str.maketrans({chr(i): chr(i - 0xFEE0) for i in range(0xFF01, 0xFF5F)})
HIDDEN = dict.fromkeys(map(ord, "\u200b\ufeff\u2060"))
SUPER = str.maketrans("⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "+-0123456789")
ROLES = ("point", "bound", "spread", "count", "plain")
LIMITS = {"min", "max", "gt", "lt", "integer"}
CHECKS = {
    "range_action",
    "missing",
    "invalid",
    "decimal",
    "thousands",
    "suffix",
    "by_role",
    "numeric_markers",
    "warn_min",
    "warn_max",
    "by_field",
} | LIMITS


def require(test, msg):
    if not test:
        raise ValueError(msg)


def known(d, allowed, context):
    bad = set(d) - set(allowed)
    require(not bad, f"Unknown options at {context}: {sorted(bad)}")


def normalize(s, steps):
    for step in steps:
        if step == "trim":
            s = s.strip()
        elif step == "width":
            s = s.translate(WIDTH)
        elif step == "invisible":
            s = s.translate(HIDDEN)
        elif step == "spaces":
            s = " ".join(s.split())
        elif step == "casefold":
            s = s.casefold()
        elif step == "nfc":
            s = ud.normalize("NFC", s)
        else:
            raise ValueError("Unknown text operation " + step)
    return s


def token(s):
    # Whole-unit aliases only. Avoid NFKC, which flattens superscript powers.
    return normalize(s, ["width", "invisible", "trim"]).replace("µ", "μ").replace("−", "-")


def number(s, rule):
    """No float round-trip. Never strip arbitrary punctuation or footnotes."""
    dec, sep = rule.get("decimal", "."), rule.get("thousands", "")
    if dec == "either":
        require(not sep, "either requires ungrouped decimal data")
        dec = "," if "," in token(s) else "."
    require(
        dec in (".", ",") and sep in ("", ",", ".", " ", "'", "\u00a0", "\u202f") and dec != sep,
        "Invalid decimal/thousands rule",
    )
    s = token(s)
    suffix = rule.get("suffix", "")
    if suffix and s.endswith(suffix):
        s = s[: -len(suffix)].rstrip()
    sup = re.fullmatch(r"(.+?)\s*[xX×·]\s*10([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)", s)
    if sup:
        s = sup[1] + "E" + sup[2].translate(SUPER)
    else:
        s = re.sub(r"\s*[xX×·]\s*10\^\s*([+-]?[0-9]+)$", r"E\1", s)
    whole = r"[0-9]+"
    if sep:
        whole = r"(?:[0-9]+|[0-9]{1,3}(?:" + re.escape(sep) + r"[0-9]{3})+)"
    d = re.escape(dec)
    syntax = rf"[+-]?(?:{whole}(?:{d}[0-9]*)?|{d}[0-9]+)(?:[eE][+-]?[0-9]+)?"
    if not re.fullmatch(syntax, s):
        raise InvalidOperation(s)
    val = D(s.replace(sep, "").replace(dec, "."))
    if not val.is_finite() or abs(val.as_tuple().exponent) > 1000:
        raise InvalidOperation(s)
    return val


def coefficient(s):
    require(
        type(s) in (int, str), "Supply decimal factors, offsets and limits as strings or integers"
    )
    x = D(s)
    require(x.is_finite() and abs(x.as_tuple().exponent) <= 1000, "Nonfinite or extreme rule")
    return x


def compile_plan(h, p):
    """Reject silent column omissions and inconsistent dictionary rules before reading values."""
    known(
        p,
        {
            "key",
            "groups",
            "metrics",
            "encoding",
            "delimiter",
            "source_id",
            "ignore",
            "normalize",
            "aliases",
            "key_missing",
            "timestamps",
            "duplicates",
            "conflicts",
            "priority",
            "duplicate_priority",
            "unknown_unit_label",
            "unit_whitelist",
            "missing_action",
            "invalid_action",
            "order",
            "basis",
            "allowed",
            "order_action",
            "key_action",
            "label_action",
        }
        | CHECKS,
        "plan",
    )
    require(
        isinstance(p["key"], list) and p["key"] and len(set(p["key"])) == len(p["key"]),
        "Supply a nonempty, unique business key",
    )
    need = set(p["key"]) | set(p.get("ignore", []))
    if "source_id" in p:
        need.add(p["source_id"])
    for k in ["normalize", "aliases", "allowed", "timestamps"]:
        need.update(p.get(k, {}))
    actions = {
        "duplicates": ["keep", "collapse", "review"],
        "conflicts": ["review", "keep", "priority"],
        "invalid_action": ["review", "null"],
        "missing_action": ["keep", "review"],
        "range_action": ["review", "null", "flag"],
        "order_action": ["review", "flag"],
        "key_action": ["review", "flag"],
        "label_action": ["review", "flag"],
    }
    for k, v in actions.items():
        require(p.get(k, v[0]) in v, f"{k} must be one of {v}")
    require(p.get("unknown_unit_label", "blank") in ("blank", "target"), "Bad unknown_unit_label")
    require(type(p.get("unit_whitelist", False)) is bool, "Bad unit_whitelist")
    if p.get("conflicts") == "priority":
        col, ordered = p["priority"]
        require(
            ordered and len(set(ordered)) == len(ordered), "Supply ordered unique priority labels"
        )
        need.add(col)
    if "duplicate_priority" in p:
        col, ordered = p["duplicate_priority"]
        require(
            p.get("duplicates") == "collapse" and ordered and len(set(ordered)) == len(ordered),
            "duplicate_priority requires collapse and a unique rank list",
        )
        need.add(col)
    require(p["groups"] and p["metrics"], "No numeric groups or metrics defined")
    nums, units, labels = set(), set(), set()
    for g in p["groups"]:
        known(g, {"metric", "fixed_metric", "unit", "fixed_unit", "values"}, "group")
        require(
            ("metric" in g) != ("fixed_metric" in g) and g["values"], "Bad metric or empty group"
        )
        require(("unit" in g) != ("fixed_unit" in g), "Specify unit or fixed_unit")
        if "metric" in g:
            labels.add(g["metric"])
        else:
            require(g["fixed_metric"] in p["metrics"], "Undefined fixed_metric")
        if "unit" in g:
            require(g["unit"] not in units, "Group columns sharing a unit together")
            units.add(g["unit"])
        for name, role in g["values"].items():
            require(name not in nums, "Value column assigned twice: " + name)
            nums.add(name)
            if isinstance(role, dict):
                known(role, {"column", "map"}, "role")
                labels.add(role["column"])
                require(role["map"] and set(role["map"].values()) <= set(ROLES), "Unknown role map")
            else:
                require(role in ROLES, f"Invalid numeric role {role}")
    require(
        not (nums & (units | labels | set(p["key"])) or units & labels), "Ambiguous field roles"
    )
    require(not (set(p.get("timestamps", {})) & (nums | units)), "Timestamp overlaps measurement")
    require(
        not (set(p.get("allowed", {})) & nums), "Use numeric QC, not label rules, for measurements"
    )
    require(
        not (set(p.get("normalize", {})) & nums), "Use numeric rules or literal aliases for values"
    )
    require(
        not (set(p.get("ignore", [])) & (nums | units | labels | set(p["key"]))), "Unsafe ignore"
    )
    for seq in p.get("order", []):
        require(len(seq) >= 2 and set(seq) <= nums, "order must reference numeric fields")
    require(
        not (need | nums | units | labels) - set(h),
        f"Columns absent from source: {sorted((need | nums | units | labels) - set(h))}",
    )
    compiled = {}
    for metric, rule in p["metrics"].items():
        known(rule, CHECKS | {"canonical", "units", "basis", "unit_basis"}, "metrics." + metric)
        lut = {}
        for u, pair in rule["units"].items():
            factor, offset = map(coefficient, pair)
            require(factor != 0, "Zero conversion factor")
            key = token(u)
            require(key not in lut or lut[key] == (factor, offset), "Ambiguous unit: " + u)
            lut[key] = (factor, offset)
        canonical = token(rule["canonical"])
        require(lut.get(canonical, (D(1), D(0))) == (1, 0), "Nonidentity canonical conversion")
        if not p.get("unit_whitelist"):
            lut[canonical] = (D(1), D(0))
        compiled[metric] = lut
    for rule in [p, *p["metrics"].values()]:
        for name, keys in [("by_role", set(ROLES)), ("by_field", nums)]:
            known(rule.get(name, {}), keys, name)
            for part in rule.get(name, {}).values():
                known(part, CHECKS - {"by_role", "by_field"}, name + " entry")
        for part in [rule, *rule.get("by_role", {}).values(), *rule.get("by_field", {}).values()]:
            require(
                part.get("range_action", "review") in actions["range_action"],
                "Invalid range_action",
            )
            if "numeric_markers" in part:
                require(type(part["numeric_markers"]) is bool, "numeric_markers must be boolean")
            if "decimal" in part:
                require(part["decimal"] in (".", ",", "either"), "Unknown decimal convention")
            for limit in (LIMITS - {"integer"} | {"warn_min", "warn_max"}) & set(part):
                coefficient(part[limit])
            if "integer" in part:
                require(type(part["integer"]) is bool, "integer must be boolean")
            require(
                isinstance(part.get("missing", {}), dict)
                and isinstance(part.get("invalid", {}), dict),
                "missing/invalid must map literal tokens to reasons",
            )
    return compiled, nums


def rules_for(p, m, col, role):
    # A mean's domain does not apply to its spread or sample size.
    r = {"min": "0"} if role in ("spread", "count") else {}
    if role == "count":
        r["integer"] = True
    for source in (p, m):
        base = {k: v for k, v in source.items() if k in CHECKS and k not in ("by_role", "by_field")}
        if role not in ("point", "bound"):
            for k in LIMITS | {"suffix", "warn_min", "warn_max"}:
                base.pop(k, None)
        r.update(base)
        r.update(source.get("by_role", {}).get(role, {}))
        r.update(source.get("by_field", {}).get(col, {}))
    require(r.get("decimal", ".") != "either" or not r.get("thousands"), "either forbids grouping")
    for lo, hi in [
        ("min", "max"),
        ("min", "lt"),
        ("gt", "max"),
        ("gt", "lt"),
        ("warn_min", "warn_max"),
    ]:
        if lo in r and hi in r:
            l, h = coefficient(r[lo]), coefficient(r[hi])
            require(l < h or (l == h and lo != "gt" and hi != "lt"), "Inverted limits on " + col)
    return r


def range_failures(x, rule):
    out = []
    for k, test in (("min", D.__lt__), ("max", D.__gt__), ("gt", D.__le__), ("lt", D.__ge__)):
        if k in rule and test(x, coefficient(rule[k])):
            out.append(k + "=" + str(rule[k]))
    if rule.get("integer") and x != x.to_integral_value():
        out.append("not_integer")
    return out


def markers(spec):
    result = {}
    for k, v in spec.items():
        require(isinstance(v, str) and v, "Supply nonempty reasons for marker tokens")
        t = token(k)
        require(t not in result or result[t] == v, "Ambiguous marker: " + k)
        result[t] = v
    return result


def measure(prepared, rule, role, pair, unit_problem, metric_known):
    """Return candidate, parsed source number, state, reasons, transformation."""
    s = token(prepared)
    reasons = []
    if not metric_known:
        reasons.append("unknown_metric")
    if role is None:
        reasons.append("unknown_role")
    use_unit = role not in ("count", "plain")
    if use_unit and unit_problem:
        reasons.append(unit_problem)
    missing = markers(rule.get("missing", {}))
    invalid = markers(rule.get("invalid", {}))
    require(not set(missing) & set(invalid), "Same token mapped as missing and invalid")
    if rule.get("numeric_markers"):
        # Numeric sentinels refer to source magnitude, never transformed magnitude.
        table = {}
        for kind, lut in (("missing", missing), ("invalid", invalid)):
            for key, reason in lut.items():
                try:
                    if not re.fullmatch(
                        r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", key
                    ):
                        continue
                    marker = coefficient(key)
                except (InvalidOperation, ValueError):
                    continue
                require(
                    marker not in table or table[marker] == (kind, reason),
                    "Ambiguous numeric marker",
                )
                table[marker] = (kind, reason)
        try:
            hit = table.get(number(s, rule))
        except InvalidOperation:
            hit = None
        if hit:
            kind, reason = hit
            require(
                (s not in missing or (kind, reason) == ("missing", missing[s]))
                and (s not in invalid or (kind, reason) == ("invalid", invalid[s])),
                "Ambiguous sentinel",
            )
            return "", "", kind, reasons + [kind + ":" + reason], ""
    if s in missing or (not s and s not in invalid):
        reasons.append("missing:" + missing.get(s, "blank"))
        return "", "", "missing", reasons, ""
    if s in invalid:
        return "", "", "invalid", reasons + ["invalid:" + invalid[s]], ""
    if s.startswith(("<", ">", "≤", "≥")):
        return "", "", "censored", reasons + ["censored:" + s], ""
    try:
        x = number(s, rule)
    except InvalidOperation:
        return "", "", "invalid", reasons + ["bad_number"], ""
    if reasons:
        return "", str(x), "invalid", reasons, ""
    a, b = pair if use_unit else (D(1), D(0))
    if role == "spread":
        a, b = abs(a), D(0)
    y = x if (a, b) == (1, 0) else x * a + b
    if not y.is_finite():
        raise ArithmeticError("Nonfinite conversion")
    formula = f"x*{a}+{b}"
    fails = range_failures(y, rule)
    if fails:
        flagged = rule.get("range_action") == "flag"
        return (
            str(y) if flagged else "",
            str(x),
            "flag" if flagged else "out_of_range",
            fails,
            formula + "=" + str(y),
        )
    alerts = [
        k + "=" + str(rule[k])
        for k, op in (("warn_min", D.__lt__), ("warn_max", D.__gt__))
        if k in rule and op(y, coefficient(rule[k]))
    ]
    return str(y), str(x), "flag" if alerts else "ok", alerts, formula


def build_row(i, line, raw, p, compiled, nums):
    row, events, holds, sig = raw.copy(), [], [], {}

    def event(
        col, kind, prepared, state, reasons, rule="", metric="", role="", parsed="", formula=""
    ):
        events.append(
            {
                "record": i,
                "field": col,
                "kind": kind,
                "raw": raw[col],
                "prepared": prepared,
                "parsed": parsed,
                "canonical": row[col],
                "state": state,
                "reasons": reasons,
                "rule": rule,
                "metric": metric,
                "role": role,
                "formula": formula,
            }
        )

    for col, s in raw.items():
        value = normalize(s, p.get("normalize", {}).get(col, []))
        value = p.get("aliases", {}).get(col, {}).get(value, value)
        require(isinstance(value, str), "Alias replacements must be strings")
        reasons = []
        if col in p.get("timestamps", {}) and value:
            try:
                dt = datetime.strptime(value, p["timestamps"][col])
                if dt.tzinfo is None:
                    raise ValueError("missing offset")
                value = dt.astimezone(timezone.utc).isoformat()
            except ValueError:
                reasons.append("ambiguous_time")
        if col in p.get("allowed", {}) and value not in p["allowed"][col]:
            reasons.append("unknown_label")
        if reasons and p.get("label_action", "review") == "review":
            holds.extend(reasons)
        row[col] = value
        if (s != value and col not in nums) or reasons:
            event(col, "text", value, "flag" if reasons else "edit", reasons, "columns/" + col)
    for j, g in enumerate(p["groups"]):
        metric = row[g["metric"]] if "metric" in g else g["fixed_metric"]
        spec = p["metrics"].get(metric)
        unit = row[g["unit"]] if "unit" in g else g["fixed_unit"]
        pair = compiled.get(metric, {}).get(token(unit))
        problem = (
            None
            if pair
            else (
                "unknown_metric"
                if spec is None
                else ("unknown_unit" if token(unit) else "missing_unit")
            )
        )
        roles = {
            col: (r["map"].get(row[r["column"]]) if isinstance(r, dict) else r)
            for col, r in g["values"].items()
        }
        ref = f"groups/{j};metrics/{metric}"
        basis = (
            (spec or {})
            .get("unit_basis", {})
            .get(token(unit), (spec or {}).get("basis", p.get("basis", "")))
        )
        if any(r not in ("count", "plain") for r in roles.values()):
            if problem and p.get("invalid_action", "review") == "review":
                holds.append(problem)
            if "unit" in g:
                col = g["unit"]
                row[col] = (
                    spec["canonical"]
                    if pair or (spec and p.get("unknown_unit_label") == "target")
                    else ""
                )
                event(
                    col,
                    "unit",
                    token(unit),
                    "invalid" if problem else "ok",
                    [problem] if problem else [],
                    ref,
                    metric,
                )
                if problem:
                    sig[col] = ("problem", unit)
        for col, role in roles.items():
            rule = rules_for(p, spec or {}, col, role)
            prepared = row[col]
            if raw[col] != prepared:
                rawtoken = token(raw[col])
                raw_state = measure(
                    raw[col],
                    rule,
                    role,
                    pair,
                    problem if problem != "unknown_metric" else None,
                    spec is not None,
                )
                require(
                    not any(
                        reason.startswith(("invalid:", "missing:", "censored:"))
                        for reason in raw_state[3]
                    )
                    or token(prepared) == rawtoken,
                    "Cannot rewrite a source marker at " + col,
                )
            value, x, state, why, formula = measure(
                prepared,
                rule,
                role,
                pair,
                problem if problem != "unknown_metric" else None,
                spec is not None,
            )
            row[col] = value
            event(col, "value", token(prepared), state, why, ref, metric, role or "", x, formula)
            uses_unit = role not in ("count", "plain")
            events[-1].update(
                unit_in=unit if uses_unit else "",
                unit_out=spec["canonical"]
                if uses_unit and (pair or (spec and p.get("unknown_unit_label") == "target"))
                else "",
                unit_changed=bool(uses_unit and pair and unit != spec["canonical"]),
                basis=basis,
                group_index=j,
                unit_field=g.get("unit", ""),
                unit_raw=raw[g["unit"]] if "unit" in g else g["fixed_unit"],
                limits={
                    k: rule[k] for k in sorted((LIMITS | {"warn_min", "warn_max"}) & set(rule))
                },
            )
            if state == "out_of_range":
                review = rule.get("range_action", "review") == "review"
            elif state == "missing":
                review = p.get("missing_action") == "review" or (
                    any(t in why for t in ("unknown_metric", "unknown_role"))
                    and p.get("invalid_action", "review") == "review"
                )
            else:
                review = (
                    state in ("invalid", "censored")
                    and p.get("invalid_action", "review") == "review"
                )
            if review:
                holds.extend([col + ":" + t for t in why])
            if value:
                sig[col] = ("number", D(value), state)
            elif state == "missing":
                sig[col] = ("missing", tuple(why))
            else:
                sig[col] = ("invalid", raw[col], unit, tuple(why))
    for seq in p.get("order", []):
        pairs = [(c, D(row[c])) for c in seq if row[c]]
        for (a, x), (b, y) in pairwise(pairs):
            if x > y:
                reason = f"order:{a}>{b}"
                event(a, "order", row[a], "flag", [reason], "order/" + "<=".join(seq))
                if p.get("order_action", "review") == "review":
                    holds.append(reason)
    key = tuple(row[c] for c in p["key"])
    broken = False
    for c in p["key"]:
        if not row[c].strip() or row[c] in p.get("key_missing", []):
            broken = True
            event(c, "key", row[c], "invalid", ["incomplete_key"], "key/" + c)
            if p.get("key_action", "review") == "review":
                holds.append("incomplete_key")
    signature = tuple(
        (c, sig.get(c, ("text", v))) for c, v in row.items() if c not in p.get("ignore", [])
    )
    return {
        "record": i,
        "line_end": line,
        "source_id": raw.get(p.get("source_id"), ""),
        "raw": raw,
        "row": row,
        "events": events,
        "key": key,
        "broken": broken,
        "signature": signature,
        "reasons": list(dict.fromkeys(holds)),
        "decision": "review" if holds else "keep",
        "group": "incomplete_key" if broken else "unique",
        "survivor": None,
        "output_record": None,
    }


def resolve(rows, p):
    """Compare whole normalized records; only order by trust if explicitly specified."""
    by_key, groups = defaultdict(list), []
    for r in rows:
        if not r["broken"]:
            by_key[r["key"]].append(r)
    for key, members in by_key.items():
        if len(members) < 2:
            continue
        same = defaultdict(list)
        exact = defaultdict(list)
        for r in members:
            same[r["signature"]].append(r["record"])
            exact[tuple(r["raw"].values())].append(r["record"])
        kind = "conflict" if len(same) > 1 else ("exact" if len(exact) == 1 else "equivalent")
        policy = p.get("conflicts", "review") if kind == "conflict" else p.get("duplicates", "keep")
        good = [r for r in members if r["decision"] == "keep"]
        winner = None
        if policy == "collapse" and good:
            winner = good[0]
            if "duplicate_priority" in p:
                col, order = p["duplicate_priority"]
                if all(r["row"][col] in order for r in good):
                    winner = min(good, key=lambda r: order.index(r["row"][col]))
                else:
                    winner, policy = None, "review"
        if policy == "priority":
            col, order = p["priority"]
            # Only resolve a fully ranked group with one unique best record.
            if all(r["row"][col] in order for r in members):
                rank = min(order.index(r["row"][col]) for r in members)
                top = [r for r in members if r["row"][col] == order[rank]]
                ok_tie = (
                    p.get("duplicates") == "collapse"
                    and p.get("duplicate_priority") == p["priority"]
                    and len({r["signature"] for r in top}) == 1
                    and all(r["decision"] == "keep" for r in top)
                )
                if (len(top) == 1 or ok_tie) and top[0]["decision"] == "keep":
                    winner = top[0]
            if not winner:
                policy = "review"
        for r in members:
            r["group"] = kind
            if winner is not None:
                r["survivor"] = winner["record"]
                if r is not winner and r["decision"] == "keep":
                    r["decision"] = (
                        "duplicate"
                        if kind != "conflict"
                        or (
                            p.get("duplicates") == "collapse"
                            and r["signature"] == winner["signature"]
                        )
                        else "superseded"
                    )
                    r["reasons"].append(kind + ":" + policy)
            elif policy == "review":
                r["decision"] = "review"
                r["reasons"].append(kind + ":review")
            elif policy == "keep":
                r["reasons"].append(kind + ":retained")
        compared = [dict(r["signature"]) for r in members]
        varying = [c for c in compared[0] if len({s[c] for s in compared}) > 1]
        format_only = [
            c for c in compared[0] if c not in varying and len({r["raw"][c] for r in members}) > 1
        ]
        groups.append(
            {
                "key": key,
                "kind": kind,
                "policy": policy,
                "rank": p.get("priority")
                if policy == "priority"
                else (p.get("duplicate_priority") if policy == "collapse" else None),
                "varying_fields": varying,
                "equivalent_representations": format_only,
                "source_ids": [r["source_id"] for r in members],
                "records": [r["record"] for r in members],
                "exact_clusters": [v for v in exact.values() if len(v) > 1],
                "equal_clusters": [v for v in same.values() if len(v) > 1],
                "survivor": winner["record"] if winner else None,
            }
        )
    kept = []
    for r in rows:
        if r["decision"] == "keep":
            kept.append(r["row"])
            r["output_record"] = len(kept)
    return kept, groups


def clean(header, records, p):
    """records is a sequence of (physical_end_line, dict_of_strings) pairs."""
    compiled, nums = compile_plan(header, p)
    require(records, "No data records")
    with localcontext() as ctx:
        ctx.prec = 160
        ctx.traps[Inexact] = True
        result = [
            build_row(i, line, row, p, compiled, nums) for i, (line, row) in enumerate(records, 1)
        ]
        kept, groups = resolve(result, p)
    events = [e for r in result for e in r["events"]]
    lineage = [
        {k: v for k, v in r.items() if k not in ("row", "raw", "signature", "events", "broken")}
        for r in result
    ]
    return kept, events, lineage, groups
