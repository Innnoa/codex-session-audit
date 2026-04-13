#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from codex_session_audit import DEFAULT_CODEX_HOME, connect_sqlite


ANSI_RESET = "\033[0m"
ANSI_BOLD = "\033[1m"
ANSI_DIM = "\033[2m"
ANSI_RED = "\033[31m"
ANSI_YELLOW = "\033[33m"
ANSI_GREEN = "\033[32m"
ANSI_CYAN = "\033[36m"

DEFAULT_WARN_TOTAL = 600_000
DEFAULT_WARN_INPUT = 600_000
DEFAULT_WARN_CACHED = 550_000
DEFAULT_WARN_OUTPUT = 12_000
DEFAULT_WARN_LAST_INPUT_RATIO = 0.35


@dataclass
class SessionRecord:
    session_id: str
    rollout_path: str
    created_at: int
    updated_at: int
    cwd: str
    title: str
    first_user_message: str
    model_provider: str
    model: str
    reasoning_effort: str
    cli_version: str
    tokens_used: int


@dataclass
class TokenSnapshot:
    session: SessionRecord
    sampled_at: str
    token_event_ts: str | None
    total_usage: dict[str, int] | None
    last_usage: dict[str, int] | None
    model_context_window: int | None

    @property
    def fallback_total_tokens(self) -> int:
        return int(self.session.tokens_used or 0)

    def total_tokens(self) -> int:
        if self.total_usage:
            return int(self.total_usage.get("total_tokens", 0) or 0)
        return self.fallback_total_tokens

    def total_input_tokens(self) -> int | None:
        if not self.total_usage:
            return None
        return int(self.total_usage.get("input_tokens", 0) or 0)

    def total_cached_input_tokens(self) -> int | None:
        if not self.total_usage:
            return None
        return int(self.total_usage.get("cached_input_tokens", 0) or 0)

    def total_output_tokens(self) -> int | None:
        if not self.total_usage:
            return None
        return int(self.total_usage.get("output_tokens", 0) or 0)

    def total_reasoning_tokens(self) -> int | None:
        if not self.total_usage:
            return None
        return int(self.total_usage.get("reasoning_output_tokens", 0) or 0)

    def last_total_tokens(self) -> int | None:
        if not self.last_usage:
            return None
        return int(self.last_usage.get("total_tokens", 0) or 0)

    def last_input_tokens(self) -> int | None:
        if not self.last_usage:
            return None
        return int(self.last_usage.get("input_tokens", 0) or 0)

    def last_cached_input_tokens(self) -> int | None:
        if not self.last_usage:
            return None
        return int(self.last_usage.get("cached_input_tokens", 0) or 0)

    def last_output_tokens(self) -> int | None:
        if not self.last_usage:
            return None
        return int(self.last_usage.get("output_tokens", 0) or 0)

    def last_reasoning_tokens(self) -> int | None:
        if not self.last_usage:
            return None
        return int(self.last_usage.get("reasoning_output_tokens", 0) or 0)


