/**
 * Blackberrys Ops Console — Frontend SPA
 * Separate Human & Agent Sign-In + Role-Scoped RBAC Workspace
 */

const state = {
  token: localStorage.getItem("bb_token") || "",
  user: JSON.parse(localStorage.getItem("bb_user") || "null"),
  permissions: JSON.parse(localStorage.getItem("bb_perms") || "[]"),
  agentToken: "",
  inventory: [],
  kpis: {},
  activeFilter: { q: "", category: "All", status: "All", low_stock_lt: null },
};

const ROLE_LABELS = {
  admin: "Admin (Full CRUD)",
  inventory_manager: "Inventory Manager",
  analyst: "Analyst (Read-Only)",
  agent_admin: "Agent Admin (Full)",
  agent_operator: "Agent Operator",
  agent_reader: "Agent Reader (Read-Only)",
};

const TOOL_SAMPLE_ARGS = {
  list_inventory: { low_stock_lt: 15 },
  get_product: { sku: "BB-BLZ-042" },
  create_product: {
    sku: "BB-JKT-512",
    name: "Tailored Bandhgala Jacket — Midnight",
    category: "Blazers",
    warehouse: "Delhi South",
    unit_price: 11490,
    stock: 22,
  },
  update_stock: { sku: "BB-BLZ-042", delta_stock: 10 },
  delete_product: { sku: "BB-JKT-512" },
  get_sales_summary: { quarter: "Q4" },
  run_prompt_command: { prompt: "Show low stock < 15" },
};

function formatINR(num) {
  return "₹" + Number(num || 0).toLocaleString("en-IN");
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token && !headers.Authorization) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.json);
    delete options.json;
  }
  const resp = await fetch(path, { ...options, headers });
  if (resp.status === 401) {
    showAuthScreen();
  }
  return resp;
}

function hasPerm(perm) {
  return state.permissions.includes(perm);
}

function showAuthScreen() {
  document.getElementById("authScreen").classList.remove("hidden");
  document.getElementById("appShell").classList.add("hidden");
}

function showAppShell() {
  document.getElementById("authScreen").classList.add("hidden");
  document.getElementById("appShell").classList.remove("hidden");
}

function updateAuthUI() {
  const badge = document.getElementById("roleBadgeText");
  const chip = document.getElementById("rbacCapabilitiesChip");

  if (!state.user) {
    showAuthScreen();
    return;
  }

  showAppShell();
  const roleLabel = ROLE_LABELS[state.user.role] || state.user.role;
  const displayName = state.user.full_name || state.user.name || state.user.actor_id;
  badge.textContent = `${displayName} · ${roleLabel}`;

  if (state.user.role === "admin" || state.user.role === "agent_admin") {
    chip.textContent = "RBAC: CRUD + Excel + Prompt + Agentic";
  } else if (state.user.role === "inventory_manager" || state.user.role === "agent_operator") {
    chip.textContent = "RBAC: CRUD + Excel + Prompt (Delete Blocked)";
  } else {
    chip.textContent = "RBAC: Read-Only + Export + Dashboards";
  }

  // Visually reflect RBAC on toolbar buttons (backend also enforces strictly)
  document.getElementById("addSkuBtn").style.opacity = hasPerm("inventory:create") ? "1" : "0.55";
  document.getElementById("uploadExcelBtn").style.opacity = hasPerm("inventory:upload") ? "1" : "0.55";
}

async function performHumanLogin(email, password) {
  const errEl = document.getElementById("humanAuthError");
  errEl.classList.add("hidden");

  const resp = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    errEl.textContent = data.message || "Invalid email or password.";
    errEl.classList.remove("hidden");
    return false;
  }
  state.token = data.access_token;
  state.user = data.user;
  state.permissions = data.permissions || [];
  localStorage.setItem("bb_token", state.token);
  localStorage.setItem("bb_user", JSON.stringify(state.user));
  localStorage.setItem("bb_perms", JSON.stringify(state.permissions));
  updateAuthUI();
  showToast(`Signed in as ${state.user.full_name}`, "success");
  await Promise.all([loadInventory(), loadPromptHistory(), loadLiveAgenticJson(), loadDashboard()]);
  return true;
}

