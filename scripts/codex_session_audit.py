#!/usr/bin/env python3
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import re
import shlex
import sqlite3
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator


DEFAULT_CODEX_HOME = Path.home() / ".codex"
PATCH_FILE_RE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.MULTILINE)
LOG_TOOL_RE = re.compile(r"ToolCall:\s*([a-zA-Z0-9_]+)\s*(.*)")


@dataclass
class ThreadRecord:
    session_id: str
    created_at: int
    updated_at: int
    cwd: str
    title: str
    first_user_message: str
    rollout_path: str
    model_provider: str
    model: str
    reasoning_effort: str
    cli_version: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit Codex CLI sessions from ~/.codex logs and rollout files."
    )
    parser.add_argument(
        "--codex-home",
        type=Path,
        default=DEFAULT_CODEX_HOME,
        help="Codex home directory. Default: %(default)s",
    )
    parser.add_argument(
        "--session-id",
        action="append",
        dest="session_ids",
        help="Specific session id to audit. Repeatable.",
    )
    parser.add_argument(
        "--last",
        type=int,
        default=1,
        help="Audit the latest N sessions when --session-id is not provided.",
    )
    parser.add_argument(
        "--cwd",
        dest="cwd_filter",
        help="Only include sessions whose cwd contains this value.",
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Write the report to this path instead of stdout.",
    )
    return parser.parse_args()


def safe_json_loads(raw: str) -> Any:
    try:
        return json.loads(raw)
    except Exception:
        return raw


