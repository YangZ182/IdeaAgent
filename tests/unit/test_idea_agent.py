import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException

import idea_agent as agent


# Synthetic transcript for testing only.
TRANSCRIPT = {"segments": [
    {"text": "We will study proactive prompts using pauses.", "start": 2, "end": 4, "speaker": "SPEAKER_00"},
    {"text": "Compare with prompts triggered by a button.", "start": 4, "end": 7, "speaker": "SPEAKER_01"},
    {"text": "Drop the heart rate route.", "start": 7, "end": 9, "speaker": "SPEAKER_00"},
]}
TASK = {"question": "Which dataset has pause annotations?", "reason": "To choose evaluation data",
        "routes": ["pause"], "evidence_ids": [0], "source_type": "web", "query": "public pause dataset"}


class CapturingTasks:
    def __init__(self):
        self.calls = []

    def add_task(self, function, *args):
        self.calls.append((function, args))


class ResearchWorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / str(uuid4())
        self.folder.mkdir()
        data_patch = patch.object(agent, "DATA_DIR", Path(folder.name))
        data_patch.start()
        self.addCleanup(data_patch.stop)
        agent.save_json(self.folder / "audio.json", TRANSCRIPT)
        self.chunks = agent.load_transcript(self.folder / "audio.json")

    def test_empty_plan_never_searches(self):
        with patch.object(agent, "complete", return_value={"stage": "", "tasks": []}) as llm:
            plan = agent.plan_research(self.chunks)
            with patch.object(agent, "execute_task") as execute:
                self.assertFalse(agent.generate_result(self.folder, self.chunks, plan))
                execute.assert_not_called()
            llm.assert_called_once()
        self.assertTrue(all(not chunk["events"] for chunk in self.chunks))

    def test_planning_prompt_stays_at_idea_and_early_feasibility_level(self):
        with patch.object(agent, "complete", return_value={"stage": "", "tasks": []}) as llm:
            agent.plan_research(self.chunks)
        instruction = llm.call_args.args[0]
        self.assertIn("组织研究想法并初步确认可行性", instruction)
        self.assertIn("不询问或检索具体实现细节", instruction)
        self.assertIn("最多输出5项任务", instruction)
        self.assertNotIn("实际可用 GPU", instruction)
        self.assertNotIn("显存要求", instruction)

    def test_synthesis_prompt_requests_content_based_title(self):
        entry = {"task_id": 1, "status": "done", "source_type": "web", "sources": [
            {"id": "s", "title": "Dataset", "url": "https://example.org/data", "summary": "Pause annotations"}]}
        review = {"idea_summary": "Compare proactive and manual prompts.",
                  "academic_context": "A dataset exists.", "feasibility": "Conditionally feasible.",
                  "decisive_gaps": ["Labels are missing."], "recommended_path": ["Audit labels."]}
        with patch.object(agent, "complete", return_value={"review": review, "suggestions": []}) as llm:
            agent.synthesize_research("design", [entry])
        self.assertIn("review.title", llm.call_args.args[0])
        self.assertIn("概括本场调研主题或核心判断", llm.call_args.args[0])

    def test_audio_timeout_has_clear_error(self):
        with patch.object(agent.subprocess, "run", side_effect=subprocess.TimeoutExpired("whisperx", 3600)), \
                self.assertRaisesRegex(RuntimeError, "音频处理超时"):
            agent.run_command(["whisperx"], 3600)

    def test_transcribe_uses_bundled_ffmpeg_without_a_path_entry(self):
        binary = self.folder / "ffmpeg.exe"
        binary.touch()
        with patch.object(agent, "BUNDLED_FFMPEG", binary), patch.dict(os.environ, {"PATH": ""}), \
                patch.object(agent, "run_command") as run:
            self.assertEqual(agent.transcribe(self.folder, self.folder / "upload.m4a"), self.chunks)
        convert, transcribe = run.call_args_list
        self.assertEqual(convert.args[0][0], str(binary))
        self.assertEqual(transcribe.args[0][3], str(binary.parent))
        self.assertEqual(transcribe.kwargs["env"]["PATH"].split(os.pathsep)[0], str(binary.parent))

    def test_shared_query_and_partial_result_with_citations(self):
        duplicate = {**TASK, "query": " PUBLIC   pause dataset ", "routes": ["button"], "evidence_ids": [1]}
        other = {**TASK, "query": "button click baseline", "routes": ["button"], "evidence_ids": [1]}
        plan_json = {"stage": "design", "tasks": [TASK, duplicate, other]}
        source = {"id": "source-1", "title": "Dataset", "url": "https://example.org/data", "summary": "Pause annotations"}
        review = {"title": "主动提示与手动提示的路线比较",
                  "idea_summary": "Compare proactive and manual prompts.",
                  "academic_context": "The available dataset supports pause-based evaluation.",
                  "feasibility": "Conditionally feasible if button labels are added.",
                  "decisive_gaps": ["Button labels are missing."],
                  "recommended_path": ["Audit annotation coverage."]}
        suggestion = {"task_id": 1, "finding": "Pause annotations exist.", "source_ids": ["source-1"],
                      "impact": "Supports the pause route.", "gap": "Button labels unknown.",
                      "next_step": "Review annotation coverage."}
        with patch.object(agent, "complete", side_effect=[plan_json, {"suggestions": [suggestion]},
                                                          {"review": review, "suggestions": [suggestion]},
                                                          {"idea": "围绕暂停与按钮触发设计可比较的主动提示实验。"}]) as llm, \
                patch.object(agent, "search_web", side_effect=[[source], RuntimeError("Test failure")]) as search:
            plan = agent.plan_research(self.chunks)
            self.assertTrue(agent.generate_result(self.folder, self.chunks, plan))
        self.assertEqual(len(llm.call_args_list[0].args[1]), 3)
        self.assertEqual(len(llm.call_args_list), 4)
        self.assertEqual([call.args[0] for call in search.call_args_list],
                         ["public pause dataset", "button click baseline"])
        tasks = json.loads((self.folder / "research.json").read_text(encoding="utf-8"))["tasks"]
        self.assertEqual(tasks[0]["routes"], ["pause", "button"])
        self.assertEqual(tasks[0]["evidence_ids"], [0, 1])
        self.assertEqual(tasks[1]["status"], "failed")
        report = (self.folder / "report.md").read_text(encoding="utf-8")
        self.assertIn("## 核心构思", report)
        self.assertIn("## 总体可行性", report)
        self.assertIn("## 精简证据", report)
        self.assertNotIn("为什么查 ·", report)
        self.assertIn("00:02 SPEAKER_00", report)
        self.assertIn("00:04 SPEAKER_01", report)
        self.assertIn(source["url"], report)
        self.assertTrue(report.startswith("# 主动提示与手动提示的路线比较\n"))
        report_json = json.loads((self.folder / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(agent.CardStore(agent.DATA_DIR / "runtime").idea(self.folder.name), "围绕暂停与按钮触发设计可比较的主动提示实验。")
        self.assertEqual(report_json["report_markdown"], report)
        card = self.chunks[0]["events"][1]["data"]["insight"]
        self.assertEqual(card["title"], "讨论总结")
        self.assertEqual(card["cited_documents"][0]["source_url"], source["url"])

    def test_bad_evidence_or_retrieval_type_rejected(self):
        for invalid in [{"evidence_ids": [99]}, {"source_type": "other"}]:
            with self.subTest(invalid=invalid), patch.object(agent, "complete", return_value={
                "stage": "design", "tasks": [{**TASK, **invalid}],
            }), self.assertRaises(RuntimeError):
                agent.plan_research(self.chunks)

    def test_user_questions_and_dependencies_remain_pending(self):
        question = {**TASK, "id": 1, "source_type": "user", "question": "Which GPU can we use?",
                    "query": "internal GPU inventory"}
        dependent = {**TASK, "id": 2, "source_type": "academic", "depends_on": [1]}
        with patch.object(agent, "complete", return_value={"stage": "design", "tasks": [question, dependent]}) as llm, \
                patch.object(agent, "search_web") as web:
            plan = agent.plan_research(self.chunks)
            self.assertEqual([task.query for task in plan.tasks], ["", ""])
            self.assertTrue(agent.generate_result(self.folder, self.chunks, plan))
        web.assert_not_called()
        llm.assert_called_once()
        tasks = json.loads((self.folder / "research.json").read_text(encoding="utf-8"))["tasks"]
        self.assertEqual([task["status"] for task in tasks], ["waiting_user", "waiting_dependency"])
        self.assertEqual(tasks[1]["depends_on"], [1])
        report = (self.folder / "report.md").read_text(encoding="utf-8")
        self.assertIn(question["question"], report)
        self.assertIn("阶段性结果", report)

    def test_duplicate_tasks_preserve_dependency_references(self):
        first = {**TASK, "id": 1}
        duplicate = {**TASK, "id": 2, "routes": ["button"]}
        dependent = {**TASK, "id": 3, "source_type": "user", "question": "Which route should we choose?",
                     "query": "", "depends_on": [2]}
        with patch.object(agent, "complete", return_value={"stage": "design", "tasks": [first, duplicate, dependent]}):
            plan = agent.plan_research(self.chunks)
        self.assertEqual([task.id for task in plan.tasks], [1, 3])
        self.assertEqual(plan.tasks[0].routes, ["pause", "button"])
        self.assertEqual(plan.tasks[1].depends_on, [1])

    def test_invalid_task_dependencies_rejected(self):
        for tasks in [
            [{**TASK, "id": 1, "depends_on": [99]}],
            [{**TASK, "id": 1, "depends_on": [1]}],
            [{**TASK, "id": 1, "depends_on": [2]}, {**TASK, "id": 2, "depends_on": [1]}],
            [{**TASK, "id": 1}, {**TASK, "id": 1}],
        ]:
            with self.subTest(tasks=tasks), patch.object(agent, "complete", return_value={
                "stage": "design", "tasks": tasks,
            }), self.assertRaises(RuntimeError):
                agent.plan_research(self.chunks)

    def test_search_covers_academic_tasks_and_merges_shared_queries(self):
        academic = {**TASK, "source_type": "academic", "evidence_ids": [1]}
        web = {**TASK, "query": "another dataset"}
        source = {"id": "paper", "url": "https://example.org/paper", "summary": "Evidence"}
        with patch.object(agent, "complete", return_value={"stage": "design", "tasks": [academic, TASK, web]}), \
                patch.object(agent, "search_web", return_value=[source]) as search:
            plan = agent.plan_research(self.chunks)
            self.assertEqual(len(plan.tasks), 2)
            self.assertEqual(plan.tasks[0].evidence_ids, [1, 0])
            result = agent.execute_task(plan.tasks[0])
        search.assert_called_once_with(academic["query"])
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["sources"], [source])

    def test_web_and_academic_tasks_use_deepseek_search(self):
        source = {"title": "Paper", "url": "https://example.org/paper", "snippet": "Evidence"}
        for source_type in ("web", "academic"):
            with self.subTest(source_type=source_type), patch.object(
                agent, "deepseek", return_value={"results": [source]}
            ) as deepseek:
                task = agent.ResearchTask.model_validate({**TASK, "source_type": source_type})
                result = agent.execute_task(task)
            deepseek.assert_called_once_with("/v1/tools/search", {"query": TASK["query"]})
            self.assertEqual(result["status"], "done")
            self.assertEqual(result["sources"][0]["summary"], source["snippet"])

    def test_process_pauses_every_search_for_user_questions(self):
        data = self.folder / "data"
        result = data / str(uuid4())
        result.mkdir(parents=True)
        question = agent.ResearchTask.model_validate({
            **TASK, "id": 1, "source_type": "user", "question": "Which GPU can we use?", "query": "",
        })
        public = agent.ResearchTask.model_validate({**TASK, "id": 2})
        plan = agent.ResearchPlan(stage="design", tasks=[question, public])
        with patch.object(agent, "DATA_DIR", data), patch.object(agent, "job", {
            "phase": "running", "message": "", "result": result.name,
        }), patch.object(agent, "transcribe", return_value=self.chunks), \
                patch.object(agent, "plan_research", return_value=plan), \
                patch.object(agent, "generate_result") as generate:
            agent.process(result, None)
        generate.assert_not_called()
        latest = agent.read_json(data / "latest.json", {})
        self.assertEqual(latest["phase"], "waiting_user")
        self.assertEqual(latest["result"], result.name)
        self.assertEqual(agent.read_json(result / "draft_plan.json", {})["questions"][0]["attempts"], 0)
        self.assertEqual(agent.read_json(result / "user_answers.json", {}), {"answers": []})
        self.assertTrue((result / "input.json").is_file())

    def test_open_is_idempotent_and_third_later_resumes(self):
        data = self.folder / "data"
        result_id = uuid4()
        result = data / str(result_id)
        result.mkdir(parents=True)
        state = {"plan": None, "open_ids": [], "questions": [{
            "id": 1, "question": "Which GPU can we use?", "reason": "Choose a model",
            "attempts": 0, "defaulted": False,
        }]}
        agent.save_json(result / "draft_plan.json", state)
        agent.save_json(result / "user_answers.json", {"answers": []})
        agent.save_json(data / "latest.json", {
            "result": result.name, "phase": "waiting_user", "message": "Waiting",
        })
        queued = CapturingTasks()
        with patch.object(agent, "DATA_DIR", data), patch.object(agent, "job", {
            "phase": "waiting_user", "message": "", "result": result.name,
        }):
            open_action = agent.ClarificationAction(action="open")
            later = agent.ClarificationAction(action="later")
            agent.update_clarifications(result_id, open_action, queued, x_idea_agent="1")
            agent.update_clarifications(result_id, open_action, queued, x_idea_agent="1")
            self.assertEqual(agent.clarification_state(result)["questions"][0]["attempts"], 1)
            agent.update_clarifications(result_id, later, queued, x_idea_agent="1")
            for _ in range(2):
                agent.update_clarifications(result_id, open_action, queued, x_idea_agent="1")
                agent.update_clarifications(result_id, later, queued, x_idea_agent="1")
        question = agent.clarification_state(result)["questions"][0]
        self.assertEqual(question["attempts"], 3)
        self.assertTrue(question["defaulted"])
        self.assertEqual(queued.calls, [(agent.resume_research, (result,))])
        self.assertEqual(agent.read_json(data / "latest.json", {})["phase"], "running")

    def test_answers_are_saved_separately_before_resume(self):
        data = self.folder / "data"
        result_id = uuid4()
        result = data / str(result_id)
        result.mkdir(parents=True)
        agent.save_json(result / "draft_plan.json", {"plan": None, "open_ids": [], "questions": [{
            "id": 1, "question": "Which GPU can we use?", "reason": "Choose a model",
            "attempts": 0, "defaulted": False,
        }]})
        agent.save_json(result / "user_answers.json", {"answers": []})
        agent.save_json(data / "latest.json", {
            "result": result.name, "phase": "waiting_user", "message": "Waiting",
        })
        queued = CapturingTasks()
        with patch.object(agent, "DATA_DIR", data), patch.object(agent, "job", {
            "phase": "waiting_user", "message": "", "result": result.name,
        }):
            agent.update_clarifications(
                result_id, agent.ClarificationAction(action="open"), queued, x_idea_agent="1",
            )
            agent.update_clarifications(result_id, agent.ClarificationAction(
                action="submit", answers=[agent.ClarificationAnswer(id=1, answer="RTX 4090")],
            ), queued, x_idea_agent="1")
        saved = agent.user_answers(result)["answers"]
        self.assertEqual(saved, [{"id": 1, "question": "Which GPU can we use?", "answer": "RTX 4090"}])
        self.assertEqual(queued.calls, [(agent.resume_research, (result,))])

    def test_resume_replans_with_answers_then_generates_once(self):
        data = self.folder / "data"
        result = data / str(uuid4())
        result.mkdir(parents=True)
        agent.save_json(result / "audio.json", TRANSCRIPT)
        agent.save_json(result / "draft_plan.json", {"plan": None, "open_ids": [], "questions": [{
            "id": 1, "question": "Which GPU can we use?", "reason": "Choose a model",
            "attempts": 1, "defaulted": False,
        }]})
        answers = [{"id": 1, "question": "Which GPU can we use?", "answer": "RTX 4090"}]
        agent.save_json(result / "user_answers.json", {"answers": answers})
        plan = agent.ResearchPlan(stage="design", tasks=[agent.ResearchTask.model_validate({**TASK, "id": 1})])
        with patch.object(agent, "DATA_DIR", data), patch.object(agent, "job", {
            "phase": "running", "message": "", "result": result.name,
        }), patch.object(agent, "plan_research", return_value=plan) as planning, \
                patch.object(agent, "generate_result", return_value=False) as generate, \
                patch.object(agent, "refresh_speaker_matches"):
            agent.resume_research(result)
        planning.assert_called_once_with(self.chunks, answers, [], True)
        generate.assert_called_once()
        self.assertEqual(agent.read_json(data / "latest.json", {})["phase"], "done")


class SpeakerWorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        data_dir = patch.object(agent, "DATA_DIR", self.root)
        data_dir.start()
        self.addCleanup(data_dir.stop)
        self.first, self.second = uuid4(), uuid4()
        self.first_folder = self.recording(self.first, {"SPEAKER_00": [1, 0]})
        self.second_folder = self.recording(self.second, {"SPEAKER_00": [0, 1], "SPEAKER_01": [1, 0]})

    def recording(self, result_id, vectors):
        folder = self.root / str(result_id)
        folder.mkdir()
        agent.save_json(folder / "audio.json", {**TRANSCRIPT, "speaker_embeddings": vectors})
        (folder / "report.md").write_text("# A single report", encoding="utf-8")
        return folder

    def action(self, result_id, action, label="", contact_id=None, name=""):
        return agent.update_speakers(result_id, agent.SpeakerAction(
            action=action, label=label, contact_id=contact_id, name=name,
        ), x_idea_agent="1")

    def calibrate(self):
        agent.save_json(self.root / "speaker_calibration.json", {
            "model": agent.SPEAKER_MODEL, "validated": True, "min_similarity": 0.8, "min_margin": 0.15,
        })

    def test_cross_file_registration_refresh_and_revoke(self):
        self.assertEqual(agent.get_speakers(self.second)["suggested_ids"], [])
        registered = self.action(self.first, "register", "SPEAKER_00", name="Reference")
        contact = registered["contacts"][0]["id"]
        self.assertIsNone(registered["speakers"][0]["score"])
        pending = agent.get_speakers(self.second)
        self.assertEqual(pending["status"], "uncalibrated")
        self.assertEqual(pending["suggested_ids"], [])
        self.calibrate()
        report = self.second_folder / "report.md"
        before = report.read_bytes()
        matched = self.action(self.second, "refresh")
        self.assertFalse(matched["speakers"][0]["matched"])
        self.assertTrue(matched["speakers"][1]["matched"])
        self.assertEqual(matched["suggested_ids"], [contact])
        self.assertEqual(report.read_bytes(), before)
        self.action(self.first, "register", "SPEAKER_00", contact_id=contact)
        self.assertEqual(len(agent.speaker_library()["samples"]), 1)
        self.action(self.first, "rename", contact_id=contact, name="Renamed")
        self.assertEqual(agent.get_speakers(self.second)["contacts"][0]["name"], "Renamed")
        self.action(self.first, "revoke", "SPEAKER_00")
        self.assertEqual(agent.get_speakers(self.second)["suggested_ids"], [])

    def test_speaker_http_route_precedes_file_route(self):
        paths = [route.path for route in agent.app.routes]
        self.assertLess(
            paths.index("/api/idea-agent/result/{result_id}/speakers"),
            paths.index("/api/idea-agent/result/{result_id}/{filename}"),
        )

    def test_report_viewers_follow_confirmed_speakers_per_recording(self):
        self.calibrate()
        registered = self.action(self.first, "register", "SPEAKER_00", name="Reference")
        contact = registered["contacts"][0]
        self.assertEqual(registered["viewers"], [contact])
        pending = agent.get_speakers(self.second)
        self.assertEqual(pending["suggested_ids"], [contact["id"]])
        self.assertEqual(pending["viewers"], [])
        self.assertIn("暂无确认人员", agent.result_file(self.second, "report.md").body.decode())

        for label in ("SPEAKER_00", "SPEAKER_01"):
            self.action(self.second, "register", label, contact_id=contact["id"])
        self.assertEqual(agent.get_speakers(self.second)["viewers"], [contact])
        report = agent.result_file(self.second, "report.md")
        self.assertIn("**报告可查看人员（本地名单）**：Reference\n", report.body.decode())
        self.assertEqual(report.headers["content-disposition"], 'attachment; filename="report.md"')
        self.assertEqual((self.second_folder / "report.md").read_text(encoding="utf-8"), "# A single report")

        self.action(self.second, "revoke", "SPEAKER_00")
        self.assertEqual(agent.get_speakers(self.second)["viewers"], [contact])
        self.action(self.second, "revoke", "SPEAKER_01")
        self.assertEqual(agent.get_speakers(self.second)["viewers"], [])
        self.assertEqual(agent.get_speakers(self.first)["viewers"], [contact])
        self.assertIn("暂无确认人员", agent.result_file(self.second, "report.md").body.decode())

    def test_ambiguous_invalid_and_legacy_embeddings(self):
        self.calibrate()
        self.action(self.first, "register", "SPEAKER_00", name="First")
        third = uuid4()
        self.recording(third, {"SPEAKER_00": [1, 0.02]})
        self.action(third, "register", "SPEAKER_00", name="Second")
        self.assertEqual(agent.get_speakers(self.second)["suggested_ids"], [])
        agent.save_json(self.second_folder / "audio.json", TRANSCRIPT)
        self.assertEqual(agent.get_speakers(self.second)["status"], "unavailable")
        agent.save_json(self.second_folder / "audio.json", {
            **TRANSCRIPT, "speaker_embeddings": {"SPEAKER_00": [0, 0]},
        })
        with self.assertRaises(HTTPException):
            self.action(self.second, "register", "SPEAKER_00", name="Invalid")

    def test_report_is_published_when_matching_fails(self):
        chunks = agent.load_transcript(self.first_folder / "audio.json")
        plan = agent.ResearchPlan(stage="", tasks=[])

        def fail_matching(folder):
            self.assertTrue((folder / "input.json").is_file())
            self.assertIn("没有识别到", (folder / "report.md").read_text(encoding="utf-8"))
            raise OSError("simulated matching failure")

        with patch.object(agent, "job", {}), patch.object(agent, "transcribe", return_value=chunks), \
                patch.object(agent, "plan_research", return_value=plan), \
                patch.object(agent, "refresh_speaker_matches", side_effect=fail_matching), \
                self.assertLogs("uvicorn.error", level="ERROR"):
            agent.process(self.first_folder, None)
        self.assertEqual(agent.read_json(self.root / "latest.json", {})["phase"], "done")


if __name__ == "__main__":
    unittest.main()