async function performAgentScreenLogin(agentId, apiKey) {
  const errEl = document.getElementById("agentAuthError");
  errEl.classList.add("hidden");

  const resp = await fetch("/api/agent/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agent_id: agentId, api_key: apiKey }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    errEl.textContent = data.message || "Invalid agent ID or API key.";
    errEl.classList.remove("hidden");
    return false;
  }
  state.token = data.access_token;
  state.agentToken = data.access_token;
  state.user = {
    full_name: data.agent.name,
    role: data.agent.role,
    actor_id: data.agent.agent_id,
    actor_type: "agent",
  };
  state.permissions = data.permissions || [];
  localStorage.setItem("bb_token", state.token);
  localStorage.setItem("bb_user", JSON.stringify(state.user));
  localStorage.setItem("bb_perms", JSON.stringify(state.permissions));
  updateAuthUI();
  showToast(`Authenticated AI Agent: ${data.agent.agent_id} (${data.agent.role})`, "success");
  await Promise.all([loadInventory(), loadPromptHistory(), loadLiveAgenticJson(), loadDashboard()]);
  return true;
}

function logout() {
  state.token = "";
  state.agentToken = "";
  state.user = null;
  state.permissions = [];
  localStorage.removeItem("bb_token");
  localStorage.removeItem("bb_user");
  localStorage.removeItem("bb_perms");
  document.getElementById("loginEmail").value = "";
  document.getElementById("loginPassword").value = "";
  document.getElementById("agentLoginId").value = "";
  document.getElementById("agentLoginKey").value = "";
  updateAuthUI();
}

/* ==================== INVENTORY ==================== */
async function loadInventory() {
  if (!state.token) return;
  const params = new URLSearchParams();
  if (state.activeFilter.q) params.set("q", state.activeFilter.q);
  if (state.activeFilter.category && state.activeFilter.category !== "All") {
    params.set("category", state.activeFilter.category);
  }
  if (state.activeFilter.status && state.activeFilter.status !== "All") {
    params.set("status", state.activeFilter.status);
  }
  if (state.activeFilter.low_stock_lt !== null) {
    params.set("low_stock_lt", String(state.activeFilter.low_stock_lt));
  }

  const resp = await apiFetch(`/api/inventory?${params.toString()}`);
  const data = await resp.json();
  if (!resp.ok) {
    showToast(data.message || "Unable to load inventory", "error");
    return;
  }
  state.inventory = data.items || [];
  state.kpis = data.kpis || {};
  renderKPIs();
  populateCategoryDropdown();
  renderInventoryTable();
}

function renderKPIs() {
  document.getElementById("kpiActiveSkus").textContent = state.kpis.active_skus ?? state.inventory.length;
  document.getElementById("kpiLowStock").textContent = state.kpis.low_and_out_of_stock ?? 0;
  document.getElementById("kpiStockValue").textContent = formatINR(state.kpis.warehouse_stock_value ?? 0);
}

function populateCategoryDropdown() {
  const select = document.getElementById("categoryFilter");
  const current = select.value || "All";
  const cats = state.kpis.categories || [];
  select.innerHTML = `<option value="All">All Categories</option>` +
    cats.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
  if (cats.includes(current)) select.value = current;
}

function statusBadge(status) {
  if (status === "In Stock") return `<span class="badge badge-green">In Stock</span>`;
  if (status === "Low Stock") return `<span class="badge badge-amber">Low Stock</span>`;
  return `<span class="badge badge-red">Out of Stock</span>`;
}

