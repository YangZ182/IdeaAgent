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



def plan_meeting_ideas(folder, chunks, *, complete, answers=None, default_questions=None,
                       allow_user_questions=True, history=None, people=None):
    """Keep extraction stable across clarification rounds and plan each idea on full text."""
    import hashlib
    import json
    from ideaagent.idea_cards.extractor import extract_ideas, PROMPT_VERSION
    from ideaagent.models import IdeaExtraction, ResearchPlan
    from ideaagent.research.pipeline import plan_research

    digest = hashlib.sha256(json.dumps([{k: v for k, v in c.items() if k != "events"}
        for c in chunks], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    path = folder / "ideas.json"
    cache = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if cache.get("transcript_hash") == digest and cache.get("prompt_version") == PROMPT_VERSION:
        extraction = IdeaExtraction.model_validate(cache["extraction"])
    else:
        for attempt in range(2):
            try:
                extraction = extract_ideas(str(folder.name), chunks, complete)
                break
            except (RuntimeError, ValueError, TypeError, KeyError):
                if attempt:
                    raise
        payload = {"transcript_hash": digest, "prompt_version": PROMPT_VERSION,
                   "extraction": extraction.model_dump()}
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)
    combined = ResearchPlan(stage="多 Idea 调研", tasks=[], idea_mode=True)
    for idea in extraction.ideas:
        for attempt in range(2):
            try:
                plan = plan_research(chunks, answers, default_questions, allow_user_questions,
                    history=history, people=people, complete=complete, target_idea=idea,
                    confirmed_facts=[fact.model_dump() for fact in extraction.confirmed_facts])
                break
            except (RuntimeError, ValueError, TypeError, KeyError) as error:
                if attempt:
                    combined.ideas.append({"idea": idea.model_dump(), "status": "failed", "error": str(error)})
                    plan = None
        if plan is None:
            continue
        aliases = {t.id: len(combined.tasks) + i for i, t in enumerate(plan.tasks, 1)}
        for task in plan.tasks:
            task.id = aliases[task.id]
            task.depends_on = [aliases[value] for value in task.depends_on]
            task.idea_id = idea.idea_id
        combined.tasks.extend(plan.tasks)
        combined.ideas.append({"idea": idea.model_dump(), "status": "ready", "stage": plan.stage,
                               "assumptions": plan.assumptions})
        combined.history_ids = list(dict.fromkeys(combined.history_ids + plan.history_ids))[:5]
        combined.memory_items.extend(item for item in plan.memory_items if item not in combined.memory_items)
    combined.meeting_note = "\n".join(i.description for i in extraction.ideas)[:300]
    return combined


def generate_idea_reports(folder, chunks, plan, *, generate_result, card_store,
                          report_revision, history=None, progress=None):
    """Reuse the research executor independently and publish one versioned card collection."""
    import copy
    import json
    from ideaagent.models import ResearchPlan

    class CardResult:
        result = None

        def save(self, meeting_id, revision, result):
            self.result = result

    def save(path, value):
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)

    cards, reports, research = [], [], []
    partial = False
    for chunk in chunks:
        chunk["events"] = []
    for item in plan.ideas:
        idea = item["idea"]
        record = {"idea_id": idea["idea_id"], "title": idea["title"],
                  "description": idea["description"], "evidence_ids": idea["evidence_ids"]}
        if item["status"] == "failed":
            cards.append({**record, "status": "failed", "idea": None, "error": item["error"]})
            reports.append(f"## {idea['title']}\n\n规划未完成，请重试。")
            partial = True
            continue
        subfolder = folder / "ideas" / idea["idea_id"]
        subfolder.mkdir(parents=True, exist_ok=True)
        subplan = ResearchPlan(stage=item["stage"], assumptions=item["assumptions"],
            meeting_note=idea["description"], tasks=[t for t in plan.tasks if t.idea_id == idea["idea_id"]],
            history_ids=plan.history_ids)
        local_chunks = copy.deepcopy(chunks)
        for chunk in local_chunks:
            chunk["events"] = []
        sink = CardResult()
        try:
            unfinished = generate_result(subfolder, local_chunks, subplan, history=history,
                progress=progress, card_store=sink, report_revision=report_revision, save_input=False)
            result = sink.result or {"status": "failed", "idea": None, "error": "卡片生成未完成。"}
            partial = partial or unfinished or result["status"] == "failed"
            text = (subfolder / "report.md").read_text(encoding="utf-8")
            reports.append(f"## {idea['title']}\n\n" + text)
            detail = json.loads((subfolder / "research.json").read_text(encoding="utf-8"))
            research.append({"idea_id": idea["idea_id"], **detail})
            for source, target in zip(local_chunks, chunks):
                target["events"].extend(source.get("events", []))
        except RuntimeError as error:
            result = {"status": "failed", "idea": None, "error": str(error)}
            partial = True
            reports.append(f"## {idea['title']}\n\n调研未完成，请重试。")
        cards.append({**record, **result})
    markdown = "# 会议 Idea 调研报告\n\n" + ("\n\n".join(reports) or "本场未识别到可独立验证的 Idea。")
    stored = card_store.save_many(str(folder.name), report_revision, cards)
    save(folder / "report.json", {"report_markdown": markdown, "ideas": stored})
    save(folder / "research.json", {"ideas": research, "tasks": [t for item in research for t in item["tasks"]]})
    save(folder / "input.json", chunks)
    (folder / "report.md").write_text(markdown, encoding="utf-8")
    return partial
