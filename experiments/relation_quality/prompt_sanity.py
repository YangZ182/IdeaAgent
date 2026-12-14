"""Sanity-check judge_pair on obviously-related synthetic pairs.

Distinguishes "prompt too conservative / broken" from "the 6 real cards are
genuinely unrelated". Four hand-written cases, one per relation, each expected
to yield at least one edge in the labelled direction.
"""

import json
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT / "src"))
sys.path.insert(0, str(APP_ROOT / "experiments"))
from _eval_common import complete  # noqa: E402
from ideaagent.idea_graph.relations import judge_pair  # noqa: E402

CASES = [
    ("refinement",
     {"meeting_id": "s-a", "idea": "研究通用遥控器兼容性：预置协议库无法覆盖非标老设备，需要引入学习模式。"},
     {"meeting_id": "s-b", "idea": "在学习模式方向上进一步聚焦：把学习流程压缩为单次按键即可录入非标设备的码库，以降低首次配置成本。"}),
    ("objection",
     {"meeting_id": "s-c", "idea": "假设学习模式能够覆盖所有非标设备，并据此对外承诺兼容范围。"},
     {"meeting_id": "s-d", "idea": "质疑该假设：部分设备使用滚动码或加密协议，学习模式无法捕获，兼容性承诺因此不成立。"}),
    ("method_transfer",
     {"meeting_id": "s-e", "idea": "可穿戴手环与手套的关节角误差未知，无法判断消费级设备对机器人驱动的保真度。"},
     {"meeting_id": "s-f", "idea": "把骨架动作识别中已有的标定与角度估计方法迁移过来，用于量化消费级可穿戴设备的关节角误差。"}),
    ("dependency",
     {"meeting_id": "s-g", "idea": "需要判断学习模式与预置协议库哪个更值得优先投入。"},
     {"meeting_id": "s-h", "idea": "该判断的前提是先建立协议库覆盖度的基准测试集与学习成功率指标，否则两种路线无法比较。"}),
]


def main():
    for label, first, second in CASES:
        try:
            edges = judge_pair(first, second, complete)
            print(f"[{label}] {json.dumps(edges, ensure_ascii=False)}")
        except Exception as exc:  # noqa: BLE001
            print(f"[{label}] ERROR {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