function renderInventoryTable() {
  const tbody = document.getElementById("inventoryTableBody");
  if (!state.inventory.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty-cell">No SKUs match the current filter.</td></tr>`;
    return;
  }

  const canUpdate = hasPerm("inventory:update");
  const canDelete = hasPerm("inventory:delete");

  tbody.innerHTML = state.inventory
    .map(
      (item) => `
      <tr>
        <td><span class="sku-code">${escapeHtml(item.sku)}</span></td>
        <td><strong>${escapeHtml(item.name)}</strong></td>
        <td>${escapeHtml(item.category)}</td>
        <td>${escapeHtml(item.warehouse)}</td>
        <td class="num">${formatINR(item.unit_price)}</td>
        <td class="num"><strong>${item.stock}</strong></td>
        <td>${statusBadge(item.status)}</td>
        <td class="actions-col">
          <div class="row-actions">
            <button type="button" class="mini-btn" style="opacity:${canUpdate ? 1 : 0.45}" data-restock="${escapeHtml(item.sku)}" title="Quick restock +10">+10</button>
            <button type="button" class="mini-btn" style="opacity:${canUpdate ? 1 : 0.45}" data-edit="${escapeHtml(item.sku)}" title="Edit SKU">✎</button>
            <button type="button" class="mini-btn mini-btn-del" style="opacity:${canDelete ? 1 : 0.4}" data-delete="${escapeHtml(item.sku)}" title="Delete SKU (Admin)">🗑</button>
          </div>
        </td>
      </tr>`
    )
    .join("");
}

async function quickRestock(sku) {
  const resp = await apiFetch(`/api/inventory/${encodeURIComponent(sku)}`, {
    method: "PATCH",
    json: { delta_stock: 10 },
  });
  const data = await resp.json();
  if (!resp.ok) {
    showToast(data.message || "Restock blocked by RBAC", "error");
    return;
  }
  showToast(`Restocked ${sku} by +10 units (now ${data.item.stock})`, "success");
  await Promise.all([loadInventory(), loadLiveAgenticJson()]);
}

async function deleteSku(sku) {
  const resp = await apiFetch(`/api/inventory/${encodeURIComponent(sku)}`, { method: "DELETE" });
  const data = await resp.json();
  if (!resp.ok) {
    showToast(data.message || "Delete blocked by RBAC", "error");
    return;
  }
  showToast(`Deleted SKU ${sku}`, "success");
  await Promise.all([loadInventory(), loadLiveAgenticJson()]);
}

/* ==================== PROMPT-TO-DB ==================== */
async function runPromptCommand(promptText) {
  const resp = await apiFetch("/api/prompt/execute", {
    method: "POST",
    json: { prompt: promptText },
  });
  const data = await resp.json();
  document.getElementById("latestPromptJson").textContent = JSON.stringify(data, null, 2);

  if (!resp.ok) {
    showToast(data.message || "Prompt blocked or failed", "error");
    await loadPromptHistory();
    return;
  }

  showToast(data.message, "success");

  if (data.action === "filter" && data.filter) {
    state.activeFilter = {
      q: data.filter.q || "",
      category: data.filter.category || "All",
      status: data.filter.status || "All",
      low_stock_lt: data.filter.low_stock_lt ?? null,
    };
    document.getElementById("searchInput").value = state.activeFilter.q;
    document.getElementById("categoryFilter").value = state.activeFilter.category;
    document.getElementById("statusFilter").value = state.activeFilter.status;
    await loadInventory();
  } else if (data.action === "refresh") {
    await Promise.all([loadInventory(), loadLiveAgenticJson()]);
  } else if (data.action === "download" && data.download_url) {
    await triggerAuthenticatedDownload(data.download_url, `blackberrys_export.${data.format || "csv"}`);
  } else if (data.action === "open_upload_modal") {
    openModal("uploadModal");
  } else if (data.action === "render_dashboard" && data.dashboard) {
    renderDashboard(data.dashboard);
    switchMainTab("dashboards");
  }

  await loadPromptHistory();
}

