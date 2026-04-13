const state = {
  sessions: [],
  selectedSessionId: null,
  snapshot: null,
  snapshotSignature: null,
  previousSnapshot: null,
  historyBySession: new Map(),
  chartHistoryLimit: 24,
  listPollMs: 15000,
  detailPollMs: 2000,
  sessionLimit: 250,
  sessionPageSize: 5,
  sessionPage: 1,
  listRequestInFlight: false,
  snapshotRequestInFlight: false,
  listTimer: null,
  detailTimer: null,
  scrollPauseMs: 240,
  scrollPauseUntil: 0,
  scrollPauseTimer: null,
  pendingSnapshotRender: null,
};

const MODEL_PRICING = {
  "gpt-5.4": {
    input: 2.5,
    cachedInput: 0.25,
    output: 15,
    longContextThreshold: 272_000,
  },
  "gpt-5.4-mini": {
    input: 0.75,
    cachedInput: 0.075,
    output: 4.5,
  },
  "gpt-5.4-nano": {
    input: 0.2,
    cachedInput: 0.02,
    output: 1.25,
  },
  "gpt-5.3-codex": {
    input: 1.75,
    cachedInput: 0.175,
    output: 14,
  },
  "gpt-5.2-codex": {
    input: 1.75,
    cachedInput: 0.175,
    output: 14,
  },
  "gpt-5.1-codex-max": {
    input: 1.25,
    cachedInput: 0.125,
    output: 10,
  },
  "gpt-5.1-codex": {
    input: 1.25,
    cachedInput: 0.125,
    output: 10,
  },
  "gpt-5-codex": {
    input: 1.25,
    cachedInput: 0.125,
    output: 10,
  },
  "gpt-5": {
    input: 1.25,
    cachedInput: 0.125,
    output: 10,
  },
  "gpt-5-mini": {
    input: 0.25,
    cachedInput: 0.025,
    output: 2,
  },
  "gpt-5-nano": {
    input: 0.05,
    cachedInput: 0.005,
    output: 0.4,
  },
  "gpt-5-pro": {
    input: 15,
    cachedInput: null,
    output: 120,
  },
};
const SESSION_TEXT_PREVIEW_LENGTH = 10;
const SESSION_HIGH_USAGE_THRESHOLD = 600000;

const elements = {
  sessionSearch: document.querySelector("#session-search"),
  refreshButton: document.querySelector("#refresh-button"),
  autoRefresh: document.querySelector("#auto-refresh"),
  detailInterval: document.querySelector("#detail-interval"),
  listMeta: document.querySelector("#list-meta"),
  sessionList: document.querySelector("#session-list"),
  sessionPagination: document.querySelector("#session-pagination"),
  chartLegend: document.querySelector("#chart-legend"),
  tokenChart: document.querySelector("#token-chart"),
  chartEmpty: document.querySelector("#chart-empty"),
  selectedTitle: document.querySelector("#selected-title"),
  selectedSubtitle: document.querySelector("#selected-subtitle"),
  statusPill: document.querySelector("#status-pill"),
  sampledAt: document.querySelector("#sampled-at"),
  tokenEventAt: document.querySelector("#token-event-at"),
  totalsGrid: document.querySelector("#totals-grid"),
  lastGrid: document.querySelector("#last-grid"),
  cacheRatioLabel: document.querySelector("#cache-ratio-label"),
  cacheRatioBar: document.querySelector("#cache-ratio-bar"),
  windowRatioLabel: document.querySelector("#window-ratio-label"),
  windowRatioBar: document.querySelector("#window-ratio-bar"),
  detailFacts: document.querySelector("#detail-facts"),
  alertsList: document.querySelector("#alerts-list"),
};

function formatNumber(value) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "n/a";
  }
  return new Intl.NumberFormat("en-US").format(value);
}

function formatDate(value) {
  if (!value) {
    return "n/a";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString();
}

function formatPercent(value) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "n/a";
  }
  return `${(value * 100).toFixed(1)}%`;
}

function formatUsd(value) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "n/a";
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
  }).format(value);
}

function clampRatio(value) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return 0;
  }
  return Math.max(0, Math.min(value, 1));
}

function tokenDelta(current, previous) {
  if (current === null || current === undefined || previous === null || previous === undefined) {
    return null;
  }
  return current - previous;
}

