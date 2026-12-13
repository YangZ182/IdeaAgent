"""Backfill Idea Cards for meetings that have report.md but no card JSON.

Mirrors app.complete/deepseek without importing the FastAPI app (which would
bootstrap the HAR model and database). Safe to rerun: existing ready cards are
skipped.
"""

import json
import os
import sqlite3
import sys
from pathlib import Path

import requests
from dotenv import dotenv_values

APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT / "src"))

RUNTIME = APP_ROOT / ".idea-agent" / "runtime"
API = "https://api.deepseek.com"
MODEL = "deepseek-flash"

config = dotenv_values(APP_ROOT / ".env", interpolate=False)
for name in ("DEEPSEEK_API_KEY",):
    if (value := config.get(name)) and name not in os.environ:
        os.environ[name] = value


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


from ideaagent.idea_cards import CardStore, generate_idea  # noqa: E402


def revision_of(meeting_id):
    db = RUNTIME / "ideaagent.sqlite3"
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        row = con.execute("SELECT revision FROM meetings WHERE id=?", (meeting_id,)).fetchone()
        return row[0] if row else 0
    finally:
        con.close()


def main():
    store = CardStore(RUNTIME)
    reports = sorted((RUNTIME / "meetings").glob("*/report.md"))
    print(f"found {len(reports)} meetings with report.md")
    for md in reports:
        meeting_id = md.parent.name
        try:
            existing = store.load(meeting_id)
            if existing and existing.get("status") == "ready":
                print(f"SKIP {meeting_id} (already ready)")
                continue
            revision = revision_of(meeting_id)
            markdown = md.read_text(encoding="utf-8")
            result = generate_idea(markdown, complete, allow_generation=True)
            store.save(meeting_id, revision, result)
            loaded = store.load(meeting_id, revision=revision)
            idea_len = len(result.get("idea") or "")
            extra = f" error={result.get('error')}" if result.get("status") == "failed" else ""
            print(f"{meeting_id} rev={revision} status={result['status']} "
                  f"idea_len={idea_len} reload={'ok' if loaded else 'MISS'}{extra}")
        except Exception as exc:  # keep going on per-meeting failures
            print(f"ERROR {meeting_id}: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
