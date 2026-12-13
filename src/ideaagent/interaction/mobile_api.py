"""Mobile authentication, session state and FastAPI route behavior."""

from __future__ import annotations

import math
from uuid import UUID

from fastapi import HTTPException

from ideaagent.api.security import InvalidSharedToken, MissingSharedToken, validate_shared_token
from ideaagent.interaction.mobile import new_session, session_view


def require_mobile_token(runtime, request) -> None:
    try:
        validate_shared_token(
            runtime.os.environ.get("PHYSIO_TOKEN"), request.headers.get("x-physio-token", ""),
        )
    except MissingSharedToken:
        raise HTTPException(503, "请先在本机 .env 配置 PHYSIO_TOKEN 并重启服务。")
    except InvalidSharedToken:
        raise HTTPException(403, "手机接口校验失败。")


def pending_status(runtime) -> dict:
    if runtime.unified_service is not None:
        return runtime.unified_service.mobile_pending_status()
    current = runtime.status()
    can_start = (
        current.get("phase") == "waiting_user"
        and current.get("pending_questions", 0) > 0
        and not current.get("questions")
    )
    return {
        "result": current.get("result"),
        "phase": current.get("phase"),
        "message": current.get("message", ""),
        "pending_questions": current.get("pending_questions", 0),
        "questions": current.get("questions", []),
        "clarification_batch_id": current.get("clarification_batch_id"),
        "can_start": can_start,
    }


def get_session(runtime, session_id):
    if runtime.mobile_session is None or runtime.mobile_session["id"] != str(session_id):
        raise HTTPException(404, "找不到这次手机监听。")
    return runtime.mobile_session


def status(runtime, request):
    require_mobile_token(runtime, request)
    pending = pending_status(runtime)
    with runtime.mobile_lock:
        session = session_view(runtime.mobile_session) if (
            runtime.mobile_session
            and runtime.mobile_session["result"] == pending["result"]
            and runtime.mobile_session.get("clarification_batch_id") == pending.get("clarification_batch_id")
        ) else None
    return {**pending, "session": session}


def start_session(runtime, request):
    require_mobile_token(runtime, request)
    pending = pending_status(runtime)
    if not pending["can_start"]:
        raise HTTPException(409, "当前没有尚未打开的待确认问题。")
    try:
        runtime.har_model.ensure_loaded()
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from None
    with runtime.mobile_lock:
        current = runtime.mobile_session
        if current and (current["active"] or current["prompt_ready"]):
            if (current["result"] == pending["result"]
                    and current.get("clarification_batch_id") == pending.get("clarification_batch_id")):
                return {**session_view(current), "sample_rate_hz": 50, "inference_channels": 3}
            current["active"] = False
            current["prompt_ready"] = False
        runtime.mobile_session = new_session(
            pending["result"], pending.get("clarification_batch_id"), runtime._now(),
            lambda: runtime.WalkingStillDetector(runtime.har_model),
        )
        return {**session_view(runtime.mobile_session), "sample_rate_hz": 50, "inference_channels": 3}


def receive_samples(runtime, session_id, batch, request):
    require_mobile_token(runtime, request)
    current = pending_status(runtime)
    with runtime.mobile_lock:
        session = get_session(runtime, session_id)
        now = runtime._now()
        if (current["result"] != session["result"]
                or current.get("clarification_batch_id") != session.get("clarification_batch_id")
                or current["phase"] != "waiting_user"
                or current["pending_questions"] == 0 or current["questions"]):
            session["active"] = False
            raise HTTPException(409, "待确认问题已经更新，请停止本次监听。")
        if not session["active"]:
            return {**session_view(session), "stop": True}
        if batch.seq <= session["last_seq"]:
            return {**session_view(session), "duplicate": True, "stop": False}
        if (session["last_received_at"]
                and now - session["last_received_at"] > runtime.MOBILE_CONNECTION_STALE_SECONDS):
            session["detector"].reset()
        gyro_fields = [(sample.gx, sample.gy, sample.gz, sample.gyro_timestamp) for sample in batch.samples]
        if any(any(value is None for value in values) and any(value is not None for value in values)
               for values in gyro_fields):
            raise HTTPException(400, "每个陀螺仪样本必须同时包含 gx、gy、gz 和 gyro_timestamp。")
        if not all(math.isfinite(value) for sample in batch.samples
                   for value in (sample.ax, sample.ay, sample.az, sample.gx, sample.gy, sample.gz)
                   if value is not None):
            raise HTTPException(400, "IMU 样本包含无效数值。")
        inference = None
        for sample in batch.samples:
            inference = session["detector"].add(
                sample.timestamp, (sample.ax, sample.ay, sample.az),
            ) or inference
        session["last_seq"] = batch.seq
        session["last_received_at"] = now
        if inference and inference["triggered"]:
            session["active"] = False
            session["prompt_ready"] = True
        return {
            **session_view(session),
            "stop": session["prompt_ready"],
            "channels_received": 6 if gyro_fields and all(values[0] is not None for values in gyro_fields) else 3,
        }


