# AI_GUIDE.md

<!-- AI_GUIDE:SUMMARY:BEGIN -->
## 0. 文件说明

- 本文件用于记录 `codex-session-audit` 项目的 AI 审计信息、关键状态、验证结论与后续待办。
- 更新原则：优先增量读取与精简回写，不记录敏感信息，不粘贴整段会话原文。

## 1. 当前项目状态

- 项目目录：`/home/zazaki/Projects/codex-session-audit`
- 当前阶段：已具备会话审计脚本、CLI 实时监控脚本与本地网页实时监控器
- 技术栈：`Python 3`、本地 `sqlite`、原生 `HTML/CSS/JavaScript`
- 构建 / 运行入口：
  - `python3 scripts/codex_session_audit.py --last 5 --format markdown`
  - `python3 scripts/codex_live_token_monitor.py`
  - `python3 scripts/codex_web_token_monitor.py --host 127.0.0.1 --port 8765`

## 2. 当前约定与风险

- 优先基于 `~/.codex/state_5.sqlite` 与 rollout JSONL 提供事实，不猜测缺失字段。
- 网页监控器默认只依赖本地标准库与静态文件，不引入额外第三方依赖。
- 本地网页服务需要能在宿主环境绑定 `127.0.0.1` 端口；沙箱环境下可能被限制。

## 3. 最近一次会话摘要

- 2026-03-31：新增 `codex_live_token_monitor.py`，支持 CLI 实时查看单会话 token 明细与阈值告警。
- 2026-03-31：新增 `codex_web_token_monitor.py` 与 `web/` 页面，支持会话列表选择与实时网页监控。
- 2026-03-31：网页会话列表改为前端分页展示，每页固定 `7` 条，并增加上一页 / 下一页控件。
- 2026-03-31：网页会话列表进一步收敛为每页固定 `5` 条，卡片定高，标题只显示前 `30` 个字符。
- 2026-03-31：网页监控器新增累计 token 折线图，并减少重复轮询 / 重绘以缓解页面卡顿。
- 2026-03-31：网页监控器已接入 `systemd --user` 自启动，当前用户 `Linger=yes`，因此支持真正开机自启。
- 2026-03-31：网页监控器完成第一轮滚动减帧优化，滚动中暂停自动刷新、比率条改为 `transform` 动画，并削弱高成本背景 / 面板效果。
- 2026-03-31：网页监控器的折线图历史已切到服务端维护，页面刷新后会通过 `/api/snapshot` 恢复最近采样点。
- 2026-03-31：网页监控器的折线图历史已进一步落到项目内 sqlite，服务重启后仍可恢复最近采样点。
- 2026-03-31：网页折线图已去掉 `Total` 曲线，只保留 `Input` 与 `Cached` 两条线。
- 2026-03-31：网页右侧指标、图例、比例与告警标题已统一改为中文，减少中英混杂。
- 2026-03-31：网页统计区剩余的 `tokens_used` / `total` 混合文案已继续收敛为中文。
- 2026-03-31：网页监控器已加入按输入 / 输出单价估算成本的展示，并把 `rollout` 术语进一步改为中文。
- 2026-03-31：网页“最近一轮”概念已统一改成“最近一次请求”，并新增“最近一次请求新增输入”卡片。
- 2026-03-31：单会话详情区的主标题已限制为展示前 `20` 个字，避免长标题撑满界面。
- 2026-03-31：修复网页监控器 sqlite 连接未关闭导致的文件描述符泄漏，避免长期运行后出现 `Too many open files` 与数据库打开失败。
- 2026-04-01：费用估算已改为按模型价表分别计算未缓存输入、缓存输入和输出，未知模型不再硬算。
- 2026-04-01：会话列表、实时详情标题和详情 facts 中的标题类文案已统一缩略为前 `10` 个字。
- 2026-04-01：左侧会话列表间距问题已改为容器顶部堆叠修复，不再通过压缩单卡片高度解决。
- 2026-04-01：旧会话首次选中时会从 rollout 的 `token_count` 事件回放最近 `24` 个历史点，折线图可直接显示。
- 2026-04-01：`connect_sqlite()` 已补上 `commit()` / `rollback()` 语义，历史 sqlite 写入可真正落盘。
- 2026-04-01：默认止损阈值已按本地活动会话分位数重校，列表分档与右侧止损文案同步调整。
- 2026-04-01：已明确“最近一次请求输入”包含缓存命中的上下文回放，解释单轮 input 时需同时看 `cached_input`、新增未缓存输入与上下文窗口比例；当前本地 `144` 个含 `token_count` 的会话未见 `last_input >= 300k`。
<!-- AI_GUIDE:SUMMARY:END -->

## 4. 执行记录

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 14:48:25 CST id=session-20260331-144825-web-monitor -->
- 时间：`2026-03-31 14:48:25 CST`
- 目标：为 `codex-session-audit` 增加本地网页监控器，支持会话列表选择与实时 token 刷新。
- 操作：
  - 复用 `codex_live_token_monitor.py` 中的会话查询、rollout 增量读取与告警逻辑。
  - 新增 `scripts/codex_web_token_monitor.py`，提供 `/api/sessions` 与 `/api/snapshot` JSON 接口，并托管静态页面。
  - 新增 `web/index.html`、`web/app.js`、`web/styles.css`，实现会话列表、详情面板、自动刷新与阈值展示。
  - 更新 `SKILL.md`，补充网页监控器启动命令。
- 涉及文件：
  - `AI_GUIDE.md`
  - `SKILL.md`
  - `scripts/codex_web_token_monitor.py`
  - `web/index.html`
  - `web/app.js`
  - `web/styles.css`
- 验证：
  - `python3 -m py_compile scripts/codex_web_token_monitor.py scripts/codex_live_token_monitor.py scripts/codex_session_audit.py`
  - `curl -sS http://127.0.0.1:8765/api/sessions?limit=3`
  - `curl -sS http://127.0.0.1:8765/api/snapshot?session_id=019d427e-9433-76a2-a69e-8b77942ddcdf`
  - `curl -sS http://127.0.0.1:8765/`
  - `node --check web/app.js`
