"""完整流程最小示例：合成工单 → 清洗与描述统计 → Welch 对比 → result.json。

用法（在技能目录下）：
    python examples/pipeline_example.py --out <工作区之外的空输出目录>

数据全部来自 examples/sample_case/ 的合成演示值，仅说明接口与完整使用流程，
不是正式案例结果。
"""
import argparse
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL))

from audit import Run, check_summary, read, summarize  # noqa: E402
from infer import contrast  # noqa: E402

CASE = Path(__file__).resolve().parent / "sample_case"


def main():
    parser = argparse.ArgumentParser(description="合成演示工单的最小完整流程示例")
    parser.add_argument("--out", required=True, help="空输出目录（不要位于 case 目录内）")
    args = parser.parse_args()

    run = Run(CASE, args.out, __file__)
    data = run.begin(read(run.snapshot("measurements.csv")), "measurements.csv")
    run.numeric(data, "value", missing=("",))
    data = run.clean(data)

    summary = run.table("summary.csv", summarize(data, ["group"], ["value"]))
    check = check_summary(data, ["group"], ["value"], summary)
    if not check["match"]:
        raise ValueError("summary check failed")

    control = data.loc[data["group"] == "control", "value"].dropna().astype(float).tolist()
    treatment = data.loc[data["group"] == "treatment", "value"].dropna().astype(float).tolist()
    welch = contrast(control, treatment)

    result = {
        "case_id": run.id,
        "status": "example_only",
        "summary": summary.to_dict("records"),
        "contrast": welch,
        "notes": ["示例数据：合成演示值，仅说明接口与完整使用流程，不是正式案例结果"],
    }
    run.finish(
        result,
        required=["case_id", "status", "summary", "contrast", "notes"],
        artifacts=["summary.csv", "clean.csv"],
    )
    print(json.dumps({
        "out": str(run.out),
        "case_id": run.id,
        "status": result["status"],
        "n": welch["n"],
        "a_minus_b": welch["a_minus_b"],
        "note": "示例输出：合成演示数据，仅说明接口，不是正式案例结果",
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