def iso_local(ts: int | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def format_duration(created_at: int, updated_at: int) -> str:
    total_seconds = max(updated_at - created_at, 0)
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    parts.append(f"{seconds}s")
    return " ".join(parts)


@contextmanager
def connect_sqlite(path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def load_threads(
    codex_home: Path,
    session_ids: list[str] | None,
    last: int,
    cwd_filter: str | None,
) -> list[ThreadRecord]:
    db_path = codex_home / "state_5.sqlite"
    if not db_path.exists():
        raise FileNotFoundError(f"state database not found: {db_path}")

    query = """
        SELECT
            id,
            created_at,
            updated_at,
            cwd,
            title,
            first_user_message,
            rollout_path,
            model_provider,
            model,
            reasoning_effort,
            cli_version
        FROM threads
    """
    clauses: list[str] = []
    params: list[Any] = []

    if session_ids:
        placeholders = ",".join("?" for _ in session_ids)
        clauses.append(f"id IN ({placeholders})")
        params.extend(session_ids)
    if cwd_filter:
        clauses.append("cwd LIKE ?")
        params.append(f"%{cwd_filter}%")

    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created_at DESC"

    with connect_sqlite(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    if not session_ids:
        rows = rows[: max(last, 1)]

    return [
        ThreadRecord(
            session_id=row["id"],
            created_at=int(row["created_at"]),
            updated_at=int(row["updated_at"]),
            cwd=row["cwd"] or "",
            title=row["title"] or "",
            first_user_message=row["first_user_message"] or "",
            rollout_path=row["rollout_path"] or "",
            model_provider=row["model_provider"] or "",
            model=row["model"] or "",
            reasoning_effort=row["reasoning_effort"] or "",
            cli_version=row["cli_version"] or "",
        )
        for row in rows
    ]


def iter_rollout_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if not path.exists():
        return events

    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return events


def extract_files_from_patch(patch_text: str) -> list[str]:
    matches = PATCH_FILE_RE.findall(patch_text)
    return sorted({match.strip() for match in matches if match.strip()})


def normalize_candidate_path(token: str, workdir: str | None) -> str | None:
    token = token.strip().strip("\"'()[]{}:,")
    if not token or token.startswith("-"):
        return None
    if token in {"&&", "||", "|", ";"}:
        return None
    if token.startswith("app://") or token.startswith("plugin://"):
        return None

    looks_like_path = (
        "/" in token
        or token.startswith("./")
        or token.startswith("../")
        or token.startswith("~/")
        or token.endswith((".py", ".md", ".jsonl", ".sqlite", ".toml", ".yaml", ".yml", ".txt", ".log", ".db"))
    )
    if not looks_like_path:
        return None

    expanded = Path(token).expanduser()
    if expanded.is_absolute():
        return str(expanded)

    if workdir:
        resolved = (Path(workdir) / expanded).resolve(strict=False)
    else:
        resolved = expanded.resolve(strict=False)

    if "/" not in token and not str(token).startswith(("./", "../", "~/")) and not resolved.exists():
        return None
    return str(resolved)


def extract_paths_from_command(command: str, workdir: str | None) -> list[str]:
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()

    found: set[str] = set()
    for token in tokens:
        candidate = normalize_candidate_path(token, workdir)
        if candidate:
            found.add(candidate)
    return sorted(found)


def coerce_tool_arguments(raw_arguments: Any) -> Any:
    if not isinstance(raw_arguments, str):
        return raw_arguments
    stripped = raw_arguments.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        return safe_json_loads(stripped)
    return raw_arguments


def load_tool_fallback_from_logs(codex_home: Path, session_id: str) -> list[dict[str, Any]]:
    db_path = codex_home / "logs_1.sqlite"
    if not db_path.exists():
        return []

    query = """
        SELECT ts, message
        FROM logs
        WHERE thread_id = ?
          AND message LIKE 'ToolCall:%'
        ORDER BY ts ASC, id ASC
    """
    entries: list[dict[str, Any]] = []
    with connect_sqlite(db_path) as conn:
        rows = conn.execute(query, (session_id,)).fetchall()
    for row in rows:
        message = row["message"] or ""
        match = LOG_TOOL_RE.search(message)
        if not match:
            continue
        tool_name = match.group(1)
        raw_args = match.group(2).strip()
        entries.append(
            {
                "timestamp": int(row["ts"]),
                "name": tool_name,
                "arguments": safe_json_loads(raw_args) if raw_args else {},
            }
        )
    return entries


def extract_text_from_message_payload(payload: dict[str, Any]) -> str:
    content = payload.get("content")
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "output_text":
            text = item.get("text")
            if isinstance(text, str) and text:
                parts.append(text)
    return "\n".join(parts).strip()


def record_tool_call(
    tool_counts: Counter[str],
    modified_files: set[str],
    referenced_paths: set[str],
    commands: list[dict[str, Any]],
    thread: ThreadRecord,
    tool_name: str,
    raw_payload: Any,
) -> tuple[int, int]:
    tool_counts[tool_name] += 1
    agents_spawned = 1 if tool_name == "spawn_agent" else 0
    plan_updates = 1 if tool_name == "update_plan" else 0

    parsed_payload = coerce_tool_arguments(raw_payload)
    if tool_name == "exec_command" and isinstance(parsed_payload, dict):
        command = parsed_payload.get("cmd", "")
        workdir = parsed_payload.get("workdir") or thread.cwd
        commands.append(
            {
                "cmd": command,
                "workdir": workdir,
            }
        )
        for item in extract_paths_from_command(command, workdir):
            referenced_paths.add(item)
    elif tool_name == "apply_patch" and isinstance(raw_payload, str):
        for item in extract_files_from_patch(raw_payload):
            modified_files.add(item)

    return agents_spawned, plan_updates


def summarize_session(thread: ThreadRecord, codex_home: Path) -> dict[str, Any]:
    rollout_path = Path(thread.rollout_path).expanduser()
    events = iter_rollout_events(rollout_path)

    top_level_counts: Counter[str] = Counter()
    nested_counts: Counter[str] = Counter()
    tool_counts: Counter[str] = Counter()
    modified_files: set[str] = set()
    referenced_paths: set[str] = set()
    commands: list[dict[str, Any]] = []
    final_message = ""
    token_usage: dict[str, Any] | None = None

    tasks_started = 0
    tasks_completed = 0
    agents_spawned = 0
    plan_updates = 0
    used_logs_fallback = False

    for event in events:
        event_type = event.get("type", "unknown")
        top_level_counts[event_type] += 1
        payload = event.get("payload")
        if not isinstance(payload, dict):
            continue

        if event_type == "event_msg":
            nested_type = payload.get("type", "unknown")
            nested_counts[f"event_msg.{nested_type}"] += 1
            if nested_type == "task_started":
                tasks_started += 1
            elif nested_type == "task_complete":
                tasks_completed += 1
            elif nested_type == "token_count":
                info = payload.get("info")
                if isinstance(info, dict):
                    token_usage = info.get("total_token_usage") or token_usage

        elif event_type == "response_item":
            item_type = payload.get("type", "unknown")
            nested_counts[f"response_item.{item_type}"] += 1
            if item_type == "function_call":
                tool_name = payload.get("name", "unknown")
                raw_arguments = payload.get("arguments", "")
                agent_delta, plan_delta = record_tool_call(
                    tool_counts=tool_counts,
                    modified_files=modified_files,
                    referenced_paths=referenced_paths,
                    commands=commands,
                    thread=thread,
                    tool_name=tool_name,
                    raw_payload=raw_arguments,
                )
                agents_spawned += agent_delta
                plan_updates += plan_delta

            elif item_type == "message" and payload.get("phase") == "final":
                text = extract_text_from_message_payload(payload)
                if text:
                    final_message = text

            elif item_type == "custom_tool_call":
                tool_name = payload.get("name", "unknown")
                raw_input = payload.get("input", "")
                agent_delta, plan_delta = record_tool_call(
                    tool_counts=tool_counts,
                    modified_files=modified_files,
                    referenced_paths=referenced_paths,
                    commands=commands,
                    thread=thread,
                    tool_name=tool_name,
                    raw_payload=raw_input,
                )
                agents_spawned += agent_delta
                plan_updates += plan_delta

        elif event_type == "custom_tool_call":
            nested_counts["custom_tool_call"] += 1

    if not tool_counts:
        fallback_entries = load_tool_fallback_from_logs(codex_home, thread.session_id)
        if fallback_entries:
            used_logs_fallback = True
        for entry in fallback_entries:
            tool_name = entry["name"]
            arguments = entry.get("arguments")
            agent_delta, plan_delta = record_tool_call(
                tool_counts=tool_counts,
                modified_files=modified_files,
                referenced_paths=referenced_paths,
                commands=commands,
                thread=thread,
                tool_name=tool_name,
                raw_payload=arguments,
            )
            agents_spawned += agent_delta
            plan_updates += plan_delta

    return {
        "session_id": thread.session_id,
        "created_at": iso_local(thread.created_at),
        "updated_at": iso_local(thread.updated_at),
        "duration": format_duration(thread.created_at, thread.updated_at),
        "cwd": thread.cwd,
        "title": thread.title,
        "first_user_message": thread.first_user_message,
        "model_provider": thread.model_provider,
        "model": thread.model,
        "reasoning_effort": thread.reasoning_effort,
        "cli_version": thread.cli_version,
        "rollout_path": thread.rollout_path,
        "rollout_exists": rollout_path.exists(),
        "tool_calls_total": sum(tool_counts.values()),
        "tool_calls_by_name": dict(tool_counts.most_common()),
        "commands_run_count": len(commands),
        "commands": commands,
        "tasks_detected": {
            "started": tasks_started,
            "completed": tasks_completed,
        },
        "agents_spawned": agents_spawned,
        "plan_updates": plan_updates,
        "files_modified": sorted(modified_files),
        "files_referenced": sorted(referenced_paths),
        "event_counts": {
            "top_level": dict(top_level_counts),
            "nested": dict(nested_counts),
        },
        "token_usage": token_usage,
        "final_message": final_message,
        "used_logs_fallback": used_logs_fallback,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# Codex Session Audit")
    lines.append("")
    lines.append(f"- Generated at: `{report['generated_at']}`")
    lines.append(f"- Codex home: `{report['codex_home']}`")
    lines.append(f"- Sessions analyzed: `{report['session_count']}`")

    for session in report["sessions"]:
        lines.append("")
        lines.append(f"## Session `{session['session_id']}`")
        lines.append("")
        lines.append(f"- Time: `{session['created_at']}` -> `{session['updated_at']}`")
        lines.append(f"- Duration: `{session['duration']}`")
        lines.append(f"- CWD: `{session['cwd']}`")
        lines.append(f"- Title: `{session['title']}`")
        lines.append(f"- First user message: `{session['first_user_message']}`")
        lines.append(
            f"- Model: `{session['model_provider']}/{session['model']}` (`{session['reasoning_effort']}`, CLI `{session['cli_version']}`)"
        )
        lines.append(
            f"- Tool calls: `{session['tool_calls_total']}` {json.dumps(session['tool_calls_by_name'], ensure_ascii=False)}"
        )
        lines.append(
            f"- Tasks detected: started `{session['tasks_detected']['started']}`, completed `{session['tasks_detected']['completed']}`"
        )
        lines.append(f"- Agents spawned: `{session['agents_spawned']}`")
        lines.append(f"- Plan updates: `{session['plan_updates']}`")
        lines.append(f"- Commands run: `{session['commands_run_count']}`")
        lines.append(f"- Rollout file present: `{session['rollout_exists']}`")
        lines.append(f"- Logs fallback used: `{session['used_logs_fallback']}`")

        token_usage = session.get("token_usage") or {}
        if token_usage:
            lines.append(
                "- Tokens: "
                f"input `{token_usage.get('input_tokens', 0)}`, "
                f"cached `{token_usage.get('cached_input_tokens', 0)}`, "
                f"output `{token_usage.get('output_tokens', 0)}`, "
                f"reasoning `{token_usage.get('reasoning_output_tokens', 0)}`, "
                f"total `{token_usage.get('total_tokens', 0)}`"
            )

        lines.append("")
        lines.append("### Commands")
        if session["commands"]:
            for index, command in enumerate(session["commands"], start=1):
                lines.append(
                    f"{index}. `{command['cmd']}`"
                    + (f"  \n   workdir: `{command['workdir']}`" if command.get("workdir") else "")
                )
        else:
            lines.append("- No command executions recorded.")

        lines.append("")
        lines.append("### Files Modified")
        if session["files_modified"]:
            for item in session["files_modified"]:
                lines.append(f"- `{item}`")
        else:
            lines.append("- No file modifications detected.")

        lines.append("")
        lines.append("### Files Referenced")
        if session["files_referenced"]:
            for item in session["files_referenced"]:
                lines.append(f"- `{item}`")
        else:
            lines.append("- No file paths detected from commands.")

        if session["final_message"]:
            lines.append("")
            lines.append("### Final Message")
            lines.append(session["final_message"])

    return "\n".join(lines).rstrip() + "\n"


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    threads = load_threads(
        codex_home=args.codex_home.expanduser(),
        session_ids=args.session_ids,
        last=args.last,
        cwd_filter=args.cwd_filter,
    )
    sessions = [summarize_session(thread, args.codex_home.expanduser()) for thread in threads]
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "codex_home": str(args.codex_home.expanduser()),
        "session_count": len(sessions),
        "filters": {
            "session_ids": args.session_ids or [],
            "last": args.last,
            "cwd": args.cwd_filter,
        },
        "sessions": sessions,
    }


def main() -> int:
    args = parse_args()
    try:
        report = build_report(args)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.format == "json":
        content = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    else:
        content = render_markdown(report)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding="utf-8")
    else:
        sys.stdout.write(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