- 结论：
  - 网页监控器已能返回会话列表、指定会话实时 token 快照和静态页面。
  - 在当前宿主环境中，服务已验证可绑定本地端口并通过 `curl` 访问。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 14:48:25 CST id=session-20260331-144825-web-monitor -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 14:54:50 CST id=session-20260331-145450-web-pagination -->
- 时间：`2026-03-31 14:54:50 CST`
- 目标：将网页监控器左侧会话列表改为分页显示，避免一次性渲染全部会话。
- 操作：
  - 更新 `web/index.html`，增加分页控件容器。
  - 更新 `web/styles.css`，为分页信息与上一页 / 下一页按钮补充样式。
  - 更新 `web/app.js`，加入 `sessionPageSize=7`、当前页状态、分页切片与按钮点击逻辑；搜索时自动回到第一页。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/index.html`
  - `web/styles.css`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
- 结论：
  - 会话列表现改为每页 `7` 条，避免加载 `148` 条时整列铺满。
  - 当前实现为前端分页，不改变后端 `/api/sessions` 的返回结构。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 14:54:50 CST id=session-20260331-145450-web-pagination -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 15:01:24 CST id=session-20260331-150124-web-card-tightening -->
- 时间：`2026-03-31 15:01:24 CST`
- 目标：进一步压缩网页会话列表的密度，让每页更短、更规整。
- 操作：
  - 更新 `web/app.js`，将 `sessionPageSize` 从 `7` 调整为 `5`。
  - 为列表标题增加 `truncateText(..., 30)`，超过 `30` 个字符时只显示前缀并追加 `...`。
  - 更新 `web/styles.css`，将会话卡片设为固定高度并限制文本溢出，避免长消息撑高卡片。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
  - `web/styles.css`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/app.js | rg "sessionPageSize|truncateText|slice\\(0, maxLength\\)"`
  - `curl -sS http://127.0.0.1:8765/styles.css | rg "min-height: 142px|height: 142px|session-meta span|overflow: hidden"`
- 结论：
  - 当前左侧列表每页固定 `5` 条，会话标题只展示前 `30` 个字符，卡片高度保持一致。
  - 完整标题仍通过 `title` 属性保留，可在鼠标悬停时查看。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 15:01:24 CST id=session-20260331-150124-web-card-tightening -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 15:10:50 CST id=session-20260331-151050-web-chart-and-perf -->
- 时间：`2026-03-31 15:10:50 CST`
- 目标：为网页监控器增加折线图，并收敛页面卡顿感。
- 操作：
  - 更新 `web/index.html`，新增趋势图区域与图例容器。
  - 更新 `web/styles.css`，为图表框、图例、网格线和折线样式补充布局。
  - 更新 `web/app.js`，加入会话级历史采样缓存与 `SVG` 折线图绘制逻辑，展示 `total / input / cached` 三条累计 token 曲线。
  - 调整前端刷新策略：将会话列表轮询从 `6s` 提高到 `15s`，列表刷新不再默认重复触发详情拉取；当快照签名未变化时跳过整面板重绘；标签页隐藏时暂停轮询，恢复可见后再补拉一次。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/index.html`
  - `web/styles.css`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/ | rg "Token 折线图|chart-legend|token-chart"`
  - `curl -sS http://127.0.0.1:8765/app.js | rg "listPollMs: 15000|snapshotSignature|visibilitychange|rememberSnapshot"`
  - `curl -sS http://127.0.0.1:8765/styles.css | rg "chart-panel|chart-frame|chart-series|chart-grid-line|legend-chip"`
- 结论：
  - 页面现已具备累计 token 趋势折线图，且前端会显著减少无意义的重复请求与重复重绘。
  - 之前的卡顿感主要来自“列表轮询 + 详情轮询 + 列表刷新顺手再拉详情”叠加，以及无变化时仍整块重绘右侧面板。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 15:10:50 CST id=session-20260331-151050-web-chart-and-perf -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 15:25:30 CST id=session-20260331-152530-web-autostart -->
- 时间：`2026-03-31 15:25:30 CST`
- 目标：将 `Codex Session Audit Web Monitor` 配置为开机自启动。
- 操作：
  - 更新 `scripts/codex_web_token_monitor.py`，启用 `allow_reuse_address = True`，减少服务快速重启时的端口占用问题。
  - 新增用户级 systemd 单元 `~/.config/systemd/user/codex-session-audit-web.service`，固定以 `127.0.0.1:8765` 启动本地网页监控器。
  - 执行 `systemctl --user daemon-reload`、`systemctl --user enable --now codex-session-audit-web.service`，并再次 `start` 确认服务常驻。
  - 检查 `loginctl show-user zazaki -p Linger`，确认当前用户 `Linger=yes`。
- 涉及文件：
  - `AI_GUIDE.md`
  - `/home/zazaki/.config/systemd/user/codex-session-audit-web.service`
  - `scripts/codex_web_token_monitor.py`
- 验证：
  - `python3 -m py_compile scripts/codex_web_token_monitor.py`
  - `systemctl --user is-enabled codex-session-audit-web.service`
  - `systemctl --user status --no-pager codex-session-audit-web.service`
  - `journalctl --user -u codex-session-audit-web.service -n 50 --no-pager`
  - `loginctl show-user zazaki -p Linger`
  - `curl -sS http://127.0.0.1:8765/`
- 结论：
  - `codex-session-audit-web.service` 当前已处于 `enabled` 且 `active (running)`。
  - 由于当前用户 `Linger=yes`，该用户级服务符合“开机后无需手动登录也能启动”的条件。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 15:25:30 CST id=session-20260331-152530-web-autostart -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 15:37:38 CST id=session-20260331-153738-web-scroll-perf-pass1 -->
