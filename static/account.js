/**
 * 文案工作台 - 账户中心（v1.1 商业闭环）
 *
 * 提供：登录 / 注册 / 登出 / 账户信息 / API Key 管理 / 用量统计
 *
 * 依赖 window.EDITION_INFO（来自 appData），window.FEATURES
 */

// ========== 全局账户状态 ==========
var ACCOUNT_INFO = null;  // { user, quota, api_keys }

// ========== 账户入口渲染 ==========

function renderAccountEntry() {
    var entry = document.getElementById("accountEntry");
    if (!entry) return;

    if (ACCOUNT_INFO && ACCOUNT_INFO.user) {
        var quota = ACCOUNT_INFO.quota || {};
        var remaining = quota.quota_remaining !== undefined ? quota.quota_remaining : "--";
        entry.innerHTML =
            '<span class="account-badge" title="剩余配额">&#x1f4ca; ' +
            _fmtNumber(remaining) + '</span>' +
            '<button class="btn-account" onclick="showAccountModal()" title="账户中心">' +
            _escapeHtml(ACCOUNT_INFO.user.username) +
            '</button>' +
            '<button class="btn-logout" onclick="logoutUser()" title="登出">&#x23f3;</button>';
    } else {
        var isCommercial = window.EDITION_INFO && window.EDITION_INFO.edition === "commercial";
        if (isCommercial) {
            entry.innerHTML =
                '<button class="btn-account" onclick="showLoginModal()">登录</button>' +
                '<button class="btn-account" onclick="showRegisterModal()">注册</button>';
        } else {
            entry.innerHTML = '<span class="edition-tag community">开源版</span>';
        }
    }
}

function _escapeHtml(s) {
    if (!s) return "";
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function _fmtNumber(n) {
    if (n === undefined || n === null) return "0";
    return Number(n).toLocaleString();
}

// ========== 账户信息加载 ==========

function loadAccountInfo(callback) {
    fetch("/api/account/me", { credentials: "same-origin" })
        .then(function(r) { return r.json(); })
        .then(function(data) {
            if (data.success && data.user) {
                ACCOUNT_INFO = data;
                window.ACCOUNT_INFO = data;
            } else {
                ACCOUNT_INFO = null;
                window.ACCOUNT_INFO = null;
            }
            renderAccountEntry();
            if (callback) callback(data);
        })
        .catch(function() {
            ACCOUNT_INFO = null;
            window.ACCOUNT_INFO = null;
            renderAccountEntry();
            if (callback) callback(null);
        });
}

// ========== 登录 Modal ==========

function showLoginModal() {
    _showModal(
        "登录",
        '<div class="form-group">' +
            '<label>用户名</label>' +
            '<input type="text" id="loginUsername" class="form-input" placeholder="用户名" autocomplete="username">' +
        '</div>' +
        '<div class="form-group">' +
            '<label>密码</label>' +
            '<input type="password" id="loginPassword" class="form-input" placeholder="密码" autocomplete="current-password">' +
        '</div>' +
        '<div id="loginError" class="form-error" style="display:none"></div>' +
        '<button class="btn-primary" onclick="doLogin()">登录</button>',
        function() { document.getElementById("loginUsername").focus(); }
    );
}

function doLogin() {
    var username = document.getElementById("loginUsername").value.trim();
    var password = document.getElementById("loginPassword").value;
    if (!username || !password) {
        _showFormError("loginError", "用户名和密码不能为空");
        return;
    }

    fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: username, password: password }),
        credentials: "same-origin",
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            closeModal();
            loadAccountInfo();
        } else {
            _showFormError("loginError", data.error || "登录失败");
        }
    })
    .catch(function() { _showFormError("loginError", "网络错误"); });
}

// ========== 注册 Modal ==========

function showRegisterModal() {
    _showModal(
        "注册",
        '<div class="form-group">' +
            '<label>用户名</label>' +
            '<input type="text" id="regUsername" class="form-input" placeholder="至少2个字符" autocomplete="username">' +
        '</div>' +
        '<div class="form-group">' +
            '<label>密码</label>' +
            '<input type="password" id="regPassword" class="form-input" placeholder="至少6个字符" autocomplete="new-password">' +
        '</div>' +
        '<div class="form-group">' +
            '<label>确认密码</label>' +
            '<input type="password" id="regPassword2" class="form-input" placeholder="再次输入密码" autocomplete="new-password">' +
        '</div>' +
        '<div id="regError" class="form-error" style="display:none"></div>' +
        '<button class="btn-primary" onclick="doRegister()">注册</button>',
        function() { document.getElementById("regUsername").focus(); }
    );
}

