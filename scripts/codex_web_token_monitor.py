#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlparse

from codex_session_audit import DEFAULT_CODEX_HOME, connect_sqlite
from codex_live_token_monitor import (
    DEFAULT_WARN_CACHED,
    DEFAULT_WARN_INPUT,
    DEFAULT_WARN_LAST_INPUT_RATIO,
    DEFAULT_WARN_OUTPUT,
    DEFAULT_WARN_TOTAL,
    RolloutTracker,
    build_alerts,
    build_snapshot,
    iso_local,
    normalize_usage_dict,
    query_session,
)


WEB_ROOT = Path(__file__).resolve().parents[1] / "web"
DEFAULT_HISTORY_LIMIT = 24
DEFAULT_HISTORY_DB = Path(__file__).resolve().parents[1] / "data" / "web_monitor_history.sqlite"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="启动 Codex 会话网页监控器，提供会话列表和实时 token 监控。"
    )
    parser.add_argument(
        "--codex-home",
        type=Path,
        default=DEFAULT_CODEX_HOME,
        help="Codex 主目录。默认：%(default)s",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="监听地址。默认：%(default)s",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="监听端口。默认：%(default)s",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=250,
        help="会话列表默认加载数量。默认：%(default)s",
    )
    parser.add_argument(
        "--cwd",
        dest="cwd_filter",
        help="只展示 cwd 中包含该值的会话。",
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
    parser.add_argument(
        "--history-db",
        type=Path,
        default=DEFAULT_HISTORY_DB,
        help="用于持久化网页折线图历史的 sqlite 文件。默认：%(default)s",
    )
    return parser.parse_args()


def ratio_value(numerator: int | None, denominator: int | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator


class MonitorState:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.codex_home = args.codex_home
        self.history_db = args.history_db.expanduser()
        self.trackers: dict[str, RolloutTracker] = {}
        self.snapshot_history_limit = DEFAULT_HISTORY_LIMIT
        self._lock = Lock()
        self.alert_args = SimpleNamespace(
            warn_total=args.warn_total,
            warn_input=args.warn_input,
            warn_cached=args.warn_cached,
            warn_output=args.warn_output,
            warn_last_input_ratio=args.warn_last_input_ratio,
        )
        self._init_history_store()

    def _init_history_store(self) -> None:
        self.history_db.parent.mkdir(parents=True, exist_ok=True)
        with connect_sqlite(self.history_db) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS snapshot_history (
                    session_id TEXT NOT NULL,
                    point_key TEXT NOT NULL,
                    sampled_at TEXT NOT NULL,
                    token_event_ts TEXT,
                    total_tokens INTEGER,
                    input_tokens INTEGER,
                    cached_input_tokens INTEGER,
                    last_total_tokens INTEGER,
                    touched_at_ns INTEGER NOT NULL,
                    PRIMARY KEY (session_id, point_key)
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_snapshot_history_session_touched
                ON snapshot_history (session_id, touched_at_ns DESC)
                """
            )

    def _history_point(
        self,
        snapshot: Any,
        resolved_totals: dict[str, Any],
        resolved_last: dict[str, Any],
    ) -> dict[str, Any]:
        point_key = "|".join(
            [
                snapshot.token_event_ts or "none",
                str(resolved_totals["total_tokens"] if resolved_totals["total_tokens"] is not None else "na"),
                str(resolved_totals["input_tokens"] if resolved_totals["input_tokens"] is not None else "na"),
                str(
                    resolved_totals["cached_input_tokens"]
                    if resolved_totals["cached_input_tokens"] is not None
                    else "na"
                ),
                str(resolved_last["total_tokens"] if resolved_last["total_tokens"] is not None else "na"),
            ]
        )
        return {
            "key": point_key,
            "sampled_at": snapshot.sampled_at,
            "token_event_ts": snapshot.token_event_ts,
            "totals": {
                "total_tokens": resolved_totals["total_tokens"],
                "input_tokens": resolved_totals["input_tokens"],
                "cached_input_tokens": resolved_totals["cached_input_tokens"],
            },
            "last_total_tokens": resolved_last["total_tokens"],
        }

    def _load_history(self, session_id: str) -> list[dict[str, Any]]:
        with connect_sqlite(self.history_db) as conn:
            rows = conn.execute(
                """
                SELECT
                    point_key,
                    sampled_at,
                    token_event_ts,
                    total_tokens,
                    input_tokens,
                    cached_input_tokens
                FROM (
                    SELECT
                        point_key,
                        sampled_at,
                        token_event_ts,
                        total_tokens,
                        input_tokens,
                        cached_input_tokens,
                        touched_at_ns
                    FROM snapshot_history
                    WHERE session_id = ?
                    ORDER BY touched_at_ns DESC
                    LIMIT ?
                )
                    ORDER BY touched_at_ns ASC
                """,
                (session_id, self.snapshot_history_limit),
            ).fetchall()

        return [
            {
                "key": row["point_key"],
                "sampled_at": row["sampled_at"],
                "token_event_ts": row["token_event_ts"],
                "totals": {
                    "total_tokens": row["total_tokens"],
                    "input_tokens": row["input_tokens"],
                    "cached_input_tokens": row["cached_input_tokens"],
                },
            }
            for row in rows
        ]

    def _upsert_history_points(self, session_id: str, points: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not points:
            return self._load_history(session_id)

        touched_at_ns = time.time_ns()
        with connect_sqlite(self.history_db) as conn:
            for index, point in enumerate(points):
                conn.execute(
                    """
                    INSERT INTO snapshot_history (
                        session_id,
                        point_key,
                        sampled_at,
                        token_event_ts,
                        total_tokens,
                        input_tokens,
                        cached_input_tokens,
                        last_total_tokens,
                        touched_at_ns
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_id, point_key) DO UPDATE SET
                        sampled_at = excluded.sampled_at,
                        token_event_ts = excluded.token_event_ts,
                        total_tokens = excluded.total_tokens,
                        input_tokens = excluded.input_tokens,
                        cached_input_tokens = excluded.cached_input_tokens,
                        last_total_tokens = excluded.last_total_tokens,
                        touched_at_ns = excluded.touched_at_ns
                    """,
                    (
                        session_id,
                        point["key"],
                        point["sampled_at"],
                        point["token_event_ts"],
                        point["totals"]["total_tokens"],
                        point["totals"]["input_tokens"],
                        point["totals"]["cached_input_tokens"],
                        point["last_total_tokens"],
                        touched_at_ns + index,
                    ),
                )

            conn.execute(
                """
                DELETE FROM snapshot_history
                WHERE session_id = ?
                  AND rowid NOT IN (
                      SELECT rowid
                      FROM snapshot_history
                      WHERE session_id = ?
                      ORDER BY touched_at_ns DESC
                      LIMIT ?
                  )
                """,
                (session_id, session_id, self.snapshot_history_limit),
            )

        return self._load_history(session_id)

    def _remember_history(self, session_id: str, point: dict[str, Any]) -> list[dict[str, Any]]:
        return self._upsert_history_points(session_id, [point])

    def _rollout_history_points(self, rollout_path: Path) -> list[dict[str, Any]]:
        if not rollout_path.exists():
            return []

        points: list[dict[str, Any]] = []
        for raw_line in rollout_path.open("r", encoding="utf-8"):
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            if event.get("type") != "event_msg":
                continue
            payload = event.get("payload")
            if not isinstance(payload, dict) or payload.get("type") != "token_count":
                continue

            info = payload.get("info")
            if not isinstance(info, dict):
                continue

            total_usage_raw = info.get("total_token_usage")
            if not isinstance(total_usage_raw, dict):
                continue

            total_usage = normalize_usage_dict(total_usage_raw)
            last_usage_raw = info.get("last_token_usage")
            last_usage = normalize_usage_dict(last_usage_raw) if isinstance(last_usage_raw, dict) else {}
            token_event_ts = str(event.get("timestamp") or "") or None
            last_total_tokens = int(last_usage.get("total_tokens", 0) or 0) if last_usage else None
            point = {
                "key": "|".join(
                    [
                        token_event_ts or "none",
                        str(total_usage["total_tokens"]),
                        str(total_usage["input_tokens"]),
                        str(total_usage["cached_input_tokens"]),
                        str(last_total_tokens if last_total_tokens is not None else "na"),
                    ]
                ),
                "sampled_at": token_event_ts or "",
                "token_event_ts": token_event_ts,
                "totals": {
                    "total_tokens": total_usage["total_tokens"],
                    "input_tokens": total_usage["input_tokens"],
                    "cached_input_tokens": total_usage["cached_input_tokens"],
                },
                "last_total_tokens": last_total_tokens,
            }
            if points and points[-1]["key"] == point["key"]:
                points[-1] = point
            else:
                points.append(point)

        return points[-self.snapshot_history_limit :]

    def list_sessions(self, limit: int | None = None) -> dict[str, Any]:
        db_path = self.codex_home / "state_5.sqlite"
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
                tokens_used,
                archived
            FROM threads
        """
        params: list[Any] = []
        clauses: list[str] = []
        if self.args.cwd_filter:
            clauses.append("cwd LIKE ?")
            params.append(f"%{self.args.cwd_filter}%")
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY updated_at DESC LIMIT ?"
        params.append(max(int(limit or self.args.limit), 1))

        with connect_sqlite(db_path) as conn:
            rows = conn.execute(query, params).fetchall()

        sessions = []
        for row in rows:
            rollout_path = Path(row["rollout_path"]).expanduser()
            sessions.append(
                {
                    "session_id": row["id"],
                    "created_at": iso_local(int(row["created_at"])),
                    "updated_at": iso_local(int(row["updated_at"])),
                    "cwd": row["cwd"] or "",
                    "title": row["title"] or "",
                    "first_user_message": row["first_user_message"] or "",
                    "model_provider": row["model_provider"] or "",
                    "model": row["model"] or "",
                    "reasoning_effort": row["reasoning_effort"] or "",
                    "cli_version": row["cli_version"] or "",
                    "tokens_used": int(row["tokens_used"] or 0),
                    "archived": bool(row["archived"]),
                    "rollout_exists": rollout_path.exists(),
                }
            )

        return {
            "generated_at": iso_local(int(Path(db_path).stat().st_mtime)),
            "cwd_filter": self.args.cwd_filter,
            "limit": max(int(limit or self.args.limit), 1),
            "count": len(sessions),
            "latest_session_id": sessions[0]["session_id"] if sessions else None,
            "sessions": sessions,
        }

    def get_snapshot(self, session_id: str | None) -> dict[str, Any] | None:
        session = query_session(self.codex_home, session_id, self.args.cwd_filter if session_id is None else None)
        if session is None:
            return None

        with self._lock:
            tracker = self.trackers.setdefault(session.session_id, RolloutTracker())
            snapshot = build_snapshot(session, tracker)
            alerts = build_alerts(snapshot, self.alert_args)
            rollout_path = Path(session.rollout_path).expanduser()
            history = self._load_history(session.session_id)
            if len(history) < 2:
                history = self._upsert_history_points(
                    session.session_id,
                    self._rollout_history_points(rollout_path),
                )

            resolved_totals = {
                "total_tokens": snapshot.total_tokens(),
                "input_tokens": snapshot.total_input_tokens(),
                "cached_input_tokens": snapshot.total_cached_input_tokens(),
                "output_tokens": snapshot.total_output_tokens(),
                "reasoning_output_tokens": snapshot.total_reasoning_tokens(),
            }
            resolved_last = {
                "total_tokens": snapshot.last_total_tokens(),
                "input_tokens": snapshot.last_input_tokens(),
                "cached_input_tokens": snapshot.last_cached_input_tokens(),
                "output_tokens": snapshot.last_output_tokens(),
                "reasoning_output_tokens": snapshot.last_reasoning_tokens(),
            }
            history = self._remember_history(
                session.session_id,
                self._history_point(snapshot, resolved_totals, resolved_last),
            )

            cache_ratio = ratio_value(
                resolved_totals["cached_input_tokens"],
                resolved_totals["input_tokens"],
            )
            last_input_window_ratio = ratio_value(
                resolved_last["input_tokens"],
                snapshot.model_context_window,
            )

            status = "idle"
            if alerts:
                status = "warning"
            elif snapshot.total_usage or snapshot.fallback_total_tokens:
                status = "live"

            return {
                "sampled_at": snapshot.sampled_at,
                "status": status,
                "alerts": alerts,
                "session": {
                    "session_id": session.session_id,
                    "title": session.title,
                    "cwd": session.cwd,
                    "first_user_message": session.first_user_message,
                    "model_provider": session.model_provider,
                    "model": session.model,
                    "reasoning_effort": session.reasoning_effort,
                    "cli_version": session.cli_version,
                    "created_at": iso_local(session.created_at),
                    "updated_at": iso_local(session.updated_at),
                    "rollout_path": session.rollout_path,
                    "rollout_exists": rollout_path.exists(),
                },
                "source": {
                    "live_rollout": snapshot.total_usage is not None,
                    "db_fallback_total": snapshot.fallback_total_tokens,
                },
                "token_event_ts": snapshot.token_event_ts,
                "totals": resolved_totals,
                "last": resolved_last,
                "raw_totals": snapshot.total_usage,
                "raw_last": snapshot.last_usage,
                "model_context_window": snapshot.model_context_window,
                "derived": {
                    "cache_ratio": cache_ratio,
                    "last_input_window_ratio": last_input_window_ratio,
                },
                "history": history,
            }


class MonitorHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], handler_class: type[BaseHTTPRequestHandler], state: MonitorState) -> None:
        super().__init__(server_address, handler_class)
        self.state = state
        self.web_root = WEB_ROOT


class MonitorHandler(BaseHTTPRequestHandler):
    server: MonitorHTTPServer

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/sessions":
            self.handle_sessions(parsed)
            return
        if parsed.path == "/api/snapshot":
            self.handle_snapshot(parsed)
            return
        self.handle_static(parsed.path)

    def log_message(self, format: str, *args: Any) -> None:
        return

    def handle_sessions(self, parsed: Any) -> None:
        params = parse_qs(parsed.query)
        limit = None
        raw_limit = params.get("limit", [None])[0]
        if raw_limit:
            try:
                limit = max(int(raw_limit), 1)
            except ValueError:
                self.send_json({"error": "invalid limit"}, status=HTTPStatus.BAD_REQUEST)
                return

        try:
            payload = self.server.state.list_sessions(limit=limit)
        except FileNotFoundError as exc:
            self.send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return
        self.send_json(payload)

    def handle_snapshot(self, parsed: Any) -> None:
        params = parse_qs(parsed.query)
        session_id = params.get("session_id", [None])[0]
        try:
            payload = self.server.state.get_snapshot(session_id)
        except FileNotFoundError as exc:
            self.send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return
        if payload is None:
            self.send_json({"error": "session not found"}, status=HTTPStatus.NOT_FOUND)
            return
        self.send_json(payload)

    def handle_static(self, raw_path: str) -> None:
        path = raw_path or "/"
        if path == "/":
            target = self.server.web_root / "index.html"
        else:
            target = (self.server.web_root / path.lstrip("/")).resolve()
            try:
                target.relative_to(self.server.web_root.resolve())
            except ValueError:
                self.send_error(HTTPStatus.FORBIDDEN)
                return

        if not target.exists() or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content_type, _ = mimetypes.guess_type(target.name)
        if content_type is None:
            content_type = "application/octet-stream"

        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main() -> int:
    args = parse_args()
    if not WEB_ROOT.exists():
        raise FileNotFoundError(f"未找到静态页面目录：{WEB_ROOT}")

    state = MonitorState(args)
    server = MonitorHTTPServer((args.host, args.port), MonitorHandler, state)
    print(
        f"Codex web monitor listening on http://{args.host}:{args.port} "
        f"(sessions limit={args.limit}, cwd filter={args.cwd_filter or 'none'}, history db={state.history_db})"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Codex web monitor.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