- 时间：`2026-03-31 15:37:38 CST`
- 目标：针对网页监控器滚动时的掉帧感做第一轮前端减帧优化。
- 操作：
  - 更新 `web/app.js`，在窗口或左侧会话列表发生滚动时短暂挂起自动刷新；滚动结束后再恢复快照渲染 / 拉取，避免滚动中途插入详情重绘。
  - 更新 `web/app.js`，将比率条填充从 `width` 改为 `transform: scaleX(...)`，减少布局开销。
  - 更新 `web/styles.css`，移除面板 `backdrop-filter`，收敛阴影强度，并将背景网格从固定层改为随文档滚动的绝对定位层。
  - 更新 `web/styles.css`，为图表与底部大块面板增加 `content-visibility: auto` 与 `contain-intrinsic-size`，减少离屏区域绘制成本。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
  - `web/styles.css`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/app.js | rg "scrollPauseMs|noteScrollActivity|scaleX\\(|requestAnimationFrame|isScrollPaused"`
  - `curl -sS http://127.0.0.1:8765/styles.css | rg "content-visibility|contain-intrinsic-size|transform: scaleX|position: absolute|box-shadow: var\\(--shadow\\)"`
- 结论：
  - 当前页面会在滚动期主动避开详情重绘，高频刷新对滚动的打断明显收敛。
  - 本轮优先处理了渲染与刷新策略，尚未把图表和详情区彻底改为细粒度 DOM 增量更新。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 15:37:38 CST id=session-20260331-153738-web-scroll-perf-pass1 -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 15:49:38 CST id=session-20260331-154938-web-server-history -->
- 时间：`2026-03-31 15:49:38 CST`
- 目标：把折线图历史从前端内存态切到服务端返回，解决浏览器刷新后历史清空的问题。
- 操作：
  - 更新 `scripts/codex_web_token_monitor.py`，为每个 session 在服务端内存中保留最近 `24` 个采样点，并在 `/api/snapshot` 响应中新增 `history` 字段。
  - 为服务端历史点增加去重键；当连续采样仍是同一组 token 状态时只覆盖最后一点，避免无意义膨胀。
  - 更新 `web/app.js`，优先消费后端下发的 `snapshot.history` 来渲染折线图，仅在缺失该字段时回退到本地追加逻辑。
  - 重启 `codex-session-audit-web.service`，让新的后端接口生效。
- 涉及文件：
  - `AI_GUIDE.md`
  - `scripts/codex_web_token_monitor.py`
  - `web/app.js`
- 验证：
  - `python3 -m py_compile scripts/codex_web_token_monitor.py scripts/codex_live_token_monitor.py scripts/codex_session_audit.py`
  - `node --check web/app.js`
  - `systemctl --user restart codex-session-audit-web.service`
  - `systemctl --user status --no-pager codex-session-audit-web.service`
  - `curl -sS http://127.0.0.1:8765/api/sessions?limit=1`
  - `curl -sS 'http://127.0.0.1:8765/api/snapshot?session_id=019d42ca-7140-7ce0-9553-4f3c86fd3067'`
- 结论：
  - 页面刷新后，前端会从服务端重新拿到该 session 的最近采样点，折线图不再因浏览器 reload 而从零开始。
  - 当前历史保存在网页监控器进程内存里；若需要跨服务重启保留，还需再接入持久化存储。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 15:49:38 CST id=session-20260331-154938-web-server-history -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 15:58:50 CST id=session-20260331-155850-web-history-sqlite -->
- 时间：`2026-03-31 15:58:50 CST`
- 目标：将网页折线图历史从进程内存进一步持久化到 sqlite，支持跨服务重启恢复。
- 操作：
  - 更新 `scripts/codex_web_token_monitor.py`，新增 `--history-db` 参数，默认落到项目内 `data/web_monitor_history.sqlite`。
  - 在服务端启动时自动初始化 `snapshot_history` 表与索引，并在每次生成快照时用 `UPSERT` 写入采样点。
  - 按 session 保留最近 `24` 个点，并在写入后清理更老记录，避免历史表无限增长。
  - 保持前端 `web/app.js` 继续消费 `/api/snapshot.history`，因此浏览器刷新与服务重启后的恢复路径一致。
  - 重启 `codex-session-audit-web.service`，确认新配置与 sqlite 持久化路径实际生效。
- 涉及文件：
  - `AI_GUIDE.md`
  - `scripts/codex_web_token_monitor.py`
- 验证：
  - `python3 -m py_compile scripts/codex_web_token_monitor.py scripts/codex_live_token_monitor.py scripts/codex_session_audit.py`
  - `node --check web/app.js`
  - `systemctl --user restart codex-session-audit-web.service`
  - `systemctl --user status --no-pager codex-session-audit-web.service`
  - `curl -sS http://127.0.0.1:8765/api/sessions?limit=1`
  - `curl -sS 'http://127.0.0.1:8765/api/snapshot?session_id=019d42ca-7140-7ce0-9553-4f3c86fd3067'`
  - `sqlite3 data/web_monitor_history.sqlite "SELECT session_id, COUNT(*) AS points, MIN(sampled_at), MAX(sampled_at) FROM snapshot_history GROUP BY session_id;"`
- 结论：
  - 当前折线图历史不再仅依赖进程内存；即使网页监控器服务重启，已采样的历史点仍可从 sqlite 恢复。
  - 历史 sqlite 当前位于项目目录 `data/web_monitor_history.sqlite`，属于本地运行时状态文件，不影响原有 `~/.codex/state_5.sqlite`。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 15:58:50 CST id=session-20260331-155850-web-history-sqlite -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 16:01:58 CST id=session-20260331-160158-web-chart-drop-total -->
