"""Build a flat, source-addressable ledger. Check delivered numbers with rational arithmetic."""

import re
from collections import Counter, defaultdict
from decimal import Decimal as D
from fractions import Fraction as Q

from engine import require, token
from qc import dump, encode_csv, read_table

COLUMNS = """record source_id line_start line_end key field metric role raw_value raw_unit
prepared parsed scale offset converted_value target_unit limits state flags decision group
survivor survivor_id output_record final_value final_unit rule basis""".split()


def mapping(plan, e):
    """A second implementation starts from the declared map, not the logged formula."""
    if e["role"] in ("count", "plain"):
        return 1, 0
    m = plan["metrics"].get(e["metric"])
    if not m or not e["role"]:
        return None
    units = {token(u): pair for u, pair in m["units"].items()}
    if not plan.get("unit_whitelist"):
        units[token(m["canonical"])] = [1, 0]
    pair = units.get(token(e["unit_in"]))
    if not pair:
        return None
    a, b = map(lambda x: D(str(x)), pair)
    if e["role"] == "spread":
        a, b = a.copy_abs(), 0
    require(e["unit_out"] == m["canonical"], "Incorrect canonical unit")
    return a, b


def witness(plan, e, actual):
    pair = mapping(plan, e)
    allowed = e["state"] in ("ok", "flag")
    require(allowed == bool(e["canonical"]), "Inconsistent numeric state")
    if "unknown_unit" in e["reasons"] or "missing_unit" in e["reasons"]:
        require(pair is None and not allowed, "Unrecognized unit was treated as a measurement")
    require(actual is None or actual == e["canonical"], "Output differs from cell decision")
    scaled = ""
    if allowed or e["state"] == "out_of_range":
        require(pair and e["parsed"] != "", "Number without source or conversion")
        a, b = pair
        scaled = e["canonical"] or e["formula"].rsplit("=", 1)[-1]
        z = Q(scaled)
        require(
            (z - Q(b)) / Q(a) == Q(e["parsed"]),
            f"Inverse conversion failed at {e['record']}:{e['field']}",
        )
        limits = e["limits"]
        hard = any(
            k in limits and test(z, Q(limits[k]))
            for k, test in (
                ("min", Q.__lt__),
                ("max", Q.__gt__),
                ("gt", Q.__le__),
                ("lt", Q.__ge__),
            )
        ) or (limits.get("integer", False) and z.denominator != 1)
        alert = any(
            k in limits and test(z, Q(limits[k]))
            for k, test in (("warn_min", Q.__lt__), ("warn_max", Q.__gt__))
        )
        require(
            (hard or alert) == (e["state"] != "ok"), "Mismatch between QC limits and numeric state"
        )
        require(hard or e["state"] != "out_of_range", "Incorrect range rejection")
    elif actual is not None:
        require(actual == "", "A source absence or invalid value was filled")
    return pair, scaled


def flat(x):
    return dump(x) if isinstance(x, (dict, list, tuple)) else x


