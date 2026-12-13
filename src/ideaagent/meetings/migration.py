"""Preview or apply the one-time migration into .idea-agent/runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from .store import MeetingStore, iso_now
from .memory import MemoryStore
from ideaagent.idea_cards import CardStore


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ROOT_SOURCE = ROOT / ".idea-agent"
DEFAULT_SUBAPP_SOURCE = ROOT / "IdeaAgent-insighttoast" / "private"
DEFAULT_TARGET = DEFAULT_ROOT_SOURCE / "runtime"


@contextmanager
def readonly(path: Path):
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        yield connection
    finally:
        connection.close()


def manifest(folder: Path) -> tuple[str, list[dict]]:
    files = []
    if folder.is_dir():
        for path in sorted(item for item in folder.rglob("*") if item.is_file()):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            files.append({"path": path.relative_to(folder).as_posix(), "size": path.stat().st_size,
                          "sha256": digest})
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest(), files


def stable_target_id(source_key: str, source_id: str, occupied: set[str]) -> str:
    if source_id not in occupied:
        return source_id
    candidate = str(uuid5(NAMESPACE_URL, f"ideaagent-migration:{source_key}"))
    if candidate in occupied:
        raise RuntimeError(f"Stable migrated id also conflicts: {source_key}")
    return candidate


def build_plan(root_source: Path, subapp_source: Path, target: Path) -> dict:
    records, warnings = [], []
    source_db = subapp_source / "insighttoast.sqlite3"
    if source_db.is_file():
        with readonly(source_db) as db:
            for row in db.execute("SELECT * FROM meetings ORDER BY created_at,id"):
                folder = subapp_source / "meetings" / row["id"]
                digest, files = manifest(folder)
                records.append({"source": "subapp", "source_id": row["id"], "source_key": f"subapp:{row['id']}",
                    "folder": str(folder), "manifest_hash": digest, "files": files,
                    "title": row["title"], "original_name": row["original_name"], "status": row["status"],
                    "message": row["message"], "created_at": row["created_at"],
                    "published_at": row["published_at"]})
    elif not subapp_source.exists():
        warnings.append(f"旧子项目来源不存在：{subapp_source}；可用 --subapp-source 显式指定。")
    else:
        warnings.append(f"旧子项目数据库不存在：{source_db}；可用 --subapp-source 显式指定。")
    root_count = 0
    for folder in sorted(root_source.iterdir()) if root_source.is_dir() else []:
        if not folder.is_dir() or folder == target:
            continue
        try:
            UUID(folder.name)
        except ValueError:
            continue
        root_count += 1
        digest, files = manifest(folder)
        has_report = (folder / "report.md").is_file()
        records.append({"source": "root", "source_id": folder.name, "source_key": f"root:{folder.name}",
            "folder": str(folder), "manifest_hash": digest, "files": files,
            "title": f"导入会议 {folder.name[:8]}", "original_name": "legacy",
            "status": "draft" if has_report else "retryable",
            "message": "已导入，请审核。" if has_report else "仅保留录音，可手动重新处理。",
            "created_at": __import__("datetime").datetime.fromtimestamp(folder.stat().st_mtime,
                __import__("datetime").timezone.utc).isoformat(), "published_at": None})
    if not root_source.exists():
        warnings.append(f"旧根项目来源不存在：{root_source}；可用 --root-source 显式指定。")
    elif not root_source.is_dir():
        warnings.append(f"旧根项目来源不是目录：{root_source}；可用 --root-source 显式指定。")
    elif root_count == 0:
        warnings.append(f"旧根项目来源未发现 UUID 会议目录：{root_source}。")
    return {"target": str(target), "records": records,
            "warnings": warnings,
            "summary": {"subapp": sum(row["source"] == "subapp" for row in records),
                        "root": sum(row["source"] == "root" for row in records),
                        "published": sum(bool(row["published_at"]) for row in records),
                        "draft": sum(row["status"] == "draft" for row in records),
                        "retryable": sum(row["status"] == "retryable" for row in records)}}


def copy_verified(source: Path, destination: Path, expected_hash: str) -> None:
    if destination.exists():
        current, _ = manifest(destination)
        if current != expected_hash:
            raise RuntimeError(f"Existing target differs: {destination}")
        return
    staging = destination.parent / f".{destination.name}.staging"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(source, staging)
    current, _ = manifest(staging)
    if current != expected_hash:
        shutil.rmtree(staging)
        raise RuntimeError(f"Copied files failed verification: {source}")
    staging.replace(destination)


def insert_meeting(db, record, meeting_id):
    stamp = iso_now()
    published_revision = 1 if record["published_at"] else None
    revision = published_revision or 0
    db.execute("""INSERT INTO meetings(id,title,original_name,status,message,created_at,updated_at,
        published_at,published_revision,stale,revision,excluded_history)
        VALUES (?,?,?,?,?,?,?,?,?,0,?,'[]')""", (meeting_id, record["title"], record["original_name"],
        record["status"], record["message"], record["created_at"], stamp,
        record["published_at"], published_revision, revision))


def copy_subapp_relations(source_db: Path, store: MeetingStore, id_map: dict[str, str]) -> None:
    if not source_db.is_file():
        return
    with readonly(source_db) as source, store.connect() as target:
        tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for row in source.execute("SELECT * FROM people") if "people" in tables else []:
            target.execute("INSERT OR IGNORE INTO people VALUES (?,?,?,?,?)", tuple(row))
        if "grants" in tables:
            for row in source.execute("SELECT * FROM grants"):
                values = dict(row)
                target.execute("""INSERT OR IGNORE INTO grants(id,meeting_id,participant_name,code_hash,
                    created_at,expires_at,revoked_at,person_id) VALUES (?,?,?,?,?,?,?,?)""",
                    (values["id"], id_map[values["meeting_id"]], values["participant_name"],
                     values["code_hash"], values["created_at"], values["expires_at"], values["revoked_at"],
                     values.get("person_id")))
        for table, columns in (("meeting_speakers", 5), ("meeting_memories", 4)):
            if table not in tables:
                continue
            for row in source.execute(f"SELECT * FROM {table}"):
                values = list(row)
                values[0] = id_map[values[0]]
                target.execute(f"INSERT OR IGNORE INTO {table} VALUES ({','.join('?' * columns)})", values)
        if "voice_samples" in tables:
            for row in source.execute("SELECT * FROM voice_samples"):
                values = list(row)
                values[1] = id_map.get(values[1], values[1])
                target.execute("INSERT OR IGNORE INTO voice_samples VALUES (?,?,?,?,?,?)", values)
        if "context_uses" in tables:
            for row in source.execute("SELECT * FROM context_uses"):
                values = list(row)
                values[0], values[1] = id_map[values[0]], id_map[values[1]]
                target.execute("INSERT OR IGNORE INTO context_uses VALUES (?,?,?,?)", values)
        if "memory_actions" in tables:
            for row in source.execute("SELECT * FROM memory_actions"):
                values = dict(row)
                target.execute("INSERT OR IGNORE INTO memory_actions(id,created_at,action,details) VALUES (?,?,?,?)",
                    (values["id"], values["created_at"], values["action"], values["details"]))


def apply_plan(plan: dict, subapp_source: Path, target: Path) -> dict:
    store = MeetingStore(target)
    with store.connect() as db:
        MemoryStore.migrate(db)
        occupied = {row[0] for row in db.execute("SELECT id FROM meetings")}
        imported = {row["source_key"]: dict(row) for row in db.execute("SELECT * FROM migration_sources")}
    id_by_source_key, completed = {}, []
    for record in plan["records"]:
        previous = imported.get(record["source_key"])
        if previous:
            if previous["manifest_hash"] != record["manifest_hash"]:
                raise RuntimeError(f"Source changed after migration: {record['source_key']}")
            id_by_source_key[record["source_key"]] = previous["meeting_id"]
            continue
        meeting_id = stable_target_id(record["source_key"], record["source_id"], occupied)
        id_by_source_key[record["source_key"]] = meeting_id
        copy_verified(Path(record["folder"]), store.meeting_folder(meeting_id), record["manifest_hash"])
        with store.connect() as db:
            insert_meeting(db, record, meeting_id)
            db.execute("INSERT INTO migration_sources VALUES (?,?,?,?,?)", (record["source_key"],
                record["source_id"], meeting_id, record["manifest_hash"], iso_now()))
        occupied.add(meeting_id)
        completed.append(meeting_id)
    cards = CardStore(target)
    for record in plan["records"]:
        meeting_id = id_by_source_key[record["source_key"]]
        meeting = store.meeting(meeting_id)
        if not cards._path(meeting_id).exists():
            card = cards.load(meeting_id, meeting["revision"], store.meeting_folder(meeting_id))
            if card:
                cards.save(meeting_id, meeting["revision"], card)
    subapp_map = {record["source_id"]: id_by_source_key[record["source_key"]]
                  for record in plan["records"] if record["source"] == "subapp"}
    copy_subapp_relations(subapp_source / "insighttoast.sqlite3", store, subapp_map)
    for record in plan["records"]:
        if not record["published_at"]:
            continue
        meeting_id = id_by_source_key[record["source_key"]]
        folder = store.meeting_folder(meeting_id)
        revision = folder / "published" / "revisions" / "1"
        if not revision.exists() and (folder / "published" / "report.json").is_file():
            revision.mkdir(parents=True)
            shutil.copy2(folder / "published" / "report.json", revision / "report.json")
            shutil.copy2(folder / "published" / "report.md", revision / "report.md")
    with store.connect() as db:
        quick = db.execute("PRAGMA quick_check").fetchone()[0]
        foreign_keys = [tuple(row) for row in db.execute("PRAGMA foreign_key_check")]
    if quick != "ok" or foreign_keys:
        raise RuntimeError(f"Migrated database check failed: {quick}, foreign keys={foreign_keys}")
    return {"target": str(target), "imported": completed, "skipped": len(plan["records"]) - len(completed),
            "quick_check": quick, "foreign_key_errors": foreign_keys,
            "warnings": plan.get("warnings", [])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root-source", type=Path, default=DEFAULT_ROOT_SOURCE,
                        help="旧根项目数据目录；默认 .idea-agent")
    parser.add_argument("--subapp-source", type=Path, default=DEFAULT_SUBAPP_SOURCE,
                        help="旧子项目 private 目录；默认 IdeaAgent-insighttoast/private")
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    plan = build_plan(args.root_source.resolve(), args.subapp_source.resolve(), args.target.resolve())
    if args.apply and not plan["records"]:
        details = " ".join(plan["warnings"])
        parser.error(f"未发现可迁移会议。{details}")
    output = apply_plan(plan, args.subapp_source.resolve(), args.target.resolve()) if args.apply else plan
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return output


if __name__ == "__main__":
    main()
