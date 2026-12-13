"""Register HTTP and WebSocket routes for the local application."""

from pathlib import Path

from fastapi import FastAPI


def register_routes(app: FastAPI, module, root: Path, runtime_dir: Path):
    from ideaagent.interaction import mobile_api
    from ideaagent.meetings.memory import MemoryStore
    from ideaagent.meetings.organizer import OrganizerService, create_router
    from ideaagent.meetings.store import MeetingStore

    mobile_api.register_routes(app, module)
    meeting_store = MeetingStore(runtime_dir)
    memory_store = MemoryStore(meeting_store, module)
    unified_service = OrganizerService(root, module, meeting_store, memory_store)
    app.include_router(create_router(unified_service))
    return meeting_store, memory_store, unified_service
