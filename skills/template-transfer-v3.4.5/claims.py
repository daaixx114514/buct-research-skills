"""Conservative review of unsupported scientific equivalences; no claim to understand all prose."""

import re, unicodedata
from rendercheck import norm

# Require a positive assertion, not merely simultaneous discussion of two terms.
RULES = [
    (
        "threshold_vs_slope",
        r"(?:检出限|检测限|LOD|定量限|检出浓度)[^。！？\n]{0,38}?(?:越低|越小|更低|更小)[，,，、 ]*(?:就|则|说明|意味着|因此)?(?:越灵敏|更灵敏|灵敏度(?:越|更)高)",
        "检出阈值和标定斜率是不同指标，需核查噪声、标定条件及斜率证据。",
    ),
    (
        "resolution_vs_detection",
        r"(?:检出限|定量限|最低可检浓度)[^。！？\n]{0,12}?(?:就是|等于|衡量的是|描述的是|由)(?:仪器|光谱|光学)?分辨(?:能力|率|本领)(?:决定)?",
        "区分信号的最小可分辨变化和被测量的检出阈值，说明换算依据。",
    ),
    (
        "correlation_vs_cause",
        r"(?:相关性|线性相关|相关系数|相关关系)[^。！？\n]{0,16}?(?:足以证明|就能证明|因而证明|直接证明|证实了)因果",
        "相关关系本身不能判定因果。核对控制变量和独立证据。",
    ),
    (
        "threshold_vs_equivalence",
        r"(?:无显著差异|差异不显著|未达显著)[，, ]*(?:就|已经|可|即可|所以|因此|即)?(?:证明|表明|说明|意味着)(?:两者|两组|二者)?(?:完全相同|相等|等效|一样)",
        "缺乏显著差异不等于已证明等效。",
    ),
    (
        "percent_vs_points",
        r"(?:百分比|百分率|相对变化率)(?:就是|等于|即是)(?:两者)?百分点",
        "区分百分点与相对变化，检查基准值。",
    ),
]
NEG = re.compile(
    r"并不|不代表|不得|不能|不可|没有|并非|不应|不等于|不意味着|不足以|误解|误认为|错误|不是|不能说|不一定"
)


def inspect_claims(pg, row):
    checks = []
    parts = [("claim", row.get("claim", "")), ("notes", pg.get("notes", ""))]
    parts.extend((str(x.get("id")), x.get("text", "")) for x in row.get("objects", []))
    for origin, body in parts:
        text = unicodedata.normalize("NFKC", body)
        for sentence in re.split(r"[。！？\n；;]", text):
            for tag, regex, why in RULES:
                m = re.search(regex, sentence, re.I)
                if not m or NEG.search(sentence[max(0, m.start() - 12) : m.end()]):
                    continue
                checks.append(
                    dict(rule=tag, source=origin, excerpt=m[0][:110], review=why)
                )
    row["claim_checks"] = checks
    # A specific supported exception can be documented, never silently accepted.
    approved = pg.get("reviewed_claims", {})
    warnings = []
    for finding in checks:
        record = approved.get(finding["rule"]) if isinstance(approved, dict) else None
        if (
            isinstance(record, dict)
            and all(
                isinstance(record.get(k), str) and record[k].strip()
                for k in ("reason", "source", "excerpt")
            )
            and finding["excerpt"] == record["excerpt"]
            and row.get("refs")
        ):
            finding["author_review"] = record
        else:
            warnings.append(
                finding["rule"] + " " + finding["excerpt"] + " — " + finding["review"]
            )
    return list(dict.fromkeys(warnings))