def read_session(runtime, session_id, request):
    require_mobile_token(runtime, request)
    with runtime.mobile_lock:
        return session_view(get_session(runtime, session_id))


def stop_session(runtime, session_id, request):
    require_mobile_token(runtime, request)
    with runtime.mobile_lock:
        session = get_session(runtime, session_id)
        session["active"] = False
        session["detector"].reset()
        return session_view(session)


def open_questions(runtime, session_id, request, tasks):
    require_mobile_token(runtime, request)
    pending = pending_status(runtime)
    with runtime.mobile_lock:
        session = get_session(runtime, session_id)
        if (session["result"] != pending["result"]
                or session.get("clarification_batch_id") != pending.get("clarification_batch_id")):
            raise HTTPException(409, "待确认问题已经更新，请重新监听。")
        if not session["prompt_ready"]:
            raise HTTPException(409, "尚未检测到步行转静止。")
        result_id = UUID(session["result"])
        batch_id = session.get("clarification_batch_id")
    opened = (runtime.unified_service.open_batch(batch_id)
              if runtime.unified_service is not None else runtime.update_clarifications(
                  result_id, runtime.ClarificationAction(action="open"), tasks, x_idea_agent="1"))
    with runtime.mobile_lock:
        get_session(runtime, session_id)["prompt_opened"] = True
    return opened


def submit_clarifications(runtime, session_id, change, request, tasks):
    require_mobile_token(runtime, request)
    if change.action == "open":
        raise HTTPException(400, "请使用手机问题打开接口。")
    pending = pending_status(runtime)
    with runtime.mobile_lock:
        session = get_session(runtime, session_id)
        if (session["result"] != pending["result"]
                or session.get("clarification_batch_id") != pending.get("clarification_batch_id")):
            raise HTTPException(409, "待确认问题已经更新，请重新监听。")
        if not session["prompt_opened"]:
            raise HTTPException(409, "请先打开这批问题。")
        result_id = UUID(session["result"])
        batch_id = session.get("clarification_batch_id")
    updated = (runtime.unified_service.submit_batch(batch_id, change, tasks)
               if runtime.unified_service is not None else runtime.update_clarifications(
                   result_id, change, tasks, x_idea_agent="1"))
    with runtime.mobile_lock:
        session = get_session(runtime, session_id)
        session["active"] = False
        session["prompt_ready"] = False
    return updated


def register_routes(app, runtime) -> None:
    app.add_api_route("/api/idea-agent/mobile/status", runtime.mobile_status, methods=["GET"])
    app.add_api_route("/api/idea-agent/mobile/session/start", runtime.start_mobile_session, methods=["POST"])
    app.add_api_route("/api/idea-agent/mobile/session/{session_id}/samples",
                      runtime.receive_mobile_samples, methods=["POST"])
    app.add_api_route("/api/idea-agent/mobile/session/{session_id}", runtime.read_mobile_session, methods=["GET"])
    app.add_api_route("/api/idea-agent/mobile/session/{session_id}/stop",
                      runtime.stop_mobile_session, methods=["POST"])
    app.add_api_route("/api/idea-agent/mobile/session/{session_id}/open",
                      runtime.open_mobile_questions, methods=["POST"])
    app.add_api_route("/api/idea-agent/mobile/session/{session_id}/clarifications",
                      runtime.submit_mobile_clarifications, methods=["POST"])