- 时间：`2026-03-31 16:01:58 CST`
- 目标：将网页折线图中的 `Total` 曲线移除，降低视觉噪音。
- 操作：
  - 更新 `web/app.js`，调整 `seriesConfig()`，只保留 `Input` 与 `Cached` 两条折线配置。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/app.js | rg 'seriesConfig|input_tokens|cached_input_tokens|total_tokens'`
- 结论：
  - 当前趋势图图例与折线都不再展示 `Total`，页面会更聚焦于输入与缓存占比变化。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 16:01:58 CST id=session-20260331-160158-web-chart-drop-total -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 16:09:28 CST id=session-20260331-160928-web-metrics-cn -->
- 时间：`2026-03-31 16:09:28 CST`
- 目标：将网页监控器右侧统计与相关图例文案统一改为中文。
- 操作：
  - 更新 `web/app.js`，把累计卡片、最近一轮卡片、图例标签、详情 facts、告警标题以及会话卡片的 `heavy/light` 状态改为中文。
  - 更新 `web/index.html`，将右侧分区 eyebrow、比例文案、图表 `aria-label` 和搜索框占位提示中的英文改为中文。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
  - `web/index.html`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/app.js | rg '累计总 Token|累计输入|最近一轮输入|上下文窗口|建议止损|高占用|轻占用|缓存输入'`
  - `curl -sS http://127.0.0.1:8765/ | rg '会话选择|实时详情|累计统计|最近一轮|比例|止损信号|缓存输入 / 总输入|最近一轮输入 / 上下文窗口'`
- 结论：
  - 当前页面的主要用户可见标签已统一为中文，阅读成本会更低。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 16:09:28 CST id=session-20260331-160928-web-metrics-cn -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 16:12:52 CST id=session-20260331-161252-web-metrics-cn-followup -->
- 时间：`2026-03-31 16:12:52 CST`
- 目标：继续清理统计区残留的中英混合文案。
- 操作：
  - 更新 `web/app.js`，将左侧会话卡片里的 `total` 前缀改为 `总量`。
  - 更新 `web/app.js`，将 `数据库 tokens_used` 改为 `数据库总量（兜底）`，并把说明文案改成中文表述。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/app.js | rg '数据库总量（兜底）|已由 rollout 实时明细接管|当前仅有数据库总量|总量 \\$\\{'`
- 结论：
  - 当前统计区主要用户可见标签已经没有明显的中英混合残留，语义也比之前更直接。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 16:12:52 CST id=session-20260331-161252-web-metrics-cn-followup -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 16:09:28 CST id=session-20260331-160928-web-costing -->
- 时间：`2026-03-31 16:09:28 CST`
- 目标：继续清理术语并为网页监控器增加基于单价的成本估算。
- 操作：
  - 更新 `web/app.js`，将 `rollout` 相关说明改为中文表述，如“已由实时明细接管”“实时明细文件”。
  - 新增前端计价常量：输入 `$2.5000 / 1M Token`、输出 `$15.0000 / 1M Token`。
  - 在累计区与最近一轮区分别增加“累计费用估算”“本轮费用估算”卡片，并显示相对上次采样的金额变化。
  - 在详情 facts 中增加输入单价、输出单价与计价口径说明；当前按输入 / 输出估算，缓存输入不单独重复计价。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/app.js | rg '累计费用估算|本轮费用估算|已由实时明细接管|实时明细文件|输入单价|输出单价|计价口径'`
- 结论：
  - 页面现已能直接展示按指定价格估算的累计成本与本轮成本，同时避免继续暴露 `rollout` 术语给普通用户。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 16:09:28 CST id=session-20260331-160928-web-costing -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 16:32:15 CST id=session-20260331-163215-web-last-request-labels -->
- 时间：`2026-03-31 16:32:15 CST`
- 目标：让“最近一轮”指标更精确地表达为“最近一次请求”，并补充未命中缓存的新输入量。
- 操作：
  - 更新 `web/index.html`，将右侧分区标题与比例文案中的“最近一轮”统一改为“最近一次请求”。
  - 更新 `web/app.js`，把“最近一轮总 Token / 输入 / 缓存输入 / 输出 / 推理输出”改名为“最近一次请求...”。
  - 新增 `uncachedInputTokens()` 计算函数，并增加“最近一次请求新增输入”卡片，值按 `input - cached_input` 计算。
  - 将“本轮费用估算”同步改名为“本次请求费用估算”，与新命名保持一致。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/index.html`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/app.js | rg '最近一次请求输入|最近一次请求缓存输入|最近一次请求新增输入|本次请求费用估算'`
  - `curl -sS http://127.0.0.1:8765/ | rg '最近一次请求|最近一次请求输入 / 上下文窗口'`
- 结论：
  - 页面现在能更明确地区分“请求输入总量”和“本次真正新增塞进上下文的输入量”，减少对缓存输入的误解。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 16:32:15 CST id=session-20260331-163215-web-last-request-labels -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 17:33:36 CST id=session-20260331-173336-web-detail-title-truncate -->
- 时间：`2026-03-31 17:33:36 CST`
- 目标：收敛单会话详情区的长标题展示，避免主标题过长影响界面观感。
- 操作：
  - 更新 `web/app.js`，将详情区主标题改为 `truncateText(..., 20)`，默认仅显示前 `20` 个字。
  - 为详情区主标题补充 `title` 属性，鼠标悬停时仍可查看完整标题。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
  - `curl -sS http://127.0.0.1:8765/app.js | rg 'truncateText\\(rawSelectedTitle, 20\\)|selectedTitle.title'`
- 结论：
  - 当前单会话详情区主标题不会再直接展示整段长标题，但完整信息仍可通过悬停查看。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 17:33:36 CST id=session-20260331-173336-web-detail-title-truncate -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-03-31 17:42:58 CST id=session-20260331-174258-web-fd-leak-fix -->
- 时间：`2026-03-31 17:42:58 CST`
- 目标：修复网页监控器长期运行后出现 `sqlite3.OperationalError: unable to open database file` 的问题。
- 操作：
  - 检查 `journalctl --user -u codex-session-audit-web.service`，确认错误并非路径丢失，而是伴随 `OSError: [Errno 24] Too many open files` 一起出现。
  - 验证 `sqlite3.Connection` 在 `with conn as c:` 结束后不会自动关闭连接，定位到项目里的 `connect_sqlite()` 实现仅返回裸连接。
  - 更新 `scripts/codex_session_audit.py`，将 `connect_sqlite()` 改为真正会在 `with connect_sqlite(...)` 退出时执行 `conn.close()` 的上下文管理器。
  - 重启 `codex-session-audit-web.service`，清理旧进程已泄漏的文件描述符并让修复生效。
