#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from codex_session_audit import (
    DEFAULT_CODEX_HOME,
    ThreadRecord,
    connect_sqlite,
    summarize_session,
)


DEFAULT_OUTPUT_DIR = Path.home() / "docs" / "codex-session-audits"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="为指定本地日期生成 Codex 会话日报。"
    )
    parser.add_argument(
        "--codex-home",
        type=Path,
        default=DEFAULT_CODEX_HOME,
        help="Codex 主目录。默认：%(default)s",
    )
    parser.add_argument(
        "--date",
        dest="target_date",
        help="目标本地日期，格式为 YYYY-MM-DD。默认：昨天。",
    )
    parser.add_argument(
        "--days-ago",
        type=int,
        default=1,
        help="未提供 --date 时，回溯多少天。默认：%(default)s",
    )
    parser.add_argument(
        "--cwd",
        dest="cwd_filter",
        help="只包含 cwd 中含有该值的会话。",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="日报输出目录。默认：%(default)s",
    )
    return parser.parse_args()


def resolve_target_date(raw_date: str | None, days_ago: int) -> date:
    if raw_date:
        return date.fromisoformat(raw_date)
    if days_ago < 0:
        raise ValueError("--days-ago 必须大于等于 0")
    return datetime.now().astimezone().date() - timedelta(days=days_ago)


def local_day_bounds(target_day: date) -> tuple[int, int]:
    tzinfo = datetime.now().astimezone().tzinfo
    if tzinfo is None:
        raise RuntimeError("无法获取本地时区信息")

    start_dt = datetime.combine(target_day, time.min, tzinfo=tzinfo)
    end_dt = start_dt + timedelta(days=1)
    return int(start_dt.timestamp()), int(end_dt.timestamp())


