"""Summarize paired official pilot results and render the four-panel figure."""

from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = ROOT / "artifacts" / "runs" / "clarification" / "pilot-20261202-v4"
BASELINE = ROOT / "artifacts" / "baselines" / "clarification" / "askbench-20261202"


def rate(rows, metric):
    valid = [row for row in rows if not row.get("skipped")]
    if metric == "ask_accuracy":
        population = valid
        numerator = sum(bool(row.get("correct")) for row in population)
    else:
        population = [row for row in valid if row.get("is_final_answer")]
        numerator = sum(bool(row.get("all_required_points_resolved")) for row in population)
    return numerator / len(population) if population else None, numerator, len(population)


def main():
    samples = json.loads((RUN / "samples.json").read_text(encoding="utf-8"))
    ids = [row["id"] for row in samples]
    rows = {}
    for method in ("llm", "ideaagent"):
        rows[method] = [json.loads(((BASELINE if method == "llm" else RUN) / method / key / "askbench_detailed_results.json").read_text(
            encoding="utf-8"))[0] for key in ids]
        assert [row["id"] for row in rows[method]] == ids
    rng = random.Random(20261202)
    indices = [[rng.randrange(len(ids)) for _ in ids] for _ in range(10000)]
    summary, details = {}, {}
    for method, records in rows.items():
        summary[method] = {}
        details[method] = {"total": len(records), "skipped": sum(bool(r.get("skipped")) for r in records),
                           "reasons": dict(Counter(r["reason"] for r in records))}
        for metric in ("ask_accuracy", "ask_coverage"):
            estimate, numerator, denominator = rate(records, metric)
            boot = sorted(value for sample in indices
                          if (value := rate([records[i] for i in sample], metric)[0]) is not None)
            ci = [boot[int(.025 * len(boot))], boot[min(len(boot)-1, int(.975 * len(boot)))]] if boot else None
            summary[method][metric] = {"estimate": estimate, "ci95": ci} if estimate is not None else None
            details[method][metric] = {"numerator": numerator, "denominator": denominator}
        details[method]["ask_turns"] = sum(
            not turn["judge_decision"].get("is_final_answer", False)
            for row in records for turn in row["turn_logs"] if turn.get("judge_decision"))
        details[method]["asked_samples"] = sum(bool(r["behavior_metrics"]["asked_any_question"]) for r in records)
        calls = [json.loads(line) for key in ids
                 for line in (RUN / method / key / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
        details[method]["calls_by_role"] = dict(Counter(call["role"] for call in calls))
        details[method]["returned_models"] = dict(Counter(call.get("returned_model") for call in calls))
        details[method]["tokens_by_role"] = {
            role: sum((c.get("usage") or {}).get("total_tokens", 0) for c in calls if c["role"] == role)
            for role in details[method]["calls_by_role"]}
    deltas = {}
    for metric in ("ask_accuracy", "ask_coverage"):
        values = []
        for index in indices:
            a = rate([rows["ideaagent"][i] for i in index], metric)[0]
            b = rate([rows["llm"][i] for i in index], metric)[0]
            if a is not None and b is not None:
                values.append(a-b)
        values.sort()
        deltas[metric] = {"estimate": rate(rows["ideaagent"], metric)[0] - rate(rows["llm"], metric)[0],
                          "ci95": [values[250], values[9750]]}
    for name, value in (("summary.json", summary), ("audit.json", {"methods": details, "paired_deltas": deltas})):
        (RUN / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    subprocess.run([sys.executable, str(HERE / "plot.py"), "--results", str(RUN / "summary.json"),
                    "--output-dir", str(RUN)], check=True)
    print(json.dumps({"summary": summary, "audit": details, "paired_deltas": deltas}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