- 涉及文件：
  - `AI_GUIDE.md`
  - `scripts/codex_session_audit.py`
- 验证：
  - `python3 -m py_compile scripts/codex_session_audit.py scripts/codex_live_token_monitor.py scripts/codex_web_token_monitor.py scripts/generate_daily_session_audit.py`
  - `systemctl --user restart codex-session-audit-web.service`
  - `systemctl --user status --no-pager codex-session-audit-web.service`
  - `curl -sS http://127.0.0.1:8765/api/sessions?limit=1 | head -c 240`
  - `journalctl --user -u codex-session-audit-web.service --since '2026-03-31 17:39:39' --no-pager`
- 结论：
  - 本次根因是 sqlite 连接未被真正关闭，导致文件描述符持续累积，最终连带触发数据库打开失败与静态文件读取失败。
  - 修复后新进程已正常运行，重启后的日志区间内未再出现新的 `Too many open files`、`unable to open database file` 或 traceback。
<!-- AI_GUIDE:ENTRY:END ts=2026-03-31 17:42:58 CST id=session-20260331-174258-web-fd-leak-fix -->

## 5. 修改标记 / 审计轨迹

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 14:48:25 CST id=trace-20260331-144825-web-monitor -->
- 文件：`scripts/codex_web_token_monitor.py`
- 原因：新增本地 web 服务与 JSON API。
- 影响范围：新增网页入口，不影响原有 CLI 审计能力。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 14:48:25 CST id=trace-20260331-144825-web-monitor -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 14:48:25 CST id=trace-20260331-144825-web-assets -->
- 文件：`web/index.html`、`web/app.js`、`web/styles.css`
- 原因：新增会话选择界面、实时展示逻辑与样式。
- 影响范围：仅影响新网页监控器页面。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 14:48:25 CST id=trace-20260331-144825-web-assets -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 14:54:50 CST id=trace-20260331-145450-web-pagination -->
- 文件：`web/index.html`、`web/styles.css`、`web/app.js`
- 原因：将网页会话列表从整页展示调整为分页展示。
- 影响范围：仅影响左侧会话选择区的交互和显示数量。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 14:54:50 CST id=trace-20260331-145450-web-pagination -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 15:01:24 CST id=trace-20260331-150124-web-card-tightening -->
- 文件：`web/app.js`、`web/styles.css`
- 原因：进一步缩短分页容量并固定会话卡片的视觉尺寸。
- 影响范围：仅影响左侧会话列表的分页数量、标题长度和卡片高度。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 15:01:24 CST id=trace-20260331-150124-web-card-tightening -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 15:10:50 CST id=trace-20260331-151050-web-chart-and-perf -->
- 文件：`web/index.html`、`web/styles.css`、`web/app.js`
- 原因：补充折线图可视化并减少前端重复轮询 / 重绘。
- 影响范围：影响右侧详情区展示方式和页面刷新策略。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 15:10:50 CST id=trace-20260331-151050-web-chart-and-perf -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 15:25:30 CST id=trace-20260331-152530-web-autostart -->
- 文件：`scripts/codex_web_token_monitor.py`、`/home/zazaki/.config/systemd/user/codex-session-audit-web.service`
- 原因：将网页监控器切换到 `systemd --user` 托管并支持开机自启。
- 影响范围：影响服务启动方式和本地 `8765` 端口的管理方式。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 15:25:30 CST id=trace-20260331-152530-web-autostart -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 15:37:38 CST id=trace-20260331-153738-web-scroll-perf-pass1 -->
- 文件：`web/app.js`、`web/styles.css`
- 原因：降低网页监控器在滚动期间的重绘和布局成本。
- 影响范围：影响前端刷新节奏、比率条动画方式以及背景 / 面板视觉实现。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 15:37:38 CST id=trace-20260331-153738-web-scroll-perf-pass1 -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 15:49:38 CST id=trace-20260331-154938-web-server-history -->
- 文件：`scripts/codex_web_token_monitor.py`、`web/app.js`
- 原因：让折线图历史通过后端接口返回，支持页面刷新后的恢复。
- 影响范围：影响 `/api/snapshot` 返回结构以及前端图表的数据来源。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 15:49:38 CST id=trace-20260331-154938-web-server-history -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 15:58:50 CST id=trace-20260331-155850-web-history-sqlite -->
- 文件：`scripts/codex_web_token_monitor.py`
- 原因：将网页折线图历史持久化到项目内 sqlite，支持跨服务重启恢复。
- 影响范围：影响网页监控器的运行时状态落盘方式，并新增 `data/web_monitor_history.sqlite`。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 15:58:50 CST id=trace-20260331-155850-web-history-sqlite -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 16:01:58 CST id=trace-20260331-160158-web-chart-drop-total -->
- 文件：`web/app.js`
- 原因：收敛折线图展示，移除 `Total` 曲线。
- 影响范围：影响趋势图图例与折线数量。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 16:01:58 CST id=trace-20260331-160158-web-chart-drop-total -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 16:09:28 CST id=trace-20260331-160928-web-metrics-cn -->
- 文件：`web/app.js`、`web/index.html`
- 原因：将右侧指标和相关用户可见文案统一改为中文。
- 影响范围：影响统计卡片、图例、比例、告警标题和部分搜索 / 分区提示文案。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 16:09:28 CST id=trace-20260331-160928-web-metrics-cn -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 16:12:52 CST id=trace-20260331-161252-web-metrics-cn-followup -->
- 文件：`web/app.js`
- 原因：继续清理统计区残留的中英混合文案。
- 影响范围：影响左侧会话卡片和右侧数据库总量卡片的标签与说明。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 16:12:52 CST id=trace-20260331-161252-web-metrics-cn-followup -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 16:09:28 CST id=trace-20260331-160928-web-costing -->
- 文件：`web/app.js`
- 原因：增加按输入 / 输出单价估算的成本展示，并继续收敛术语为中文。
- 影响范围：影响累计区、最近一轮区与详情 facts 的展示内容。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 16:09:28 CST id=trace-20260331-160928-web-costing -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 16:32:15 CST id=trace-20260331-163215-web-last-request-labels -->
- 文件：`web/index.html`、`web/app.js`
- 原因：将“最近一轮”更准确地改为“最近一次请求”，并补充新增输入量卡片。
- 影响范围：影响最近一次请求分区、比例文案和相关统计卡片。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 16:32:15 CST id=trace-20260331-163215-web-last-request-labels -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 17:33:36 CST id=trace-20260331-173336-web-detail-title-truncate -->
- 文件：`web/app.js`
- 原因：限制详情区主标题长度，避免长标题影响实时详情区域的可读性。
- 影响范围：影响单会话详情区标题展示方式。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 17:33:36 CST id=trace-20260331-173336-web-detail-title-truncate -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-03-31 17:42:58 CST id=trace-20260331-174258-web-fd-leak-fix -->
- 文件：`scripts/codex_session_audit.py`
- 原因：修复 sqlite 连接未关闭导致的文件描述符泄漏。
- 影响范围：影响项目内所有通过 `with connect_sqlite(...)` 打开的 sqlite 连接。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-03-31 17:42:58 CST id=trace-20260331-174258-web-fd-leak-fix -->