def load_threads_for_day(
    codex_home: Path,
    target_day: date,
    cwd_filter: str | None,
) -> list[ThreadRecord]:
    db_path = codex_home / "state_5.sqlite"
    if not db_path.exists():
        raise FileNotFoundError(f"未找到状态数据库：{db_path}")

    start_ts, end_ts = local_day_bounds(target_day)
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
        WHERE created_at >= ?
          AND created_at < ?
    """
    params: list[Any] = [start_ts, end_ts]
    if cwd_filter:
        query += " AND cwd LIKE ?"
        params.append(f"%{cwd_filter}%")
    query += " ORDER BY created_at ASC"

    with connect_sqlite(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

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


def format_number(value: int) -> str:
    return f"{value:,}"


def summarize_totals(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    cwd_counts: Counter[str] = Counter()
    model_counts: Counter[str] = Counter()
    tool_counts: Counter[str] = Counter()
    modified_files: Counter[str] = Counter()
    referenced_files: Counter[str] = Counter()
    sessions_by_modified_file: defaultdict[str, list[str]] = defaultdict(list)

    totals = {
        "tool_calls": 0,
        "commands_run": 0,
        "tasks_started": 0,
        "tasks_completed": 0,
        "agents_spawned": 0,
        "plan_updates": 0,
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "reasoning_output_tokens": 0,
        "total_tokens": 0,
    }

    for session in sessions:
        cwd_counts[session["cwd"] or "(空 cwd)"] += 1
        model_key = f"{session['model_provider']}/{session['model']}".strip("/")
        model_counts[model_key or "(未知模型)"] += 1
        tool_counts.update(session["tool_calls_by_name"])
        totals["tool_calls"] += session["tool_calls_total"]
        totals["commands_run"] += session["commands_run_count"]
        totals["tasks_started"] += session["tasks_detected"]["started"]
        totals["tasks_completed"] += session["tasks_detected"]["completed"]
        totals["agents_spawned"] += session["agents_spawned"]
        totals["plan_updates"] += session["plan_updates"]

        token_usage = session.get("token_usage") or {}
        totals["input_tokens"] += int(token_usage.get("input_tokens", 0) or 0)
        totals["cached_input_tokens"] += int(token_usage.get("cached_input_tokens", 0) or 0)
        totals["output_tokens"] += int(token_usage.get("output_tokens", 0) or 0)
        totals["reasoning_output_tokens"] += int(
            token_usage.get("reasoning_output_tokens", 0) or 0
        )
        totals["total_tokens"] += int(token_usage.get("total_tokens", 0) or 0)

        for path in session["files_modified"]:
            modified_files[path] += 1
            sessions_by_modified_file[path].append(session["session_id"])
        for path in session["files_referenced"]:
            referenced_files[path] += 1

    return {
        "cwd_counts": cwd_counts,
        "model_counts": model_counts,
        "tool_counts": tool_counts,
        "modified_files": modified_files,
        "referenced_files": referenced_files,
        "sessions_by_modified_file": sessions_by_modified_file,
        "totals": totals,
    }


def render_markdown(
    target_day: date,
    codex_home: Path,
    output_path: Path,
    sessions: list[dict[str, Any]],
    cwd_filter: str | None,
) -> str:
    generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
    totals = summarize_totals(sessions)
    start_ts, end_ts = local_day_bounds(target_day)
    start_label = datetime.fromtimestamp(start_ts).astimezone().isoformat(timespec="seconds")
    end_label = datetime.fromtimestamp(end_ts).astimezone().isoformat(timespec="seconds")

    lines: list[str] = []
    lines.append("# Codex 会话日报")
    lines.append("")
    lines.append(f"- 报告日期：`{target_day.isoformat()}`")
    lines.append(f"- 本地时间窗口：`{start_label}` -> `{end_label}`")
    lines.append(f"- 生成时间：`{generated_at}`")
    lines.append(f"- Codex 主目录：`{codex_home}`")
    lines.append(f"- 输出路径：`{output_path}`")
    lines.append(f"- 纳入会话数：`{len(sessions)}`")
    if cwd_filter:
        lines.append(f"- CWD 过滤条件：`{cwd_filter}`")

    lines.append("")
    lines.append("## 摘要")
    lines.append("")
    lines.append(f"- 工具调用总数：`{format_number(totals['totals']['tool_calls'])}`")
    lines.append(f"- 命令执行总数：`{format_number(totals['totals']['commands_run'])}`")
    lines.append(
        f"- 检测到的任务：开始 `{format_number(totals['totals']['tasks_started'])}`，完成 `{format_number(totals['totals']['tasks_completed'])}`"
    )
    lines.append(f"- 派生代理数：`{format_number(totals['totals']['agents_spawned'])}`")
    lines.append(f"- 计划更新次数：`{format_number(totals['totals']['plan_updates'])}`")
    lines.append(
        "- Token 用量："
        f"输入 `{format_number(totals['totals']['input_tokens'])}`，"
        f"缓存 `{format_number(totals['totals']['cached_input_tokens'])}`，"
        f"输出 `{format_number(totals['totals']['output_tokens'])}`，"
        f"推理 `{format_number(totals['totals']['reasoning_output_tokens'])}`，"
        f"总计 `{format_number(totals['totals']['total_tokens'])}`"
    )

    lines.append("")
    lines.append("## 分布统计")
    lines.append("")
    if totals["cwd_counts"]:
        lines.append("### 按 CWD")
        lines.append("")
        for cwd, count in totals["cwd_counts"].most_common():
            lines.append(f"- `{cwd}`: `{count}`")
        lines.append("")

    if totals["model_counts"]:
        lines.append("### 按模型")
        lines.append("")
        for model, count in totals["model_counts"].most_common():
            lines.append(f"- `{model}`: `{count}`")
        lines.append("")

    if totals["tool_counts"]:
        lines.append("### 工具使用")
        lines.append("")
        for tool_name, count in totals["tool_counts"].most_common():
            lines.append(f"- `{tool_name}`: `{count}`")
        lines.append("")

    lines.append("## 会话明细")
    lines.append("")
    if not sessions:
        lines.append("- 该日期未找到任何会话。")
    else:
        for index, session in enumerate(sessions, start=1):
            lines.append(f"### {index}. `{session['session_id']}`")
            lines.append("")
            lines.append(
                f"- 时间：`{session['created_at']}` -> `{session['updated_at']}`（`{session['duration']}`）"
            )
            lines.append(f"- CWD：`{session['cwd']}`")
            lines.append(f"- 标题：`{session['title']}`")
            lines.append(f"- 首条用户消息：`{session['first_user_message']}`")
            lines.append(
                f"- 模型：`{session['model_provider']}/{session['model']}`（`{session['reasoning_effort']}`，CLI `{session['cli_version']}`）"
            )
            lines.append(
                f"- 工具调用：`{session['tool_calls_total']}` {json.dumps(session['tool_calls_by_name'], ensure_ascii=False)}"
            )
            lines.append(f"- 命令执行：`{session['commands_run_count']}`")
            lines.append(
                f"- 检测到的任务：开始 `{session['tasks_detected']['started']}`，完成 `{session['tasks_detected']['completed']}`"
            )
            token_usage = session.get("token_usage") or {}
            lines.append(
                f"- Token 总量：`{format_number(int(token_usage.get('total_tokens', 0) or 0))}`"
            )

            lines.append("")
            lines.append("#### 修改文件")
            lines.append("")
            if session["files_modified"]:
                for path in session["files_modified"]:
                    lines.append(f"- `{path}`")
            else:
                lines.append("- 未检测到文件修改。")

            lines.append("")
            lines.append("#### 命令")
            lines.append("")
            if session["commands"]:
                for cmd_index, command in enumerate(session["commands"], start=1):
                    lines.append(
                        f"{cmd_index}. `{command['cmd']}`"
                        + (
                            f"  \n   工作目录：`{command['workdir']}`"
                            if command.get("workdir")
                            else ""
                        )
                    )
            else:
                lines.append("- 未记录到命令执行。")
            lines.append("")

    lines.append("## 修改文件汇总")
    lines.append("")
    if totals["modified_files"]:
        for path, count in totals["modified_files"].most_common():
            session_ids = ", ".join(totals["sessions_by_modified_file"][path])
            lines.append(f"- `{path}`：`{count}` 个会话 [{session_ids}]")
    else:
        lines.append("- 本次审计覆盖的会话中未检测到文件修改。")

    lines.append("")
    lines.append("## 引用文件汇总")
    lines.append("")
    if totals["referenced_files"]:
        for path, count in totals["referenced_files"].most_common(20):
            lines.append(f"- `{path}`: `{count}`")
    else:
        lines.append("- 未从命令中检测到引用文件路径。")

    lines.append("")
    lines.append("## 说明")
    lines.append("")
    lines.append("- 该日报按会话创建时间归档；跨天继续运行的会话归入其开始日期。")
    lines.append("- 若某些旧会话缺少 rollout 或 token 字段，报告会保留缺口，不做猜测。")
    return "\n".join(lines).rstrip() + "\n"


def build_output_path(output_dir: Path, target_day: date) -> Path:
    filename = f"{target_day.isoformat()}-codex-session-audit.md"
    return output_dir.expanduser() / filename


def main() -> int:
    args = parse_args()
    codex_home = args.codex_home.expanduser()
    output_dir = args.output_dir.expanduser()

    try:
        target_day = resolve_target_date(args.target_date, args.days_ago)
        threads = load_threads_for_day(codex_home, target_day, args.cwd_filter)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(str(exc), flush=True)
        return 1

    sessions = [summarize_session(thread, codex_home) for thread in threads]
    output_path = build_output_path(output_dir, target_day)
    content = render_markdown(target_day, codex_home, output_path, sessions, args.cwd_filter)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
