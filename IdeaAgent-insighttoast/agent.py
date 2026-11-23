"""Minimal IdeaAgent CLI: audio in, post-meeting report out."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
ROOT_DIR = PROJECT_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from dotenv import dotenv_values

for env_file in (PROJECT_DIR / ".env", ROOT_DIR / ".env"):
    for key, value in dotenv_values(env_file, interpolate=False).items():
        if value:
            os.environ.setdefault(key, value)

import idea_agent as pipeline  # noqa: E402


def fail(message: str) -> None:
    print(f"错误：{message}", file=sys.stderr)
    raise SystemExit(1)


def parse_names(values: list[str]) -> dict[str, str]:
    mapping = {}
    for value in values:
        for item in value.split(","):
            if not item.strip():
                continue
            if "=" not in item:
                fail(f"--name 需要 SPEAKER_00=姓名 格式，收到：{item!r}")
            speaker, name = item.split("=", 1)
            if not speaker.strip() or not name.strip():
                fail(f"--name 两侧都不能为空：{item!r}")
            mapping[speaker.strip()] = name.strip()
    return mapping


def format_clock(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 60:02d}:{total % 60:02d}"


UNKNOWN_SPEAKER = "未识别"


def participant_rows(chunks: list[dict]) -> tuple[list[tuple[str, str, int, float]], int, float]:
    rows: dict[str, list[float]] = {}
    unknown_segments, unknown_seconds = 0, 0.0
    for chunk in chunks:
        speaker = chunk.get("speaker") or UNKNOWN_SPEAKER
        duration = chunk.get("duration_seconds") or (chunk["end_timestamp"] - chunk["start_timestamp"])
        if speaker == UNKNOWN_SPEAKER:
            unknown_segments += 1
            unknown_seconds += duration
            continue
        row = rows.setdefault(speaker, [0, 0.0, chunk["start_timestamp"]])
        row[0] += 1
        row[1] += duration
    participants = [(speaker, format_clock(row[2]), int(row[0]), row[1]) for speaker, row in rows.items()]
    return participants, unknown_segments, unknown_seconds


def demote_headings(markdown: str) -> str:
    return "\n".join("#" + line if line.startswith("#") else line for line in markdown.splitlines())


def build_report(title: str, audio: Path, chunks: list[dict], names: dict[str, str], body: str) -> str:
    rows, unknown_segments, unknown_seconds = participant_rows(chunks)
    duration = chunks[-1]["end_timestamp"] - chunks[0]["start_timestamp"]
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# {title}",
        "",
        f"- 音频：{audio.name}",
        f"- 录音时长：{format_clock(duration)}",
        f"- 生成时间：{stamp}",
        f"- 参会者：{len(rows)} 人",
    ]
    if unknown_segments:
        lines.append(f"- 未识别发言：{unknown_segments} 段（{format_clock(unknown_seconds)}），未计入参会者")
    lines.extend([
        "",
        "## 参会者",
        "",
        "| 讲话人 | 发言段数 | 累计发言 | 首次发言 |",
        "| --- | --- | --- | --- |",
    ])
    for speaker, first, segments, seconds in rows:
        label = f"{names[speaker]}（{speaker}）" if speaker in names else speaker
        lines.append(f"| {label} | {segments} | {format_clock(seconds)} | {first} |")
    lines.extend(["", "---", "", demote_headings(body).rstrip()])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="音频输入，输出注明参会者的会后报告。")
    parser.add_argument("audio", type=Path, help="WAV、MP3 或 M4A 录音文件")
    parser.add_argument("--out", type=Path, help="输出目录，默认 private/cli/<时间戳>")
    parser.add_argument("--title", help="报告标题，默认使用音频文件名")
    parser.add_argument("--name", action="append", default=[], metavar="SPEAKER_00=姓名",
                        help="给讲话人标注姓名，可重复或逗号分隔")
    args = parser.parse_args(argv)

    audio = args.audio.expanduser().resolve()
    if not audio.is_file():
        fail(f"找不到音频文件：{audio}")
    if audio.suffix.lower() not in {".wav", ".mp3", ".m4a"}:
        fail("仅支持 WAV、MP3、M4A 格式。")
    missing = [key for key in ("HF_TOKEN", "DEEPSEEK_API_KEY") if not os.environ.get(key)]
    if missing:
        fail(f".env 缺少 {', '.join(missing)}。")
    if not pipeline.find_ffmpeg():
        fail("找不到 FFmpeg，请检查父项目 .tools 目录或 PATH。")

    names = parse_names(args.name)
    out = (args.out or PROJECT_DIR / "private" / "cli" / datetime.now().strftime("%Y%m%d-%H%M%S")).resolve()
    out.mkdir(parents=True, exist_ok=True)

    print(f"[1/3] 转写并区分说话人：{audio.name}（CPU 转写可能需要几分钟）", file=sys.stderr, flush=True)
    chunks = pipeline.transcribe(out, audio)
    print("[2/3] 制定调研计划并执行检索…", file=sys.stderr, flush=True)
    plan = pipeline.plan_research(chunks)
    partial = pipeline.generate_result(out, chunks, plan)

    body = (out / "report.md").read_text(encoding="utf-8")
    for speaker, name in names.items():
        body = body.replace(speaker, name)
    report = build_report(args.title or audio.stem, audio, chunks, names, body)
    target = out / "会后报告.md"
    target.write_text(report, encoding="utf-8")

    rows, unknown_segments, unknown_seconds = participant_rows(chunks)
    print(f"[3/3] 参会者 {len(rows)} 人：", file=sys.stderr)
    for speaker, _, segments, seconds in rows:
        label = f"{names[speaker]}（{speaker}）" if speaker in names else speaker
        print(f"  - {label}：{segments} 段，累计 {format_clock(seconds)}", file=sys.stderr)
    if unknown_segments:
        print(f"  - 未识别：{unknown_segments} 段，累计 {format_clock(unknown_seconds)}（未计入参会者）",
              file=sys.stderr)
    if partial:
        print("提示：部分检索未完成，报告中已保留状态。", file=sys.stderr)
    print(f"报告：{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
