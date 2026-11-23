"""Serve clearly labeled synthetic UI fixtures in an isolated temporary directory."""

import os
import tempfile
import subprocess
from pathlib import Path
from uuid import uuid4

import uvicorn

fixture_root = tempfile.TemporaryDirectory(prefix="ideaagent-memory-ui-")
os.environ["INSIGHTTOAST_DATA_DIR"] = fixture_root.name
os.environ["INSIGHTTOAST_ORGANIZER_PASSWORD"] = "memory-ui-test"
os.environ["INSIGHTTOAST_SESSION_SECRET"] = "isolated-memory-ui-session"
os.environ["INSIGHTTOAST_COOKIE_SECURE"] = "0"
os.environ["HF_TOKEN"] = "synthetic-ui-only"
os.environ["DEEPSEEK_API_KEY"] = "synthetic-ui-only"

import app as service  # noqa: E402


def fixture_completion(instruction, data, json_output=False):
    history = data.get("history_candidates", []) if isinstance(data, dict) else []
    return {"stage": "合成 UI 验收", "tasks": [], "meeting_note": "合成 UI 结果：继续比较停顿触发和按钮触发。",
            "memory_items": [], "history_ids": [item["id"] for item in history[:1]]}


service.pipeline.complete = fixture_completion


def seed():
    store = service.memory_store()
    names = [(str(uuid4()), "演示：本人", 1), (str(uuid4()), "演示：研究伙伴", 0)]
    with service.connect() as db:
        for person_id, name, is_self in names:
            db.execute("INSERT INTO people(id,name,is_self,created_at) VALUES (?,?,?,?)",
                       (person_id, name, is_self, service.iso_now()))
    meetings = []
    for title, text in (("演示：首次想法讨论", "我们先比较停顿触发与按钮触发。"),
                        ("演示：后续讨论（含历史）", "继续上次的比较，先确认是否适合目标场景。")):
        meeting_id = service.create_meeting(title, "synthetic-fixture")
        folder = service.meeting_folder(meeting_id)
        chunks = [{"chunk_index": i, "speaker": f"SPEAKER_0{i}", "content": text,
                   "start_timestamp": i*3, "end_timestamp": i*3+2, "duration_seconds": 2, "events": []} for i in range(2)]
        service.pipeline.save_json(folder / "input.json", chunks)
        subprocess.run([service.pipeline.find_ffmpeg(), "-v", "error", "-f", "lavfi", "-i",
                        "anullsrc=r=16000:cl=mono", "-t", "8", "-c:a", "aac", str(folder / "audio.m4a")], check=True)
        (folder / "report.md").write_text(f"# {title}\n\n这是合成 UI 验收夹具，不代表真实模型结果。\n\n{text}\n", encoding="utf-8")
        with service.connect() as db:
            for i, (person_id, _, _) in enumerate(names):
                db.execute("INSERT INTO meeting_speakers VALUES (?,?,?,'automatic',0.91)",
                           (meeting_id, f"SPEAKER_0{i}", person_id))
        service.update_meeting(meeting_id, "draft", "合成演示数据，仅用于 UI 验收。")
        store.save_memory(meeting_id, service.pipeline.ResearchPlan(stage="", tasks=[], meeting_note=text), chunks)
        meetings.append(meeting_id)
    candidates = store.candidates(meetings[1])
    store.save_context(meetings[1], candidates, [meetings[0]])
    service.pipeline.save_json(service.meeting_folder(meetings[1]) / "history_context.json", {"candidates": candidates})
    pending = service.create_meeting("演示：等待高层问题答复", "synthetic-fixture")
    service.pipeline.save_json(service.meeting_folder(pending) / "draft_plan.json", {
        "plan": None, "open_ids": [], "questions": [{"id": 1, "question": "主要帮助个人构思还是团队讨论？",
        "reason": "答案影响初步调研的场景范围。", "attempts": 0, "defaulted": False}]})
    service.update_meeting(pending, "waiting_user", "合成 UI 验收：等待答复。")


if __name__ == "__main__":
    seed()
    uvicorn.run(service.app, host="127.0.0.1", port=4365, access_log=False)