async function loadPromptHistory() {
  if (!state.token) return;
  const resp = await apiFetch("/api/prompt/history?limit=12");
  if (!resp.ok) return;
  const data = await resp.json();
  const list = document.getElementById("promptHistoryList");
  list.innerHTML = (data.history || [])
    .map(
      (h) => `
      <div class="history-item">
        <div class="history-item-top">
          <span>${escapeHtml(h.intent)} · ${escapeHtml(h.role)}</span>
          <span>${escapeHtml(h.status)}</span>
        </div>
        <strong>${escapeHtml(h.prompt_text)}</strong>
        <span class="muted-text">${escapeHtml(h.response_summary)}</span>
      </div>`
    )
    .join("") || `<div class="muted-text">No prompt executions logged yet.</div>`;
}

async function triggerAuthenticatedDownload(url, fallbackName) {
  const resp = await apiFetch(url);
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    showToast(err.message || "Export failed", "error");
    return;
  }
  const blob = await resp.blob();
  const disp = resp.headers.get("Content-Disposition") || "";
  const match = disp.match(/filename="?([^"]+)"?/);
  const filename = match ? match[1] : fallbackName;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  showToast(`Downloaded ${filename}`, "success");
}

async function loadLiveAgenticJson() {
  if (!state.token) return;
  const resp = await apiFetch("/api/agent/v1/catalog");
  if (!resp.ok) return;
  const data = await resp.json();
  document.getElementById("liveAgenticJsonBox").textContent = JSON.stringify(data, null, 2);
}

/* ==================== DASHBOARDS (SVG CHARTS) ==================== */
async function loadDashboard(promptText = "Show Q4 revenue by category and warehouse stock distribution") {
  if (!state.token) return;
  const resp = await apiFetch("/api/prompt/dashboard", {
    method: "POST",
    json: { prompt: promptText },
  });
  const data = await resp.json();
  if (!resp.ok) {
    showToast(data.message || "Unable to generate dashboard", "error");
    return;
  }
  renderDashboard(data.dashboard);
}

function renderBarChartSVG(chart) {
  const maxVal = Math.max(1, ...chart.values);
  const colors = ["#1d4ed8", "#2563eb", "#0ea5e9", "#10b981", "#f59e0b"];
  const bars = chart.labels
    .map((label, idx) => {
      const val = chart.values[idx] || 0;
      const pct = Math.max(4, Math.round((val / maxVal) * 100));
      const color = colors[idx % colors.length];
      return `
        <div style="margin-bottom:10px;">
          <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;">
            <span>${escapeHtml(label)}</span>
            <strong>${formatINR(val)}</strong>
          </div>
          <div style="height:10px;background:#f1f5f9;border-radius:999px;overflow:hidden;">
            <div style="width:${pct}%;height:100%;background:${color};border-radius:999px;"></div>
          </div>
        </div>`;
    })
    .join("");
  return `<div class="card chart-card"><h4>${escapeHtml(chart.title)}</h4>${bars}</div>`;
}

function renderDonutChartSVG(chart) {
  const total = chart.values.reduce((a, b) => a + b, 0) || 1;
  const colors = ["#1d4ed8", "#10b981", "#f59e0b", "#6366f1"];
  let offset = 0;
  const radius = 38;
  const circumference = 2 * Math.PI * radius;

  const slices = chart.values
    .map((val, idx) => {
      const dash = (val / total) * circumference;
      const slice = `<circle r="${radius}" cx="50" cy="50" fill="transparent"
        stroke="${colors[idx % colors.length]}" stroke-width="14"
        stroke-dasharray="${dash} ${circumference}"
        stroke-dashoffset="${-offset}" />`;
      offset += dash;
      return slice;
    })
    .join("");

  const legend = chart.labels
    .map(
      (lbl, idx) => `
      <div style="display:flex;align-items:center;justify-content:space-between;font-size:12px;margin-bottom:4px;">
        <span style="display:flex;align-items:center;gap:6px;">
          <span style="width:9px;height:9px;border-radius:2px;background:${colors[idx % colors.length]};display:inline-block;"></span>
          ${escapeHtml(lbl)}
        </span>
        <strong>${Math.round(((chart.values[idx] || 0) / total) * 100)}%</strong>
      </div>`
    )
    .join("");

  return `
    <div class="card chart-card">
      <h4>${escapeHtml(chart.title)}</h4>
      <div style="display:flex;align-items:center;gap:14px;">
        <svg width="100" height="100" viewBox="0 0 100 100" style="transform:rotate(-90deg);flex-shrink:0;">
          ${slices}
        </svg>
        <div style="flex:1;">${legend}</div>
      </div>
    </div>`;
}

