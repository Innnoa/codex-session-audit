# CURRENT_TASK.md

本文件是当前任务的唯一权威状态文件。任务切换时应覆盖旧内容，不保留无关历史。

最后更新：2026-04-01 11:35:18 CST

## 目标

- 判断“单轮对话输入高达 30w”在当前仓库的 token 口径下是否合理，并给出有证据的解释。

## 范围

- 读取 `AGENTS.md`、`AI_GUIDE.md` 固定概要区与最新 `READ_ANCHOR` 后增量、必要的 `DECISIONS.md` 条目。
- 核对 `scripts/codex_live_token_monitor.py`、`scripts/codex_session_audit.py`、`web/app.js` 中对 `last_input_tokens`、`cached_input_tokens` 与止损阈值的定义。
- 基于本地 `~/.codex/state_5.sqlite` 与 rollout `token_count` 事件做最小必要统计，不修改运行时代码。

## 验收标准

- 明确区分“累计输入”与“最近一次请求输入”，避免把累计值误读为单轮值。
- 明确说明 `last_input_tokens` 是否包含缓存命中的上下文回放，以及为什么这会把单轮输入抬高。
- 结合当前模型上下文窗口与本地会话分布，说明 `30w / 轮` 何时算合理、何时该警惕。

## 相关文件

- `scripts/codex_live_token_monitor.py`
- `scripts/codex_session_audit.py`
- `web/app.js`
- `AI_GUIDE.md`
- `CURRENT_TASK.md`
- `DECISIONS.md`

## 当前状态

- 已完成：按 `$context-handoff` 读取 `AGENTS.md`、`CURRENT_TASK.md`、`AI_GUIDE.md` 概要区与最新锚点、相关 `DECISIONS.md`。
- 已完成：核对 rollout `token_count` 口径，确认“最近一次请求输入”来自 `last_token_usage.input_tokens`，并单独记录 `cached_input_tokens`。
- 已完成：实测当前会话最新快照为累计输入 `237,488`，最近一次请求输入 `74,143`，其中缓存输入 `73,088`，新增未缓存输入仅约 `1,055`。
- 已完成：扫描本地 `144` 个含 `token_count` 的会话，未发现 `last_input_tokens >= 300,000` 的样本；`last_input` 的 `p95≈173,816`。
- 结论：`30w / 轮` 不是当前本地样本里的常态；若真的出现，也必须结合缓存输入占比与上下文窗口比例判断，不能只看原始 input 数。
- 阻塞：无。

## 下一步

1. 若用户仍觉得网页文案易混淆，可把“最近一次请求输入”旁再补一行提示，强调其包含缓存命中的上下文回放。
2. 若后续要把“是否该新开会话”做得更稳，可优先基于“新增未缓存输入 / 上下文窗口”而不是只看原始 `last_input_tokens`。