class RolloutTracker:
    def __init__(self) -> None:
        self.path: Path | None = None
        self.offset = 0
        self.total_usage: dict[str, int] | None = None
        self.last_usage: dict[str, int] | None = None
        self.model_context_window: int | None = None
        self.token_event_ts: str | None = None

    def switch_to(self, path: Path) -> None:
        if self.path == path:
            return
        self.path = path
        self.offset = 0
        self.total_usage = None
        self.last_usage = None
        self.model_context_window = None
        self.token_event_ts = None
        self._read_new_lines(force_full_scan=True)

    def refresh(self) -> None:
        self._read_new_lines(force_full_scan=False)

    def _read_new_lines(self, force_full_scan: bool) -> None:
        if self.path is None or not self.path.exists():
            return

        stat = self.path.stat()
        if force_full_scan or self.offset > stat.st_size:
            start_offset = 0
        else:
            start_offset = self.offset

        with self.path.open("r", encoding="utf-8") as handle:
            handle.seek(start_offset)
            for raw_line in handle:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                self._consume_event(event)
            self.offset = handle.tell()

    def _consume_event(self, event: dict[str, Any]) -> None:
        if event.get("type") != "event_msg":
            return
        payload = event.get("payload")
        if not isinstance(payload, dict):
            return
        if payload.get("type") != "token_count":
            return

        info = payload.get("info")
        if not isinstance(info, dict):
            return

        total_usage = info.get("total_token_usage")
        last_usage = info.get("last_token_usage")
        if isinstance(total_usage, dict):
            self.total_usage = normalize_usage_dict(total_usage)
        if isinstance(last_usage, dict):
            self.last_usage = normalize_usage_dict(last_usage)

        context_window = info.get("model_context_window")
        if isinstance(context_window, int):
            self.model_context_window = context_window
        self.token_event_ts = str(event.get("timestamp") or "")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="实时监控 Codex 会话 token 使用情况。默认锁定最新活跃会话。"
    )
    parser.add_argument(
        "--codex-home",
        type=Path,
        default=DEFAULT_CODEX_HOME,
        help="Codex 主目录。默认：%(default)s",
    )
    parser.add_argument(
        "--session-id",
        help="指定要监控的会话 ID。",
    )
    parser.add_argument(
        "--cwd",
        dest="cwd_filter",
        help="只在 cwd 包含该值的会话中选择目标。",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="刷新间隔秒数。默认：%(default)s",
    )
    parser.add_argument(
        "--follow-latest",
        action="store_true",
        help="若出现更新的会话，自动切换到最新会话。",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="只输出一次快照，不持续刷新。",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="以 JSON 输出；若非 --once，则每轮输出一行 JSON。",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="持续刷新时不要清屏。",
    )
    parser.add_argument(
        "--warn-total",
        type=int,
        default=DEFAULT_WARN_TOTAL,
        help="总 token 达到该阈值时告警。默认：%(default)s",
    )
    parser.add_argument(
        "--warn-input",
        type=int,
        default=DEFAULT_WARN_INPUT,
        help="累计 input token 达到该阈值时告警。默认：%(default)s",
    )
    parser.add_argument(
        "--warn-cached",
        type=int,
        default=DEFAULT_WARN_CACHED,
        help="累计 cached input token 达到该阈值时告警。默认：%(default)s",
    )
    parser.add_argument(
        "--warn-output",
        type=int,
        default=DEFAULT_WARN_OUTPUT,
        help="累计 output token 达到该阈值时告警。默认：%(default)s",
    )
    parser.add_argument(
        "--warn-last-input-ratio",
        type=float,
        default=DEFAULT_WARN_LAST_INPUT_RATIO,
        help="单轮 input token / context window 达到该比例时告警。默认：%(default)s",
    )
    return parser.parse_args()


def normalize_usage_dict(raw_usage: dict[str, Any]) -> dict[str, int]:
    keys = (
        "input_tokens",
        "cached_input_tokens",
        "output_tokens",
        "reasoning_output_tokens",
        "total_tokens",
    )
    return {key: int(raw_usage.get(key, 0) or 0) for key in keys}


def query_session(
    codex_home: Path,
    session_id: str | None,
    cwd_filter: str | None,
) -> SessionRecord | None:
    db_path = codex_home / "state_5.sqlite"
    if not db_path.exists():
        raise FileNotFoundError(f"未找到状态数据库：{db_path}")

    query = """
        SELECT
            id,
            rollout_path,
            created_at,
            updated_at,
            cwd,
            title,
            first_user_message,
            model_provider,
            model,
            reasoning_effort,
            cli_version,
            tokens_used
        FROM threads
    """
    params: list[Any] = []
    clauses: list[str] = []
    if session_id:
        clauses.append("id = ?")
        params.append(session_id)
    if cwd_filter:
        clauses.append("cwd LIKE ?")
        params.append(f"%{cwd_filter}%")
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY updated_at DESC LIMIT 1"

    with connect_sqlite(db_path) as conn:
        row = conn.execute(query, params).fetchone()
    if row is None:
        return None
    return SessionRecord(
        session_id=row["id"],
        rollout_path=row["rollout_path"],
        created_at=int(row["created_at"]),
        updated_at=int(row["updated_at"]),
        cwd=row["cwd"] or "",
        title=row["title"] or "",
        first_user_message=row["first_user_message"] or "",
        model_provider=row["model_provider"] or "",
        model=row["model"] or "",
        reasoning_effort=row["reasoning_effort"] or "",
        cli_version=row["cli_version"] or "",
        tokens_used=int(row["tokens_used"] or 0),
    )


def iso_local(ts: int) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def format_number(value: int | None) -> str:
    if value is None:
        return "n/a"
    return f"{int(value):,}"


def format_ratio(numerator: int | None, denominator: int | None) -> str:
    if numerator is None or denominator in (None, 0):
        return "n/a"
    return f"{(numerator / denominator) * 100:.1f}%"


def build_snapshot(session: SessionRecord, tracker: RolloutTracker) -> TokenSnapshot:
    tracker.switch_to(Path(session.rollout_path).expanduser())
    tracker.refresh()
    return TokenSnapshot(
        session=session,
        sampled_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        token_event_ts=tracker.token_event_ts,
        total_usage=tracker.total_usage,
        last_usage=tracker.last_usage,
        model_context_window=tracker.model_context_window,
    )