function renderDashboard(dash) {
  document.getElementById("dashTitle").textContent = dash.title;
  document.getElementById("dashMeta").textContent = `Prompt: "${dash.prompt}" · Scope: ${dash.quarter_filter}`;

  document.getElementById("dashKpis").innerHTML = (dash.kpis || [])
    .map(
      (k) => `
      <div class="card kpi-card">
        <div class="kpi-top"><span class="kpi-label">${escapeHtml(k.label.toUpperCase())}</span></div>
        <div class="kpi-value">${k.format === "currency" ? formatINR(k.value) : k.value}</div>
      </div>`
    )
    .join("");

  document.getElementById("dashCharts").innerHTML = (dash.charts || [])
    .map((c) => (c.type === "donut" ? renderDonutChartSVG(c) : renderBarChartSVG(c)))
    .join("");

  document.getElementById("dashTopSkusBody").innerHTML = (dash.top_skus || [])
    .map(
      (r) => `<tr>
        <td><span class="sku-code">${escapeHtml(r.sku)}</span></td>
        <td>${escapeHtml(r.name)}</td>
        <td class="num">${formatINR(r.revenue)}</td>
        <td class="num">${r.stock}</td>
      </tr>`
    )
    .join("");

  document.getElementById("dashLowStockBody").innerHTML = (dash.low_stock_items || [])
    .map(
      (r) => `<tr>
        <td><span class="sku-code">${escapeHtml(r.sku)}</span></td>
        <td>${escapeHtml(r.warehouse)}</td>
        <td class="num">${r.stock}</td>
        <td>${statusBadge(r.status)}</td>
      </tr>`
    )
    .join("") || `<tr><td colspan="4" class="empty-cell">All SKUs healthy.</td></tr>`;
}

/* ==================== AGENTIC JSON & MCP ==================== */
async function authenticateAgent(agentId, apiKey) {
  const resp = await fetch("/api/agent/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agent_id: agentId, api_key: apiKey }),
  });
  const data = await resp.json();
  document.getElementById("agentAuthResultBox").textContent = JSON.stringify(data, null, 2);
  if (!resp.ok) {
    showToast(data.message || "Agent authentication failed", "error");
    return;
  }
  state.agentToken = data.access_token;
  showToast(`Agent '${data.agent.agent_id}' authenticated (${data.agent.role})`, "success");
}

async function runAgentEndpointTest(spec) {
  const [method, path] = spec.split(" ");
  const headers = {};
  if (state.agentToken) {
    headers.Authorization = `Bearer ${state.agentToken}`;
  } else {
    headers["X-Agent-API-Key"] = document.getElementById("agentKeyInput").value.trim();
  }
  const opts = { method, headers };
  if (method === "PATCH") {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify({ delta_stock: 5 });
  }
  const resp = await fetch(path, opts);
  const data = await resp.json();
  document.getElementById("agentRespStatus").textContent = `HTTP ${resp.status}`;
  document.getElementById("agentResponseBox").textContent = JSON.stringify(data, null, 2);
  if (resp.ok && method !== "GET") await loadInventory();
}

