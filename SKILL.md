---
name: codex-session-audit
description: Use when the user wants to audit Codex CLI sessions, summarize what was executed, count detected tasks or tool calls, inspect modified or referenced files, review token usage, or export Markdown or JSON reports from local ~/.codex session logs.
---

# Codex Session Audit

Use this skill when the user asks for Codex session auditing, per-session summaries, recent activity reports, or structured exports of local Codex CLI history.

## Workflow

1. Narrow the scope first: prefer `session_id`, then `last N`, then optional `cwd` filter.
2. Run `python3 scripts/codex_session_audit.py` with the smallest range that answers the request.
3. If the user wants a saved artifact, pass `--output <path>`.
4. Summarize the report in prose, focusing on commands, tool counts, tasks detected, modified files, referenced files, token usage, model, and cwd.

## Commands

Single session:

```bash
python3 scripts/codex_session_audit.py --session-id <session_id> --format markdown
```

Recent sessions:

```bash
python3 scripts/codex_session_audit.py --last 5 --format markdown
```

Live monitor for the latest active session:

```bash
python3 scripts/codex_live_token_monitor.py
```

Web monitor with a selectable session list and live token refresh:

```bash
python3 scripts/codex_web_token_monitor.py --host 127.0.0.1 --port 8765
```

Live monitor for a specific project path:

```bash
python3 scripts/codex_live_token_monitor.py --cwd /home/zazaki/Projects/applicantapp
```

Single JSON snapshot for automation:

```bash
python3 scripts/codex_live_token_monitor.py --once --json
```

Filter by project path and export JSON:

```bash
python3 scripts/codex_session_audit.py --last 10 --cwd /home/zazaki/Projects/applicantapp --format json --output /tmp/codex-audit.json
```

## Notes

- The script reads `~/.codex/sessions`, `~/.codex/state_5.sqlite`, and `~/.codex/logs_1.sqlite`.
- Prefer `files_modified` over heuristic `files_referenced` when explaining change impact.
- If older session files miss fields, report the gap instead of guessing.