function deltaLabel(current, previous) {
  const delta = tokenDelta(current, previous);
  if (delta === null) {
    return "首次采样";
  }
  if (delta === 0) {
    return "与上次相同";
  }
  const sign = delta > 0 ? "+" : "";
  return `Δ ${sign}${formatNumber(delta)}`;
}

function deltaUsdLabel(current, previous) {
  const delta = tokenDelta(current, previous);
  if (delta === null) {
    return "首次采样";
  }
  if (delta === 0) {
    return "与上次相同";
  }
  const sign = delta > 0 ? "+" : "-";
  return `Δ ${sign}${formatUsd(Math.abs(delta))}`;
}

function normalizeModelName(modelName) {
  if (!modelName) {
    return "";
  }
  return String(modelName).trim().toLowerCase().replace(/\s+/g, "-");
}

function modelPricing(modelName) {
  return MODEL_PRICING[normalizeModelName(modelName)] || null;
}

function inputBreakdown(inputTokens, cachedInputTokens) {
  if (inputTokens === null || inputTokens === undefined || Number.isNaN(inputTokens)) {
    return null;
  }

  const safeInput = Number.isFinite(inputTokens) ? inputTokens : 0;
  const safeCached = Number.isFinite(cachedInputTokens) ? cachedInputTokens : 0;
  const cached = Math.max(Math.min(safeCached, safeInput), 0);

  return {
    uncached: Math.max(safeInput - cached, 0),
    cached,
  };
}

function tokenCostUsd(modelName, inputTokens, cachedInputTokens, outputTokens) {
  const pricing = modelPricing(modelName);
  if (!pricing) {
    return null;
  }

  if (
    (inputTokens === null || inputTokens === undefined || Number.isNaN(inputTokens)) &&
    (outputTokens === null || outputTokens === undefined || Number.isNaN(outputTokens))
  ) {
    return null;
  }

  const breakdown = inputBreakdown(inputTokens, cachedInputTokens);
  const uncachedInput = breakdown ? breakdown.uncached : 0;
  const cachedInput = breakdown ? breakdown.cached : 0;
  const safeOutput = Number.isFinite(outputTokens) ? outputTokens : 0;
  const cachedInputRate = pricing.cachedInput === null ? pricing.input : pricing.cachedInput;

  return (
    (uncachedInput / 1_000_000) * pricing.input +
    (cachedInput / 1_000_000) * cachedInputRate +
    (safeOutput / 1_000_000) * pricing.output
  );
}

function truncateText(value, maxLength = 30) {
  if (!value) {
    return "";
  }
  if (value.length <= maxLength) {
    return value;
  }
  return `${value.slice(0, maxLength)}...`;
}

function seriesConfig() {
  return [
    { key: "input_tokens", label: "输入", color: "#4dc1bf" },
    { key: "cached_input_tokens", label: "缓存输入", color: "#82d39c" },
  ];
}

async function fetchJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const payload = await response.json();
      detail = payload.error || detail;
    } catch (_) {
      // ignore JSON parse failure
    }
    throw new Error(detail);
  }
  return response.json();
}

