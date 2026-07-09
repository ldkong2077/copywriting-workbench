/**
 * 文案工作台 - 商业功能入口（v1.1 商业闭环）
 *
 * 提供：文档比对功能、商业状态指示、高级融合入口
 *
 * 依赖 window.EDITION_INFO, window.ACCOUNT_INFO, window.FEATURES
 */

// ========== 文档比对 ==========

function showComparePanel() {
    // 切换到比对模式（第4个 tab）
    var compareTab = document.getElementById("compareTab");
    var comparePanel = document.getElementById("comparePanel");

    if (!compareTab || !comparePanel) {
        // 动态创建比对面板
        _ensureCompareUI();
        // 重新获取引用
        compareTab = document.getElementById("compareTab");
        comparePanel = document.getElementById("comparePanel");
    }

    if (compareTab && comparePanel) {
        // 隐藏其他模式
        document.querySelectorAll(".mode-tab").forEach(function(t) { t.classList.remove("active"); });
        document.querySelectorAll(".mode-panel").forEach(function(p) { p.classList.remove("active"); });
        compareTab.classList.add("active");
        comparePanel.classList.add("active");
    }
}

function _ensureCompareUI() {
    // 如果比对面板已存在则不重复创建
    if (document.getElementById("comparePanel")) return;

    // 创建比对 tab
    var tabBar = document.querySelector(".mode-tabs");
    if (tabBar) {
        var tab = document.createElement("button");
        tab.className = "mode-tab";
        tab.id = "compareTab";
        tab.textContent = "文档比对";
        tab.onclick = function() { showComparePanel(); };

        var commercialIndicator = window.EDITION_INFO && window.EDITION_INFO.edition === "commercial"
            ? '<span class="badge-commercial">商业</span>' : '';
        tab.innerHTML = '文档比对' + commercialIndicator;
        tabBar.appendChild(tab);
    }

    // 创建比对面板
    var container = document.querySelector(".mode-panels");
    if (!container) return;

    var panel = document.createElement("div");
    panel.className = "mode-panel";
    panel.id = "comparePanel";
    panel.innerHTML =
        '<div class="panel-header">' +
            '<h3>语义化文档比对</h3>' +
            '<span class="edition-tag commercial">商业版功能</span>' +
        '</div>' +
        '<div class="panel-body">' +
            '<div class="compare-grid">' +
                '<div class="compare-col">' +
                    '<label>版本 A</label>' +
                    '<textarea id="compareTextA" class="form-textarea" rows="10" placeholder="输入版本 A 的内容..."></textarea>' +
                    '<div class="form-group" style="margin-top:8px">' +
                        '<input type="text" id="compareNameA" class="form-input" placeholder="版本 A 名称（可选）" value="版本A">' +
                    '</div>' +
                '</div>' +
                '<div class="compare-col">' +
                    '<label>版本 B</label>' +
                    '<textarea id="compareTextB" class="form-textarea" rows="10" placeholder="输入版本 B 的内容..."></textarea>' +
                    '<div class="form-group" style="margin-top:8px">' +
                        '<input type="text" id="compareNameB" class="form-input" placeholder="版本 B 名称（可选）" value="版本B">' +
                    '</div>' +
                '</div>' +
            '</div>' +
            '<div class="compare-actions">' +
                '<select id="compareModelId" class="form-select"></select>' +
                '<button class="btn-primary" onclick="doCompare()">开始比对</button>' +
            '</div>' +
            '<div id="compareResult" class="compare-result" style="display:none"></div>' +
        '</div>';

    container.appendChild(panel);

    // 给模型选择器填充选项
    _populateCompareModelSelect();
}

function _populateCompareModelSelect() {
    var sel = document.getElementById("compareModelId");
    if (!sel) return;

    // 使用全局模型列表
    var models = window.ALL_MODELS || [];
    models.forEach(function(m) {
        var opt = document.createElement("option");
        opt.value = m.id;
        opt.textContent = m.display_name || m.id;
        opt.selected = (m.id === "glm-4-flash" || m.id === "gpt-4o-mini");
        sel.appendChild(opt);
    });
}

