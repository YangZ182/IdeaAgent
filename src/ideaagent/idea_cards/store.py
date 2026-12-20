"""Versioned Idea Cards stored independently from meeting reports."""

import hashlib
import json
from pathlib import Path
from uuid import UUID, uuid4


def content_hash(idea):
    return hashlib.sha256(" ".join(idea.split()).encode("utf-8")).hexdigest() if idea else None


class CardStore:
    def __init__(self, runtime_dir):
        self.runtime_dir = Path(runtime_dir)
        self.cards_dir = self.runtime_dir / "idea_cards"

    def _path(self, meeting_id):
        return self.cards_dir / f"{UUID(str(meeting_id))}.json"

    def save(self, meeting_id, revision, result):
        if type(revision) is not int or revision < 0:
            raise ValueError("Card revision must be a nonnegative integer.")
        status = result["status"]
        idea = result.get("idea")
        if status not in {"ready", "empty", "failed"}:
            raise ValueError("Invalid card status.")
        if status == "ready":
            if not isinstance(idea, str):
                raise ValueError("Ready card must contain an idea.")
            idea = " ".join(idea.split())
            if not idea or len(idea) > 300:
                raise ValueError("Invalid idea length.")
        elif idea is not None:
            raise ValueError("Empty and failed cards must have a null idea.")
        card = {"schema_version": 1, "meeting_id": str(meeting_id), "idea": idea,
                "status": status, "source_report_revision": int(revision), "content_hash": content_hash(idea)}
        if status == "failed":
            card["error"] = result.get("error", "Idea generation failed.")
        path = self._path(meeting_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid4()}.tmp")
        try:
            temporary.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return card

    def load(self, meeting_id, revision=None, legacy_folder=None):
        path = self._path(meeting_id)
        if path.is_file():
            try:
                card = json.loads(path.read_text(encoding="utf-8"))
                if card.get("schema_version") == 2:
                    cards = self.load_all(meeting_id, revision=revision)
                    # A collection with multiple proposals has no single-card representation.
                    return cards[0] if len(cards) == 1 else None
                if (card.get("schema_version") != 1 or card.get("meeting_id") != str(meeting_id)
                        or card.get("status") not in {"ready", "empty", "failed"}
                        or type(card.get("source_report_revision")) is not int
                        or card["source_report_revision"] < 0
                        or revision is not None and card.get("source_report_revision") != revision):
                    return None
                idea = card.get("idea")
                if card["status"] == "ready" and (not isinstance(idea, str) or not idea.strip()
                        or len(idea) > 300 or card.get("content_hash") != content_hash(idea)):
                    return None
                if card["status"] != "ready" and (idea is not None or card.get("content_hash") is not None):
                    return None
                return card
            except (OSError, ValueError, TypeError, AttributeError):
                return None
        if legacy_folder is None:
            return None
        legacy = Path(legacy_folder) / "report.json"
        if not legacy.is_file():
            return None
        try:
            report = json.loads(legacy.read_text(encoding="utf-8"))
            idea = report.get("idea")
            if not isinstance(idea, str) or not idea.strip() or len(idea) > 300:
                return None
            idea = " ".join(idea.split())
            return {"schema_version": 1, "meeting_id": str(meeting_id), "idea": idea,
                    "status": "ready", "source_report_revision": revision,
                    "content_hash": content_hash(idea)}
        except (OSError, ValueError, TypeError, AttributeError):
            return None

    def idea(self, meeting_id, revision=None, legacy_folder=None):
        card = self.load(meeting_id, revision, legacy_folder)
        return card["idea"] if card and card["status"] == "ready" else None

    def delete(self, meeting_id):
        self._path(meeting_id).unlink(missing_ok=True)


    def save_many(self, meeting_id, revision, cards):
        if type(revision) is not int or revision < 0:
            raise ValueError("Invalid card revision.")
        ids = set()
        result = []
        for item in cards:
            item = dict(item)
            if not item.get("idea_id") or item["idea_id"] in ids:
                raise ValueError("Idea IDs must be unique.")
            ids.add(item["idea_id"])
            status, idea = item.get("status"), item.get("idea")
            if status not in {"ready", "empty", "failed"}:
                raise ValueError("Invalid card status.")
            if status == "ready":
                if not isinstance(idea, str) or not idea.strip() or len(idea) > 300:
                    raise ValueError("Invalid idea text.")
            elif idea is not None:
                raise ValueError("Unavailable card must have null text.")
            result.append({**item, "meeting_id": str(meeting_id), "source_report_revision": revision,
                           "content_hash": content_hash(idea)})
        payload = {"schema_version": 2, "meeting_id": str(meeting_id),
                   "source_report_revision": revision, "cards": result}
        path = self._path(meeting_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid4()}.tmp")
        try:
            temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return result

    def load_all(self, meeting_id, revision=None, legacy_folder=None):
        path = self._path(meeting_id)
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("schema_version") == 2:
                    if data.get("meeting_id") != str(meeting_id) or (revision is not None and data.get("source_report_revision") != revision):
                        return []
                    cards = data["cards"]
                    if not isinstance(cards, list) or len({c["idea_id"] for c in cards}) != len(cards):
                        return []
                    for card in cards:
                        if card["meeting_id"] != str(meeting_id) or card["source_report_revision"] != data["source_report_revision"]:
                            return []
                        if card["status"] not in {"ready", "empty", "failed"}:
                            return []
                        idea = card.get("idea")
                        if card["status"] == "ready" and (not isinstance(idea, str) or not idea.strip() or len(idea) > 300):
                            return []
                        if card["status"] != "ready" and idea is not None:
                            return []
                        if card.get("content_hash") != content_hash(idea):
                            return []
                    return cards
            except (OSError, ValueError, KeyError, TypeError):
                return []
        card = self.load(meeting_id, revision=revision, legacy_folder=legacy_folder)
        return [dict(card, idea_id=str(meeting_id), title="Idea")] if card else []