## 6. 待办与后续动作

- 若后续需要更强的可视化，可在网页中增加趋势图、筛选标签和手动导出入口。
- 若要长期驻留，可再补 `systemd --user` 服务或桌面快捷启动方式。

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-04-01 09:24:01 CST id=session-20260401-092401-web-cost-cache-pricing -->
- 时间：`2026-04-01 09:24:01 CST`
- 目标：修正网页监控器的费用估算口径，避免缓存输入被按普通输入价格高估。
- 操作：
  - 更新 `web/app.js`，新增按模型匹配的前端价格表，覆盖当前项目已出现的 `gpt-5.4`、`gpt-5.3-codex` 及常见 GPT-5 / Codex 变体。
  - 将费用计算从“`input + output`”改为“未缓存输入 + 缓存输入 + 输出”三段计价；其中 `uncached = input - cached_input`。
  - 当模型暂无内置价格表时，前端不再继续硬算费用，而是显示 `n/a` 与“当前模型价格未知”提示，避免给出误导数字。
  - 在详情 facts 中补充“普通输入单价 / 缓存输入单价 / 输出单价 / 计价口径 / 估算限制”，明确说明当前为标准价估算。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
  - 以当前会话快照 `input=165576`、`cached=149120`、`output=1758` 手工复核：旧公式约 `$0.4403`，修正后按 `gpt-5.4` 标准价约 `$0.1048`。
- 结论：
  - 当前页面的主要误差来自把缓存命中部分按普通输入价计费；修正后估算值会明显下降，并更接近 OpenAI 官方的 `Input / Cached input / Output` 口径。
<!-- AI_GUIDE:ENTRY:END ts=2026-04-01 09:24:01 CST id=session-20260401-092401-web-cost-cache-pricing -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-04-01 09:24:01 CST id=trace-20260401-092401-web-cost-cache-pricing -->
- 文件：`web/app.js`
- 原因：修正费用估算把缓存输入按普通输入高价计算的问题。
- 影响范围：影响网页监控器右侧累计区、最近一次请求区与详情 facts 的费用相关展示。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-04-01 09:24:01 CST id=trace-20260401-092401-web-cost-cache-pricing -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-04-01 09:41:48 CST id=session-20260401-094148-web-title-truncate-10 -->
- 时间：`2026-04-01 09:41:48 CST`
- 目标：将网页监控器中的会话标题与首条用户消息统一缩略为 10 个字。
- 操作：
  - 更新 `web/app.js`，新增统一常量 `SESSION_TEXT_PREVIEW_LENGTH = 10`。
  - 将左侧会话列表标题从 `30` 个字缩短为 `10` 个字。
  - 将右侧实时详情主标题从 `20` 个字缩短为 `10` 个字。
  - 将详情 facts 中的“标题 / 首条用户消息”也改为 `10` 个字缩略显示，完整值仍保留在底层数据中。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/app.js`
- 验证：
  - `node --check web/app.js`
- 结论：
  - 页面中与会话标题相关的主要展示位已统一为 10 字缩略口径，视觉上会更紧凑一致。
<!-- AI_GUIDE:ENTRY:END ts=2026-04-01 09:41:48 CST id=session-20260401-094148-web-title-truncate-10 -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-04-01 09:41:48 CST id=trace-20260401-094148-web-title-truncate-10 -->
- 文件：`web/app.js`
- 原因：统一收窄标题与首条用户消息的展示长度。
- 影响范围：影响左侧会话列表、右侧实时详情标题与详情 facts 中的标题类文案展示。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-04-01 09:41:48 CST id=trace-20260401-094148-web-title-truncate-10 -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-04-01 09:48:23 CST id=session-20260401-094823-web-session-list-compact -->
- 时间：`2026-04-01 09:48:23 CST`
- 目标：让左侧会话列表更紧凑，一屏容纳更多会话卡片。
- 操作：
  - 更新 `web/styles.css`，将会话列表项间距从 `12px` 收紧到 `8px`。
  - 将会话卡片固定高度从 `142px` 收紧到 `112px`，同时减小内边距。
  - 下调列表标题字号、徽标尺寸、元信息字号与行间距，并缩短 token 行上边距。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/styles.css`
- 验证：
  - 人工检查 CSS 改动未引入非法语法。
- 结论：
  - 左侧列表的垂直密度已明显提高，默认页内可见会话数会增加。
