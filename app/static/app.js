const ROLE_LABELS = {
  submitter: "提交测试人员",
  admin: "管理员",
  developer: "开发人员",
  verifier: "验证测试人员",
};

const STATUSES = ["新建", "已驳回", "已确认", "开发中", "待验证", "重新打开", "已关闭"];
const SEVERITIES = ["致命", "高", "中", "低"];
const TERMINAL_STATUSES = ["已驳回", "已关闭"];
const USER_STORAGE_KEY = "bug-track-current-user";

let currentUsers = [];
let currentUser = null;

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => {
    const map = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
    return map[ch];
  });
}

function formatTime(value) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}

function selectedUserId() {
  const raw = localStorage.getItem(USER_STORAGE_KEY);
  return raw ? Number(raw) : null;
}

function newIdempotencyKey() {
  if (window.crypto && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `bug-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (options.body !== undefined && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const userId = currentUser ? currentUser.id : selectedUserId();
  if (userId) headers["X-User-ID"] = String(userId);

  const response = await fetch(path, Object.assign({}, options, { headers }));
  const text = await response.text();
  let payload = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = text;
    }
  }
  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`;
    if (payload) {
      if (typeof payload.detail === "string") {
        message = payload.detail;
      } else if (Array.isArray(payload.detail)) {
        message = payload.detail.map((item) => item.msg || JSON.stringify(item)).join("；");
      }
    }
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return payload;
}

function updateNav() {
  const newLink = document.getElementById("nav-new");
  if (newLink) newLink.hidden = !currentUser || currentUser.role !== "submitter";
}

async function initHeader(onUserChange) {
  try {
    currentUsers = await api("/api/users");
  } catch (error) {
    alert(`加载用户失败：${error.message}`);
    return null;
  }
  const savedId = selectedUserId();
  currentUser = currentUsers.find((user) => user.id === savedId) || currentUsers[0] || null;
  if (!currentUser) return null;
  localStorage.setItem(USER_STORAGE_KEY, String(currentUser.id));

  const select = document.getElementById("user-select");
  if (select) {
    select.innerHTML = currentUsers
      .map(
        (user) =>
          `<option value="${user.id}" ${user.id === currentUser.id ? "selected" : ""}>` +
          `${escapeHtml(user.display_name)}（${ROLE_LABELS[user.role] || user.role}）</option>`
      )
      .join("");
    select.addEventListener("change", async () => {
      currentUser = currentUsers.find((user) => user.id === Number(select.value));
      localStorage.setItem(USER_STORAGE_KEY, String(currentUser.id));
      updateNav();
      if (onUserChange) await onUserChange(currentUser);
    });
  }
  updateNav();
  return currentUser;
}

function statusBadge(status) {
  const classes = {
    新建: "status-new",
    已确认: "status-confirmed",
    开发中: "status-dev",
    待验证: "status-verify",
    重新打开: "status-reopen",
    已关闭: "status-closed",
    已驳回: "status-rejected",
  };
  return `<span class="badge ${classes[status] || ""}">${escapeHtml(status)}</span>`;
}

function severityTag(severity) {
  const classes = { 致命: "sev-critical", 高: "sev-high", 中: "sev-mid", 低: "sev-low" };
  return `<span class="badge ${classes[severity] || ""}">${escapeHtml(severity)}</span>`;
}
