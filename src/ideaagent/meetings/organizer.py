"""Personal meeting management and orchestration API."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
from datetime import datetime
from itertools import combinations
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, WebSocket
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from ideaagent.meetings.store import MeetingStore
from ideaagent.models import ClarificationAction
from ideaagent.transcription.live import LiveTranscription

if TYPE_CHECKING:
    from ideaagent.meetings.memory import MemoryStore


class PersonInput(BaseModel):
    name: str = ""
    is_self: bool = False


class MeetingTitleInput(BaseModel):
    title: str


class RecordingInput(BaseModel):
    title: str = ""


class PersonChange(BaseModel):
    name: str | None = None
    is_self: bool | None = None


class MergeInput(BaseModel):
    target_id: UUID


class SpeakerInput(BaseModel):
    person_id: UUID | None = None
    add_sample: bool = False


class HistoryInput(BaseModel):
    excluded_ids: list[UUID | Annotated[str, Field(pattern=r"^[0-9a-f-]{36}-I[0-9]+$")]] = Field(default_factory=list)


class PublishInput(BaseModel):
    acknowledge_history: bool = False


from ideaagent.idea_cards.store import CardStore
from ideaagent.idea_graph.store import GraphStore
from ideaagent.idea_graph.relations import detect_mentions, detect_intent
from ideaagent.idea_graph.retrieval import retrieve
from ideaagent.idea_graph.prefilter import rank_pairs


class OrganizerService:
    def __init__(self, root: Path, pipeline: Any, store: MeetingStore, memory: MemoryStore):
        self.root = root
        self.pipeline = pipeline
        self.store = store
        self.memory = memory
        self.cards = CardStore(store.data_dir)
        self.graph = GraphStore(store)
        self.samples = root / "data" / "datasets"
        self.restore_meeting_sources()
        self.process_lock = Lock()
        self.migration_lock = Lock()
        self.live = LiveTranscription(self)

    def source_from_filename(self, name: str) -> str:
        if Path(name).name == name and (self.samples / name).is_file():
            return "sample"
        if name in {"recording.webm", "recording.mp4", "recording.ogg"}:
            return "recording"
        return "upload"

    def restore_meeting_sources(self) -> None:
        with self.store.connect() as db:
            for row in db.execute("SELECT id,title,original_name FROM meetings WHERE source_type=''").fetchall():
                name = row["original_name"]
                source = self.source_from_filename(name)
                title = Path(name).stem if source == "sample" and re.fullmatch(r"会议 \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", row["title"]) else row["title"]
                db.execute("UPDATE meetings SET source_type=?,title=? WHERE id=?", (source, title, row["id"]))

    def require_processing_setup(self) -> None:
        missing = [name for name in ("HF_TOKEN", "DEEPSEEK_API_KEY") if not os.environ.get(name)]
        if missing:
            raise HTTPException(503, f"请先配置 {', '.join(missing)} 并重启服务。")
        if not self.pipeline.find_ffmpeg():
            raise HTTPException(503, "当前服务找不到 FFmpeg，请检查项目 .tools 目录或 PATH。")

    def delete_meeting(self, meeting_id: str) -> None:
        folder = self.store.meeting_folder(meeting_id).resolve()
        if folder.parent != self.store.meetings_dir.resolve():
            raise HTTPException(400, "会议目录无效。")
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            meeting = db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
            if meeting is None:
                raise HTTPException(404, "找不到这场会议。")
            if meeting["processing_token"] or meeting["status"] in {"processing", "running", "recording", "finalizing"}:
                raise HTTPException(409, "会议正在处理，请完成后再删除。")
            self.graph.delete_meeting(meeting_id, db=db)
            self.memory.invalidate(db, [meeting_id])
            db.execute("DELETE FROM context_uses WHERE source_id=?", (meeting_id,))
            db.execute("DELETE FROM voice_samples WHERE meeting_id=?", (meeting_id,))
            db.execute("DELETE FROM migration_sources WHERE meeting_id=?", (meeting_id,))
            db.execute("DELETE FROM meetings WHERE id=?", (meeting_id,))
            if folder.is_dir():
                shutil.rmtree(folder)
        self.cards.delete(meeting_id)

    @staticmethod
    def save_upload(upload: UploadFile, target: Path) -> None:
        total = 0
        with target.open("wb") as output:
            while data := upload.file.read(1024 * 1024):
                total += len(data)
                if total > 100 * 1024 * 1024:
                    raise HTTPException(400, "请选择不超过 100 MB 的录音。")
                output.write(data)
        if total == 0:
            raise HTTPException(400, "请选择非空录音。")

    def finish_recording(self, meeting_id: str, file: UploadFile) -> dict:
        with self.live.finish_lock:
            meeting = self.store.meeting(meeting_id)
            if meeting is None or meeting["source_type"] != "recording":
                raise HTTPException(404, "找不到这场录音。")
            folder = self.store.meeting_folder(meeting_id)
            if (folder / "recording_saved.json").is_file() and (folder / "audio.m4a").is_file():
                status = meeting["status"]
                if status in {"recording", "finalizing", "retryable"}:
                    status = "recorded"
                    self.store.update_meeting(meeting_id, status, "录音已保存，可手动开始会后处理。")
                if self.live.recording_id == meeting_id:
                    self.live.release()
                return {"meeting_id": meeting_id, "status": status}
            if meeting["status"] not in {"recording", "finalizing", "retryable"}:
                raise HTTPException(409, "这场录音无法保存，请刷新会议状态。")
            if (folder / "input.json").exists() or (folder / "audio.json").exists():
                raise HTTPException(409, "这场会议已有正式转写，不能重新上传覆盖录音。")
            extension = Path(file.filename or "").suffix.lower()
            if extension not in self.pipeline.RECORDING_EXTENSIONS:
                raise HTTPException(400, "不支持的录音格式。")
            self.live.reserve_finish(meeting_id)
            self.store.update_meeting(meeting_id, "finalizing", "正在保存完整录音…")
            temporary = folder / "recording-upload.tmp"
            media = folder / "audio.recording.m4a"
            try:
                self.live.stop(meeting_id)
                self.save_upload(file, temporary)
                upload = folder / f"upload{extension}"
                temporary.replace(upload)
                ffmpeg = self.pipeline.find_ffmpeg()
                if not ffmpeg:
                    raise RuntimeError("找不到 FFmpeg，请检查本机安装后重试保存。")
                self.pipeline.run_command([
                    ffmpeg, "-nostdin", "-y", "-v", "error", "-i", str(upload), "-vn", "-ac", "1",
                    "-c:a", "aac", "-movflags", "+faststart", str(media),
                ], 180)
                media.replace(folder / "audio.m4a")
                self.pipeline.replace_json(folder / "recording_saved.json", {"original_name": file.filename})
                self.store.update_meeting(meeting_id, "recorded", "录音已保存，可手动开始会后处理。")
                (folder / "live.webm").unlink(missing_ok=True)
                if self.live.recording_id == meeting_id:
                    self.live.release()
                return {"meeting_id": meeting_id, "status": "recorded"}
            except Exception:
                self.store.update_meeting(meeting_id, "retryable", "保存未完成，请保留当前网页并重试保存。")
                raise
            finally:
                temporary.unlink(missing_ok=True)
                media.unlink(missing_ok=True)

    def _answers_and_defaults(self, meeting_id: str) -> tuple[list[dict], list[str], dict[str, dict]]:
        with self.store.connect() as db:
            rows = db.execute("""SELECT b.questions,a.question_id,a.question,a.answer
                FROM clarification_batches b LEFT JOIN clarification_answers a ON a.batch_id=b.id
                WHERE b.meeting_id=? ORDER BY b.generation,a.question_id""", (meeting_id,)).fetchall()
        answers, questions = {}, {}
        for row in rows:
            for question in json.loads(row["questions"]):
                key = " ".join(question["question"].split()).casefold()
                current = questions.get(key)
                if current is None or question.get("attempts", 0) > current.get("attempts", 0):
                    questions[key] = question
            if row["question_id"] is not None:
                origins = next((q.get("idea_ids", []) for q in json.loads(row["questions"]) if q["id"] == row["question_id"]), [])
                answers[int(row["question_id"])] = {
                    "id": int(row["question_id"]), "question": row["question"], "answer": row["answer"],
                    **({"idea_ids": origins} if origins else {}),
                }
        answered_text = {" ".join(item["question"].split()).casefold() for item in answers.values()}
        defaults = [item["question"] for key, item in questions.items()
                    if key not in answered_text and item.get("attempts", 0) >= self.pipeline.MAX_CLARIFICATION_ATTEMPTS]
        return list(answers.values()), defaults, questions

    def _new_questions(self, meeting_id: str, plan: Any, known: dict[str, dict]) -> tuple[list[dict], list[str]]:
        answers, defaults, _ = self._answers_and_defaults(meeting_id)
        resolved = {" ".join(item["question"].split()).casefold() for item in answers}
        resolved.update(" ".join(item.split()).casefold() for item in defaults)
        questions, overflow = [], []
        total = len(known)
        for task in (task for task in plan.tasks if task.source_type == "user"):
            key = " ".join(task.question.split()).casefold()
            if key in resolved or key in known or any(
                    " ".join(item["question"].split()).casefold() == key for item in questions):
                continue
            if total + len(questions) >= self.pipeline.MAX_CLARIFICATION_QUESTIONS:
                overflow.append(task.question)
                continue
            questions.append({"id": total + len(questions) + 1, "question": task.question,
                              "reason": task.reason, "attempts": 0, "defaulted": False,
                              "idea_ids": list(dict.fromkeys(t.idea_id for t in plan.tasks
                                  if t.idea_id and " ".join(t.question.split()).casefold() == key))})
        for question in questions:
            question["idea_titles"] = [item["idea"]["title"] for item in plan.ideas
                if item["idea"]["idea_id"] in question.get("idea_ids", [])]
        return questions, overflow

    def _write_provenance(self, folder: Path, plan: Any, questions: list[dict], answers: list[dict]) -> None:
        self.pipeline.replace_json(folder / "draft_plan.json", {
            "plan": plan.model_dump(), "questions": questions, "open_ids": [], "batch_id": None,
        })
        self.pipeline.replace_json(folder / "user_answers.json", {"answers": answers})

    def analyze(self, meeting_id: str, chunks: list[dict]) -> tuple[str, str]:
        folder = self.store.meeting_folder(meeting_id)
        self.store.update_meeting(meeting_id, "processing", "正在匹配人物并读取相关历史…")
        people = self.memory.identify(meeting_id, chunks)
        graph_cards = self.memory.graph_candidates(meeting_id, self.cards)
        by_meeting = {}
        for card in graph_cards:
            by_meeting.setdefault(card["meeting_id"], []).append(card)
        candidates = [card for source in self.memory.candidates(meeting_id)
                      for card in by_meeting.get(source["id"], [])]
        answers, defaults, known = self._answers_and_defaults(meeting_id)
        plan = self.pipeline.plan_ideas(
            folder, chunks, answers, defaults,
            len(known) < self.pipeline.MAX_CLARIFICATION_QUESTIONS,
            history=candidates, people=people,
        )
        questions, overflow = self._new_questions(meeting_id, plan, known)
        self.memory.save_memory(meeting_id, plan, chunks)
        self.memory.save_context(meeting_id, candidates, plan.history_ids)
        self.pipeline.replace_json(folder / "history_context.json", {
            "candidates": candidates, "selected_ids": plan.history_ids, "people": people,
            "limits": {"candidate_meetings": 20, "selected": 5},
        })
        self._write_provenance(folder, plan, questions, answers)
        if questions:
            self.store.save_clarification_batch(meeting_id, questions)
            return "waiting_user", f"有 {len(questions)} 个高层问题待回答，可选择稍后。"
        if any(task.source_type == "user" for task in plan.tasks):
            plan = self.pipeline.plan_ideas(
                folder, chunks, answers, list(dict.fromkeys([*defaults, *overflow])), False,
                history=candidates, people=people,
            )
            self.memory.save_memory(meeting_id, plan, chunks)
            self.memory.save_context(meeting_id, candidates, plan.history_ids)
        self._write_provenance(folder, plan, [], answers)
        by_id = {item["id"]: item for item in candidates}
        selected_ids = list(plan.history_ids)
        graph_snapshot = {}
        try:
            if graph_cards and selected_ids:
                current = self.store.meeting(meeting_id)
                intent = "neutral"
                try:
                    intent = detect_intent(chunks, self.pipeline.complete)
                except Exception:
                    logging.getLogger(__name__).exception("Query intent unavailable; using neutral graph weights")
                graph_snapshot = retrieve(graph_cards, self.graph.edges(graph_cards, current["created_at"]),
                                          selected_ids, intent=intent)
                if graph_snapshot["seeds"] and graph_snapshot["paths"]:
                    selected_ids = graph_snapshot["selected_ids"]
                by_id.update({card["id"]: card for card in graph_cards})
        except Exception:
            logging.getLogger(__name__).exception("Graph retrieval unavailable; using direct history")
        selected = [by_id[value] for value in selected_ids if value in by_id]
        plan.history_ids = [item["id"] for item in selected]
        snapshot_candidates = list(by_id.values())
        self.memory.save_context(meeting_id, snapshot_candidates, plan.history_ids)
        self.store.update_meeting(meeting_id, "processing", "正在检索并生成会后简报…")
        revision = self.store.meeting(meeting_id)["revision"] + 1
        partial = self.pipeline.generate_result(
            folder, chunks, plan, history=selected, card_store=self.cards, report_revision=revision,
            progress=lambda phase, message: self.store.update_meeting(meeting_id, phase, message),
        )
        with self.store.connect() as db:
            db.execute("UPDATE meetings SET stale=0,revision=? WHERE id=?", (revision, meeting_id))
        try:
            current_cards = self.cards.load_all(meeting_id, revision=revision)
            all_cards = graph_cards + [card for card in current_cards if card["status"] == "ready"]
            pairs = rank_pairs(all_cards)
            total = len(list(combinations(all_cards, 2)))
            graph_snapshot["pair_counts"] = {"selected": len(pairs), "total": total}
            graph_snapshot["prefiltered"] = len(pairs) < total
            self.graph.ensure_relations(all_cards, self.pipeline.complete, pairs=pairs)
            if not partial:
                mentions = detect_mentions(graph_cards, chunks, self.pipeline.complete)
                self.graph.replace_feedback(meeting_id, graph_cards, plan.history_ids, mentions,
                                            complete=self.pipeline.complete)
        except Exception:
            logging.getLogger(__name__).exception("Graph update incomplete; saved report remains available")
        self.pipeline.replace_json(folder / "history_context.json", {
            "candidates": snapshot_candidates, "selected_ids": plan.history_ids, "people": people,
            "graph": graph_snapshot, "limits": {"selected": 5},
        })
        return ("draft", "报告已保存；部分检索未完成，请检查。") if partial else (
            "draft", "报告已保存。")

    def process_meeting(self, meeting_id: str, upload: Path, *, reuse_transcript: bool = False) -> None:
        token = self.store.claim_processing(meeting_id, ("processing", "waiting_user", "draft", "published", "error", "retryable", "recorded"))
        if token is None:
            return
        try:
            with self.process_lock, self.pipeline.track_calls(self.store.meeting_folder(meeting_id)):
                folder = self.store.meeting_folder(meeting_id)
                if reuse_transcript:
                    chunks = self.pipeline.load_transcript(folder / "audio.json") if (folder / "audio.json").is_file() \
                        else self.pipeline.read_json(folder / "input.json", [])
                else:
                    chunks = self.pipeline.transcribe(folder, upload)
                    self.pipeline.save_json(folder / "input.json", chunks)
                status, message = self.analyze(meeting_id, chunks)
            self.store.release_processing(meeting_id, token, status, message)
        except Exception as error:
            self.pipeline.logger.exception("Unified meeting processing failed")
            message = str(error) if isinstance(error, RuntimeError) else "处理失败，详情见本机终端。"
            self.store.release_processing(meeting_id, token, "error", message)

    def open_batch(self, batch_id: str, meeting_id: str | None = None) -> dict:
        batch = self.store.open_batch(batch_id, meeting_id)
        if batch is None:
            raise HTTPException(409, "这批问题已更新，请刷新页面。")
        return {"clarification_batch_id": batch_id, "questions": batch["questions"]}

    def submit_batch(self, batch_id: str, change: Any, tasks: BackgroundTasks) -> dict:
        batch = self.store.batch(batch_id)
        if batch is None or batch["state"] != "open":
            raise HTTPException(409, "这批问题已更新，请刷新页面。")
        supplied = [{"id": item.id, "answer": item.answer.strip()} for item in change.answers if item.answer.strip()]
        if len({item["id"] for item in supplied}) != len(supplied):
            raise HTTPException(400, "同一问题只能提交一次。")
        try:
            result = self.store.submit_batch(
                batch_id, batch["meeting_id"], supplied, action=change.action,
                max_attempts=self.pipeline.MAX_CLARIFICATION_ATTEMPTS,
            )
        except ValueError as error:
            messages = {
                "At least one answer is required.": "请至少回答一个问题。",
                "Later cannot include answers.": "稍后回答时请不要提交内容。",
                "Answer contains a question outside this batch.": "回答中包含当前批次以外的问题。",
            }
            raise HTTPException(400, messages.get(str(error), str(error))) from error
        if result is None:
            raise HTTPException(409, "这批问题已提交，请刷新页面。")
        if result["next_batch"]:
            next_batch = result["next_batch"]
            return {"clarification_batch_id": next_batch["id"], "questions": next_batch["questions"]}
        self.store.update_meeting(batch["meeting_id"], "processing", "正在根据答复更新调研计划…")
        tasks.add_task(self.process_meeting, batch["meeting_id"], self.store.meeting_folder(batch["meeting_id"]),
                       reuse_transcript=True)
        return {"clarification_batch_id": None, "questions": []}

    def mobile_pending_status(self) -> dict:
        batch = self.store.pending_batch()
        if batch is None:
            return {"result": None, "phase": "idle", "message": "", "pending_questions": 0,
                    "questions": [], "clarification_batch_id": None, "can_start": False}
        meeting = self.store.meeting(batch["meeting_id"])
        return {
            "result": batch["meeting_id"], "phase": "waiting_user",
            "meeting_title": meeting["title"] if meeting else "这次会议",
            "message": meeting["message"] if meeting else "有待确认问题。",
            "pending_questions": len(batch["questions"]),
            "questions": batch["questions"] if batch["state"] == "open" else [],
            "clarification_batch_id": batch["id"], "can_start": batch["state"] == "pending",
        }

    @staticmethod
    def report_payload(meeting: dict, chunks: list[dict], markdown: str, idea: str | None = None, ideas=None) -> dict:
        cards = []
        for chunk in chunks:
            for event in chunk.get("events", []):
                insight = event.get("data", {}).get("insight") if event.get("event") == "insight_generated" else None
                if isinstance(insight, dict) and insight.get("type") == "text":
                    cards.append({**insight, "source_chunk_index": chunk["chunk_index"], "quote": {
                        "speaker": chunk.get("speaker", "未识别"), "content": chunk.get("content", ""),
                        "start_timestamp": chunk.get("start_timestamp", 0),
                        "end_timestamp": chunk.get("end_timestamp", 0),
                    }})
        return {"meeting_id": meeting["id"], "title": meeting["title"],
                "published_at": meeting.get("published_at"), "idea": idea,
                "markdown": markdown, "cards": cards, "ideas": ideas or []}

    def meeting_detail(self, meeting_id: str) -> dict:
        meeting = self.store.meeting(meeting_id)
        if meeting is None:
            raise HTTPException(404, "找不到这场会议。")
        folder = self.store.meeting_folder(meeting_id)
        chunks = self.pipeline.read_json(folder / "input.json", [])
        report_json = self.pipeline.read_json(folder / "report.json", {})
        markdown = report_json.get("report_markdown", "") if isinstance(report_json, dict) else ""
        if not isinstance(markdown, str) or not markdown:
            markdown = (folder / "report.md").read_text(encoding="utf-8") if (folder / "report.md").is_file() else ""
        idea = self.cards.idea(meeting_id, revision=meeting["revision"], legacy_folder=folder)
        if not isinstance(idea, str):
            idea = None
        batch = self.store.pending_batch(meeting_id)
        result = {**meeting, "stale": bool(meeting["stale"]),
                  "excluded_history": json.loads(meeting["excluded_history"]),
                  "transcript": chunks or None, "report": self.report_payload(meeting, chunks, markdown, idea, self.cards.load_all(meeting_id, revision=meeting["revision"], legacy_folder=folder)) if markdown else None,
                  "live_transcript": self.pipeline.read_json(folder / "live_transcript.json", []),
                  "audio_ready": (folder / "audio.m4a").is_file(),
                  "speakers": self.memory.speakers(meeting_id), "history": self.memory.context(meeting_id),
                  "clarification_batch_id": batch["id"] if batch else None,
                  "questions": batch["questions"] if batch else []}
        return result


def create_router(service: OrganizerService) -> APIRouter:
    router = APIRouter()
    @router.get("/api/organizer/meetings")
    def meetings(person_id: UUID | None = None):
        return service.store.list_meetings(str(person_id) if person_id else None)

    @router.post("/api/organizer/recordings", status_code=201)
    def start_recording(request: RecordingInput):
        service.live.prepare()
        title = request.title.strip() or datetime.now().astimezone().strftime("会议 %Y-%m-%d %H:%M:%S")
        try:
            meeting_id = service.store.create_meeting(
                title, "recording.webm", status="recording", message="正在录音并同步转文字…", source_type="recording",
            )
            service.live.reserve(meeting_id)
        except Exception:
            service.live.release()
            raise
        return {"meeting_id": meeting_id}

    @router.websocket("/api/organizer/recordings/{meeting_id}")
    async def recording_stream(websocket: WebSocket, meeting_id: UUID):
        await service.live.websocket(websocket, str(meeting_id))

    @router.post("/api/organizer/recordings/{meeting_id}/finish")
    def finish_recording(meeting_id: UUID, file: UploadFile = File(...)):
        return service.finish_recording(str(meeting_id), file)

    @router.post("/api/organizer/meetings", status_code=202)
    def upload_meeting(tasks: BackgroundTasks, file: UploadFile = File(...), title: str = Form(""),
                       source_type: Annotated[Literal["recording", "upload", "sample"] | None, Form()] = None):
        if service.live.busy():
            raise HTTPException(409, "正在录音，请结束后再处理其他会议。")
        source_type = source_type or service.source_from_filename(file.filename or "")
        extension = Path(file.filename or "").suffix.lower()
        if extension not in service.pipeline.RECORDING_EXTENSIONS:
            raise HTTPException(400, "请选择 WAV、MP3、M4A、WebM、MP4 或 OGG 录音。")
        default_title = Path(file.filename or "").stem if source_type == "sample" else datetime.now().astimezone().strftime("会议 %Y-%m-%d %H:%M:%S")
        meeting_id = service.store.create_meeting(title.strip() or default_title,
                                                  file.filename or "recording", source_type=source_type)
        folder = service.store.meeting_folder(meeting_id)
        upload = folder / f"upload{extension}"
        try:
            service.save_upload(file, upload)
        except Exception:
            service.store.update_meeting(meeting_id, "error", "保存录音失败。")
            raise
        try:
            service.require_processing_setup()
        except HTTPException as error:
            service.store.update_meeting(meeting_id, "retryable", f"录音已保存。{error.detail}")
        else:
            tasks.add_task(service.process_meeting, meeting_id, upload)
        return {"meeting_id": meeting_id}

    @router.get("/api/organizer/meetings/{meeting_id}")
    def meeting(meeting_id: UUID):
        return service.meeting_detail(str(meeting_id))

    @router.patch("/api/organizer/meetings/{meeting_id}")
    def rename_meeting(meeting_id: UUID, change: MeetingTitleInput):
        title = change.title.strip()
        if not title:
            raise HTTPException(400, "会议名称不能为空。")
        if not service.store.rename_meeting(meeting_id, title):
            raise HTTPException(404, "找不到这场会议。")
        return service.meeting_detail(str(meeting_id))

    @router.delete("/api/organizer/meetings/{meeting_id}")
    def delete_meeting(meeting_id: UUID):
        service.delete_meeting(str(meeting_id))
        return {"deleted": True}

    @router.get("/api/organizer/meetings/{meeting_id}/audio")
    def meeting_audio(meeting_id: UUID):
        path = service.store.meeting_folder(meeting_id) / "audio.m4a"
        if not path.is_file():
            raise HTTPException(404, "录音尚未生成。")
        return FileResponse(path, media_type="audio/mp4")

    @router.get("/api/organizer/meetings/{meeting_id}/transcript")
    def meeting_transcript(meeting_id: UUID):
        path = service.store.meeting_folder(meeting_id) / "input.json"
        if not path.is_file():
            raise HTTPException(404, "逐字稿尚未生成。")
        return FileResponse(path, media_type="application/json")

    @router.get("/api/organizer/meetings/{meeting_id}/report.md")
    def meeting_report(meeting_id: UUID):
        path = service.store.meeting_folder(meeting_id) / "report.md"
        if not path.is_file():
            raise HTTPException(404, "报告尚未生成。")
        return FileResponse(path, media_type="text/markdown", filename="report.md")

    @router.get("/api/organizer/meetings/{meeting_id}/report.json")
    def meeting_report_json(meeting_id: UUID):
        folder = service.store.meeting_folder(meeting_id)
        path = folder / "report.json"
        if path.is_file():
            payload = service.pipeline.read_json(path, {})
            meeting = service.store.meeting(meeting_id)
            payload["idea"] = service.cards.idea(str(meeting_id), revision=meeting["revision"], legacy_folder=folder)
            payload["ideas"] = service.cards.load_all(str(meeting_id), revision=meeting["revision"], legacy_folder=folder)
            return Response(json.dumps(payload, ensure_ascii=False), media_type="application/json",
                            headers={"Content-Disposition": 'attachment; filename="report.json"'})
        markdown_path = folder / "report.md"
        if not markdown_path.is_file():
            raise HTTPException(404, "报告尚未生成。")
        payload = {"idea": None, "report_markdown": markdown_path.read_text(encoding="utf-8")}
        return Response(json.dumps(payload, ensure_ascii=False, indent=2), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="report.json"'})

    @router.post("/api/organizer/meetings/{meeting_id}/reanalyze", status_code=202)
    def reanalyze(meeting_id: UUID, tasks: BackgroundTasks):
        meeting = service.store.meeting(meeting_id)
        if meeting is None:
            raise HTTPException(404, "找不到这场会议。")
        if service.live.busy():
            raise HTTPException(409, "正在录音，请结束后再开始会后处理。")
        if meeting["processing_token"] or meeting["status"] not in {"draft", "published", "error", "retryable", "recorded"}:
            raise HTTPException(409, "本场正在处理或仍有待确认问题。")
        service.require_processing_setup()
        folder = service.store.meeting_folder(meeting_id)
        reuse_transcript = (folder / "input.json").is_file() or (folder / "audio.json").is_file()
        uploads = sorted(path for path in folder.glob("upload.*")
                         if path.suffix.lower() in service.pipeline.RECORDING_EXTENSIONS)
        if not reuse_transcript and not uploads:
            raise HTTPException(409, "本场没有可复用的逐字稿或原始录音。")
        source = folder if reuse_transcript else uploads[0]
        service.store.update_meeting(meeting_id, "processing", "正在重新分析…")
        tasks.add_task(service.process_meeting, str(meeting_id), source, reuse_transcript=reuse_transcript)
        return {"meeting_id": str(meeting_id), "status": "processing"}

    @router.post("/api/organizer/meetings/{meeting_id}/clarifications")
    def clarify(meeting_id: UUID, change: ClarificationAction,
                tasks: BackgroundTasks):
        batch = service.store.pending_batch(str(meeting_id))
        if batch is None:
            raise HTTPException(409, "本场没有待确认问题。")
        if change.clarification_batch_id is None or str(change.clarification_batch_id) != batch["id"]:
            raise HTTPException(409, "这批问题已更新，请刷新页面。")
        if change.action == "open":
            return service.open_batch(batch["id"], str(meeting_id))
        return service.submit_batch(batch["id"], change, tasks)

    @router.post("/api/organizer/meetings/{meeting_id}/publish")
    def publish(meeting_id: UUID, request: PublishInput = PublishInput()):
        meeting = service.store.meeting(meeting_id)
        if meeting is None:
            raise HTTPException(404, "找不到这场会议。")
        if meeting["status"] not in {"draft", "published"} or meeting["stale"]:
            raise HTTPException(409, "报告草稿尚未生成，或人物与历史已变化。")
        if service.memory.context(str(meeting_id)) and not request.acknowledge_history:
            raise HTTPException(409, "请预览历史使用记录并确认发布。")
        folder = service.store.meeting_folder(meeting_id)
        chunks = service.pipeline.read_json(folder / "input.json", [])
        report = folder / "report.md"
        report_json = service.pipeline.read_json(folder / "report.json", {})
        has_json_report = isinstance(report_json, dict) and isinstance(report_json.get("report_markdown"), str)
        if not report.is_file() and not has_json_report:
            raise HTTPException(409, "报告草稿不完整。")
        markdown = report_json.get("report_markdown", "") if isinstance(report_json, dict) else ""
        if not isinstance(markdown, str) or not markdown:
            markdown = report.read_text(encoding="utf-8")
        idea = service.cards.idea(str(meeting_id), revision=meeting["revision"], legacy_folder=folder)
        if not isinstance(idea, str):
            idea = None
        payload = service.report_payload(meeting, chunks, markdown, idea, service.cards.load_all(str(meeting_id), revision=meeting["revision"], legacy_folder=folder))
        try:
            return service.store.publish_snapshot(
                str(meeting_id), payload, markdown, expected_revision=meeting["revision"])
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @router.post("/api/organizer/meetings/{meeting_id}/unpublish")
    def unpublish(meeting_id: UUID):
        if not service.store.update_meeting(meeting_id, "draft", "已撤回发布。", published_at=None):
            raise HTTPException(404, "找不到这场会议。")
        return {"unpublished": True}

    @router.get("/api/organizer/people")
    def people():
        return service.memory.people()

    @router.post("/api/organizer/people", status_code=201)
    def create_person(request: PersonInput):
        try:
            return service.memory.create_person(request.name, is_self=request.is_self)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error

    @router.get("/api/organizer/people/{person_id}")
    def person(person_id: UUID):
        value = next((item for item in service.memory.people() if item["id"] == str(person_id)), None)
        if value is None:
            raise HTTPException(404, "人物不存在。")
        return value

    @router.patch("/api/organizer/people/{person_id}")
    def change_person(person_id: UUID, request: PersonChange):
        try:
            service.memory.change_person(str(person_id), name=request.name, is_self=request.is_self)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return {"updated": True}

    @router.post("/api/organizer/people/{person_id}/merge")
    def merge_person(person_id: UUID, request: MergeInput):
        try:
            service.memory.change_person(str(person_id), merge_into=str(request.target_id))
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return {"merged": True}

    @router.patch("/api/organizer/meetings/{meeting_id}/speakers/{label}")
    def assign_speaker(meeting_id: UUID, label: str, request: SpeakerInput):
        try:
            return service.memory.assign(str(meeting_id), label,
                str(request.person_id) if request.person_id else None, add_sample=request.add_sample)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error

    @router.post("/api/organizer/meetings/{meeting_id}/speakers/refresh")
    def refresh_speakers(meeting_id: UUID):
        if service.store.meeting(meeting_id) is None:
            raise HTTPException(404, "找不到这场会议。")
        folder = service.store.meeting_folder(meeting_id)
        chunks = service.pipeline.read_json(folder / "input.json", [])
        if not chunks:
            raise HTTPException(409, "本场逐字稿尚未生成。")
        return service.memory.identify(str(meeting_id), chunks, refresh=True)

    @router.put("/api/organizer/meetings/{meeting_id}/history")
    def exclude_history(meeting_id: UUID, request: HistoryInput):
        encoded = json.dumps([str(item) for item in request.excluded_ids])
        with service.store.connect() as db:
            changed = db.execute("UPDATE meetings SET excluded_history=?,stale=1 WHERE id=?",
                                 (encoded, str(meeting_id))).rowcount
        if changed != 1:
            raise HTTPException(404, "找不到这场会议。")
        return {"updated": True}

    @router.get("/api/organizer/samples")
    def samples():
        if not service.samples.is_dir():
            return []
        return sorted(path.name for path in service.samples.iterdir()
                      if path.is_file()
                      and path.suffix.lower() in service.pipeline.RECORDING_EXTENSIONS)

    @router.get("/api/organizer/samples/{filename}")
    def sample(filename: str):
        path = service.samples / filename
        if (path.suffix.lower() not in service.pipeline.RECORDING_EXTENSIONS or not path.is_file()
                or path.resolve().parent != service.samples.resolve()):
            raise HTTPException(404)
        return FileResponse(path, filename=path.name)

    @router.get("/api/organizer/import/preview")
    def import_preview():
        from .migration import DEFAULT_ROOT_SOURCE, DEFAULT_SUBAPP_SOURCE, build_plan
        plan = build_plan(DEFAULT_ROOT_SOURCE, DEFAULT_SUBAPP_SOURCE, service.store.data_dir)
        with service.store.connect() as db:
            imported = {row[0] for row in db.execute("SELECT source_key FROM migration_sources")}
        pending = [row["source_id"] for row in plan["records"] if row["source_key"] not in imported]
        warnings = [{"id": row["source_id"], "message": "缺少原始转写/声纹，仍可导入现有资料。"}
                    for row in plan["records"] if not any(
                        item["path"] in {"audio.json", "input.json"} for item in row["files"])]
        people = len(service.pipeline.read_json(DEFAULT_ROOT_SOURCE / "speaker_library.json",
                                                 {"contacts": {}}).get("contacts", {}))
        return {"people": people, "meetings": len(plan["records"]),
                "pending": pending, "warnings": warnings}

    @router.post("/api/organizer/import")
    def import_legacy():
        from .migration import DEFAULT_ROOT_SOURCE, DEFAULT_SUBAPP_SOURCE, apply_plan, build_plan
        with service.process_lock, service.migration_lock:
            with service.store.connect() as db:
                active = db.execute("SELECT 1 FROM meetings WHERE processing_token IS NOT NULL "
                                    "OR status='processing' LIMIT 1").fetchone()
            if active:
                raise HTTPException(409, "有会议正在处理，暂不能导入。")
            plan = build_plan(DEFAULT_ROOT_SOURCE, DEFAULT_SUBAPP_SOURCE, service.store.data_dir)
            preview = import_preview()
            try:
                result = apply_plan(plan, DEFAULT_SUBAPP_SOURCE, service.store.data_dir)
                return {"imported": result["imported"], "failures": [], "warnings": preview["warnings"]}
            except (OSError, ValueError, RuntimeError) as error:
                return {"imported": [], "failures": [{"id": "migration", "message": str(error)}],
                        "warnings": preview["warnings"]}

    return router