def delta_value(current: int | None, previous: int | None) -> int | None:
    if current is None or previous is None:
        return None
    return current - previous


def build_alerts(snapshot: TokenSnapshot, args: argparse.Namespace) -> list[str]:
    alerts: list[str] = []
    total_tokens = snapshot.total_tokens()
    total_input = snapshot.total_input_tokens()
    total_cached = snapshot.total_cached_input_tokens()
    total_output = snapshot.total_output_tokens()
    last_input = snapshot.last_input_tokens()

    if args.warn_total and total_tokens >= args.warn_total:
        alerts.append(
            f"总 token 已达到 {format_number(total_tokens)}，超过阈值 {format_number(args.warn_total)}。"
        )
    if args.warn_input and total_input is not None and total_input >= args.warn_input:
        alerts.append(
            f"累计 input token 已达到 {format_number(total_input)}，超过阈值 {format_number(args.warn_input)}。"
        )
    if args.warn_cached and total_cached is not None and total_cached >= args.warn_cached:
        alerts.append(
            f"累计 cached input token 已达到 {format_number(total_cached)}，超过阈值 {format_number(args.warn_cached)}。"
        )
    if args.warn_output and total_output is not None and total_output >= args.warn_output:
        alerts.append(
            f"累计 output token 已达到 {format_number(total_output)}，超过阈值 {format_number(args.warn_output)}。"
        )
    if (
        args.warn_last_input_ratio
        and last_input is not None
        and snapshot.model_context_window
        and snapshot.model_context_window > 0
    ):
        ratio = last_input / snapshot.model_context_window
        if ratio >= args.warn_last_input_ratio:
            alerts.append(
                "最近一次请求 input token 占上下文窗口比例过高，"
                f"当前为 {ratio * 100:.1f}%（阈值 {args.warn_last_input_ratio * 100:.1f}%）。"
            )
    return alerts