async function callMcpRpc(method, params = {}) {
  const apiKey = document.getElementById("mcpAgentKeySelect").value;
  const payload = { jsonrpc: "2.0", id: Date.now(), method, params };
  const headers = { "Content-Type": "application/json", "X-Agent-API-Key": apiKey };

  const resp = await fetch("/api/setup/mcp-rpc", {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  const data = await resp.json();
  document.getElementById("mcpResponseBox").textContent = JSON.stringify(data, null, 2);
  if (!resp.ok || data.error || data.result?.isError) {
    showToast(data.error?.message || "MCP call returned an error / RBAC block", "error");
  } else {
    showToast(`MCP ${method} succeeded`, "success");
    if (method === "tools/call") await loadInventory();
  }
}

/* ==================== NAVIGATION & MODALS ==================== */
function switchMainTab(tabName) {
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
}

function openModal(id) {
  document.getElementById(id).classList.remove("hidden");
}
function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

function openSkuModalForCreate() {
  if (!hasPerm("inventory:create")) {
    showToast(`RBAC Blocked: Role '${state.user?.role}' cannot create SKUs.`, "error");
    return;
  }
  document.getElementById("skuModalTitle").textContent = "Add New SKU";
  document.getElementById("skuEditMode").value = "create";
  document.getElementById("skuField").disabled = false;
  document.getElementById("skuField").value = "";
  document.getElementById("nameField").value = "";
  document.getElementById("categoryField").value = "Shirts";
  document.getElementById("warehouseField").value = "Bengaluru DC";
  document.getElementById("priceField").value = "3290";
  document.getElementById("stockField").value = "45";
  openModal("skuModal");
}

function openSkuModalForEdit(sku) {
  if (!hasPerm("inventory:update")) {
    showToast(`RBAC Blocked: Role '${state.user?.role}' cannot edit SKUs.`, "error");
    return;
  }
  const item = state.inventory.find((p) => p.sku === sku);
  if (!item) return;
  document.getElementById("skuModalTitle").textContent = `Edit ${sku}`;
  document.getElementById("skuEditMode").value = "edit";
  document.getElementById("skuField").disabled = true;
  document.getElementById("skuField").value = item.sku;
  document.getElementById("nameField").value = item.name;
  document.getElementById("categoryField").value = item.category;
  document.getElementById("warehouseField").value = item.warehouse;
  document.getElementById("priceField").value = item.unit_price;
  document.getElementById("stockField").value = item.stock;
  openModal("skuModal");
}

/* ==================== EVENT BINDINGS ==================== */
document.addEventListener("DOMContentLoaded", async () => {
  // Auth screen tabs (Human vs AI Agent)
  document.querySelectorAll(".auth-mode-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      const mode = btn.dataset.authMode;
      document.querySelectorAll(".auth-mode-btn").forEach((b) => b.classList.toggle("active", b === btn));
      document.getElementById("humanAuthPane").classList.toggle("active", mode === "human");
      document.getElementById("agentAuthPane").classList.toggle("active", mode === "agent");
    })
  );

  // Autofill helper buttons on Sign-In screen (still requires clicking Sign In)
  document.querySelectorAll("[data-fill-email]").forEach((btn) =>
    btn.addEventListener("click", () => {
      document.getElementById("loginEmail").value = btn.dataset.fillEmail;
      document.getElementById("loginPassword").value = btn.dataset.fillPass;
    })
  );
  document.querySelectorAll("[data-fill-agent-id]").forEach((btn) =>
    btn.addEventListener("click", () => {
      document.getElementById("agentLoginId").value = btn.dataset.fillAgentId;
      document.getElementById("agentLoginKey").value = btn.dataset.fillAgentKey;
    })
  );

  document.getElementById("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await performHumanLogin(document.getElementById("loginEmail").value, document.getElementById("loginPassword").value);
  });

  document.getElementById("agentScreenLoginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await performAgentScreenLogin(document.getElementById("agentLoginId").value, document.getElementById("agentLoginKey").value);
  });

  document.getElementById("logoutBtn").addEventListener("click", logout);

  // Top nav tabs
  document.querySelectorAll(".nav-tab").forEach((btn) =>
    btn.addEventListener("click", () => switchMainTab(btn.dataset.tab))
  );

  // Subtabs inside Inventory card
  document.querySelectorAll(".subtab-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      document.querySelectorAll(".subtab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".subtab-panel").forEach((p) => p.classList.toggle("active", p.id === `subtab-${btn.dataset.subtab}`));
      if (btn.dataset.subtab === "live-json") loadLiveAgenticJson();
    })
  );

  // Prompt-to-DB form & quick chips
  document.getElementById("promptForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await runPromptCommand(document.getElementById("promptInput").value);
  });
  document.querySelectorAll(".quick-chip[data-prompt]").forEach((chip) =>
    chip.addEventListener("click", async () => {
      document.getElementById("promptInput").value = chip.dataset.prompt;
      await runPromptCommand(chip.dataset.prompt);
    })
  );

  // Filters
  document.getElementById("searchInput").addEventListener("input", (e) => {
    state.activeFilter.q = e.target.value;
    state.activeFilter.low_stock_lt = null;
    loadInventory();
  });
  document.getElementById("categoryFilter").addEventListener("change", (e) => {
    state.activeFilter.category = e.target.value;
    loadInventory();
  });
  document.getElementById("statusFilter").addEventListener("change", (e) => {
    state.activeFilter.status = e.target.value;
    state.activeFilter.low_stock_lt = null;
    loadInventory();
  });

  // Table row actions
  document.getElementById("inventoryTableBody").addEventListener("click", async (e) => {
    const restockBtn = e.target.closest("[data-restock]");
    const editBtn = e.target.closest("[data-edit]");
    const delBtn = e.target.closest("[data-delete]");
    if (restockBtn) await quickRestock(restockBtn.dataset.restock);
    else if (editBtn) openSkuModalForEdit(editBtn.dataset.edit);
    else if (delBtn) await deleteSku(delBtn.dataset.delete);
  });

  // Toolbar buttons & SKU modal
  document.getElementById("addSkuBtn").addEventListener("click", openSkuModalForCreate);
  document.getElementById("closeSkuModalBtn").addEventListener("click", () => closeModal("skuModal"));
  document.getElementById("skuForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const mode = document.getElementById("skuEditMode").value;
    const sku = document.getElementById("skuField").value.trim().toUpperCase();
    const body = {
      sku,
      name: document.getElementById("nameField").value.trim(),
      category: document.getElementById("categoryField").value.trim(),
      warehouse: document.getElementById("warehouseField").value.trim(),
      unit_price: Number(document.getElementById("priceField").value),
      stock: Number(document.getElementById("stockField").value),
    };
    const resp = await apiFetch(mode === "create" ? "/api/inventory" : `/api/inventory/${encodeURIComponent(sku)}`, {
      method: mode === "create" ? "POST" : "PATCH",
      json: body,
    });
    const data = await resp.json();
    if (!resp.ok) {
      showToast(data.message || "Save failed", "error");
      return;
    }
    closeModal("skuModal");
    showToast(data.message || `Saved ${sku}`, "success");
    await Promise.all([loadInventory(), loadLiveAgenticJson()]);
  });

  // Upload / Export
  document.getElementById("uploadExcelBtn").addEventListener("click", () => {
    if (!hasPerm("inventory:upload")) {
      showToast(`RBAC Blocked: Role '${state.user?.role}' cannot upload files.`, "error");
      return;
    }
    openModal("uploadModal");
  });
  document.getElementById("closeUploadModalBtn").addEventListener("click", () => closeModal("uploadModal"));
  document.getElementById("uploadForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("uploadFileInput");
    if (!fileInput.files.length) return;
    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    const resp = await apiFetch("/api/inventory/upload", { method: "POST", body: formData });
    const data = await resp.json();
    if (!resp.ok) {
      showToast(data.message || "Upload failed", "error");
      return;
    }
    closeModal("uploadModal");
    showToast(data.message, "success");
    await Promise.all([loadInventory(), loadLiveAgenticJson(), loadDashboard()]);
  });

  document.getElementById("exportCsvBtn").addEventListener("click", () =>
    triggerAuthenticatedDownload("/api/inventory/export?format=csv&scope=inventory", "blackberrys_inventory.csv")
  );
  document.getElementById("exportXlsxBtn").addEventListener("click", () =>
    triggerAuthenticatedDownload("/api/inventory/export?format=xlsx&scope=inventory", "blackberrys_inventory.xlsx")
  );

  // Live JSON buttons
  document.getElementById("refreshLiveJsonBtn").addEventListener("click", loadLiveAgenticJson);
  document.getElementById("copyLiveJsonBtn").addEventListener("click", async () => {
    await navigator.clipboard.writeText(document.getElementById("liveAgenticJsonBox").textContent);
    showToast("Copied Agentic JSON to clipboard", "success");
  });

  // Dashboards
  document.getElementById("dashboardPromptForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await loadDashboard(document.getElementById("dashboardPromptInput").value);
  });
  document.querySelectorAll(".dash-preset").forEach((btn) =>
    btn.addEventListener("click", async () => {
      document.getElementById("dashboardPromptInput").value = btn.dataset.prompt;
      await loadDashboard(btn.dataset.prompt);
    })
  );

  // Agentic Auth & Endpoints
  document.querySelectorAll(".agent-preset").forEach((btn) =>
    btn.addEventListener("click", () => {
      document.getElementById("agentIdInput").value = btn.dataset.id;
      document.getElementById("agentKeyInput").value = btn.dataset.key;
    })
  );
  document.getElementById("agentAuthForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await authenticateAgent(document.getElementById("agentIdInput").value, document.getElementById("agentKeyInput").value);
  });
  document.querySelectorAll("[data-agent-req]").forEach((btn) =>
    btn.addEventListener("click", () => runAgentEndpointTest(btn.dataset.agentReq))
  );

  // MCP Playground
  document.getElementById("mcpToolSelect").addEventListener("change", (e) => {
    const sample = TOOL_SAMPLE_ARGS[e.target.value] || {};
    document.getElementById("mcpArgsInput").value = JSON.stringify(sample, null, 2);
  });
  document.getElementById("mcpListToolsBtn").addEventListener("click", () => callMcpRpc("tools/list", {}));
  document.getElementById("mcpCallToolBtn").addEventListener("click", () => {
    let args = {};
    try {
      args = JSON.parse(document.getElementById("mcpArgsInput").value || "{}");
    } catch {
      showToast("Tool arguments must be valid JSON", "error");
      return;
    }
    callMcpRpc("tools/call", { name: document.getElementById("mcpToolSelect").value, arguments: args });
  });

  // Setup Workflow
  document.getElementById("setupWorkflowForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const resp = await apiFetch("/api/setup/generate", {
      method: "POST",
      json: {
        brand_name: document.getElementById("setupBrandName").value,
        brand_url: document.getElementById("setupBrandUrl").value,
      },
    });
    const data = await resp.json();
    document.getElementById("setupOutputBox").textContent = JSON.stringify(data, null, 2);
    if (!resp.ok) showToast(data.message || "Setup workflow blocked", "error");
    else showToast("Generated Base E-Commerce & Agentic JSON bundles", "success");
  });

  // Initial session check
  updateAuthUI();
  if (state.token) {
    const meResp = await apiFetch("/api/auth/me");
    if (meResp.ok) {
      await Promise.all([loadInventory(), loadPromptHistory(), loadLiveAgenticJson(), loadDashboard()]);
    } else {
      logout();
    }
  }
});