def augment(plan, source, final, events, links, groups, q, files):
    raw = [r for _, r in source]
    by_rec = defaultdict(list)
    for e in events:
        by_rec[e["record"]].append(e)
    rows, flags_by_record = [], {}
    refs = defaultdict(set)
    classes = Counter()
    seen = Counter()
    transformations = defaultdict(Counter)
    blank_sources = defaultdict(Counter)
    active = Counter()
    previous = 1 + sum(len(re.findall(r"\r\n|\r|\n", k)) for k in raw[0])
    for link in links:
        i = link["record"]
        j = link["output_record"]
        out = final[j - 1] if j is not None else None
        winner = link["survivor"]
        if link["decision"] in ("superseded", "duplicate"):
            require(
                winner
                and links[winner - 1]["decision"] == "keep"
                and links[winner - 1]["key"] == link["key"]
                and winner != i,
                "Broken survivor link",
            )
        row_flags = set()
        if link["group"] != "unique":
            row_flags.add(link["group"])
        if link["decision"] != "keep":
            row_flags.add("row_" + link["decision"])
        for e in by_rec[i]:
            k = e["field"]
            row_flags.update(e["reasons"])
            if e["kind"] == "text" and e["raw"] != e["canonical"]:
                row_flags.add("text_edit:" + k)
            if e["kind"] != "value":
                continue
            flags = list(e["reasons"])
            v = out[k] if out is not None else None
            pair, scaled = witness(plan, e, v)
            unit = e["unit_raw"] if e["role"] not in ("count", "plain") else ""
            if e["raw"] != e["prepared"] or (e["parsed"] and e["prepared"] != e["parsed"]):
                flags.append("numeric_format")
            if unit != e["unit_in"] or token(unit) != unit:
                flags.append("unit_format")
            if pair and (pair[0] != 1 or pair[1] != 0):
                if scaled != "":
                    flags.append("unit_conversion")
            elif pair and unit != e["unit_out"]:
                flags.append("unit_alias")
            if out is not None and e["unit_field"] and e["role"] not in ("count", "plain"):
                require(out[e["unit_field"]] == e["unit_out"], "Unexpected final unit")
            row_flags.update(flags)
            classes[e["state"]] += 1
            seen[e["metric"], k, e["role"]] += 1
            cell = (e["metric"], k, e["role"])
            transformations[cell].update(set(flags))
            if v == "":
                blank_sources[cell][e["state"]] += 1
            if v not in ("", None):
                active[e["metric"], k, e["role"]] += 1
            rows.append(
                dict(
                    record=i,
                    source_id=link["source_id"],
                    line_start=previous + 1,
                    line_end=link["line_end"],
                    key=link["key"],
                    field=k,
                    metric=e["metric"],
                    role=e["role"],
                    raw_value=e["raw"],
                    raw_unit=unit,
                    prepared=e["prepared"],
                    parsed=e["parsed"],
                    scale=str(pair[0]) if pair else "",
                    offset=str(pair[1]) if pair else "",
                    converted_value=scaled,
                    target_unit=e["unit_out"],
                    limits=flat(e["limits"]),
                    state=e["state"],
                    flags=flags,
                    decision=link["decision"],
                    group=link["group"],
                    survivor=winner,
                    survivor_id=links[winner - 1]["source_id"] if winner else "",
                    output_record=j,
                    final_value=v,
                    final_unit=e["unit_out"] if out is not None else "",
                    rule=e["rule"],
                    basis=flat(e["basis"]),
                )
            )
        previous = link["line_end"]
        flags_by_record[i] = sorted(row_flags)
        for flag in row_flags:
            refs[flag].add(i)
    width = sum(len(g["values"]) for g in plan["groups"])
    require(
        len(rows) == len(source) * width
        and len({(r["record"], r["field"]) for r in rows}) == len(rows),
        "Missing or duplicated cell evidence",
    )
    files["ledger.csv"] = encode_csv(COLUMNS, rows)
    reread = read_table(files["ledger.csv"])[1]
    for (_, row), expected in zip(reread, rows, strict=True):
        require(
            all(row[k] == ("" if v is None else str(flat(v))) for k, v in expected.items()),
            "Ledger serialization drift",
        )
    files["flags.csv"] = encode_csv(
        ["record", "source_id", "key", "decision", "output_record", "flags"],
        [
            {
                **{k: link[k] for k in ("record", "source_id", "key", "decision", "output_record")},
                "flags": flags_by_record[link["record"]],
            }
            for link in links
        ],
    )
    counts = {k: q["dispositions"].get(k, 0) for k in ("keep", "duplicate", "superseded", "review")}
    q["balance"] = counts
    q["cells"] = {
        k: classes[k] for k in ("ok", "flag", "missing", "invalid", "out_of_range", "censored")
    }
    require(
        sum(counts.values()) == len(raw) and sum(q["cells"].values()) == len(rows),
        "Unbalanced totals",
    )
    q["records_by_flag"] = {
        f: {"n": len(rec), "records": sorted(rec)} for f, rec in sorted(refs.items())
    }
    q["rows_with_any_flag"] = sum(bool(fs) for fs in flags_by_record.values())
    q["inverse_checks"] = sum(r["converted_value"] != "" for r in rows)
    q["final_numeric"] = sum(active.values())
    q["final_empty"] = len(final) * width - q["final_numeric"]
    q["source_measurements"] = len(rows)
    q["unknown_metrics"] = sorted({r["metric"] for r in rows if r["metric"] not in plan["metrics"]})
    q["unused_metrics"] = sorted(set(plan["metrics"]) - {r["metric"] for r in rows})
    q["unit_crosswalk"] = []
    q["row_changes"] = {
        "retained_changed": sum(
            raw[link["record"] - 1] != final[link["output_record"] - 1]
            for link in links
            if link["output_record"]
        ),
        "retained_exact": sum(
            raw[link["record"] - 1] == final[link["output_record"] - 1]
            for link in links
            if link["output_record"]
        ),
        "not_retained": len(raw) - len(final),
    }
    q["by_state_and_decision"] = {
        state: {decision: 0 for decision in counts} for state in q["cells"]
    }
    for r in rows:
        q["by_state_and_decision"][r["state"]][r["decision"]] += 1
    unit_map = defaultdict(list)
    for r in rows:
        unit_map[
            tuple(r[k] for k in ("metric", "field", "raw_unit", "target_unit", "scale", "offset"))
        ].append(r)
    for key, rr in sorted(unit_map.items()):
        q["unit_crosswalk"].append(
            dict(
                zip(("metric", "field", "raw_unit", "target_unit", "a", "b"), key),
                source_cells=len(rr),
                calculated=sum(r["converted_value"] != "" for r in rr),
                delivered=sum(r["final_value"] not in ("", None) for r in rr),
                example_record=rr[0]["record"],
            )
        )
    lines = [
        "",
        "## 记录与测量核销",
        "",
        "、".join(f"{k} {v}" for k, v in counts.items()) + "。各去向均按来源行计。",
        f"共 {len(rows)} 个源测量格，其中 "
        + "、".join(f"{k} {v}" for k, v in q["cells"].items())
        + "。",
        f"成品测量格有数值 {q['final_numeric']} 个，空白 {q['final_empty']} 个。"
        f"按规则逆算了 {q['inverse_checks']} 个换算候选值，含判界后置空的候选值。",
        "",
        "### 指标与字段",
        "",
        "|指标|字段|角色|源格数|源缺失|越界置空或复核|报警候选|数值换算|成品格数|成品空白|成品数值|真零|",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    def esc(v):
        return str(v).replace("|", r"\|").replace("\r", " ").replace("\n", " ")

    for m in q["measurements"]:
        key = m["metric"], m["field"], m["role"]
        require(
            (seen[key], active[key]) == (m["source_cells"], m["final_numeric"]), "Metric mismatch"
        )
        states = m["states"]
        m["arithmetic_conversions"] = transformations[key]["unit_conversion"]
        m["unit_alias_cells"] = transformations[key]["unit_alias"]
        m["numeric_format_cells"] = transformations[key]["numeric_format"]
        m["final_blank_reasons"] = dict(blank_sources[key])
        m["final_blank"] = m["final_cells"] - m["final_numeric"]
        require(sum(m["final_blank_reasons"].values()) == m["final_blank"], "Unattributed blank")
        m["source_missing_rate"] = states.get("missing", 0) / m["source_cells"]
        values = [
            *key,
            seen[key],
            states.get("missing", 0),
            states.get("out_of_range", 0),
            states.get("flag", 0),
            m["arithmetic_conversions"],
            m["final_cells"],
            m["final_blank"],
            active[key],
            m["final_zero"],
        ]
        lines.append("|" + "|".join(map(esc, values)) + "|")
    if groups:
        lines += [
            "",
            "### 重复组的处置",
            "",
            "|业务键|来源 record|类别|差异列|策略|保留 record|",
            "|---|---|---|---|---|---|",
        ]
        for g in groups[:40]:
            lines.append(
                "|"
                + "|".join(
                    esc(x)
                    for x in (
                        dump(g["key"]),
                        dump(g["records"]),
                        g["kind"],
                        ", ".join(g["varying_fields"]) or "无",
                        g["policy"],
                        g["survivor"] or "见逐行去向",
                    )
                )
                + "|"
            )
        if len(groups) > 40:
            lines.append("仅展示前 40 组，完整候选、来源与去向见 groups.json 和 lineage.csv。")
    lines.extend(
        [
            "",
            "### 受影响的源行",
            "",
            "格式、换算、处置和问题标签可重叠。record 为源表数据序号，完整索引见 flags.csv。",
            "",
            "|标签|不同源行数|前 5 个 record|",
            "|---|---:|---|",
        ]
    )
    for f, idx in q["records_by_flag"].items():
        lines.append(f"|{esc(f)}|{idx['n']}|{', '.join(map(str, idx['records'][:5]))}|")
    lines += [
        "",
        "逐格复核见 ledger.csv。converted_value 是判界前候选，只有 output_record 非空的行进入成品。"
        "状态为 flag 的数值仍在候选中，是否交付由行去向决定。复核、冲突与限值须按原工单单独说明。",
        "",
    ]
    files["report.md"] += ("\n".join(lines)).encode("utf8")
