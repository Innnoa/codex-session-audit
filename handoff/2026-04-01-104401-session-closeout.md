# Session Closeout

本轮任务结束，交接如下。

目标：
- 修正网页监控器的 token/cost 口径、旧会话折线图、列表展示和默认止损信号，并把当前状态外部化。

已完成：
- 费用估算改为按模型价表分别计算未缓存输入、缓存输入和输出；未知模型不再硬算费用。
- 会话列表、实时详情标题、详情 facts 中的标题与首条用户消息统一缩略为前 `10` 个字。
- 左侧会话列表的异常大间距已改为容器顶部堆叠，不再靠压缩单卡片高度解决。
- 旧会话首次选中时会从 rollout 的 `token_count` 事件回放最近 `24` 个历史点，折线图可直接显示。
- `connect_sqlite()` 已补上成功 `commit()` 与异常 `rollback()`，历史 sqlite 写入可真正落盘。
- 默认止损阈值按本地 `94` 个有 rollout 的活动会话分位数重校；左侧分档改为“偏长 / 常规”。
- 已创建 `CURRENT_TASK.md`、`DECISIONS.md` 和本 handoff。

未完成：
- 还没有在浏览器里做一轮人工交互回归，仅完成了接口、脚本和服务级验证。

当前阻塞：
- 无。

相关文件：
- `scripts/codex_web_token_monitor.py`
- `scripts/codex_live_token_monitor.py`
- `scripts/codex_session_audit.py`
- `web/app.js`
- `web/styles.css`
- `AI_GUIDE.md`
- `CURRENT_TASK.md`
- `DECISIONS.md`

实际验证：
- `python3 -m py_compile scripts/codex_session_audit.py scripts/codex_live_token_monitor.py scripts/codex_web_token_monitor.py`
- `node --check web/app.js`
- `systemctl --user restart codex-session-audit-web.service`
- `systemctl --user status --no-pager codex-session-audit-web.service`
- `curl -sS 'http://127.0.0.1:8765/api/snapshot?session_id=019d469b-aff9-7a51-86e1-1b7a24816abc'`
- `sqlite3 data/web_monitor_history.sqlite ...` 验证旧会话已回填 `24` 个历史点

下一会话先读：
1. `AI_GUIDE.md` 的固定概要区和最新 `READ_ANCHOR` 之后的增量内容
2. `CURRENT_TASK.md`
3. `DECISIONS.md`
4. `scripts/codex_web_token_monitor.py`
5. `web/app.js`
6. `web/styles.css`

残留风险：
- 止损阈值是按当前本地会话分位数校准的，后续使用习惯变化后可能需要再次重标定。
- rollout 回放目前保留最近 `24` 个点，且对“数值不变但时间变化”的点仍可能偏密。
- 浏览器端还未做人工目视回归，尤其建议再确认旧会话折线图和止损文案的最终观感。