def maybe_color(text: str, color: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"{color}{text}{ANSI_RESET}"


def render_text(
    snapshot: TokenSnapshot,
    previous: TokenSnapshot | None,
    alerts: list[str],
    color_enabled: bool,
) -> str:
    delta_total = delta_value(snapshot.total_tokens(), previous.total_tokens() if previous else None)
    delta_input = delta_value(
        snapshot.total_input_tokens(),
        previous.total_input_tokens() if previous else None,
    )
    delta_cached = delta_value(
        snapshot.total_cached_input_tokens(),
        previous.total_cached_input_tokens() if previous else None,
    )
    delta_output = delta_value(
        snapshot.total_output_tokens(),
        previous.total_output_tokens() if previous else None,
    )

    alert_header = "告警" if alerts else "状态"
    alert_text = "建议止损并新开会话" if alerts else "监控中"
    alert_color = ANSI_RED if alerts else ANSI_GREEN

    lines = [
        maybe_color("Codex Live Token Monitor", ANSI_BOLD + ANSI_CYAN, color_enabled),
        f"采样时间: {snapshot.sampled_at}",
        f"{alert_header}: {maybe_color(alert_text, alert_color, color_enabled)}",
        "",
        "会话信息",
        f"- Session ID: {snapshot.session.session_id}",
        f"- 标题: {snapshot.session.title or '(no title)'}",
        f"- CWD: {snapshot.session.cwd}",
        f"- 模型: {snapshot.session.model_provider}/{snapshot.session.model} ({snapshot.session.reasoning_effort}, CLI {snapshot.session.cli_version})",
        f"- 会话更新时间: {iso_local(snapshot.session.updated_at)}",
        f"- 最近 token 事件: {snapshot.token_event_ts or '尚未写入 token_count 事件'}",
        "",
        "累计 Token",
        f"- Total: {format_number(snapshot.total_tokens())}"
        + (f"  (Δ {format_number(delta_total)})" if delta_total is not None else ""),
        f"- Input: {format_number(snapshot.total_input_tokens())}"
        + (f"  (Δ {format_number(delta_input)})" if delta_input is not None else ""),
        f"- Cached Input: {format_number(snapshot.total_cached_input_tokens())}"
        + (f"  (Δ {format_number(delta_cached)})" if delta_cached is not None else ""),
        f"- Output: {format_number(snapshot.total_output_tokens())}"
        + (f"  (Δ {format_number(delta_output)})" if delta_output is not None else ""),
        f"- Reasoning: {format_number(snapshot.total_reasoning_tokens())}",
        f"- DB tokens_used: {format_number(snapshot.fallback_total_tokens)}",
        f"- Cache Ratio: {format_ratio(snapshot.total_cached_input_tokens(), snapshot.total_input_tokens())}",
        "",
        "最近一轮",
        f"- Last Total: {format_number(snapshot.last_total_tokens())}",
        f"- Last Input: {format_number(snapshot.last_input_tokens())}",
        f"- Last Cached Input: {format_number(snapshot.last_cached_input_tokens())}",
        f"- Last Output: {format_number(snapshot.last_output_tokens())}",
        f"- Last Reasoning: {format_number(snapshot.last_reasoning_tokens())}",
        f"- Context Window: {format_number(snapshot.model_context_window)}",
        f"- Last Input / Window: {format_ratio(snapshot.last_input_tokens(), snapshot.model_context_window)}",
    ]

    if alerts:
        lines.extend(
            [
                "",
                "告警详情",
                *[f"- {item}" for item in alerts],
                "",
                "建议",
                "- 先让 Codex 输出当前任务摘要和待办，再新开会话继续。",
                "- 避免继续贴长日志、完整 diff 和重复文件内容。",
                "- 将当前任务拆成“计划 / 实现 / 验证”三个短会话。",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "建议",
                "- 当前未触发阈值，可继续推进。",
                "- 若后续出现大段日志或多轮修复，建议在一次功能收尾后重开会话。",
            ]
        )

    return "\n".join(lines)


def render_json(snapshot: TokenSnapshot, previous: TokenSnapshot | None, alerts: list[str]) -> str:
    payload = {
        "sampled_at": snapshot.sampled_at,
        "session": {
            "session_id": snapshot.session.session_id,
            "title": snapshot.session.title,
            "cwd": snapshot.session.cwd,
            "model_provider": snapshot.session.model_provider,
            "model": snapshot.session.model,
            "reasoning_effort": snapshot.session.reasoning_effort,
            "cli_version": snapshot.session.cli_version,
            "created_at": iso_local(snapshot.session.created_at),
            "updated_at": iso_local(snapshot.session.updated_at),
            "rollout_path": snapshot.session.rollout_path,
        },
        "token_event_ts": snapshot.token_event_ts,
        "totals": snapshot.total_usage,
        "last": snapshot.last_usage,
        "db_tokens_used": snapshot.fallback_total_tokens,
        "model_context_window": snapshot.model_context_window,
        "delta": {
            "total_tokens": delta_value(snapshot.total_tokens(), previous.total_tokens() if previous else None),
            "input_tokens": delta_value(
                snapshot.total_input_tokens(),
                previous.total_input_tokens() if previous else None,
            ),
            "cached_input_tokens": delta_value(
                snapshot.total_cached_input_tokens(),
                previous.total_cached_input_tokens() if previous else None,
            ),
            "output_tokens": delta_value(
                snapshot.total_output_tokens(),
                previous.total_output_tokens() if previous else None,
            ),
        },
        "alerts": alerts,
    }
    return json.dumps(payload, ensure_ascii=False)


def print_output(
    content: str,
    args: argparse.Namespace,
    interactive: bool,
) -> None:
    if interactive and not args.no_clear and not args.json:
        sys.stdout.write("\033[2J\033[H")
    sys.stdout.write(content + ("\n" if not content.endswith("\n") else ""))
    sys.stdout.flush()


def main() -> int:
    args = parse_args()
    tracker = RolloutTracker()
    previous_snapshot: TokenSnapshot | None = None
    pinned_session_id = args.session_id
    interactive = sys.stdout.isatty()
    color_enabled = interactive and not args.json

    while True:
        if pinned_session_id is None or args.follow_latest:
            latest = query_session(args.codex_home, None, args.cwd_filter)
            if latest is None:
                print("未找到符合条件的 Codex 会话。", file=sys.stderr)
                return 1
            pinned_session_id = latest.session_id

        session = query_session(args.codex_home, pinned_session_id, args.cwd_filter)
        if session is None:
            print("未找到目标 Codex 会话。", file=sys.stderr)
            return 1

        snapshot = build_snapshot(session, tracker)
        alerts = build_alerts(snapshot, args)
        content = (
            render_json(snapshot, previous_snapshot, alerts)
            if args.json
            else render_text(snapshot, previous_snapshot, alerts, color_enabled)
        )
        print_output(content, args, interactive)
        previous_snapshot = snapshot

        if args.once:
            return 0
        time.sleep(max(args.interval, 0.2))


if __name__ == "__main__":
    raise SystemExit(main())