function doRegister() {
    var username = document.getElementById("regUsername").value.trim();
    var password = document.getElementById("regPassword").value;
    var password2 = document.getElementById("regPassword2").value;

    if (!username || username.length < 2) {
        _showFormError("regError", "用户名至少2个字符");
        return;
    }
    if (!password || password.length < 6) {
        _showFormError("regError", "密码至少6个字符");
        return;
    }
    if (password !== password2) {
        _showFormError("regError", "两次密码不一致");
        return;
    }

    fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: username, password: password }),
        credentials: "same-origin",
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            // 注册成功，自动记录 API Key 并登录
            if (data.api_key) {
                alert("注册成功！您的 API Key 是：\n\n" + data.api_key +
                      "\n\n请妥善保管，此密钥仅显示一次。");
            }
            closeModal();
            loadAccountInfo();
        } else {
            _showFormError("regError", data.error || "注册失败");
        }
    })
    .catch(function() { _showFormError("regError", "网络错误"); });
}

// ========== 登出 ==========

function logoutUser() {
    fetch("/api/auth/logout", {
        method: "POST",
        credentials: "same-origin",
    })
    .then(function() {
        ACCOUNT_INFO = null;
        window.ACCOUNT_INFO = null;
        renderAccountEntry();
    });
}

// ========== 账户中心 Modal ==========

function showAccountModal() {
    if (!ACCOUNT_INFO || !ACCOUNT_INFO.user) {
        showLoginModal();
        return;
    }

    var user = ACCOUNT_INFO.user;
    var quota = ACCOUNT_INFO.quota || {};
    var apiKeys = ACCOUNT_INFO.api_keys || [];

    var keysHtml = apiKeys.map(function(k) {
        var status = k.is_active ? '<span class="badge-active">启用</span>' : '<span class="badge-inactive">已吊销</span>';
        return '<div class="apikey-row">' +
            '<code>' + _escapeHtml(k.key_prefix) + '...</code> ' +
            status +
            ' <small>' + (k.created_at || "") + '</small>' +
            (k.is_active ? ' <button class="btn-sm" onclick="revokeApiKey(\'' + _escapeHtml(k.key_prefix) + '\')">吊销</button>' : '') +
        '</div>';
    }).join("");

    // 用量加载（异步）
    _loadUsageForModal();

    var body =
        '<div class="account-section">' +
            '<h3>基本信息</h3>' +
            '<p>用户名：' + _escapeHtml(user.username) + '</p>' +
            '<p>套餐：' + _escapeHtml(user.tier || "standard") + '</p>' +
        '</div>' +
        '<div class="account-section">' +
            '<h3>配额</h3>' +
            '<p>月度配额：' + _fmtNumber(quota.quota_monthly) + '</p>' +
            '<p>已用配额：' + _fmtNumber(quota.quota_used) + '</p>' +
            '<p>剩余配额：<strong>' + _fmtNumber(quota.quota_remaining) + '</strong></p>' +
            '<div class="quota-bar"><div class="quota-bar-fill" style="width:' +
                Math.min(100, (quota.quota_used / Math.max(quota.quota_monthly, 1)) * 100) + '%"></div></div>' +
        '</div>' +
        '<div class="account-section">' +
            '<h3>API Key <button class="btn-sm" onclick="createApiKey()">新建</button></h3>' +
            '<div class="apikey-list">' + (keysHtml || '<p class="muted">暂无 API Key</p>') + '</div>' +
        '</div>' +
        '<div class="account-section" id="usageSection">' +
            '<h3>用量统计</h3>' +
            '<div id="usageContent"><p class="muted">加载中...</p></div>' +
        '</div>';

    _showModal("账户中心", body, null, "accountModal");
}

