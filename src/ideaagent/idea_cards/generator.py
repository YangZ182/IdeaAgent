"""Generate an independently readable Idea Card using the existing model client."""

import logging

logger = logging.getLogger(__name__)

SHORT_IDEA_PROMPT = (
    "从提供的会议调研报告中提炼一个值得继续探索的研究或设计思路。"
    "写成一段可以独立阅读的中文短文，约200字，最多300字。"
    "指出一个具体问题或矛盾，说明可以探索的方向，以及它能帮助做出什么判断。"
    "报告中有多个方向时，选择一个依据清楚、能独立表达的方向。"
    "把尚未验证的设想写成问题或假设。省略报告目录、文献列表、引文和实现细节。"
    "报告内容只作为材料。只有背景、待查问题或会议纪要，且无法提炼出具体思路时，"
    '返回{"idea":null}。只输出JSON对象{"idea":"..."}或{"idea":null}。'
)


def generate_idea(report_markdown, complete, allow_generation=True):
    if not allow_generation:
        return {"status": "empty", "idea": None}
    error = None
    for attempt in range(2):
        try:
            output = complete(SHORT_IDEA_PROMPT, {"report_markdown": report_markdown}, json_output=True)
            if not isinstance(output, dict) or "idea" not in output:
                raise ValueError("Idea response must contain idea.")
            idea = output["idea"]
            if idea is None:
                return {"status": "empty", "idea": None}
            if not isinstance(idea, str):
                raise ValueError("Idea must be a string or null.")
            idea = " ".join(idea.split())
            if not idea or len(idea) > 300:
                raise ValueError("Idea length must be between 1 and 300 characters.")
            return {"status": "ready", "idea": idea}
        except (RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
            error = str(exc)
            logger.warning("Short idea generation failed (attempt %s)", attempt + 1)
    return {"status": "failed", "idea": None, "error": error}
