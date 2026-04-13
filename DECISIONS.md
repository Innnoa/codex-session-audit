# DECISIONS.md

本文件记录会被后续反复引用的重要技术决策。每条决策只保留结论、原因和影响范围，不记录冗长推理过程。

最后更新：2026-04-01 11:35:18 CST

## 2026-04-01 Token 口径与费用估算

- 结论：token 监控以 rollout JSONL 中的 `token_count` 事件为准；`threads.tokens_used` 仅作为 `total_tokens` 缺失时的兜底；费用估算必须区分未缓存输入、缓存输入和输出。
- 原因：Codex 已直接在 rollout 中提供 `total_token_usage` / `last_token_usage`；把 `cached_input_tokens` 按普通输入价计费会显著高估费用。
- 影响范围：`scripts/codex_live_token_monitor.py`、`scripts/codex_web_token_monitor.py`、`web/app.js`，以及后续所有 token/cost 展示逻辑。

## 2026-04-01 旧会话折线图历史回放

- 结论：当 `snapshot_history` 中的历史点少于 `2` 个时，后端应从 rollout 的 `token_count` 事件回放最近 `24` 个历史点并持久化到 sqlite。
- 原因：旧会话如果只依赖选中后的实时轮询，前端只能拿到单点数据，无法立即显示折线图。
- 影响范围：`scripts/codex_web_token_monitor.py`、`data/web_monitor_history.sqlite`、前端折线图的可用性预期。

## 2026-04-01 SQLite 写入语义

- 结论：项目内统一通过 `connect_sqlite()` 打开的连接，在成功路径必须 `commit()`，异常路径必须 `rollback()`。
- 原因：此前 helper 只关闭连接不提交事务，导致网页监控器历史写入看似成功但实际未落盘。
- 影响范围：`scripts/codex_session_audit.py` 及项目内所有复用该 helper 的 sqlite 读写逻辑。

## 2026-04-01 默认止损阈值标定

- 结论：默认止损线按本地活动会话 rollout 分位数标定，当前采用 `warn_total=600k`、`warn_input=600k`、`warn_cached=550k`、`warn_output=12k`、`warn_last_input_ratio=35%`，左侧长度分档同步使用 `600k`。
- 原因：旧阈值 `300k / 80k / 60k / 20k / 70%` 对当前用户的常规中段会话过于激进，容易制造噪声告警。
- 影响范围：`scripts/codex_live_token_monitor.py`、`scripts/codex_web_token_monitor.py`、`web/app.js`，以及后续所有默认止损文案与分档判断。

## 2026-04-01 单轮 Input 的解释口径

- 结论：`last_input_tokens` 表示“最近一次请求送入模型的总输入”，其中包含缓存命中的历史上下文回放；判断会话是否过长时，必须同时看 `last_cached_input_tokens`、`最近一次请求新增输入` 与 `last_input / model_context_window` 比例，不能只看原始 input 数。
- 原因：Codex 每轮都会把当前可见上下文重新带入请求，缓存命中的旧上下文会抬高 `last_input_tokens`，但这不等于本轮真的新增了同等规模的新内容。当前仓库前端已通过 `input - cached_input` 单独展示“最近一次请求新增输入”。
- 影响范围：`scripts/codex_live_token_monitor.py`、`web/app.js`、后续所有关于“单轮是否合理”或“是否该新开会话”的判断口径。
