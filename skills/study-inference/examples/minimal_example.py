"""最小调用示例：合成演示数据，仅说明接口，不是正式案例结果。

运行方式（在技能目录下）：python examples/minimal_example.py
依赖：仅使用根目录 infer.py 所需的 numpy 与 scipy。
"""
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL))

from infer import adjust, contrast, one_way  # noqa: E402

# 输入：三组合成观测值（自建演示数据，不代表任何正式案例）
control = [12.1, 11.8, 12.5, 11.9, 12.2]
treatment = [14.2, 13.9, 14.8, 14.1, 13.7]
third = [10.9, 11.4, 11.1, 11.6, 11.2]
p_values = [0.04, 0.01, 0.03]

# 调用：双侧 Welch t（a_minus_b = mean(control) − mean(treatment)）、Holm 校正、单因素 ANOVA
welch = contrast(control, treatment)
holm = adjust(p_values, "holm")
anova = one_way([control, treatment, third])

print(json.dumps({
    "note": "示例输出：合成演示数据，仅说明接口，不是正式案例结果",
    "input": {
        "control": control,
        "treatment": treatment,
        "third_group": third,
        "p_values": p_values,
    },
    "welch_contrast": welch,
    "holm_adjusted_p": holm,
    "one_way_anova": anova,
}, ensure_ascii=False, indent=2))