<!-- AI_GUIDE:ENTRY:END ts=2026-04-01 09:48:23 CST id=session-20260401-094823-web-session-list-compact -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-04-01 09:48:23 CST id=trace-20260401-094823-web-session-list-compact -->
- 文件：`web/styles.css`
- 原因：压缩会话列表卡片高度与间距，提升列表信息密度。
- 影响范围：影响左侧会话列表卡片的尺寸、标题、元信息与 token 行视觉表现。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-04-01 09:48:23 CST id=trace-20260401-094823-web-session-list-compact -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-04-01 09:52:42 CST id=session-20260401-095242-web-session-list-grid-fix -->
- 时间：`2026-04-01 09:52:42 CST`
- 目标：修正左侧会话列表项之间的异常大间距，避免由列表容器轨道拉伸造成视觉稀疏。
- 操作：
  - 更新 `web/styles.css`，为 `.session-list` 增加 `align-content: start` 与 `grid-auto-rows: max-content`，让列表项从顶部自然堆叠。
  - 回退上一轮对单卡片高度、标题字号、徽标尺寸和元信息字号的压缩，保留原始卡片尺寸。
  - 将列表项间距恢复到 `12px`，把收紧重点放回容器布局而不是卡片本身。
- 涉及文件：
  - `AI_GUIDE.md`
  - `web/styles.css`
- 验证：
  - 人工检查 CSS 改动未引入非法语法。
- 结论：
  - 列表项之间的空隙现在主要由真实 `gap` 决定，不再因为侧栏剩余高度被自动摊到每一行而显得过分松散。
<!-- AI_GUIDE:ENTRY:END ts=2026-04-01 09:52:42 CST id=session-20260401-095242-web-session-list-grid-fix -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-04-01 09:52:42 CST id=trace-20260401-095242-web-session-list-grid-fix -->
- 文件：`web/styles.css`
- 原因：修正会话列表容器的 grid 轨道拉伸行为。
- 影响范围：影响左侧会话列表项的垂直分布方式，但不再压缩单张卡片尺寸。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-04-01 09:52:42 CST id=trace-20260401-095242-web-session-list-grid-fix -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-04-01 10:09:38 CST id=session-20260401-100938-web-rollout-history-backfill -->
- 时间：`2026-04-01 10:09:38 CST`
- 目标：让旧会话在首次选中时也能立即显示 token 折线图，而不是依赖选中后的新采样慢慢积累。
- 操作：
  - 更新 `scripts/codex_web_token_monitor.py`，新增历史加载、批量 upsert 与 rollout 回放逻辑。
  - 当某个 session 当前历史点少于 `2` 个时，后端会扫描该 session 的 rollout 文件，读取其中的 `token_count` 事件，并回填最近 `24` 个历史点到 `snapshot_history`。
  - 更新 `scripts/codex_session_audit.py` 中的 `connect_sqlite()`，补上成功 `commit()` 与异常 `rollback()`；否则历史写入会在连接关闭时直接丢失。
  - 重启 `codex-session-audit-web.service` 让新逻辑生效。
- 涉及文件：
  - `AI_GUIDE.md`
  - `scripts/codex_web_token_monitor.py`
  - `scripts/codex_session_audit.py`
- 验证：
  - `python3 -m py_compile scripts/codex_session_audit.py scripts/codex_live_token_monitor.py scripts/codex_web_token_monitor.py`
  - `systemctl --user restart codex-session-audit-web.service`
  - `curl -sS 'http://127.0.0.1:8765/api/snapshot?session_id=019d469b-aff9-7a51-86e1-1b7a24816abc'`
  - `sqlite3 data/web_monitor_history.sqlite "select count(*) ..."` 验证该 session 已回填为 `24` 个历史点
- 结论：
  - 之前“没有折线图”的根因是历史库没有持久化成功，且后端不会为旧会话主动回放 rollout。修复后，首次选中旧会话就会直接拿到可绘制的历史序列。
<!-- AI_GUIDE:ENTRY:END ts=2026-04-01 10:09:38 CST id=session-20260401-100938-web-rollout-history-backfill -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-04-01 10:09:38 CST id=trace-20260401-100938-web-rollout-history-backfill -->
- 文件：`scripts/codex_web_token_monitor.py`、`scripts/codex_session_audit.py`
- 原因：为旧会话补 rollout 历史回放，并修正 sqlite 写入未提交导致的历史丢失。
- 影响范围：影响网页监控器历史折线图的数据来源与项目内所有通过 `connect_sqlite()` 执行的写入行为。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-04-01 10:09:38 CST id=trace-20260401-100938-web-rollout-history-backfill -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-04-01 10:33:10 CST id=session-20260401-103310-stoploss-threshold-recalibration -->
- 时间：`2026-04-01 10:33:10 CST`
- 目标：按当前用户会话习惯与中等会话长度，重新校准网页监控器的止损阈值与提示文案。
- 操作：
  - 基于本地 `94` 个有 rollout 的活动会话统计分位数：`total_tokens` 的 `p75≈610k`、`input_tokens` 的 `p75≈602k`、`cached_input_tokens` 的 `p75≈534k`、`output_tokens` 的 `p75≈9.4k`、`last_input/context` 的 `p90≈33.6%`。
  - 将默认阈值调整为：`warn_total=600k`、`warn_input=600k`、`warn_cached=550k`、`warn_output=12k`、`warn_last_input_ratio=35%`。
  - 更新 `web/app.js` 中的会话列表长度分档阈值到 `600k`，并把标签从“高占用 / 轻占用”改成“偏长 / 常规”。
  - 调整右侧“止损信号”文案，使其更贴近“常见区间 / 常见中段”而不是过早触发的强警报风格。
- 涉及文件：
  - `AI_GUIDE.md`
  - `scripts/codex_live_token_monitor.py`
  - `scripts/codex_web_token_monitor.py`
  - `web/app.js`
- 验证：
  - `python3 -m py_compile scripts/codex_session_audit.py scripts/codex_live_token_monitor.py scripts/codex_web_token_monitor.py`
  - `systemctl --user restart codex-session-audit-web.service`
  - 刷新网页并检查列表分档与告警文案
- 结论：
  - 默认止损信号现在更接近当前用户的中等会话长度，既不会在常规会话里过早报警，也能对明显偏长和单次大输入请求保持提醒。