function doCompare() {
    var textA = document.getElementById("compareTextA").value.trim();
    var textB = document.getElementById("compareTextB").value.trim();
    var nameA = document.getElementById("compareNameA").value.trim() || "版本A";
    var nameB = document.getElementById("compareNameB").value.trim() || "版本B";
    var modelId = document.getElementById("compareModelId").value;

    if (!textA || !textB) {
        alert("请同时输入版本 A 和版本 B 的内容");
        return;
    }

    var btn = document.querySelector("#comparePanel .btn-primary");
    if (btn) btn.disabled = true;

    var resultEl = document.getElementById("compareResult");
    if (resultEl) {
        resultEl.style.display = "block";
        resultEl.innerHTML = '<div class="loading">正在比对中，请稍候...</div>';
    }

    // 收集 custom_keys（从 localStorage BYOK 策略）
    var customKeys = {};
    try {
        var stored = JSON.parse(localStorage.getItem("custom_api_keys") || "{}");
        customKeys = stored;
    } catch(e) {}

    fetch("/api/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            version_a: textA,
            version_b: textB,
            version_a_name: nameA,
            version_b_name: nameB,
            model_id: modelId,
            custom_keys: customKeys,
        }),
        credentials: "same-origin",
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (btn) btn.disabled = false;
        if (data.success && data.result) {
            if (resultEl) {
                var text = typeof data.result === "string" ? data.result : JSON.stringify(data.result, null, 2);
                resultEl.innerHTML = '<div class="compare-output">' +
                    safeMarkdown(text) +
                    '</div>';
            }
        } else {
            if (resultEl) {
                resultEl.innerHTML = '<div class="error-message">' +
                    _escapeHtml(data.error || "比对失败") +
                    '</div>';
            }
        }
    })
    .catch(function(err) {
        if (btn) btn.disabled = false;
        if (resultEl) {
            resultEl.innerHTML = '<div class="error-message">网络错误：' + _escapeHtml(err.message) + '</div>';
        }
    });
}

// ========== 商业状态指示 ==========

function updateCommercialUI() {
    var edition = window.EDITION_INFO || { edition: "community", edition_name: "开源版" };
    var isCommercial = edition.edition === "commercial";

    // 更新许可证状态标签
    var editionTags = document.querySelectorAll(".edition-status");
    editionTags.forEach(function(el) {
        el.textContent = edition.edition_name || (isCommercial ? "商业版" : "开源版");
        el.className = "edition-status " + (isCommercial ? "commercial" : "community");
    });

    // 控制商业功能按钮可见性
    var commercialButtons = document.querySelectorAll("[data-commercial]");
    commercialButtons.forEach(function(btn) {
        if (isCommercial && btn.dataset.commercialFeature) {
            var feature = btn.dataset.commercialFeature;
            var features = window.FEATURES || {};
            btn.style.display = features[feature] ? "" : "none";
        } else if (isCommercial) {
            btn.style.display = "";
        } else {
            btn.style.display = "none";
        }
    });

    // 融合按钮更新（开源版显示基础融合）
    updateFusionButtonCommercial();
}

function updateFusionButtonCommercial() {
    var fusionBtn = document.getElementById("fusionBtn") || document.querySelector("[data-mode='fusion']");
    if (!fusionBtn) return;

    var features = window.FEATURES || {};
    if (features.advanced_fusion) {
        fusionBtn.textContent = "高级融合";
        fusionBtn.title = "支持自定义融合指令";
    } else {
        fusionBtn.textContent = "基础融合";
        fusionBtn.title = "自动融合所有版本精华";
    }
}

// ========== Docx 导出权限检查 ==========

function canExportDocx() {
    var features = window.FEATURES || {};
    return !!features.result_download_docx;
}

// 导出的 docx 按钮状态更新
function updateExportButtons() {
    var canDocx = canExportDocx();
    document.querySelectorAll(".btn-export-docx").forEach(function(btn) {
        if (!canDocx) {
            btn.disabled = true;
            btn.title = "Word 导出为商业版功能";
        } else {
            btn.disabled = false;
            btn.title = "导出为 Word 文档";
        }
    });
}

// ========== 初始化 ==========

document.addEventListener("DOMContentLoaded", function() {
    // 在 app.js 初始化完成后更新商业 UI
    setTimeout(function() {
        updateCommercialUI();
        updateExportButtons();

        // 如果版本信息已注入，同步到 window
        try {
            var dataEl = document.getElementById("appData");
            if (dataEl && dataEl.dataset.features) {
                window.FEATURES = JSON.parse(dataEl.dataset.features);
            }
        } catch(e) {}

        // 文档比对入口：如果有 #compare 锚点，直接打开比对面板
        if (window.location.hash === "#compare") {
            setTimeout(showComparePanel, 500);
        }
    }, 200);
});
