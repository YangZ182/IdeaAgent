"""Shared read-only helpers for the graph evaluation scripts.

Provides the DeepSeek ``complete`` client (mirroring app.complete without
importing the FastAPI app) and a card loader that attaches meeting created_at.

Import in scripts under experiments/ with::

    import sys
    from pathlib import Path
    APP_ROOT = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(APP_ROOT / "src"))
    sys.path.insert(0, str(APP_ROOT / "experiments"))
    from _eval_common import complete, load_cards, APP_ROOT, RUNTIME
"""

import json
import os
import sqlite3
import sys
from pathlib import Path

import requests
from dotenv import dotenv_values

APP_ROOT = Path(__file__).resolve().parents[1]
RUNTIME = APP_ROOT / ".idea-agent" / "runtime"
API = "https://api.deepseek.com"
MODEL = "deepseek-flash"

_config = dotenv_values(APP_ROOT / ".env", interpolate=False)
for _name in ("DEEPSEEK_API_KEY",):
    if (_value := _config.get(_name)) and _name not in os.environ:
        os.environ[_name] = _value


def complete(instruction, data, json_output=False):
    payload = {
        "model": MODEL,
        "thinking": {"type": "disabled"},
        "max_tokens": 4096,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ],
    }
    if json_output:
        payload["response_format"] = {"type": "json_object"}
    response = requests.post(
        API + "/chat/completions",
        json=payload,
        timeout=(10, 90),
        headers={"Authorization": f"Bearer {os.environ['DEEPSEEK_API_KEY']}"},
    )
    response.raise_for_status()
    result = response.json()
    choice = result["choices"][0]
    content = (choice["message"]["content"] or "").strip()
    if not content or choice.get("finish_reason") == "length":
        raise RuntimeError("empty or truncated response")
    return json.loads(content) if json_output else content


def _meeting_meta():
    db = RUNTIME / "ideaagent.sqlite3"
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT id, created_at, revision FROM meetings").fetchall()
        return {row[0]: {"created_at": row[1], "revision": row[2]} for row in rows}
    finally:
        con.close()


def load_cards():
    """Return ready cards sorted by meeting created_at, each with created_at."""
    meta = _meeting_meta()
    cards = []
    for path in sorted((RUNTIME / "idea_cards").glob("*.json")):
        card = json.loads(path.read_text(encoding="utf-8"))
        if card.get("status") != "ready" or not card.get("idea"):
            continue
        meeting_id = card.get("meeting_id")
        info = meta.get(meeting_id, {})
        cards.append({**card, "created_at": info.get("created_at", "")})
    cards.sort(key=lambda c: (c["created_at"], c["meeting_id"]))
    return cards


def meeting_text(meeting_id):
    """Transcript text for a query meeting, falling back to report.md."""
    meeting_dir = RUNTIME / "meetings" / str(meeting_id)
    input_json = meeting_dir / "input.json"
    if input_json.is_file():
        try:
            chunks = json.loads(input_json.read_text(encoding="utf-8"))
            if isinstance(chunks, list):
                text = "\n".join(c.get("content", "") for c in chunks if isinstance(c, dict))
                if text.strip():
                    return text
        except (OSError, ValueError):
            pass
    report = meeting_dir / "report.md"
    if report.is_file():
        return report.read_text(encoding="utf-8")
    return ""