<!-- AI_GUIDE:ENTRY:END ts=2026-04-01 10:33:10 CST id=session-20260401-103310-stoploss-threshold-recalibration -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-04-01 10:33:10 CST id=trace-20260401-103310-stoploss-threshold-recalibration -->
- 文件：`scripts/codex_live_token_monitor.py`、`scripts/codex_web_token_monitor.py`、`web/app.js`
- 原因：按本地会话分位数重设默认止损阈值，并收敛前端提示语气。
- 影响范围：影响 CLI/网页监控器默认告警阈值、左侧列表长度分档和右侧止损提示文案。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-04-01 10:33:10 CST id=trace-20260401-103310-stoploss-threshold-recalibration -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-04-01 10:44:01 CST id=session-20260401-104401-context-handoff-closeout -->
- 时间：`2026-04-01 10:44:01 CST`
- 目标：使用 `context-handoff` 收束当前会话，把当前任务状态、可复用决策与 closeout 交接落到仓库文件。
- 操作：
  - 新增 `CURRENT_TASK.md`，将本轮网页监控器修复的目标、范围、验收标准、当前状态与下一步收敛为单一权威状态文件。
  - 新增 `DECISIONS.md`，记录 token 口径、旧会话折线图回放、sqlite 写入语义与默认止损阈值标定等可复用决策。
  - 新增 `handoff/2026-04-01-104401-session-closeout.md`，生成精简 closeout handoff，供下一会话最小上下文注入。
  - 更新 `AI_GUIDE.md` 概要区与最新锚点，反映 2026-04-01 的关键变更与本次上下文收束结果。
- 涉及文件：
  - `AI_GUIDE.md`
  - `CURRENT_TASK.md`
  - `DECISIONS.md`
  - `handoff/2026-04-01-104401-session-closeout.md`
- 验证：
  - 回读 `CURRENT_TASK.md`、`DECISIONS.md`、`handoff/2026-04-01-104401-session-closeout.md` 与 `AI_GUIDE.md`，确认状态、决策与交接内容一致且无重复冲突。
- 结论：
  - 仓库现已具备项目级审计、当前任务状态、可复用决策与会话 closeout 的最小外部化上下文结构，后续无需依赖长聊天历史续接。
<!-- AI_GUIDE:ENTRY:END ts=2026-04-01 10:44:01 CST id=session-20260401-104401-context-handoff-closeout -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-04-01 10:44:01 CST id=trace-20260401-104401-context-handoff-closeout -->
- 文件：`CURRENT_TASK.md`、`DECISIONS.md`、`handoff/2026-04-01-104401-session-closeout.md`、`AI_GUIDE.md`
- 原因：为后续会话提供最小且权威的外部化上下文，减少对长聊天历史的依赖。
- 影响范围：影响后续新会话的上下文注入方式与状态读取顺序。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-04-01 10:44:01 CST id=trace-20260401-104401-context-handoff-closeout -->

<!-- AI_GUIDE:ENTRY:BEGIN ts=2026-04-01 11:35:18 CST id=session-20260401-113518-last-input-interpretation -->
- 时间：`2026-04-01 11:35:18 CST`
- 目标：刷新当前任务状态，并判断“单轮对话输入高达 30w”在当前 token 口径下是否合理。
- 操作：
  - 读取 `/home/zazaki/.codex/AGENTS.md`、`CURRENT_TASK.md`、`AI_GUIDE.md` 概要区与最新 `READ_ANCHOR` 后增量，以及相关 `DECISIONS.md` 条目。
  - 核对 `scripts/codex_live_token_monitor.py` 与 `web/app.js` 对 `last_input_tokens`、`cached_input_tokens`、`最近一次请求新增输入` 和 `warn_last_input_ratio=35%` 的定义。
  - 用 `codex_live_token_monitor.py --once --json` 查看当前会话快照；再读取最近会话审计与本地 `state_5.sqlite` 对应 rollout，检查 `last_input` 分布。
  - 更新 `CURRENT_TASK.md`、`DECISIONS.md` 与 `AI_GUIDE.md`，把本次结论收敛为可复用上下文。
- 涉及文件：
  - `AI_GUIDE.md`
  - `CURRENT_TASK.md`
  - `DECISIONS.md`
  - `scripts/codex_live_token_monitor.py`
  - `scripts/codex_session_audit.py`
  - `web/app.js`
- 验证：
  - `python3 scripts/codex_live_token_monitor.py --once --json`
  - `python3 scripts/codex_session_audit.py --last 3 --format json`
  - 基于 `~/.codex/state_5.sqlite` 与对应 rollout `token_count` 事件统计本地 `144` 个会话的 `last_input` 分布
  - 回读 `CURRENT_TASK.md`、`DECISIONS.md` 与 `AI_GUIDE.md`
- 结论：
  - 当前会话并不存在“单轮 30w 输入”，最新快照为累计输入 `237,488`、最近一次请求输入 `74,143`，其中缓存输入 `73,088`，新增未缓存输入约 `1,055`。
  - 在当前本地样本中，`30w / 轮` 不是常态；即使出现，也要先区分它有多少是缓存命中的历史上下文回放，再结合上下文窗口比例判断是否异常。
<!-- AI_GUIDE:ENTRY:END ts=2026-04-01 11:35:18 CST id=session-20260401-113518-last-input-interpretation -->

<!-- AI_GUIDE:TRACE:BEGIN ts=2026-04-01 11:35:18 CST id=trace-20260401-113518-last-input-interpretation -->
- 文件：`CURRENT_TASK.md`、`DECISIONS.md`、`AI_GUIDE.md`
- 原因：澄清单轮 input 指标的解释口径，避免把累计值或缓存回放误判为本轮新增输入。
- 影响范围：影响后续对网页监控器和 CLI 监控器中“最近一次请求输入”指标的解读方式。
- 状态：已完成
<!-- AI_GUIDE:TRACE:END ts=2026-04-01 11:35:18 CST id=trace-20260401-113518-last-input-interpretation -->

<!-- AI_GUIDE:READ_ANCHOR ts=2026-04-01 11:35:18 CST id=session-20260401-113518-last-input-interpretation -->