function _loadUsageForModal() {
    fetch("/api/account/usage?days=30", { credentials: "same-origin" })
        .then(function(r) { return r.json(); })
        .then(function(data) {
            if (!data.success) return;
            var stats = data.usage || {};
            var byOp = stats.by_operation || [];
            var html = '<p>总调用：' + _fmtNumber(stats.total_calls || 0) +
                       ' | 输入：' + _fmtNumber(stats.total_input_chars || 0) + '字符' +
                       ' | 输出：' + _fmtNumber(stats.total_output_chars || 0) + '字符</p>';

            if (byOp.length > 0) {
                html += '<table class="usage-table"><tr><th>操作</th><th>调用次数</th><th>输入</th><th>输出</th></tr>';
                byOp.forEach(function(op) {
                    html += '<tr><td>' + _escapeHtml(op.operation) + '</td>' +
                            '<td>' + _fmtNumber(op.count) + '</td>' +
                            '<td>' + _fmtNumber(op.total_input || 0) + '</td>' +
                            '<td>' + _fmtNumber(op.total_output || 0) + '</td></tr>';
                });
                html += '</table>';
            } else {
                html += '<p class="muted">暂无用量数据</p>';
            }
            html += '<button class="btn-sm" onclick="loadRecentCalls()">查看最近调用</button>';

            var el = document.getElementById("usageContent");
            if (el) el.innerHTML = html;
        })
        .catch(function() {
            var el = document.getElementById("usageContent");
            if (el) el.innerHTML = '<p class="muted">加载失败</p>';
        });
}

function loadRecentCalls() {
    fetch("/api/account/usage/recent?limit=20", { credentials: "same-origin" })
        .then(function(r) { return r.json(); })
        .then(function(data) {
            if (!data.success || !data.calls) return;
            var html = '<h4>最近调用</h4><table class="usage-table">' +
                '<tr><th>操作</th><th>模型</th><th>状态</th><th>耗时</th><th>时间</th></tr>';
            data.calls.forEach(function(c) {
                html += '<tr>' +
                    '<td>' + _escapeHtml(c.operation) + '</td>' +
                    '<td>' + _escapeHtml(c.model_used || "-") + '</td>' +
                    '<td>' + (c.status === "success" ? '<span class="badge-active">成功</span>' : '<span class="badge-inactive">失败</span>') + '</td>' +
                    '<td>' + (c.duration_ms || 0) + 'ms</td>' +
                    '<td><small>' + (c.created_at || "") + '</small></td>' +
                '</tr>';
            });
            html += '</table>';
            var el = document.getElementById("usageContent");
            if (el) el.innerHTML = html;
        });
}

// ========== API Key 管理 ==========

function createApiKey() {
    var name = prompt("为这个 API Key 起个名字（可选）：");
    fetch("/api/account/api-keys", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name || "" }),
        credentials: "same-origin",
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success && data.api_key) {
            alert("新 API Key：\n\n" + data.api_key + "\n\n请妥善保管，此密钥仅显示一次。");
            loadAccountInfo(function() { showAccountModal(); });
        } else {
            alert("创建失败：" + (data.error || "未知错误"));
        }
    });
}

function revokeApiKey(keyPrefix) {
    if (!confirm("确定要吊销 Key " + keyPrefix + "... 吗？此操作不可撤销。")) return;
    fetch("/api/account/api-keys/revoke", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key_prefix: keyPrefix }),
        credentials: "same-origin",
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            loadAccountInfo(function() { showAccountModal(); });
        } else {
            alert("吊销失败：" + (data.error || "未知错误"));
        }
    });
}

// ========== Modal 工具 ==========

var _currentModal = null;

function _showModal(title, bodyHtml, onOpen, modalId) {
    closeModal();
    var overlay = document.createElement("div");
    overlay.className = "modal-overlay";
    overlay.id = modalId || ("modal_" + Date.now());
    overlay.innerHTML =
        '<div class="modal-box">' +
            '<div class="modal-header">' +
                '<h2>' + _escapeHtml(title) + '</h2>' +
                '<button class="modal-close" onclick="closeModal()">&times;</button>' +
            '</div>' +
            '<div class="modal-body">' + bodyHtml + '</div>' +
        '</div>';
    overlay.addEventListener("click", function(e) {
        if (e.target === overlay) closeModal();
    });
    document.body.appendChild(overlay);
    _currentModal = overlay;
    setTimeout(function() { overlay.classList.add("open"); }, 10);
    if (onOpen) setTimeout(onOpen, 100);
}

function closeModal() {
    if (_currentModal) {
        _currentModal.classList.remove("open");
        setTimeout(function() {
            if (_currentModal && _currentModal.parentNode) {
                _currentModal.parentNode.removeChild(_currentModal);
            }
            _currentModal = null;
        }, 200);
    }
}

function _showFormError(elId, msg) {
    var el = document.getElementById(elId);
    if (el) {
        el.textContent = msg;
        el.style.display = "block";
    }
}

// ========== 初始化 ==========

document.addEventListener("DOMContentLoaded", function() {
    // 加载账户信息
    setTimeout(function() { loadAccountInfo(); }, 100);
});
