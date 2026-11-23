"""Independent post-meeting service for IdeaAgent InsightToast."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import shutil
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from typing import Iterator
from uuid import UUID, uuid4
from memory_store import MemoryStore

from dotenv import dotenv_values
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field


PROJECT_DIR = Path(__file__).resolve().parent
ROOT_DIR = PROJECT_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import idea_agent as pipeline  # noqa: E402


for env_file in (PROJECT_DIR / ".env", ROOT_DIR / ".env"):
    for key, value in dotenv_values(env_file, interpolate=False).items():
        if value:
            os.environ.setdefault(key, value)

DATA_DIR = Path(os.environ.get("INSIGHTTOAST_DATA_DIR", PROJECT_DIR / "private"))
MEETING_DIR = DATA_DIR / "meetings"
DB_PATH = DATA_DIR / "insighttoast.sqlite3"
WEB_DIR = PROJECT_DIR / "frontend" / "dist"
MAX_UPLOAD = 100 * 1024 * 1024
RECORDING_EXTENSIONS = {".wav", ".mp3", ".m4a"}
ORGANIZER_COOKIE = "insighttoast_organizer"
PARTICIPANT_COOKIE = "insighttoast_participant"
process_lock = Lock()
schema_lock = Lock()

app = FastAPI(title="IdeaAgent InsightToast")


class PasswordInput(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class GrantInput(BaseModel):
    participant_name: str = Field(default="", max_length=100)
    person_id: UUID | None = None
    expires_at: datetime | None = None


class AccessCodeInput(BaseModel):
    access_code: str = Field(min_length=20, max_length=200)


class PersonInput(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_self: bool | None = None


class MergeInput(BaseModel):
    target_id: UUID


class SpeakerInput(BaseModel):
    person_id: UUID | None = None
    add_sample: bool = False


class HistoryInput(BaseModel):
    excluded_ids: list[UUID]


class PublishInput(BaseModel):
    acknowledge_history: bool = False


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MEETING_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=15)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS meetings (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                original_name TEXT NOT NULL,
                status TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                published_at TEXT
            );
            CREATE TABLE IF NOT EXISTS grants (
                id TEXT PRIMARY KEY,
                meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
                participant_name TEXT NOT NULL,
                code_hash TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT,
                revoked_at TEXT
            );
            CREATE INDEX IF NOT EXISTS grants_meeting_id ON grants(meeting_id);
            """
        )
        with schema_lock:
            if "stale" not in {row[1] for row in db.execute("PRAGMA table_info(meetings)")}:
                backup = DB_PATH.with_suffix(".before-memory.sqlite3")
                if not backup.exists():
                    destination = sqlite3.connect(backup)
                    try:
                        db.backup(destination)
                    finally:
                        destination.close()
            MemoryStore.migrate(db)
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def meeting_folder(meeting_id: str | UUID) -> Path:
    return MEETING_DIR / str(meeting_id)


def memory_store():
    return MemoryStore(connect, MEETING_DIR, pipeline.DATA_DIR, pipeline)


@contextmanager
def editing():
    if not process_lock.acquire(blocking=False):
        raise HTTPException(409, "正在处理会议，请稍后修改。")
    try:
        yield
    finally:
        process_lock.release()


def meeting_row(meeting_id: str | UUID) -> sqlite3.Row:
    with connect() as db:
        row = db.execute("SELECT * FROM meetings WHERE id = ?", (str(meeting_id),)).fetchone()
    if row is None:
        raise HTTPException(404, "找不到会议。")
    return row


def meeting_json(row: sqlite3.Row) -> dict:
    return {key: row[key] for key in (
        "id", "title", "original_name", "status", "message", "created_at", "published_at", "stale", "revision"
    )}


def update_meeting(meeting_id: str | UUID, status: str, message: str, *, published_at: str | None = None) -> None:
    with connect() as db:
        if published_at is None:
            db.execute(
                "UPDATE meetings SET status = ?, message = ? WHERE id = ?",
                (status, message, str(meeting_id)),
            )
        else:
            db.execute(
                "UPDATE meetings SET status = ?, message = ?, published_at = ? WHERE id = ?",
                (status, message, published_at, str(meeting_id)),
            )