function filterSessions(sessions, query) {
  const trimmed = query.trim().toLowerCase();
  if (!trimmed) {
    return sessions;
  }
  return sessions.filter((session) => {
    const haystack = [
      session.title,
      session.cwd,
      session.session_id,
      session.first_user_message,
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(trimmed);
  });
}

function clampPage(page, totalPages) {
  if (!totalPages) {
    return 1;
  }
  return Math.min(Math.max(page, 1), totalPages);
}

function pageSlice(items, page, pageSize) {
  const start = (page - 1) * pageSize;
  return items.slice(start, start + pageSize);
}

function isScrollPaused() {
  return Date.now() < state.scrollPauseUntil;
}

function applySnapshotRender(renderState) {
  if (
    !renderState.forceRender &&
    renderState.isSameSession &&
    renderState.previousSignature === renderState.nextSignature
  ) {
    elements.sampledAt.textContent = formatDate(renderState.payload.sampled_at);
    return;
  }
  renderSnapshot(renderState.payload);
}

function scheduleSnapshotRender(renderState) {
  if (isScrollPaused()) {
    state.pendingSnapshotRender = renderState;
    return;
  }

  window.requestAnimationFrame(() => {
    applySnapshotRender(renderState);
  });
}

function noteScrollActivity() {
  state.scrollPauseUntil = Date.now() + state.scrollPauseMs;

  if (state.scrollPauseTimer) {
    window.clearTimeout(state.scrollPauseTimer);
  }

  state.scrollPauseTimer = window.setTimeout(() => {
    state.scrollPauseTimer = null;

    if (document.hidden) {
      return;
    }

    if (state.pendingSnapshotRender) {
      const pendingRender = state.pendingSnapshotRender;
      state.pendingSnapshotRender = null;
      scheduleSnapshotRender(pendingRender);
      return;
    }

    if (elements.autoRefresh.checked && state.selectedSessionId) {
      void fetchSnapshot();
    }
  }, state.scrollPauseMs + 16);
}

function snapshotSignature(snapshot) {
  return [
    snapshot.session.session_id,
    snapshot.token_event_ts || "none",
    snapshot.totals.total_tokens ?? "na",
    snapshot.last.total_tokens ?? "na",
    snapshot.session.updated_at || "na",
  ].join("|");
}

function snapshotPoint(snapshot) {
  return {
    key: [
      snapshot.token_event_ts || "none",
      snapshot.totals.total_tokens ?? "na",
      snapshot.totals.input_tokens ?? "na",
      snapshot.totals.cached_input_tokens ?? "na",
      snapshot.last.total_tokens ?? "na",
    ].join("|"),
    sampledAt: snapshot.sampled_at,
    tokenEventTs: snapshot.token_event_ts,
    totals: {
      total_tokens: snapshot.totals.total_tokens,
      input_tokens: snapshot.totals.input_tokens,
      cached_input_tokens: snapshot.totals.cached_input_tokens,
    },
  };
}

function normalizeHistoryPoint(point) {
  if (!point || typeof point !== "object" || !point.totals || typeof point.totals !== "object") {
    return null;
  }

  return {
    key:
      typeof point.key === "string"
        ? point.key
        : [
            point.token_event_ts || "none",
            point.totals.total_tokens ?? "na",
            point.totals.input_tokens ?? "na",
            point.totals.cached_input_tokens ?? "na",
          ].join("|"),
    sampledAt: point.sampled_at || point.sampledAt || null,
    tokenEventTs: point.token_event_ts || point.tokenEventTs || null,
    totals: {
      total_tokens: point.totals.total_tokens ?? null,
      input_tokens: point.totals.input_tokens ?? null,
      cached_input_tokens: point.totals.cached_input_tokens ?? null,
    },
  };
}

function rememberSnapshot(snapshot) {
  const sessionId = snapshot.session.session_id;
  if (Array.isArray(snapshot.history) && snapshot.history.length) {
    const history = snapshot.history
      .map((point) => normalizeHistoryPoint(point))
      .filter((point) => point !== null)
      .slice(-state.chartHistoryLimit);
    state.historyBySession.set(sessionId, history);
    return history;
  }

  const point = snapshotPoint(snapshot);

  const history = [...(state.historyBySession.get(sessionId) || [])];
  if (!history.length) {
    history.push(point);
  } else if (history[history.length - 1].key === point.key) {
    history[history.length - 1] = point;
  } else {
    history.push(point);
  }

  state.historyBySession.set(sessionId, history.slice(-state.chartHistoryLimit));
  return state.historyBySession.get(sessionId) || [];
}

function compactTimestamp(value) {
  if (!value) {
    return "n/a";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function chartPoint(history, index, plotWidth, plotLeft) {
  if (history.length <= 1) {
    return plotLeft + plotWidth / 2;
  }
  return plotLeft + (index / (history.length - 1)) * plotWidth;
}

function chartY(value, minValue, maxValue, plotTop, plotHeight) {
  if (maxValue === minValue) {
    return plotTop + plotHeight / 2;
  }
  return plotTop + plotHeight - ((value - minValue) / (maxValue - minValue)) * plotHeight;
}

function polylinePoints(history, key, plotLeft, plotTop, plotWidth, plotHeight, minValue, maxValue) {
  return history
    .map((point, index) => {
      const x = chartPoint(history, index, plotWidth, plotLeft);
      const y = chartY(point.totals[key], minValue, maxValue, plotTop, plotHeight);
      return `${x},${y}`;
    })
    .join(" ");
}

function renderChart(snapshot) {
  const history = state.historyBySession.get(snapshot.session.session_id) || rememberSnapshot(snapshot);
  if (!history.length) {
    elements.chartEmpty.textContent = "等待采样数据...";
    elements.chartEmpty.style.display = "flex";
    elements.chartLegend.innerHTML = "";
    elements.tokenChart.innerHTML = "";
    return;
  }

  const config = seriesConfig().filter((series) =>
    history.some((point) => point.totals[series.key] !== null && point.totals[series.key] !== undefined),
  );
  if (!config.length) {
    elements.chartEmpty.textContent = "当前没有可绘制的 token 数据。";
    elements.chartEmpty.style.display = "flex";
    elements.chartLegend.innerHTML = "";
    elements.tokenChart.innerHTML = "";
    return;
  }

  const flatValues = history.flatMap((point) =>
    config
      .map((series) => point.totals[series.key])
      .filter((value) => value !== null && value !== undefined),
  );
  if (!flatValues.length) {
    elements.chartEmpty.textContent = "当前没有可绘制的 token 数据。";
    elements.chartEmpty.style.display = "flex";
    elements.chartLegend.innerHTML = "";
    elements.tokenChart.innerHTML = "";
    return;
  }

  const rawMin = Math.min(...flatValues);
  const rawMax = Math.max(...flatValues);
  const padding = Math.max((rawMax - rawMin) * 0.12, 1);
  const minValue = Math.max(rawMin - padding, 0);
  const maxValue = rawMax + padding;
  const width = 960;
  const height = 280;
  const margin = { top: 18, right: 18, bottom: 42, left: 68 };
  const plotLeft = margin.left;
  const plotTop = margin.top;
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;

  const gridCount = 4;
  const gridLines = Array.from({ length: gridCount + 1 }, (_, index) => {
    const ratio = index / gridCount;
    const y = plotTop + plotHeight * ratio;
    const value = maxValue - (maxValue - minValue) * ratio;
    return `
      <line class="chart-grid-line" x1="${plotLeft}" y1="${y}" x2="${plotLeft + plotWidth}" y2="${y}"></line>
      <text class="chart-axis-label" x="${plotLeft - 12}" y="${y + 4}" text-anchor="end">${formatNumber(Math.round(value))}</text>
    `;
  }).join("");

  const xLabels = [0, Math.floor((history.length - 1) / 2), history.length - 1]
    .filter((value, index, array) => array.indexOf(value) === index)
    .map((index) => {
      const x = chartPoint(history, index, plotWidth, plotLeft);
      const label = compactTimestamp(history[index].tokenEventTs || history[index].sampledAt);
      return `<text class="chart-axis-label" x="${x}" y="${height - 10}" text-anchor="middle">${label}</text>`;
    })
    .join("");

  const seriesLines = config
    .map((series) => {
      const points = polylinePoints(history, series.key, plotLeft, plotTop, plotWidth, plotHeight, minValue, maxValue);
      const lastPoint = history[history.length - 1];
      const lastX = chartPoint(history, history.length - 1, plotWidth, plotLeft);
      const lastY = chartY(lastPoint.totals[series.key], minValue, maxValue, plotTop, plotHeight);
      return `
        <polyline class="chart-series" stroke="${series.color}" points="${points}"></polyline>
        <circle class="chart-point" cx="${lastX}" cy="${lastY}" r="4.5" fill="${series.color}"></circle>
      `;
    })
    .join("");

  elements.tokenChart.innerHTML = `${gridLines}${seriesLines}${xLabels}`;
  elements.chartEmpty.style.display = "none";
  elements.chartLegend.innerHTML = config
    .map((series) => {
      const lastValue = history[history.length - 1].totals[series.key];
      return `
        <span class="legend-chip">
          <span class="legend-swatch" style="background:${series.color}"></span>
          <span>${escapeHtml(series.label)} ${escapeHtml(formatNumber(lastValue))}</span>
        </span>
      `;
    })
    .join("");
}

function renderSessionPagination(totalItems, totalPages) {
  if (!totalItems) {
    elements.sessionPagination.innerHTML = "";
    return;
  }

  const page = clampPage(state.sessionPage, totalPages);
  const start = (page - 1) * state.sessionPageSize + 1;
  const end = Math.min(start + state.sessionPageSize - 1, totalItems);

  elements.sessionPagination.innerHTML = `
    <span class="page-label">第 ${page} / ${totalPages} 页 · 当前 ${start}-${end}</span>
    <div class="page-actions">
      <button class="page-button" type="button" data-page-action="prev" ${page <= 1 ? "disabled" : ""}>上一页</button>
      <button class="page-button" type="button" data-page-action="next" ${page >= totalPages ? "disabled" : ""}>下一页</button>
    </div>
  `;

  elements.sessionPagination.querySelectorAll(".page-button").forEach((button) => {
    button.addEventListener("click", () => {
      const action = button.dataset.pageAction;
      if (action === "prev") {
        state.sessionPage = clampPage(state.sessionPage - 1, totalPages);
      } else if (action === "next") {
        state.sessionPage = clampPage(state.sessionPage + 1, totalPages);
      }
      renderSessionList();
    });
  });
}

function renderSessionList() {
  const filtered = filterSessions(state.sessions, elements.sessionSearch.value);
  const totalPages = Math.max(Math.ceil(filtered.length / state.sessionPageSize), 1);
  state.sessionPage = clampPage(state.sessionPage, totalPages);

  elements.listMeta.textContent =
    `共加载 ${state.sessions.length} 个会话，筛选后 ${filtered.length} 个，` +
    `每页 ${state.sessionPageSize} 个。`;

  if (!filtered.length) {
    elements.sessionList.innerHTML = '<div class="empty-state">没有匹配的会话。</div>';
    elements.sessionPagination.innerHTML = "";
    return;
  }

  const visibleSessions = pageSlice(filtered, state.sessionPage, state.sessionPageSize);
  const html = visibleSessions
    .map((session) => {
      const selected = session.session_id === state.selectedSessionId;
      const rawTitle = session.title || session.first_user_message || "(无标题会话)";
      const title = truncateText(rawTitle, SESSION_TEXT_PREVIEW_LENGTH);
      const badgeClass = session.tokens_used >= SESSION_HIGH_USAGE_THRESHOLD ? "warn" : "ok";
      const badgeText = session.tokens_used >= SESSION_HIGH_USAGE_THRESHOLD ? "偏长" : "常规";

      return `
        <article class="session-card ${selected ? "active" : ""}" data-session-id="${session.session_id}">
          <div class="session-card-header">
            <h3 class="session-card-title" title="${escapeHtml(rawTitle)}">${escapeHtml(title)}</h3>
            <span class="badge ${badgeClass}">${badgeText}</span>
          </div>
          <div class="session-meta">
            <span>${escapeHtml(session.model_provider || "codex")}/${escapeHtml(session.model || "unknown")}</span>
            <span>${escapeHtml(session.cwd || "(no cwd)")}</span>
            <span>更新于 ${escapeHtml(formatDate(session.updated_at))}</span>
          </div>
          <div class="session-token">总量 ${formatNumber(session.tokens_used)}</div>
        </article>
      `;
    })
    .join("");

  elements.sessionList.innerHTML = html;
  elements.sessionList.querySelectorAll(".session-card").forEach((card) => {
    card.addEventListener("click", () => {
      const nextId = card.dataset.sessionId;
      if (!nextId || nextId === state.selectedSessionId) {
        return;
      }
      state.selectedSessionId = nextId;
      state.previousSnapshot = null;
      renderSessionList();
      void fetchSnapshot();
    });
  });

  renderSessionPagination(filtered.length, totalPages);
}

function metricCard(label, value, delta, tone = "") {
  return `
    <article class="metric-card ${tone}">
      <span class="metric-label">${escapeHtml(label)}</span>
      <strong class="metric-value">${escapeHtml(value)}</strong>
      <span class="metric-sub">${escapeHtml(delta)}</span>
    </article>
  `;
}

function renderMetrics(snapshot) {
  const previous = state.previousSnapshot;
  const prevTotals = previous && previous.session.session_id === snapshot.session.session_id ? previous.totals : {};
  const prevLast = previous && previous.session.session_id === snapshot.session.session_id ? previous.last : {};
  const pricing = modelPricing(snapshot.session.model);
  const totalEstimatedCost = tokenCostUsd(
    snapshot.session.model,
    snapshot.totals.input_tokens,
    snapshot.totals.cached_input_tokens,
    snapshot.totals.output_tokens,
  );
  const previousTotalEstimatedCost = tokenCostUsd(
    snapshot.session.model,
    prevTotals.input_tokens,
    prevTotals.cached_input_tokens,
    prevTotals.output_tokens,
  );
  const lastEstimatedCost = tokenCostUsd(
    snapshot.session.model,
    snapshot.last.input_tokens,
    snapshot.last.cached_input_tokens,
    snapshot.last.output_tokens,
  );
  const previousLastEstimatedCost = tokenCostUsd(
    snapshot.session.model,
    prevLast.input_tokens,
    prevLast.cached_input_tokens,
    prevLast.output_tokens,
  );
  const lastBreakdown = inputBreakdown(snapshot.last.input_tokens, snapshot.last.cached_input_tokens);
  const previousLastBreakdown = inputBreakdown(prevLast.input_tokens, prevLast.cached_input_tokens);
  const lastUncachedInput = lastBreakdown ? lastBreakdown.uncached : null;
  const previousLastUncachedInput = previousLastBreakdown ? previousLastBreakdown.uncached : null;
  const totalCostDelta = pricing
    ? deltaUsdLabel(totalEstimatedCost, previousTotalEstimatedCost)
    : "当前模型价格未知";
  const lastCostDelta = pricing
    ? deltaUsdLabel(lastEstimatedCost, previousLastEstimatedCost)
    : "当前模型价格未知";

  const totalsCards = [
    metricCard("累计总 Token", formatNumber(snapshot.totals.total_tokens), deltaLabel(snapshot.totals.total_tokens, prevTotals.total_tokens), "total"),
    metricCard("累计输入", formatNumber(snapshot.totals.input_tokens), deltaLabel(snapshot.totals.input_tokens, prevTotals.input_tokens)),
    metricCard("累计缓存输入", formatNumber(snapshot.totals.cached_input_tokens), deltaLabel(snapshot.totals.cached_input_tokens, prevTotals.cached_input_tokens)),
    metricCard("累计输出", formatNumber(snapshot.totals.output_tokens), deltaLabel(snapshot.totals.output_tokens, prevTotals.output_tokens), "cool"),
    metricCard("推理输出", formatNumber(snapshot.totals.reasoning_output_tokens), "模型推理输出", "cool"),
    metricCard("累计费用估算", formatUsd(totalEstimatedCost), totalCostDelta, "total"),
    metricCard("数据库总量（兜底）", formatNumber(snapshot.source.db_fallback_total), snapshot.source.live_rollout ? "已由实时明细接管" : "当前仅有数据库总量"),
  ];

  const lastCards = [
    metricCard("最近一次请求总 Token", formatNumber(snapshot.last.total_tokens), deltaLabel(snapshot.last.total_tokens, prevLast.total_tokens)),
    metricCard("最近一次请求输入", formatNumber(snapshot.last.input_tokens), deltaLabel(snapshot.last.input_tokens, prevLast.input_tokens)),
    metricCard("最近一次请求缓存输入", formatNumber(snapshot.last.cached_input_tokens), deltaLabel(snapshot.last.cached_input_tokens, prevLast.cached_input_tokens)),
    metricCard("最近一次请求新增输入", formatNumber(lastUncachedInput), deltaLabel(lastUncachedInput, previousLastUncachedInput)),
    metricCard("最近一次请求输出", formatNumber(snapshot.last.output_tokens), deltaLabel(snapshot.last.output_tokens, prevLast.output_tokens), "cool"),
    metricCard("最近一次请求推理输出", formatNumber(snapshot.last.reasoning_output_tokens), deltaLabel(snapshot.last.reasoning_output_tokens, prevLast.reasoning_output_tokens), "cool"),
    metricCard("本次请求费用估算", formatUsd(lastEstimatedCost), lastCostDelta, "cool"),
    metricCard("上下文窗口", formatNumber(snapshot.model_context_window), "当前模型上下文窗口"),
  ];

  elements.totalsGrid.innerHTML = totalsCards.join("");
  elements.lastGrid.innerHTML = lastCards.join("");
}

function renderRatios(snapshot) {
  const cacheRatio = snapshot.derived.cache_ratio;
  const windowRatio = snapshot.derived.last_input_window_ratio;
  const pricing = modelPricing(snapshot.session.model);
  const pricingFacts = pricing
    ? [
        ["普通输入单价", `${formatUsd(pricing.input)} / 1M Token`],
        [
          "缓存输入单价",
          pricing.cachedInput === null ? "该模型无单独缓存价" : `${formatUsd(pricing.cachedInput)} / 1M Token`,
        ],
        ["输出单价", `${formatUsd(pricing.output)} / 1M Token`],
        [
          "计价口径",
          "未缓存输入按 Input、缓存命中按 Cached input、推理输出已包含在 Output 中",
        ],
      ]
    : [
        ["计价状态", "当前模型暂无内置价格表，费用估算已停用"],
      ];

  if (pricing && pricing.longContextThreshold) {
    pricingFacts.push([
      "估算限制",
      `当前按标准价估算；单次请求输入超过 ${formatNumber(pricing.longContextThreshold)} 时，实际费用可能更高`,
    ]);
  }

  elements.cacheRatioLabel.textContent = formatPercent(cacheRatio);
  elements.windowRatioLabel.textContent = formatPercent(windowRatio);
  elements.cacheRatioBar.style.transform = `scaleX(${clampRatio(cacheRatio)})`;
  elements.windowRatioBar.style.transform = `scaleX(${clampRatio(windowRatio)})`;

  const facts = [
    ["会话 ID", snapshot.session.session_id],
    ["会话创建", formatDate(snapshot.session.created_at)],
    ["会话更新", formatDate(snapshot.session.updated_at)],
    ["实时明细文件", snapshot.session.rollout_exists ? "存在" : "缺失"],
    ["标题", truncateText(snapshot.session.title || "(无标题)", SESSION_TEXT_PREVIEW_LENGTH)],
    ["首条用户消息", truncateText(snapshot.session.first_user_message || "(空)", SESSION_TEXT_PREVIEW_LENGTH)],
    ["模型", `${snapshot.session.model_provider}/${snapshot.session.model}`],
    ["CLI 版本", snapshot.session.cli_version],
    ...pricingFacts,
  ];

  elements.detailFacts.innerHTML = facts
    .map(
      ([label, value]) => `
        <div class="fact-card">
          <span class="fact-label">${escapeHtml(label)}</span>
          <strong>${escapeHtml(String(value))}</strong>
        </div>
      `,
    )
    .join("");
}

function renderAlerts(snapshot) {
  if (!snapshot.alerts.length) {
    elements.alertsList.innerHTML = `
      <article class="alert-card ok">
        <span class="alert-title">状态</span>
        <div class="alert-copy">
          当前仍在你最近会话的常见区间内。若下一步要读取长日志、大 diff 或进入多轮排错，再考虑在一个功能段收尾后新开会话。
        </div>
      </article>
    `;
    return;
  }

  const alertCards = snapshot.alerts
    .map(
      (message) => `
        <article class="alert-card">
          <span class="alert-title">告警</span>
          <div class="alert-copy">${escapeHtml(message)}</div>
        </article>
      `,
    )
    .join("");

  elements.alertsList.innerHTML =
    alertCards +
    `
      <article class="alert-card">
        <span class="alert-title">建议止损</span>
        <div class="alert-copy">
          当前长度已超过你最近会话的常见中段。建议先让 Codex 输出当前摘要、结论和下一步，再新开会话继续；如果只差最后一小步，可再收尾 1 到 2 轮。
        </div>
      </article>
    `;
}

function renderSnapshot(snapshot) {
  const rawSelectedTitle = snapshot.session.title || snapshot.session.first_user_message || "已选中会话";
  elements.selectedTitle.textContent = truncateText(rawSelectedTitle, SESSION_TEXT_PREVIEW_LENGTH);
  elements.selectedTitle.title = rawSelectedTitle;
  elements.selectedSubtitle.textContent = `${snapshot.session.cwd} · ${snapshot.session.model_provider}/${snapshot.session.model} · ${snapshot.session.reasoning_effort}`;
  elements.sampledAt.textContent = formatDate(snapshot.sampled_at);
  elements.tokenEventAt.textContent = formatDate(snapshot.token_event_ts);

  elements.statusPill.textContent =
    snapshot.status === "warning"
      ? "已触发止损告警"
      : snapshot.status === "live"
        ? "实时监控中"
        : "暂无实时 token 事件";
  elements.statusPill.className = `status-pill ${snapshot.status === "warning" ? "warning" : snapshot.status === "idle" ? "idle" : ""}`;

  renderMetrics(snapshot);
  renderChart(snapshot);
  renderRatios(snapshot);
  renderAlerts(snapshot);
}

function escapeHtml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function fetchSessions(options = {}) {
  if (state.listRequestInFlight) {
    return;
  }
  state.listRequestInFlight = true;
  try {
    const previousSelectedSessionId = state.selectedSessionId;
    const payload = await fetchJson(`/api/sessions?limit=${state.sessionLimit}`);
    state.sessions = payload.sessions || [];
    const currentExists = state.sessions.some((session) => session.session_id === state.selectedSessionId);
    if (!state.selectedSessionId || !currentExists) {
      state.selectedSessionId = state.sessions[0]?.session_id || null;
      state.previousSnapshot = null;
      state.snapshot = null;
      state.snapshotSignature = null;
    }
    renderSessionList();
    const sessionChanged = previousSelectedSessionId !== state.selectedSessionId;
    if ((options.forceSnapshot || sessionChanged || !state.snapshot) && state.selectedSessionId) {
      await fetchSnapshot({ forceRender: true });
    }
  } catch (error) {
    elements.listMeta.textContent = `读取会话列表失败: ${error.message}`;
    elements.sessionList.innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  } finally {
    state.listRequestInFlight = false;
  }
}

async function fetchSnapshot(options = {}) {
  if (!state.selectedSessionId || state.snapshotRequestInFlight) {
    return;
  }
  state.snapshotRequestInFlight = true;
  try {
    const payload = await fetchJson(`/api/snapshot?session_id=${encodeURIComponent(state.selectedSessionId)}`);
    const nextSignature = snapshotSignature(payload);
    const isSameSession = state.snapshot && state.snapshot.session.session_id === payload.session.session_id;
    state.previousSnapshot = isSameSession ? state.snapshot : null;
    state.snapshot = payload;
    const previousSignature = state.snapshotSignature;
    state.snapshotSignature = nextSignature;
    rememberSnapshot(payload);
    scheduleSnapshotRender({
      payload,
      forceRender: Boolean(options.forceRender),
      isSameSession,
      nextSignature,
      previousSignature,
    });
  } catch (error) {
    elements.statusPill.textContent = `读取详情失败: ${error.message}`;
    elements.statusPill.className = "status-pill warning";
  } finally {
    state.snapshotRequestInFlight = false;
  }
}

function resetPolling() {
  if (state.listTimer) {
    window.clearInterval(state.listTimer);
  }
  if (state.detailTimer) {
    window.clearInterval(state.detailTimer);
  }

  if (!elements.autoRefresh.checked) {
    return;
  }

  state.detailPollMs = Number(elements.detailInterval.value) || 2000;
  state.listTimer = window.setInterval(() => {
    if (document.hidden || isScrollPaused()) {
      return;
    }
    void fetchSessions();
  }, state.listPollMs);
  state.detailTimer = window.setInterval(() => {
    if (document.hidden || isScrollPaused()) {
      return;
    }
    void fetchSnapshot();
  }, state.detailPollMs);
}

function bindEvents() {
  const handleScrollActivity = () => {
    noteScrollActivity();
  };

  elements.sessionSearch.addEventListener("input", () => {
    state.sessionPage = 1;
    renderSessionList();
  });

  elements.refreshButton.addEventListener("click", () => {
    void fetchSessions({ forceSnapshot: true });
  });

  elements.autoRefresh.addEventListener("change", () => {
    resetPolling();
  });

  elements.detailInterval.addEventListener("change", () => {
    resetPolling();
  });

  window.addEventListener("scroll", handleScrollActivity, { passive: true });
  elements.sessionList.addEventListener("scroll", handleScrollActivity, { passive: true });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      if (state.listTimer) {
        window.clearInterval(state.listTimer);
        state.listTimer = null;
      }
      if (state.detailTimer) {
        window.clearInterval(state.detailTimer);
        state.detailTimer = null;
      }
      return;
    }
    resetPolling();
    void fetchSessions({ forceSnapshot: true });
  });
}

async function bootstrap() {
  bindEvents();
  await fetchSessions();
  resetPolling();
}

void bootstrap();
