"""Persistent meetings, clarification batches, publication and access grants."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator
from uuid import UUID, uuid4


UNSET = object()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat()


class SessionSigner:
    def __init__(self, secret: str):
        if not secret:
            raise ValueError("Session secret is required.")
        self.secret = hashlib.sha256(secret.encode()).digest()

    @staticmethod
    def _encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")

    def make(self, payload: dict, lifetime: timedelta) -> str:
        body = {**payload, "exp": int((utc_now() + lifetime).timestamp())}
        encoded = self._encode(json.dumps(body, separators=(",", ":")).encode())
        signature = self._encode(hmac.digest(self.secret, encoded.encode("ascii"), "sha256"))
        return f"{encoded}.{signature}"

    def read(self, token: str | None) -> dict | None:
        if not token:
            return None
        try:
            encoded, supplied = token.split(".", 1)
            expected = self._encode(hmac.digest(self.secret, encoded.encode("ascii"), "sha256"))
            if not hmac.compare_digest(supplied, expected):
                return None
            raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            payload = json.loads(raw)
            return payload if int(payload["exp"]) > int(utc_now().timestamp()) else None
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return None


class MeetingStore:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.meetings_dir = self.data_dir / "meetings"
        self.db_path = self.data_dir / "ideaagent.sqlite3"
        self.initialize()

    def initialize(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.meetings_dir.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS meetings (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, original_name TEXT NOT NULL,
                    status TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, published_at TEXT, published_revision INTEGER,
                    published_from_revision INTEGER,
                    stale INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 0,
                    excluded_history TEXT NOT NULL DEFAULT '[]', processing_token TEXT
                );
                CREATE TABLE IF NOT EXISTS grants (
                    id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
                    participant_name TEXT NOT NULL, code_hash TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL,
                    expires_at TEXT, revoked_at TEXT, person_id TEXT
                );
                CREATE INDEX IF NOT EXISTS grants_meeting_id ON grants(meeting_id);
                CREATE TABLE IF NOT EXISTS clarification_batches (
                    id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
                    generation INTEGER NOT NULL, questions TEXT NOT NULL, state TEXT NOT NULL,
                    opened_at TEXT, closed_at TEXT, created_at TEXT NOT NULL,
                    UNIQUE(meeting_id,generation)
                );
                CREATE TABLE IF NOT EXISTS clarification_answers (
                    batch_id TEXT NOT NULL REFERENCES clarification_batches(id) ON DELETE CASCADE,
                    question_id INTEGER NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL,
                    created_at TEXT NOT NULL, PRIMARY KEY(batch_id,question_id)
                );
                CREATE TABLE IF NOT EXISTS migration_sources (
                    source_key TEXT PRIMARY KEY, source_id TEXT NOT NULL,
                    meeting_id TEXT NOT NULL REFERENCES meetings(id), manifest_hash TEXT NOT NULL,
                    imported_at TEXT NOT NULL
                );
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(meetings)")}
            for column, definition in (
                ("updated_at", "TEXT NOT NULL DEFAULT ''"),
                ("published_revision", "INTEGER"),
                ("published_from_revision", "INTEGER"),
                ("stale", "INTEGER NOT NULL DEFAULT 0"),
                ("revision", "INTEGER NOT NULL DEFAULT 0"),
                ("excluded_history", "TEXT NOT NULL DEFAULT '[]'"),
                ("processing_token", "TEXT"),
                ("source_type", "TEXT NOT NULL DEFAULT ''"),
            ):
                if column not in columns:
                    db.execute(f"ALTER TABLE meetings ADD COLUMN {column} {definition}")
            grant_columns = {row[1] for row in db.execute("PRAGMA table_info(grants)")}
            if "person_id" not in grant_columns:
                db.execute("ALTER TABLE grants ADD COLUMN person_id TEXT")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.db_path, timeout=15)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def meeting_folder(self, meeting_id: str | UUID) -> Path:
        value = str(meeting_id)
        UUID(value)
        return self.meetings_dir / value

    def create_meeting(self, title: str, original_name: str, *, meeting_id: str | None = None,
                       status: str = "processing", message: str = "等待处理…",
                       created_at: str | None = None, source_type: str = "") -> str:
        value, stamp = meeting_id or str(uuid4()), created_at or iso_now()
        UUID(value)
        with self.connect() as db:
            db.execute("INSERT INTO meetings(id,title,original_name,status,message,created_at,updated_at,source_type) "
                       "VALUES (?,?,?,?,?,?,?,?)", (value, title.strip() or "未命名会议", original_name,
                       status, message, stamp, stamp, source_type))
        self.meeting_folder(value).mkdir(parents=True, exist_ok=True)
        return value

    def rename_meeting(self, meeting_id: str | UUID, title: str) -> bool:
        with self.connect() as db:
            return db.execute("UPDATE meetings SET title=?,updated_at=? WHERE id=?",
                              (title, iso_now(), str(meeting_id))).rowcount == 1

    def meeting(self, meeting_id: str | UUID) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM meetings WHERE id=?", (str(meeting_id),)).fetchone()
        return dict(row) if row else None

    def list_meetings(self, person_id: str | None = None) -> list[dict]:
        with self.connect() as db:
            if person_id:
                rows = db.execute("SELECT DISTINCT m.* FROM meetings m JOIN meeting_speakers s "
                    "ON s.meeting_id=m.id WHERE s.person_id=? ORDER BY m.created_at DESC", (person_id,)).fetchall()
            else:
                rows = db.execute("SELECT * FROM meetings ORDER BY created_at DESC,id DESC").fetchall()
        return [dict(row) for row in rows]

    def update_meeting(self, meeting_id: str | UUID, status: str, message: str, *,
                       published_at: str | None | object = UNSET) -> bool:
        values: list[object] = [status, message, iso_now()]
        sql = "UPDATE meetings SET status=?,message=?,updated_at=?"
        if published_at is not UNSET:
            sql += ",published_at=?"
            values.append(published_at)
        values.append(str(meeting_id))
        with self.connect() as db:
            changed = db.execute(sql + " WHERE id=?", values).rowcount
        return changed == 1

    def claim_processing(self, meeting_id: str | UUID, allowed: tuple[str, ...]) -> str | None:
        token = secrets.token_urlsafe(24)
        placeholders = ",".join("?" for _ in allowed)
        with self.connect() as db:
            changed = db.execute(f"UPDATE meetings SET processing_token=?,status='processing',updated_at=? "
                f"WHERE id=? AND processing_token IS NULL AND status IN ({placeholders})",
                (token, iso_now(), str(meeting_id), *allowed)).rowcount
        return token if changed == 1 else None

    def release_processing(self, meeting_id: str | UUID, token: str, status: str, message: str) -> bool:
        with self.connect() as db:
            changed = db.execute("UPDATE meetings SET processing_token=NULL,status=?,message=?,updated_at=? "
                "WHERE id=? AND processing_token=?", (status, message, iso_now(), str(meeting_id), token)).rowcount
        return changed == 1

    def recover_processing(self) -> int:
        """Mark work left by a stopped process as explicitly retryable."""
        with self.connect() as db:
            changed = db.execute(
                "UPDATE meetings SET processing_token=NULL,status='retryable',"
                "message='上次处理被中断，可重新处理。',updated_at=? "
                "WHERE processing_token IS NOT NULL OR status='processing'",
                (iso_now(),),
            ).rowcount
            changed += db.execute(
                "UPDATE meetings SET status='retryable',message='上次录音或保存被中断；请从原网页重试保存完整录音。',"
                "updated_at=? WHERE status IN ('recording','finalizing')", (iso_now(),),
            ).rowcount
        return changed

    def save_clarification_batch(self, meeting_id: str, questions: list[dict]) -> dict:
        with self.connect() as db:
            existing = db.execute("SELECT * FROM clarification_batches WHERE meeting_id=? "
                "AND state IN ('pending','open')", (meeting_id,)).fetchone()
            if existing:
                return {**dict(existing), "questions": json.loads(existing["questions"])}
            generation = db.execute("SELECT COALESCE(MAX(generation),0)+1 FROM clarification_batches "
                "WHERE meeting_id=?", (meeting_id,)).fetchone()[0]
            batch_id, stamp = str(uuid4()), iso_now()
            db.execute("INSERT INTO clarification_batches(id,meeting_id,generation,questions,state,created_at) "
                "VALUES (?,?,?,?,?,?)", (batch_id, meeting_id, generation,
                json.dumps(questions, ensure_ascii=False), "pending", stamp))
            db.execute("UPDATE meetings SET status='waiting_user',message=?,updated_at=? WHERE id=?",
                (f"有 {len(questions)} 个问题需要确认。", stamp, meeting_id))
        return {"id": batch_id, "meeting_id": meeting_id, "generation": generation,
                "questions": questions, "state": "pending", "created_at": stamp}

    def pending_batch(self, meeting_id: str | None = None) -> dict | None:
        where, params = ("b.meeting_id=? AND", (meeting_id,)) if meeting_id else ("", ())
        with self.connect() as db:
            row = db.execute("SELECT b.* FROM clarification_batches b JOIN meetings m ON m.id=b.meeting_id "
                f"WHERE {where} b.state IN ('pending','open') ORDER BY b.created_at,b.id LIMIT 1", params).fetchone()
        return {**dict(row), "questions": json.loads(row["questions"])} if row else None

    @staticmethod
    def _batch_value(row) -> dict | None:
        return {**dict(row), "questions": json.loads(row["questions"])} if row else None

    def batch(self, batch_id: str, meeting_id: str | None = None) -> dict | None:
        sql, values = "SELECT * FROM clarification_batches WHERE id=?", [batch_id]
        if meeting_id is not None:
            sql += " AND meeting_id=?"
            values.append(meeting_id)
        with self.connect() as db:
            row = db.execute(sql, values).fetchone()
        return self._batch_value(row)

    def open_batch(self, batch_id: str, meeting_id: str | None = None) -> dict | None:
        with self.connect() as db:
            sql, values = "SELECT * FROM clarification_batches WHERE id=?", [batch_id]
            if meeting_id is not None:
                sql += " AND meeting_id=?"
                values.append(meeting_id)
            row = db.execute(sql, values).fetchone()
            if row is None or row["state"] not in {"pending", "open"}:
                return None
            questions = json.loads(row["questions"])
            if row["state"] == "pending":
                questions = [{**question, "attempts": question.get("attempts", 0) + 1}
                             for question in questions]
                changed = db.execute(
                    "UPDATE clarification_batches SET state='open',opened_at=?,questions=? "
                    "WHERE id=? AND state='pending'",
                    (iso_now(), json.dumps(questions, ensure_ascii=False), batch_id),
                ).rowcount
                if changed != 1:
                    return None
            row = db.execute("SELECT * FROM clarification_batches WHERE id=?", (batch_id,)).fetchone()
        return self._batch_value(row)

    def close_batch(self, batch_id: str, answers: list[dict]) -> bool:
        stamp = iso_now()
        with self.connect() as db:
            row = db.execute("SELECT * FROM clarification_batches WHERE id=? AND state='open'", (batch_id,)).fetchone()
            if row is None:
                return False
            questions = {int(item["id"]): item["question"] for item in json.loads(row["questions"])}
            supplied = {int(item["id"]): item["answer"].strip() for item in answers if item.get("answer", "").strip()}
            if not set(supplied).issubset(questions):
                raise ValueError("Answer contains a question outside this batch.")
            db.executemany("INSERT OR IGNORE INTO clarification_answers VALUES (?,?,?,?,?)",
                [(batch_id, question_id, questions[question_id], answer, stamp)
                 for question_id, answer in supplied.items()])
            changed = db.execute("UPDATE clarification_batches SET state='closed',closed_at=? "
                "WHERE id=? AND state='open'", (stamp, batch_id)).rowcount
        return changed == 1

    def submit_batch(self, batch_id: str, meeting_id: str, answers: list[dict], *,
                     action: str, max_attempts: int) -> dict | None:
        """Close one batch and create its continuation in the same transaction."""
        if action not in {"submit", "later"}:
            raise ValueError("Unsupported clarification action.")
        stamp = iso_now()
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM clarification_batches WHERE id=? AND meeting_id=? AND state='open'",
                (batch_id, meeting_id),
            ).fetchone()
            if row is None:
                return None
            questions = json.loads(row["questions"])
            question_map = {int(item["id"]): item for item in questions}
            supplied = {int(item["id"]): item["answer"].strip()
                        for item in answers if item.get("answer", "").strip()}
            if not set(supplied).issubset(question_map):
                raise ValueError("Answer contains a question outside this batch.")
            if action == "submit" and not supplied:
                raise ValueError("At least one answer is required.")
            if action == "later" and supplied:
                raise ValueError("Later cannot include answers.")
            db.executemany(
                "INSERT INTO clarification_answers VALUES (?,?,?,?,?)",
                [(batch_id, question_id, question_map[question_id]["question"], answer, stamp)
                 for question_id, answer in supplied.items()],
            )
            changed = db.execute(
                "UPDATE clarification_batches SET state='closed',closed_at=? "
                "WHERE id=? AND meeting_id=? AND state='open'",
                (stamp, batch_id, meeting_id),
            ).rowcount
            if changed != 1:
                return None
            remaining = [item for item in questions if int(item["id"]) not in supplied
                         and item.get("attempts", 0) < max_attempts]
            next_batch = None
            if remaining:
                generation = row["generation"] + 1
                next_id = str(uuid4())
                db.execute(
                    "INSERT INTO clarification_batches(id,meeting_id,generation,questions,state,created_at) "
                    "VALUES (?,?,?,?,?,?)",
                    (next_id, meeting_id, generation, json.dumps(remaining, ensure_ascii=False),
                     "pending", stamp),
                )
                db.execute("UPDATE meetings SET status='waiting_user',message=?,updated_at=? WHERE id=?",
                    (f"有 {len(remaining)} 个问题需要确认。", stamp, meeting_id))
                next_batch = {"id": next_id, "meeting_id": meeting_id, "generation": generation,
                              "questions": remaining, "state": "pending", "created_at": stamp}
            else:
                db.execute("UPDATE meetings SET status='ready',message='答复已保存，等待恢复调研。',"
                           "updated_at=? WHERE id=?", (stamp, meeting_id))
        return {"closed_batch_id": batch_id, "next_batch": next_batch,
                "ready": next_batch is None, "answers": len(supplied)}

    @staticmethod
    def normalize_expiry(value: str | datetime | None) -> str | None:
        if value is None:
            return None
        parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        parsed = parsed.astimezone(timezone.utc)
        if parsed <= utc_now():
            raise ValueError("Grant expiry must be in the future.")
        return parsed.isoformat()

    def create_grant(self, meeting_id: str, participant_name: str, *, person_id: str | None = None,
                     expires_at: str | datetime | None = None) -> dict:
        access_code, grant_id = secrets.token_urlsafe(32), str(uuid4())
        normalized_expiry = self.normalize_expiry(expires_at)
        with self.connect() as db:
            if db.execute("SELECT 1 FROM meetings WHERE id=?", (meeting_id,)).fetchone() is None:
                raise ValueError("Meeting does not exist.")
            if person_id and db.execute("SELECT 1 FROM people WHERE id=? AND merged_into IS NULL",
                                        (person_id,)).fetchone() is None:
                raise ValueError("Person does not exist.")
            db.execute("INSERT INTO grants(id,meeting_id,participant_name,code_hash,created_at,expires_at,person_id) "
                "VALUES (?,?,?,?,?,?,?)", (grant_id, meeting_id, participant_name,
                hashlib.sha256(access_code.encode()).hexdigest(), iso_now(), normalized_expiry, person_id))
        return {"id": grant_id, "meeting_id": meeting_id, "access_code": access_code}

    def authenticate_grant(self, access_code: str) -> dict | None:
        digest = hashlib.sha256(access_code.encode()).hexdigest()
        with self.connect() as db:
            row = db.execute("SELECT * FROM grants WHERE code_hash=?", (digest,)).fetchone()
        return dict(row) if row else None

    def list_grants(self, meeting_id: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT id,meeting_id,participant_name,created_at,expires_at,revoked_at,person_id "
                "FROM grants WHERE meeting_id=? ORDER BY created_at DESC", (meeting_id,)).fetchall()
        return [dict(row) for row in rows]

    def revoke_grant(self, grant_id: str) -> bool:
        with self.connect() as db:
            changed = db.execute("UPDATE grants SET revoked_at=COALESCE(revoked_at,?) WHERE id=?",
                (iso_now(), grant_id)).rowcount
        return changed == 1

    def active_grant(self, grant_id: str, meeting_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT g.* FROM grants g JOIN meetings m ON m.id=g.meeting_id "
                "WHERE g.id=? AND g.meeting_id=? AND g.revoked_at IS NULL AND m.published_at IS NOT NULL",
                (grant_id, meeting_id)).fetchone()
        if not row:
            return None
        grant = dict(row)
        if grant["expires_at"]:
            try:
                expiry = datetime.fromisoformat(grant["expires_at"])
                if expiry.tzinfo is None:
                    expiry = expiry.replace(tzinfo=timezone.utc)
                if expiry.astimezone(timezone.utc) <= utc_now():
                    return None
            except (TypeError, ValueError):
                return None
        return grant

    def publish_snapshot(self, meeting_id: str, payload: dict, markdown: str, *,
                         expected_revision: int | None = None) -> dict:
        published_root = self.meeting_folder(meeting_id) / "published"
        published_root.mkdir(parents=True, exist_ok=True)
        staging = published_root / f".staging-{uuid4()}"
        staging.mkdir()
        connection = sqlite3.connect(self.db_path, timeout=15)
        connection.row_factory = sqlite3.Row
        final = None
        renamed = False
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("BEGIN IMMEDIATE")
            meeting = connection.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
            if meeting is None:
                raise ValueError("Meeting does not exist.")
            draft_revision = int(meeting["revision"])
            if expected_revision is not None and draft_revision != expected_revision:
                raise ValueError("Draft revision changed before publication.")
            if meeting["stale"] or meeting["status"] not in {"draft", "published"}:
                raise ValueError("Draft is stale or unavailable.")
            snapshot_revision = int(meeting["published_revision"] or 0) + 1
            final = published_root / "revisions" / str(snapshot_revision)
            if final.exists():
                raise RuntimeError("Published snapshot revision already exists.")
            stamp = iso_now()
            snapshot = {**payload, "published_at": stamp, "snapshot_revision": snapshot_revision,
                        "draft_revision": draft_revision}
            (staging / "report.json").write_text(
                json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
            (staging / "report.md").write_text(markdown, encoding="utf-8")
            final.parent.mkdir(parents=True, exist_ok=True)
            staging.replace(final)
            renamed = True
            changed = connection.execute(
                "UPDATE meetings SET status='published',message='报告已发布。',published_at=?,"
                "published_revision=?,published_from_revision=?,updated_at=? "
                "WHERE id=? AND revision=? AND stale=0 AND status IN ('draft','published')",
                (stamp, snapshot_revision, draft_revision, stamp, meeting_id, draft_revision),
            ).rowcount
            if changed != 1:
                raise RuntimeError("Draft changed during publication.")
            connection.commit()
            return {"meeting_id": meeting_id, "published_at": stamp,
                    "revision": snapshot_revision, "draft_revision": draft_revision}
        except Exception:
            connection.rollback()
            if renamed and final is not None and final.exists():
                shutil.rmtree(final)
            raise
        finally:
            connection.close()
            if staging.exists():
                shutil.rmtree(staging)

    def published_file(self, meeting_id: str, name: str) -> Path | None:
        if name not in {"report.json", "report.md"}:
            return None
        meeting = self.meeting(meeting_id)
        if not meeting or meeting["published_revision"] is None:
            return None
        path = self.meeting_folder(meeting_id) / "published" / "revisions" / str(meeting["published_revision"]) / name
        return path if path.is_file() else None