def create_meeting(title: str, original_name: str) -> str:
    meeting_id = str(uuid4())
    with connect() as db:
        db.execute(
            "INSERT INTO meetings(id,title,original_name,status,message,created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (meeting_id, title, original_name, "processing", "等待处理…", iso_now()),
        )
    meeting_folder(meeting_id).mkdir(parents=True)
    return meeting_id


def session_secret() -> bytes:
    explicit = os.environ.get("INSIGHTTOAST_SESSION_SECRET", "")
    password = os.environ.get("INSIGHTTOAST_ORGANIZER_PASSWORD", "")
    return hashlib.sha256((explicit or f"local-session:{password}").encode("utf-8")).digest()


def encode_part(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def decode_part(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def make_session(payload: dict, lifetime: timedelta) -> str:
    body = {**payload, "exp": int((utc_now() + lifetime).timestamp())}
    encoded = encode_part(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    signature = encode_part(hmac.digest(session_secret(), encoded.encode("ascii"), "sha256"))
    return f"{encoded}.{signature}"


def read_session(token: str | None) -> dict | None:
    if not token:
        return None
    try:
        encoded, supplied = token.split(".", 1)
        expected = encode_part(hmac.digest(session_secret(), encoded.encode("ascii"), "sha256"))
        if not hmac.compare_digest(supplied, expected):
            return None
        payload = json.loads(decode_part(encoded))
        if int(payload["exp"]) <= int(utc_now().timestamp()):
            return None
        return payload
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def cookie_options() -> dict:
    return {
        "httponly": True,
        "secure": os.environ.get("INSIGHTTOAST_COOKIE_SECURE") == "1",
        "samesite": "strict",
        "path": "/",
    }


def require_organizer(request: Request) -> None:
    session = read_session(request.cookies.get(ORGANIZER_COOKIE))
    if not session or session.get("role") != "organizer":
        raise HTTPException(401, "请先以组织者身份登录。")


def grant_status(row: sqlite3.Row) -> str | None:
    if row["revoked_at"]:
        return "该访问授权已撤销。"
    if row["expires_at"] and datetime.fromisoformat(row["expires_at"]) <= utc_now():
        return "该访问授权已过期。"
    return None


def active_participant(request: Request, meeting_id: str | UUID) -> tuple[sqlite3.Row, sqlite3.Row]:
    session = read_session(request.cookies.get(PARTICIPANT_COOKIE))
    if not session or session.get("role") != "participant":
        raise HTTPException(401, "请先输入本场访问码。")
    if session.get("meeting_id") != str(meeting_id):
        raise HTTPException(403, "该访问码不属于这场会议。")
    with connect() as db:
        grant = db.execute("SELECT * FROM grants WHERE id = ?", (session.get("grant_id"),)).fetchone()
        meeting = db.execute("SELECT * FROM meetings WHERE id = ?", (str(meeting_id),)).fetchone()
    if grant is None or meeting is None or grant["meeting_id"] != str(meeting_id):
        raise HTTPException(403, "访问授权无效。")
    if reason := grant_status(grant):
        raise HTTPException(403, reason)
    if not meeting["published_at"]:
        raise HTTPException(403, "本场报告尚未发布。")
    return grant, meeting


def report_payload(meeting: sqlite3.Row, chunks: list[dict], markdown: str) -> dict:
    cards = []
    for chunk in chunks:
        for event in chunk.get("events", []):
            if event.get("event") != "insight_generated":
                continue
            insight = event.get("data", {}).get("insight")
            if not isinstance(insight, dict) or insight.get("type") != "text":
                continue
            cards.append({
                **insight,
                "source_chunk_index": chunk["chunk_index"],
                "quote": {
                    "speaker": chunk.get("speaker", "未识别"),
                    "content": chunk.get("content", ""),
                    "start_timestamp": chunk.get("start_timestamp", 0),
                    "end_timestamp": chunk.get("end_timestamp", 0),
                },
            })
    return {
        "meeting_id": meeting["id"],
        "title": meeting["title"],
        "published_at": meeting["published_at"],
        "markdown": markdown,
        "cards": cards,
    }


def process_meeting(meeting_id: str, upload: Path) -> None:
    folder = meeting_folder(meeting_id)
    try:
        with process_lock, pipeline.track_calls(folder):
            update_meeting(meeting_id, "processing", "正在转写并区分说话人…")
            chunks = pipeline.transcribe(folder, upload)
            pipeline.save_json(folder / "input.json", chunks)
            analyze_meeting(meeting_id, chunks)
    except Exception as error:
        pipeline.logger.exception("InsightToast meeting processing failed")
        message = str(error) if isinstance(error, RuntimeError) else "处理失败，详情见本机终端。"
        update_meeting(meeting_id, "error", message)


def analyze_meeting(meeting_id, chunks):
    folder, store = meeting_folder(meeting_id), memory_store()
    update_meeting(meeting_id, "processing", "正在匹配人物并读取相关历史…")
    people = store.identify(meeting_id, chunks)
    candidates = store.candidates(meeting_id)
    state = pipeline.clarification_state(folder)
    answers = pipeline.user_answers(folder)["answers"]
    defaults = [item["question"] for item in state["questions"] if item["defaulted"]]
    plan = pipeline.plan_research(chunks, answers, defaults,
        len(state["questions"]) < pipeline.MAX_CLARIFICATION_QUESTIONS, history=candidates, people=people)
    pending, overflow, had_user_tasks = pipeline.collect_clarifications(folder, plan)
    store.save_memory(meeting_id, plan, chunks)
    store.save_context(meeting_id, candidates, plan.history_ids)
    pipeline.replace_json(folder / "history_context.json", {
        "candidates": candidates, "selected_ids": plan.history_ids,
        "people": people, "limits": {"candidates": 20, "selected": 5, "characters": 12000}})
    if pending:
        update_meeting(meeting_id, "waiting_user", f"有 {len(pending)} 个高层问题待回答，可选择稍后。")
        return
    if had_user_tasks:
        plan = pipeline.plan_research(chunks, answers, list(dict.fromkeys(defaults + overflow)), False,
                                      history=candidates, people=people)
        store.save_memory(meeting_id, plan, chunks)
        store.save_context(meeting_id, candidates, plan.history_ids)
    selected = [item for item in candidates if item["id"] in plan.history_ids]
    pipeline.replace_json(folder / "history_context.json", {
        "candidates": candidates, "selected_ids": plan.history_ids,
        "people": people, "limits": {"candidates": 20, "selected": 5, "characters": 12000}})
    # Preserve the previous draft for provenance; published snapshots stay unchanged.
    row = meeting_row(meeting_id)
    if (folder / "report.md").is_file():
        revisions = folder / "revisions"
        revisions.mkdir(exist_ok=True)
        shutil.copy2(folder / "report.md", revisions / f'{row["revision"]}.md')
    update_meeting(meeting_id, "processing", "正在检索并生成会后简报…")
    partial = pipeline.generate_result(folder, chunks, plan, history=selected)
    with connect() as db:
        db.execute("UPDATE meetings SET stale=0,revision=revision+1 WHERE id=?", (meeting_id,))
    message = "草稿已生成；部分检索未完成，请审核。" if partial else "草稿已生成，请审核后发布。"
    update_meeting(meeting_id, "draft", message)


def reanalyze_meeting(meeting_id):
    try:
        folder = meeting_folder(meeting_id)
        with process_lock, pipeline.track_calls(folder):
            if (folder / "audio.json").is_file():
                chunks = pipeline.load_transcript(folder / "audio.json")
            else:
                chunks = pipeline.read_json(folder / "input.json", [])
                for chunk in chunks:
                    chunk["events"] = []
            analyze_meeting(meeting_id, chunks)
    except Exception as error:
        pipeline.logger.exception("Meeting reanalysis failed")
        update_meeting(meeting_id, "error", str(error) if isinstance(error, RuntimeError) else "重新分析失败，可重试。")


def save_upload(upload: UploadFile, target: Path) -> None:
    total = 0
    with target.open("wb") as output:
        while data := upload.file.read(1024 * 1024):
            total += len(data)
            if total > MAX_UPLOAD:
                raise HTTPException(400, "请选择不超过 100 MB 的录音。")
            output.write(data)
    if total == 0:
        raise HTTPException(400, "请选择非空录音。")


def require_processing_setup() -> None:
    missing = [key for key in ("HF_TOKEN", "DEEPSEEK_API_KEY") if not os.environ.get(key)]
    if missing:
        raise HTTPException(503, f"请先配置 {', '.join(missing)} 并重启服务。")
    if not pipeline.find_ffmpeg():
        raise HTTPException(503, "当前服务找不到 FFmpeg，请检查父项目 .tools 目录或 PATH。")


@app.post("/api/organizer/login")
def organizer_login(credentials: PasswordInput) -> Response:
    password = os.environ.get("INSIGHTTOAST_ORGANIZER_PASSWORD", "")
    if not password:
        raise HTTPException(503, "请先配置 INSIGHTTOAST_ORGANIZER_PASSWORD 并重启服务。")
    if not hmac.compare_digest(credentials.password, password):
        raise HTTPException(401, "组织者密码错误。")
    response = JSONResponse({"authenticated": True})
    response.set_cookie(ORGANIZER_COOKIE, make_session({"role": "organizer"}, timedelta(hours=8)), **cookie_options())
    return response


@app.post("/api/organizer/logout")
def organizer_logout() -> Response:
    response = JSONResponse({"authenticated": False})
    response.delete_cookie(ORGANIZER_COOKIE, path="/")
    return response


@app.get("/api/organizer/meetings")
def list_meetings(person_id: UUID | None = None, _: None = Depends(require_organizer)) -> list[dict]:
    with connect() as db:
        if person_id:
            rows = db.execute("SELECT DISTINCT m.* FROM meetings m JOIN meeting_speakers s ON s.meeting_id=m.id "
                              "WHERE s.person_id=? ORDER BY m.created_at DESC", (str(person_id),)).fetchall()
        else:
            rows = db.execute("SELECT * FROM meetings ORDER BY created_at DESC").fetchall()
    return [meeting_json(row) for row in rows]


@app.post("/api/organizer/meetings", status_code=202)
def upload_meeting(
    tasks: BackgroundTasks,
    file: UploadFile = File(),
    title: str = Form(default=""),
    _: None = Depends(require_organizer),
) -> dict:
    require_processing_setup()
    extension = Path(file.filename or "").suffix.lower()
    if extension not in RECORDING_EXTENSIONS:
        raise HTTPException(400, "请选择 WAV、MP3 或 M4A 录音。")
    clean_title = " ".join(title.split())[:200] or Path(file.filename or "会议").stem[:200]
    meeting_id = create_meeting(clean_title, Path(file.filename or "recording").name)
    target = meeting_folder(meeting_id) / f"upload{extension}"
    try:
        save_upload(file, target)
    except Exception:
        shutil.rmtree(meeting_folder(meeting_id), ignore_errors=True)
        with connect() as db:
            db.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
        raise
    tasks.add_task(process_meeting, meeting_id, target)
    return {"meeting_id": meeting_id, "status": "processing"}


@app.get("/api/organizer/meetings/{meeting_id}")
def organizer_meeting(meeting_id: UUID, _: None = Depends(require_organizer)) -> dict:
    row = meeting_row(meeting_id)
    result = meeting_json(row)
    result["speakers"] = memory_store().speakers(str(meeting_id))
    result["history"] = memory_store().context(str(meeting_id))
    result["excluded_history"] = json.loads(row["excluded_history"])
    result["api_usage"] = pipeline.read_json(meeting_folder(meeting_id) / "api_usage.json", {"runs": []})
    state = pipeline.clarification_state(meeting_folder(meeting_id))
    answered = {item["id"] for item in pipeline.user_answers(meeting_folder(meeting_id))["answers"]}
    result["questions"] = [item for item in state["questions"] if item["id"] not in answered and not item["defaulted"]]
    folder = meeting_folder(meeting_id)
    transcript_path = folder / "input.json"
    report_path = folder / "report.md"
    if transcript_path.is_file():
        chunks = pipeline.read_json(transcript_path, [])
        result["transcript"] = chunks
        if report_path.is_file():
            result["report"] = report_payload(row, chunks, report_path.read_text(encoding="utf-8"))
    return result


@app.get("/api/organizer/meetings/{meeting_id}/audio")
def organizer_audio(meeting_id: UUID, _: None = Depends(require_organizer)) -> FileResponse:
    meeting_row(meeting_id)
    path = meeting_folder(meeting_id) / "audio.m4a"
    if not path.is_file():
        raise HTTPException(404, "录音尚不可用。")
    return FileResponse(path, media_type="audio/mp4", headers={"Cache-Control": "no-store"})


@app.get("/api/organizer/meetings/{meeting_id}/transcript")
def organizer_transcript(meeting_id: UUID, _: None = Depends(require_organizer)) -> Response:
    meeting_row(meeting_id)
    path = meeting_folder(meeting_id) / "input.json"
    if not path.is_file():
        raise HTTPException(404, "逐字稿尚不可用。")
    return FileResponse(path, media_type="application/json", headers={"Cache-Control": "no-store"})


@app.post("/api/organizer/meetings/{meeting_id}/publish")
def publish_meeting(meeting_id: UUID, request: PublishInput = PublishInput(), _: None = Depends(require_organizer)) -> dict:
    row = meeting_row(meeting_id)
    if row["status"] not in {"draft", "published"}:
        raise HTTPException(409, "报告草稿尚未生成。")
    if row["stale"]:
        raise HTTPException(409, "人物或历史已变化，请先重新分析。")
    if memory_store().context(str(meeting_id)) and not request.acknowledge_history:
        raise HTTPException(409, "请预览历史使用记录并确认发布。")
    folder = meeting_folder(meeting_id)
    chunks = pipeline.read_json(folder / "input.json", None)
    report_path = folder / "report.md"
    if not isinstance(chunks, list) or not report_path.is_file():
        raise HTTPException(409, "报告草稿不完整。")
    stamp = row["published_at"] or iso_now()
    snapshot_row = dict(row)
    snapshot_row["published_at"] = stamp
    snapshot = report_payload(snapshot_row, chunks, report_path.read_text(encoding="utf-8"))
    published = folder / "published"
    published.mkdir(exist_ok=True)
    pipeline.replace_json(published / "report.json", snapshot)
    temporary = published / "report.tmp"
    temporary.write_text(snapshot["markdown"], encoding="utf-8")
    temporary.replace(published / "report.md")
    update_meeting(meeting_id, "published", "报告已发布。", published_at=stamp)
    return {"meeting_id": str(meeting_id), "published_at": stamp}


@app.post("/api/organizer/meetings/{meeting_id}/unpublish")
def unpublish_meeting(meeting_id: UUID, _: None = Depends(require_organizer)):
    meeting_row(meeting_id)
    with editing(), connect() as db:
        db.execute("UPDATE meetings SET published_at=NULL,status='draft',message='已撤回发布。' WHERE id=?", (str(meeting_id),))
    return {"unpublished": True}


@app.get("/api/organizer/people")
def list_people(_: None = Depends(require_organizer)):
    return memory_store().people()


@app.get("/api/organizer/people/{person_id}")
def person_detail(person_id: UUID, _: None = Depends(require_organizer)):
    person = next((p for p in memory_store().people() if p["id"] == str(person_id)), None)
    if person is None:
        raise HTTPException(404, "人物不存在或已合并。")
    return {**person, "meetings": list_meetings(person_id, None)}


@app.patch("/api/organizer/people/{person_id}")
def update_person(person_id: UUID, request: PersonInput, _: None = Depends(require_organizer)):
    with editing():
        try:
            memory_store().change_person(str(person_id), request.name, request.is_self)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
    return {"updated": True}


@app.post("/api/organizer/people/{person_id}/merge")
def merge_person(person_id: UUID, request: MergeInput, _: None = Depends(require_organizer)):
    with editing():
        try:
            memory_store().change_person(str(person_id), merge_into=str(request.target_id))
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
    return {"merged": True}


@app.patch("/api/organizer/meetings/{meeting_id}/speakers/{label}")
def assign_speaker(meeting_id: UUID, label: str, request: SpeakerInput, _: None = Depends(require_organizer)):
    meeting_row(meeting_id)
    with editing():
        try:
            memory_store().assign(str(meeting_id), label, str(request.person_id) if request.person_id else None, request.add_sample)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
    return {"updated": True}


@app.put("/api/organizer/meetings/{meeting_id}/history")
def exclude_history(meeting_id: UUID, request: HistoryInput, _: None = Depends(require_organizer)):
    meeting_row(meeting_id)
    with editing(), connect() as db:
        db.execute("UPDATE meetings SET excluded_history=?,stale=1 WHERE id=?",
                   (json.dumps([str(item) for item in request.excluded_ids]), str(meeting_id)))
        MemoryStore.invalidate(db, [str(meeting_id)])
    return {"updated": True}


@app.post("/api/organizer/meetings/{meeting_id}/reanalyze", status_code=202)
def reanalyze(meeting_id: UUID, tasks: BackgroundTasks, _: None = Depends(require_organizer)):
    require_processing_setup()
    with editing():
        row = meeting_row(meeting_id)
        if row["status"] == "processing":
            raise HTTPException(409, "本场正在处理。")
        update_meeting(meeting_id, "processing", "等待重新分析…")
    tasks.add_task(reanalyze_meeting, str(meeting_id))
    return {"status": "processing"}


@app.post("/api/organizer/meetings/{meeting_id}/clarifications")
def clarify(meeting_id: UUID, request: pipeline.ClarificationAction, tasks: BackgroundTasks,
            _: None = Depends(require_organizer)):
    with editing():
        if meeting_row(meeting_id)["status"] != "waiting_user":
            raise HTTPException(409, "本场不在等待答复。")
        folder = meeting_folder(meeting_id)
        state = pipeline.clarification_state(folder)
        saved = pipeline.user_answers(folder)
        answered = {item["id"]: item for item in saved["answers"]}
        questions = {q["id"]: q for q in state["questions"]}
        if request.action == "open":
            if not state["open_ids"]:
                for q in state["questions"]:
                    if q["id"] not in answered and not q["defaulted"]:
                        q["attempts"] += 1
                        state["open_ids"].append(q["id"])
        else:
            supplied = {a.id: a.answer.strip() for a in request.answers if a.answer.strip()}
            if not state["open_ids"] or not set(supplied).issubset(state["open_ids"]):
                raise HTTPException(409, "请先展开当前问题。")
            if len(supplied) != len([a for a in request.answers if a.answer.strip()]):
                raise HTTPException(400, "同一问题只能提交一次。")
            if (request.action == "submit" and not supplied) or (request.action == "later" and supplied):
                raise HTTPException(400, "请填写答复，或选择稍后回答。")
            for key, answer in supplied.items():
                answered[key] = {"id": key, "question": questions[key]["question"], "answer": answer}
            for key in set(state["open_ids"]) - set(supplied):
                if questions[key]["attempts"] >= pipeline.MAX_CLARIFICATION_ATTEMPTS:
                    questions[key]["defaulted"] = True
            state["open_ids"] = []
        pipeline.replace_json(folder / "draft_plan.json", state)
        pipeline.replace_json(folder / "user_answers.json", {"answers": list(answered.values())})
        pending = [q for q in state["questions"] if q["id"] not in answered and not q["defaulted"]]
        if not pending:
            update_meeting(meeting_id, "processing", "正在根据答复更新计划…")
            tasks.add_task(reanalyze_meeting, str(meeting_id))
    return {"questions": pending}


@app.get("/api/organizer/import/preview")
def import_preview(_: None = Depends(require_organizer)):
    return memory_store().import_preview()


@app.post("/api/organizer/import")
def import_legacy(_: None = Depends(require_organizer)):
    with editing():
        return memory_store().import_legacy()


@app.get("/api/organizer/meetings/{meeting_id}/grants")
def list_grants(meeting_id: UUID, _: None = Depends(require_organizer)) -> list[dict]:
    meeting_row(meeting_id)
    with connect() as db:
        rows = db.execute(
            "SELECT id, meeting_id, participant_name, created_at, expires_at, revoked_at "
            "FROM grants WHERE meeting_id = ? ORDER BY created_at DESC",
            (str(meeting_id),),
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/organizer/meetings/{meeting_id}/grants", status_code=201)
def create_grant(meeting_id: UUID, request: GrantInput, _: None = Depends(require_organizer)) -> dict:
    meeting_row(meeting_id)
    participant_name = " ".join(request.participant_name.split())
    if request.person_id:
        person = next((p for p in memory_store().people() if p["id"] == str(request.person_id)), None)
        if person is None:
            raise HTTPException(400, "人物不存在。")
        participant_name = person["name"]
    if not participant_name:
        raise HTTPException(400, "请填写参会者姓名。")
    expires_at = request.expires_at
    if expires_at is not None:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        expires_at = expires_at.astimezone(timezone.utc)
        if expires_at <= utc_now():
            raise HTTPException(400, "到期时间必须晚于当前时间。")
    access_code = secrets.token_urlsafe(32)
    grant_id = str(uuid4())
    with connect() as db:
        db.execute(
            "INSERT INTO grants(id,meeting_id,participant_name,code_hash,created_at,expires_at,person_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                grant_id,
                str(meeting_id),
                participant_name,
                hashlib.sha256(access_code.encode("utf-8")).hexdigest(),
                iso_now(),
                expires_at.isoformat() if expires_at else None,
                str(request.person_id) if request.person_id else None,
            ),
        )
    return {"id": grant_id, "meeting_id": str(meeting_id), "access_code": access_code}


@app.post("/api/organizer/grants/{grant_id}/revoke")
def revoke_grant(grant_id: UUID, _: None = Depends(require_organizer)) -> dict:
    with connect() as db:
        cursor = db.execute(
            "UPDATE grants SET revoked_at = COALESCE(revoked_at, ?) WHERE id = ?",
            (iso_now(), str(grant_id)),
        )
    if cursor.rowcount != 1:
        raise HTTPException(404, "找不到授权。")
    return {"id": str(grant_id), "revoked": True}


@app.post("/api/participant/login")
def participant_login(credentials: AccessCodeInput) -> Response:
    code_hash = hashlib.sha256(credentials.access_code.encode("utf-8")).hexdigest()
    with connect() as db:
        grant = db.execute("SELECT * FROM grants WHERE code_hash = ?", (code_hash,)).fetchone()
    if grant is None or (reason := grant_status(grant)):
        raise HTTPException(403, reason if grant is not None else "访问码无效。")
    token = make_session(
        {"role": "participant", "grant_id": grant["id"], "meeting_id": grant["meeting_id"]},
        timedelta(hours=24),
    )
    response = JSONResponse({"meeting_id": grant["meeting_id"]})
    response.set_cookie(PARTICIPANT_COOKIE, token, **cookie_options())
    return response


@app.post("/api/participant/logout")
def participant_logout() -> Response:
    response = JSONResponse({"authenticated": False})
    response.delete_cookie(PARTICIPANT_COOKIE, path="/")
    return response


@app.get("/api/participant/session")
def participant_session(request: Request) -> dict:
    session = read_session(request.cookies.get(PARTICIPANT_COOKIE))
    if not session or session.get("role") != "participant":
        raise HTTPException(401, "请先输入本场访问码。")
    active_participant(request, session.get("meeting_id", ""))
    return {"meeting_id": session["meeting_id"]}


@app.get("/api/participant/meetings/{meeting_id}/report")
def participant_report(meeting_id: UUID, request: Request) -> Response:
    active_participant(request, meeting_id)
    path = meeting_folder(meeting_id) / "published" / "report.json"
    if not path.is_file():
        raise HTTPException(404, "找不到已发布报告。")
    return FileResponse(path, media_type="application/json", headers={"Cache-Control": "no-store"})


@app.get("/api/participant/meetings/{meeting_id}/report.md")
def participant_download(meeting_id: UUID, request: Request) -> Response:
    active_participant(request, meeting_id)
    path = meeting_folder(meeting_id) / "published" / "report.md"
    if not path.is_file():
        raise HTTPException(404, "找不到已发布报告。")
    return FileResponse(
        path,
        media_type="text/markdown",
        filename="meeting-report.md",
        headers={"Cache-Control": "no-store"},
    )


if (WEB_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")


@app.get("/", include_in_schema=False)
@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str = "") -> FileResponse:
    if path.startswith("api/"):
        raise HTTPException(404)
    index = WEB_DIR / "index.html"
    if not index.is_file():
        raise HTTPException(503, "请先在 IdeaAgent-insighttoast/frontend 运行 npm.cmd run build。")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
