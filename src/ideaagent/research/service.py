"""Meeting-scoped orchestration with injected storage and pipeline functions."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any


def finish_research_workflow(
    folder: Path,
    chunks: list[dict],
    plan: Any,
    *,
    generate_result: Callable[..., bool],
    refresh_speakers: Callable[[Path], Any],
    publish_status: Callable[[Path, str, str], Any],
    log_matching_failure: Callable[[], None],
) -> None:
    """Generate one meeting result and publish its final meeting-scoped status."""
    if plan.tasks:
        publish_status(folder, "running", "正在执行调研计划…")
    progress = lambda phase, message: publish_status(folder, phase, message)
    partial = generate_result(folder, chunks, plan, progress=progress)
    try:
        refresh_speakers(folder)
    except Exception:
        log_matching_failure()
    phase = "partial" if partial else "done"
    message = "部分完成，详见侧栏和报告中的调研状态。" if partial else "处理完成。"
    publish_status(folder, phase, message)


def run_research_workflow(
    folder: Path,
    chunks: list[dict],
    *,
    clarification_state: Callable[[Path], dict],
    user_answers: Callable[[Path], dict],
    publish_status: Callable[[Path, str, str], Any],
    plan_research: Callable[..., Any],
    collect_clarifications: Callable[[Path, Any], tuple[list, list, bool]],
    save_json: Callable[[Path, Any], None],
    finish_research: Callable[[Path, list[dict], Any], None],
    max_questions: int,
) -> None:
    """Run planning, pause before retrieval, then resume with explicit answers."""
    state = clarification_state(folder)
    answers = user_answers(folder)["answers"]
    defaults = [question["question"] for question in state["questions"] if question["defaulted"]]
    allow_questions = len(state["questions"]) < max_questions
    publish_status(folder, "running", "正在根据已确认信息制定调研计划…")
    plan = plan_research(chunks, answers, defaults, allow_questions)
    pending, overflow, had_user_tasks = collect_clarifications(folder, plan)
    if pending:
        save_json(folder / "input.json", chunks)
        publish_status(folder, "waiting_user", f"有 {len(pending)} 个问题需要确认后再检索。")
        return
    if had_user_tasks:
        final_defaults = list(dict.fromkeys([*defaults, *overflow]))
        plan = plan_research(chunks, answers, final_defaults, False)
    finish_research(folder, chunks, plan)

