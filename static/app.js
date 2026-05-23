/**
 * 文案工作台 - 前端交互逻辑
 * 包含XSS防护：所有Markdown渲染通过DOMPurify净化
 */

// ========== XSS防护：安全的Markdown渲染 ==========
function safeMarkdown(mdText) {
    if (!mdText || typeof mdText !== 'string') return '';
    var raw = marked.parse(mdText);
    if (typeof raw !== 'string') raw = String(raw);
    if (typeof DOMPurify !== 'undefined') {
        return DOMPurify.sanitize(raw, {
            ALLOWED_TAGS: ['h1','h2','h3','h4','h5','h6','p','br','hr',
                'ul','ol','li','dl','dt','dd',
                'table','thead','tbody','tr','th','td',
                'strong','em','b','i','u','s','del','ins',
                'code','pre','blockquote',
                'a','img','span','div','sup','sub'],
            ALLOWED_ATTR: ['href','target','rel','src','alt','title','class','id'],
        });
    }
    // 降级：移除最危险的标签
    return raw.replace(/<script[\s\S]*?<\/script>/gi, '')
              .replace(/<iframe[\s\S]*?<\/iframe>/gi, '')
              .replace(/<object[\s\S]*?<\/object>/gi, '')
              .replace(/on\w+\s*=\s*"[^"]*"/gi, '')
              .replace(/on\w+\s*=\s*'[^']*'/gi, '');
}

function renderMarkdown(el, mdText) {
    el.innerHTML = safeMarkdown(mdText);
}

// ========== 全局状态 ==========
var currentMode = "generate";
var currentVersions = [];
var currentTaskId = null;
var selectedScene = { generate: "", optimize: "", review: "" };

var ALL_MODELS = [];
var LOCAL_MODELS = [];
var ALL_MODULES = [];
var ALL_SCENES = [];
var PROVIDER_PRESETS = [];
var DEFAULT_MODEL_IDS = [];
var DEFAULT_MODULES = [];
var EDITION_INFO = { edition: "community" };

// ========== 初始化 ==========
document.addEventListener("DOMContentLoaded", function() {
    // 从页面data属性读取Jinja2注入数据
    var dataEl = document.getElementById('appData');
    if (dataEl) {
        ALL_MODELS = JSON.parse(dataEl.dataset.models || '[]');
        LOCAL_MODELS = JSON.parse(dataEl.dataset.localModels || '[]');
        ALL_MODULES = JSON.parse(dataEl.dataset.modules || '[]');
        ALL_SCENES = JSON.parse(dataEl.dataset.scenes || '[]');
        PROVIDER_PRESETS = JSON.parse(dataEl.dataset.providerPresets || '[]');
        DEFAULT_MODEL_IDS = JSON.parse(dataEl.dataset.defaultModelIds || '[]');
        DEFAULT_MODULES = JSON.parse(dataEl.dataset.defaultModules || '[]');
        try { EDITION_INFO = JSON.parse(dataEl.dataset.editionInfo || '{"edition":"community"}'); } catch(e) {}
    }
    buildSceneSelectors();
    buildModuleCheckboxes();
    buildPresetGrid();
    refreshConfiguredProviders();
    initDefaultSlots();
    autoPersistOnChange();
    buildCapabilityCards();
    updateFusionButton();
});

// ========== 模式切换 ==========
function switchMode(mode) {
    currentMode = mode;
    document.querySelectorAll(".mode-tab").forEach(function(t, i) {
        t.classList.toggle("active", ["generate", "optimize", "review"][i] === mode);
    });
    document.querySelectorAll(".mode-panel").forEach(function(p) { p.classList.remove("active"); });
    document.getElementById(mode + "Panel").classList.add("active");
    hideComparison();
}

// ========== 场景选择 ==========
function buildSceneSelectors() {
    ["genSceneSelector", "optSceneSelector", "reviewSceneSelector"].forEach(function(id) {
        var container = document.getElementById(id);
        if (!container) return;
        var mode = id.replace("SceneSelector", "").replace("gen", "generate").replace("opt", "optimize").replace("review", "review");

        var defaultChip = document.createElement("div");
        defaultChip.className = "scene-chip checked";
        defaultChip.textContent = "🌐 通用";
        defaultChip.dataset.scene = "";
        defaultChip.onclick = function() { selectScene(mode, ""); };
        container.appendChild(defaultChip);

        ALL_SCENES.forEach(function(s) {
            var chip = document.createElement("div");
            chip.className = "scene-chip";
            chip.textContent = s.icon + " " + s.name;
            chip.dataset.scene = s.id;
            chip.onclick = function() { selectScene(mode, s.id); };
            container.appendChild(chip);
        });
    });
}

function selectScene(mode, sceneId) {
    selectedScene[mode] = sceneId;
    var containerId = mode === "generate" ? "genSceneSelector" : mode === "optimize" ? "optSceneSelector" : "reviewSceneSelector";
    document.querySelectorAll("#" + containerId + " .scene-chip").forEach(function(c) {
        c.classList.toggle("checked", c.dataset.scene === sceneId);
    });
}

// ========== 模型槽位管理（动态添加/删除） ==========
var genSlotCount = 0;
var optSlotCount = 0;

function buildModelOptions() {
    var options = '<option value="">-- 选择模型 --</option>';

    if (LOCAL_MODELS.length > 0) {
        options += '<optgroup label="🏠 本地模型（数据不外传）">';
        LOCAL_MODELS.forEach(function(m) {
            options += '<option value="' + m.model_id + '">' + m.display_name + (m.memory_required ? ' [' + m.memory_required + ']' : '') + '</option>';
        });
        options += '</optgroup>';
    }

    options += '<optgroup label="🆓 云端免费模型">';
    ALL_MODELS.filter(function(m) { return m.is_free; }).forEach(function(m) {
        options += '<option value="' + m.model_id + '">' + m.display_name + (m.free_tier ? ' (' + m.free_tier + ')' : '') + '</option>';
    });
    options += '</optgroup>';

    var configured = getConfiguredProviders();
    if (configured.length > 0) {
        options += '<optgroup label="🔑 已配置的供应商">';
        configured.forEach(function(p) {
            if (p.api_key) {
                if (p.models && p.models.length > 0) {
                    p.models.forEach(function(model) {
                        options += '<option value="' + model + '">' + p.name + ' - ' + model + '</option>';
                    });
                } else {
                    options += '<option value="' + (p.model || 'default') + '">' + p.name + ' - ' + (p.model || '自定义') + '</option>';
                }
            }
        });
        options += '</optgroup>';
    }

    options += '<optgroup label="💰 付费模型（需配置Key）">';
    ALL_MODELS.filter(function(m) { return !m.is_free; }).forEach(function(m) {
        options += '<option value="' + m.model_id + '">' + m.display_name + '</option>';
    });
    options += '</optgroup>';

    return options;
}

function addGenModelSlot() {
    var container = document.getElementById("genModelSlots");
    var maxModels = EDITION_INFO.edition === "commercial" ? 4 : 3;
    if (container.querySelectorAll(".model-slot").length >= maxModels) {
        showError("当前版本最多支持" + maxModels + "个模型同时对比");
        return;
    }
    genSlotCount++;
    var slot = document.createElement("div");
    slot.className = "model-slot";
    slot.id = "gen-slot-" + genSlotCount;
    slot.innerHTML = '<span class="slot-label">版本' + (container.querySelectorAll(".model-slot").length + 1) + '</span>' +
        '<select onchange="updateSlotLabels(\'genModelSlots\')">' + buildModelOptions() + '</select>' +
        '<button class="remove-slot" onclick="removeSlot(this, \'genModelSlots\')" title="删除">✕</button>';
    container.appendChild(slot);
    updateSlotLabels("genModelSlots");
}

function addOptModelSlot() {
    var container = document.getElementById("optModelSlots");
    var maxModels = EDITION_INFO.edition === "commercial" ? 4 : 3;
    if (container.querySelectorAll(".model-slot").length >= maxModels) {
        showError("当前版本最多支持" + maxModels + "个模型同时对比");
        return;
    }
    optSlotCount++;
    var slot = document.createElement("div");
    slot.className = "model-slot";
    slot.id = "opt-slot-" + optSlotCount;
    slot.innerHTML = '<span class="slot-label">版本' + (container.querySelectorAll(".model-slot").length + 1) + '</span>' +
        '<select onchange="updateSlotLabels(\'optModelSlots\')">' + buildModelOptions() + '</select>' +
        '<button class="remove-slot" onclick="removeSlot(this, \'optModelSlots\')" title="删除">✕</button>';
    container.appendChild(slot);
    updateSlotLabels("optModelSlots");
}

function removeSlot(btn, containerId) {
    var container = document.getElementById(containerId);
    if (container.querySelectorAll(".model-slot").length <= 2) {
        showError("至少需要2个模型进行对比");
        return;
    }
    btn.closest(".model-slot").remove();
    updateSlotLabels(containerId);
}

function updateSlotLabels(containerId) {
    var container = document.getElementById(containerId);
    container.querySelectorAll(".model-slot").forEach(function(slot, idx) {
        slot.querySelector(".slot-label").textContent = "版本" + (idx + 1);
    });
}

function getSelectedModelIds(containerId) {
    var container = document.getElementById(containerId);
    var selects = container.querySelectorAll("select");
    var ids = [];
    selects.forEach(function(sel) {
        if (sel.value) ids.push(sel.value);
    });
    return ids;
}

function initDefaultSlots() {
    addGenModelSlot();
    addGenModelSlot();
    var genSelects = document.querySelectorAll("#genModelSlots select");
    if (genSelects.length >= 2) {
        genSelects[0].value = "glm-4.7-flash";
        genSelects[1].value = "glm-4-flash-250414";
    }

    addOptModelSlot();
    addOptModelSlot();
    var optSelects = document.querySelectorAll("#optModelSlots select");
    if (optSelects.length >= 2) {
        optSelects[0].value = "glm-4.7-flash";
        optSelects[1].value = "glm-4-flash-250414";
    }

    initReviewModelSlots();
    loadPersistedConfig();
    updateFusionButton();
}

function initReviewModelSlots() {
    var container = document.getElementById("reviewModelSlots");
    if (!container) return;
    var labelNames = ["模型A (主审)", "模型B (副审)"];
    var defaultValues = DEFAULT_MODEL_IDS.length >= 2
        ? [DEFAULT_MODEL_IDS[0], DEFAULT_MODEL_IDS[1]]
        : ["glm-4.7-flash", "glm-4-flash-250414"];

    container.innerHTML = "";
    for (var i = 0; i < 2; i++) {
        var slot = document.createElement("div");
        slot.className = "model-slot";
        slot.innerHTML = '<span class="slot-label">' + labelNames[i] + '</span><select>' + buildModelOptions() + '</select>';
        slot.querySelector("select").value = defaultValues[i];
        container.appendChild(slot);
    }
}

function getReviewModelIds() {
    var container = document.getElementById("reviewModelSlots");
    var selects = container.querySelectorAll("select");
    return [selects[0].value, selects[1].value];
}

function buildCapabilityCards() {
    var taskLabels = { "生成": "gen", "优化": "opt", "审核": "review" };
    var styleSet = {
        "生成": { border: "#2563eb", bg: "#eff6ff", color: "#1d4ed8" },
        "优化": { border: "#7c3aed", bg: "#f5f3ff", color: "#6d28d9" },
        "审核": { border: "#059669", bg: "#ecfdf5", color: "#065f46" },
    };

    Object.entries(taskLabels).forEach(function(entry) {
        var task = entry[0], prefix = entry[1];
        var container = document.getElementById(prefix + "CapabilityCards");
        if (!container) return;
        var s = styleSet[task];

        var localRecommended = LOCAL_MODELS.filter(function(m) {
            return m.recommended_for && m.recommended_for.indexOf(task) >= 0;
        }).slice(0, 2);

        var recommended = ALL_MODELS.filter(function(m) {
            return m.recommended_for && m.recommended_for.indexOf(task) >= 0;
        }).slice(0, 4);

        if (localRecommended.length === 0 && recommended.length === 0) return;

        var html = '<div style="width:100%;font-size:12px;color:#888;margin-bottom:2px">' +
            (task === "生成" ? "🎯" : task === "优化" ? "✏️" : "🔍") + ' 推荐模型 (' + task + ')：</div>';

        if (localRecommended.length > 0) {
            html += localRecommended.map(function(m) {
                return '<span style="display:inline-flex;align-items:center;gap:4px;padding:4px 10px;border:1px solid #059669;border-radius:12px;font-size:11px;cursor:pointer;background:#ecfdf5;color:#065f46;transition:all 0.2s"' +
                    ' title="' + m.description + (m.memory_required ? ' · ' + m.memory_required : '') + ' · 本地部署，数据不外传"' +
                    ' onclick="selectRecommendedModel(\'' + prefix + '\', \'' + m.model_id + '\')">🏠 ' + m.display_name +
                    '<span style="font-size:9px;background:#059669;color:white;padding:1px 5px;border-radius:6px">本地</span>' +
                    (m.chinese_ability >= 5 ? '<span style="font-size:10px">⭐</span>' : '') +
                    '</span>';
            }).join("");
        }

        html += recommended.map(function(m) {
            return '<span style="display:inline-flex;align-items:center;gap:4px;padding:4px 10px;border:1px solid ' + s.border + ';border-radius:12px;font-size:11px;cursor:pointer;background:' + (m.available ? s.bg : '#f9fafb') + ';color:' + (m.available ? s.color : '#999') + ';transition:all 0.2s"' +
                ' title="' + m.description + (m.free_tier ? ' · ' + m.free_tier : '') + (!m.available ? ' · 需配置Key' : '') + '"' +
                ' onclick="selectRecommendedModel(\'' + prefix + '\', \'' + m.model_id + '\')">' + m.display_name +
                (m.is_free ? '<span style="font-size:9px;background:#10b981;color:white;padding:1px 5px;border-radius:6px">免费</span>' : '') +
                (!m.available ? '<span style="font-size:9px;color:#ef4444">🔑</span>' : '') +
                (m.chinese_ability >= 5 ? '<span style="font-size:10px">⭐</span>' : '') +
                '</span>';
        }).join("");

        container.innerHTML = html;
    });
}

function selectRecommendedModel(mode, modelId) {
    var containerId;
    if (mode === "gen") containerId = "genModelSlots";
    else if (mode === "opt") containerId = "optModelSlots";
    else return;

    var container = document.getElementById(containerId);
    var selects = container.querySelectorAll("select");
    for (var i = 0; i < selects.length; i++) {
        if (!selects[i].value) {
            selects[i].value = modelId;
            persistConfig();
            return;
        }
    }
    if (selects.length > 0) {
        selects[selects.length - 1].value = modelId;
        persistConfig();
    }
}

// ========== 审核维度 ==========
function buildModuleCheckboxes() {
    var grid = document.getElementById("reviewModuleGrid");
    if (!grid) return;
    var defaultSet = new Set(DEFAULT_MODULES);
    ALL_MODULES.forEach(function(m) {
        var item = document.createElement("div");
        item.className = "module-item" + (defaultSet.has(m.id) ? " checked" : "");
        item.dataset.moduleId = m.id;
        item.innerHTML = '<span style="font-size:18px">' + m.icon + '</span><div><div style="font-size:13px;font-weight:500">' + m.name + '</div><div style="font-size:11px;color:#888">' + m.description + '</div></div>';
        item.onclick = function() { item.classList.toggle("checked"); };
        grid.appendChild(item);
    });
}

function selectAllModules() {
    document.querySelectorAll("#reviewModuleGrid .module-item").forEach(function(el) { el.classList.add("checked"); });
}
function deselectAllModules() {
    document.querySelectorAll("#reviewModuleGrid .module-item").forEach(function(el) { el.classList.remove("checked"); });
}
function selectDefaultModules() {
    var defaultSet = new Set(DEFAULT_MODULES);
    document.querySelectorAll("#reviewModuleGrid .module-item").forEach(function(el) {
        el.classList.toggle("checked", defaultSet.has(el.dataset.moduleId));
    });
}

// ========== BYOK 供应商管理 ==========
function toggleByokPanel() {
    document.getElementById("byokPanel").classList.toggle("open");
    document.getElementById("byokOverlay").classList.toggle("show");
    if (document.getElementById("byokPanel").classList.contains("open")) {
        refreshConfiguredProviders();
    }
}

function getConfiguredProviders() {
    try {
        return JSON.parse(localStorage.getItem("configured_providers") || "[]");
    } catch (e) {
        return [];
    }
}

function saveConfiguredProviders(providers) {
    localStorage.setItem("configured_providers", JSON.stringify(providers));
}

function refreshConfiguredProviders() {
    var container = document.getElementById("configuredProviders");
    var providers = getConfiguredProviders();

    if (providers.length === 0) {
        container.innerHTML = '<div style="text-align:center;padding:20px;color:#999;font-size:13px;background:#f8fafc;border-radius:8px">尚未配置供应商<br><span style="font-size:11px">点击下方预设快速添加，或自定义供应商</span></div>';
    } else {
        container.innerHTML = providers.map(function(p, idx) {
            return '<div style="padding:12px;background:#f8fafc;border-radius:8px;margin-bottom:8px;border:1px solid #e8ecf0">' +
                '<div style="display:flex;justify-content:space-between;align-items:center">' +
                '<div><div style="font-weight:600;font-size:13px">' + (p.icon || "🔗") + ' ' + p.name + '</div>' +
                '<div style="font-size:11px;color:#888;margin-top:2px">' + (p.model || "默认模型") + '</div></div>' +
                '<div style="display:flex;gap:4px"><span class="status-badge" id="status-' + idx + '" style="font-size:10px;padding:2px 8px;border-radius:10px;background:#f0f0f0;color:#999">未测试</span></div></div>' +
                '<div style="display:flex;gap:6px;margin-top:8px">' +
                '<button class="btn btn-outline btn-sm" onclick="testConnection(' + idx + ')" style="flex:1;padding:4px 8px;font-size:11px">🔌 测试连接</button>' +
                '<button class="btn btn-outline btn-sm" onclick="editProvider(' + idx + ')" style="flex:1;padding:4px 8px;font-size:11px">✏️ 编辑</button>' +
                '<button class="btn btn-outline btn-sm" onclick="deleteProvider(' + idx + ')" style="padding:4px 8px;font-size:11px;color:#ef4444">🗑️</button></div></div>';
        }).join("");
    }

    document.querySelectorAll("#genModelSlots select, #optModelSlots select").forEach(function(sel) {
        var currentValue = sel.value;
        sel.innerHTML = buildModelOptions();
        sel.value = currentValue;
    });
}

function buildPresetGrid() {
    var grid = document.getElementById("presetGrid");
    grid.innerHTML = PROVIDER_PRESETS.map(function(p, idx) {
        return '<div onclick="addProviderFromPreset(' + idx + ')" style="padding:10px;background:#fafbfc;border:1px solid #e8ecf0;border-radius:8px;cursor:pointer;transition:all 0.2s;text-align:center"' +
            ' onmouseover="this.style.borderColor=\'#0f3460\';this.style.background=\'#eef4ff\'"' +
            ' onmouseout="this.style.borderColor=\'#e8ecf0\';this.style.background=\'#fafbfc\'">' +
            '<div style="font-size:20px">' + p.icon + '</div>' +
            '<div style="font-size:12px;font-weight:500;margin-top:4px">' + p.name + '</div>' +
            '<div style="font-size:10px;color:#999;margin-top:2px">' + p.category + '</div></div>';
    }).join("");
}

function addProviderFromPreset(idx) {
    var preset = PROVIDER_PRESETS[idx];
    var providers = getConfiguredProviders();

    var existing = providers.findIndex(function(p) { return p.id === preset.id; });
    if (existing >= 0) {
        showError(preset.name + " 已配置，点击编辑修改");
        return;
    }

    var newProvider = {
        id: preset.id,
        name: preset.name,
        icon: preset.icon,
        base_url: preset.base_url,
        api_key: "",
        model: preset.default_model,
        models: preset.models,
        is_openai_compat: preset.is_openai_compat,
        api_key_url: preset.api_key_url,
    };

    providers.push(newProvider);
    saveConfiguredProviders(providers);
    refreshConfiguredProviders();

    var key = prompt("请输入 " + preset.name + " 的 API Key：\n\n" + preset.description + "\n\n申请地址：" + preset.api_key_url);
    if (key && key.trim()) {
        providers[providers.length - 1].api_key = key.trim();
        saveConfiguredProviders(providers);
        refreshConfiguredProviders();
        showError("✅ " + preset.name + " 配置成功");
    } else {
        providers.pop();
        saveConfiguredProviders(providers);
        refreshConfiguredProviders();
    }
}

function testConnection(idx) {
    var providers = getConfiguredProviders();
    var p = providers[idx];
    var badge = document.getElementById("status-" + idx);

    badge.textContent = "测试中...";
    badge.style.background = "#fef3c7";
    badge.style.color = "#d97706";

    fetch("/api/test-connection", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ base_url: p.base_url, api_key: p.api_key, model: p.model })
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            badge.textContent = "✅ 已连接";
            badge.style.background = "#dcfce7";
            badge.style.color = "#166534";
            showError("✅ " + p.name + " 连接成功！模型: " + data.model);
        } else {
            badge.textContent = "❌ 失败";
            badge.style.background = "#fef2f2";
            badge.style.color = "#dc2626";
            showError("❌ " + p.name + ": " + data.message);
        }
    })
    .catch(function(err) {
        badge.textContent = "❌ 错误";
        badge.style.background = "#fef2f2";
        badge.style.color = "#dc2626";
        showError("测试失败: " + err.message);
    });
}

function editProvider(idx) {
    var providers = getConfiguredProviders();
    var p = providers[idx];
    var newKey = prompt("编辑 " + p.name + " 的 API Key：", p.api_key);
    if (newKey !== null) {
        p.api_key = newKey.trim();
        saveConfiguredProviders(providers);
        refreshConfiguredProviders();
        showError("✅ 已更新");
    }
}

function deleteProvider(idx) {
    var providers = getConfiguredProviders();
    var name = providers[idx].name;
    if (confirm("确定删除 " + name + " 吗？")) {
        providers.splice(idx, 1);
        saveConfiguredProviders(providers);
        refreshConfiguredProviders();
        showError("已删除 " + name);
    }
}

function showCustomProviderForm() {
    document.getElementById("customProviderForm").style.display = "block";
}

function hideCustomProviderForm() {
    document.getElementById("customProviderForm").style.display = "none";
    ["customName", "customBaseUrl", "customModel", "customApiKey"].forEach(function(id) {
        document.getElementById(id).value = "";
    });
}

function saveCustomProvider() {
    var name = document.getElementById("customName").value.trim();
    var baseUrl = document.getElementById("customBaseUrl").value.trim();
    var model = document.getElementById("customModel").value.trim();
    var apiKey = document.getElementById("customApiKey").value.trim();

    if (!name || !baseUrl || !apiKey) {
        showError("请填写名称、API地址和Key");
        return;
    }

    var providers = getConfiguredProviders();
    providers.push({
        id: "custom_" + Date.now(),
        name: name,
        icon: "🔗",
        base_url: baseUrl,
        api_key: apiKey,
        model: model || "default",
        models: [],
        is_openai_compat: true,
    });
    saveConfiguredProviders(providers);
    hideCustomProviderForm();
    refreshConfiguredProviders();
    showError("✅ " + name + " 已添加");
}

function exportConfig() {
    var providers = getConfiguredProviders();
    if (providers.length === 0) {
        showError("没有可导出的配置");
        return;
    }
    var data = JSON.stringify(providers, null, 2);
    var blob = new Blob([data], { type: "application/json" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "文案工作台配置_" + new Date().toISOString().slice(0,10) + ".json";
    a.click();
    URL.revokeObjectURL(url);
    showError("✅ 配置已导出");
}

function importConfig() {
    document.getElementById("importFileInput").click();
}

function handleImportFile(input) {
    var file = input.files[0];
    if (!file) return;
    var reader = new FileReader();
    reader.onload = function(e) {
        try {
            var providers = JSON.parse(e.target.result);
            if (!Array.isArray(providers)) throw new Error("格式错误");
            saveConfiguredProviders(providers);
            refreshConfiguredProviders();
            showError("✅ 已导入 " + providers.length + " 个供应商配置");
        } catch (err) {
            showError("导入失败：文件格式错误");
        }
    };
    reader.readAsText(file);
    input.value = "";
}

function getCustomKeys() {
    var providers = getConfiguredProviders();
    var keys = {};
    providers.forEach(function(p) {
        if (p.api_key && p.id) {
            if (p.models && p.models.length > 0) {
                p.models.forEach(function(model) {
                    keys[model] = p.api_key;
                });
            }
            keys[p.id] = p.api_key;
        }
    });
    return keys;
}

// ========== 生成模式 ==========
function startGenerate() {
    var topic = document.getElementById("genTopic").value.trim();
    var requirements = document.getElementById("genRequirements").value.trim();
    var modelIds = getSelectedModelIds("genModelSlots");

    if (!topic) { showError("请输入写作主题"); return; }
    if (!requirements) { showError("请输入具体要求"); return; }
    if (modelIds.length < 2) { showError("请至少选择2个模型"); return; }

    var wordCount = document.getElementById("genWordCount").value || null;
    var mustInclude = document.getElementById("genMustInclude").value ?
        document.getElementById("genMustInclude").value.split(/[,，]/).map(function(s) { return s.trim(); }).filter(Boolean) : null;
    var mustAvoid = document.getElementById("genMustAvoid").value ?
        document.getElementById("genMustAvoid").value.split(/[,，]/).map(function(s) { return s.trim(); }).filter(Boolean) : null;
    var styleSample = document.getElementById("genStyleSample").value.trim() || null;

    showProgress("正在生成文案...");
    disableBtn("genBtn", true);

    fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            topic: topic, requirements: requirements, model_ids: modelIds,
            custom_keys: getCustomKeys(),
            scene_id: selectedScene.generate || null,
            word_count: wordCount ? parseInt(wordCount) : null,
            must_include: mustInclude,
            must_avoid: mustAvoid,
            style_sample: styleSample,
        })
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        hideProgress();
        disableBtn("genBtn", false);
        if (data.error) { showError(data.error); return; }
        currentVersions = data.versions;
        currentTaskId = data.task_id;
        showComparison(data.versions, "生成结果对比");
        updateFusionButton();
    })
    .catch(function(err) {
        hideProgress();
        disableBtn("genBtn", false);
        showError("生成请求失败: " + err.message);
    });
}

function loadGenerateSample() {
    document.getElementById("genTopic").value = "新能源汽车续航焦虑";
    document.getElementById("genRequirements").value = "面向25-35岁城市白领，语言通俗易懂，避免过于技术化。需要有实际案例支撑观点，结尾给出实用的购车建议。";
    document.getElementById("genWordCount").value = "1500";
    document.getElementById("genMustInclude").value = "比亚迪,特斯拉,宁德时代";
    document.getElementById("genMustAvoid").value = "过于技术化,堆砌参数";
}

// ========== 优化模式 ==========
function startOptimize() {
    var draft = document.getElementById("optDraft").value.trim();
    var requirements = document.getElementById("optRequirements").value.trim();
    var modelIds = getSelectedModelIds("optModelSlots");

    if (!draft) { showError("请粘贴草稿内容"); return; }
    if (!requirements) { showError("请输入优化要求"); return; }
    if (modelIds.length < 2) { showError("请至少选择2个模型"); return; }

    showProgress("正在优化草稿...");
    disableBtn("optBtn", true);

    fetch("/api/optimize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            draft: draft, requirements: requirements, model_ids: modelIds,
            custom_keys: getCustomKeys(),
            scene_id: selectedScene.optimize || null,
        })
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        hideProgress();
        disableBtn("optBtn", false);
        if (data.error) { showError(data.error); return; }
        currentVersions = data.versions;
        currentTaskId = data.task_id;
        showComparison(data.versions, "优化结果对比");
        updateFusionButton();
    })
    .catch(function(err) {
        hideProgress();
        disableBtn("optBtn", false);
        showError("优化请求失败: " + err.message);
    });
}

// ========== 审核模式 ==========
function startReview() {
    var content = document.getElementById("reviewContent").value.trim();
    var modelIds = getReviewModelIds();
    var modelA = modelIds[0];
    var modelB = modelIds[1];
    var moduleIds = getSelectedReviewModules();

    if (!content) { showError("请输入或上传待审核文案"); return; }
    if (!modelA || !modelB) { showError("请选择审核模型"); return; }
    if (modelA === modelB) { showError("模型A和模型B不能相同"); return; }
    if (moduleIds.length === 0) { showError("请至少选择一个审核维度"); return; }

    showProgress("正在审核...");
    disableBtn("reviewBtn", true);

    fetch("/api/review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            content: content, model_a_id: modelA, model_b_id: modelB,
            module_ids: moduleIds,
            scene_id: selectedScene.review || null,
            custom_keys: getCustomKeys(),
        })
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        hideProgress();
        disableBtn("reviewBtn", false);
        if (data.error) { showError(data.error); return; }
        currentTaskId = data.task_id;
        showReviewResult(data.result);
    })
    .catch(function(err) {
        hideProgress();
        disableBtn("reviewBtn", false);
        showError("审核请求失败: " + err.message);
    });
}

function getSelectedReviewModules() {
    return Array.from(document.querySelectorAll("#reviewModuleGrid .module-item.checked"))
        .map(function(el) { return el.dataset.moduleId; });
}

function handleReviewFile(input) {
    var file = input.files[0];
    if (!file) return;
    var formData = new FormData();
    formData.append("file", file);
    fetch("/api/upload", { method: "POST", body: formData })
        .then(function(r) { return r.json(); })
        .then(function(data) {
            if (data.error) { showError(data.error); return; }
            document.getElementById("reviewContent").value = data.content;
        })
        .catch(function(err) { showError("上传失败: " + err.message); });
}

// ========== 对比视图 ==========
function showComparison(versions, title) {
    document.getElementById("comparisonTitle").textContent = title;
    var grid = document.getElementById("comparisonGrid");
    grid.innerHTML = "";
    grid.style.setProperty("--col-count", versions.length);

    versions.forEach(function(v, idx) {
        var card = document.createElement("div");
        card.className = "version-card";
        card.id = "version-" + idx;

        var wordCount = v.content ? v.content.length : 0;
        var readTime = Math.ceil(wordCount / 500);

        card.innerHTML = '<div class="version-header"><div>' +
            '<div class="version-name">' + v.display_name + '</div>' +
            '<div class="version-meta">' + wordCount + '字 · 约' + readTime + '分钟阅读</div>' +
            '</div></div>' +
            '<div class="version-tags">' +
            (v.tags && v.tags.length ? v.tags.map(function(t) { return '<span class="tag">' + t + '</span>'; }).join("") : '<span class="tag" style="background:#f0f0f0;color:#999">暂无标签</span>') +
            '</div>' +
            '<div class="version-content markdown-rendered" id="versionContent-' + idx + '"></div>' +
            '<div class="version-footer">' +
            '<button class="btn btn-outline btn-sm" onclick="selectMainVersion(' + idx + ')">作为主版本</button>' +
            '<button class="btn btn-outline btn-sm" onclick="copyVersion(' + idx + ')">📋 复制</button>' +
            '</div>';
        grid.appendChild(card);

        var contentEl = document.getElementById("versionContent-" + idx);
        if (v.content && v.content.indexOf("[生成失败") !== 0) {
            renderMarkdown(contentEl, v.content);
        } else {
            contentEl.textContent = v.content;
        }
    });

    document.getElementById("comparisonView").classList.add("show");
    document.getElementById("comparisonView").scrollIntoView({ behavior: "smooth" });
    setupSyncScroll();
}

function setupSyncScroll() {
    var contents = document.querySelectorAll(".version-content");
    var syncing = false;
    contents.forEach(function(el) {
        el.addEventListener("scroll", function() {
            if (syncing) return;
            syncing = true;
            var pct = el.scrollTop / (el.scrollHeight - el.clientHeight || 1);
            contents.forEach(function(other) {
                if (other !== el) {
                    other.scrollTop = pct * (other.scrollHeight - other.clientHeight);
                }
            });
            setTimeout(function() { syncing = false; }, 50);
        });
    });
}

function hideComparison() {
    document.getElementById("comparisonView").classList.remove("show");
    document.getElementById("reviewResultView").classList.remove("show");
    document.getElementById("fusionPanel").classList.remove("show");
    currentVersions = [];
}

function showReviewResult(result) {
    var container = document.getElementById("reviewResultContent");
    container.innerHTML = '<div style="margin-bottom:16px;padding:12px;background:#f8fafc;border-radius:8px;font-size:13px">' +
        '<strong>模型A：</strong>' + result.model1_name + ' &nbsp;|&nbsp;' +
        '<strong>模型B：</strong>' + result.model2_name +
        (result.scene_used ? '&nbsp;|&nbsp;<strong>场景：</strong>' + result.scene_used : "") +
        '</div><div id="reviewMarkdown"></div>';
    var mdEl = document.getElementById("reviewMarkdown");
    var fullText = '## 模型A审核结果\n\n' + result.review1 + '\n\n## 模型B审核结果\n\n' + result.review2 + '\n\n## 对比分析\n\n' + result.comparison + '\n\n## 优化后文案\n\n' + result.optimized;
    renderMarkdown(mdEl, fullText);
    document.getElementById("reviewResultView").classList.add("show");
    document.getElementById("reviewResultView").scrollIntoView({ behavior: "smooth" });
}

// ========== 融合 ==========
function updateFusionButton() {
    var fusionBtn = document.getElementById("fusionBtn");
    if (!fusionBtn) return;
    if (currentVersions.length >= 2) {
        fusionBtn.style.display = "inline-flex";
    } else {
        fusionBtn.style.display = "none";
    }
}

function showFusionPanel() {
    var panel = document.getElementById("fusionPanel");
    panel.classList.add("show");

    var isCommercial = EDITION_INFO.edition === "commercial";
    var hintEl = document.getElementById("fusionEditionHint");
    if (hintEl) {
        hintEl.textContent = isCommercial
            ? "商业版 · 高级融合：可精确指定从每个版本吸收的内容"
            : "开源版 · 基础融合：自动吸收所有版本的精华，AI帮你择优融合";
    }

    var sel = document.getElementById("fusionMainVersion");
    sel.innerHTML = "";
    currentVersions.forEach(function(v, idx) {
        var opt = document.createElement("option");
        opt.value = idx;
        opt.textContent = v.display_name;
        sel.appendChild(opt);
    });

    var fusionModel = document.getElementById("fusionModelSelect");
    fusionModel.innerHTML = "";
    ALL_MODELS.filter(function(m) { return m.is_free || getCustomKeys()[m.provider]; }).forEach(function(m) {
        var opt = document.createElement("option");
        opt.value = m.model_id;
        opt.textContent = m.display_name;
        fusionModel.appendChild(opt);
    });

    document.getElementById("instructionList").innerHTML = "";
    
    if (!isCommercial) {
        document.getElementById("fusionInstructions").style.display = "none";
    } else {
        document.getElementById("fusionInstructions").style.display = "block";
        addFusionInstruction();
    }

    panel.scrollIntoView({ behavior: "smooth" });
}

function hideFusionPanel() {
    document.getElementById("fusionPanel").classList.remove("show");
}

function addFusionInstruction() {
    var list = document.getElementById("instructionList");
    var div = document.createElement("div");
    div.className = "fusion-instruction";

    var versionSelect = document.createElement("select");
    versionSelect.innerHTML = '<option value="">选择参考版本...</option>';
    currentVersions.forEach(function(v, idx) {
        var opt = document.createElement("option");
        opt.value = idx;
        opt.textContent = v.display_name;
        versionSelect.appendChild(opt);
    });

    var input = document.createElement("input");
    input.type = "text";
    input.placeholder = "描述要吸收的内容，如：标题和开头、数据部分、结尾";

    var removeBtn = document.createElement("button");
    removeBtn.className = "btn btn-outline btn-sm";
    removeBtn.textContent = "✕";
    removeBtn.onclick = function() { div.remove(); };

    div.appendChild(versionSelect);
    div.appendChild(input);
    div.appendChild(removeBtn);
    list.appendChild(div);
}

function selectMainVersion(idx) {
    document.querySelectorAll(".version-card").forEach(function(c, i) {
        c.classList.toggle("selected", i === idx);
    });
    showFusionPanel();
    document.getElementById("fusionMainVersion").value = idx;
}

function executeFusion() {
    var mainIdx = parseInt(document.getElementById("fusionMainVersion").value);
    var fusionModelId = document.getElementById("fusionModelSelect").value;
    var isCommercial = EDITION_INFO.edition === "commercial";

    if (!fusionModelId) { showError("请选择用于融合的模型"); return; }

    var mainVersion = currentVersions[mainIdx];
    var otherVersions = currentVersions
        .filter(function(_, i) { return i !== mainIdx; })
        .map(function(v) { return { name: v.display_name, content: v.content }; });

    disableBtn("fusionPanel .btn-primary", true);

    // 商业版用高级融合端点，开源版用基础融合端点
    var endpoint = isCommercial ? "/api/fusion" : "/api/fusion/basic";
    var body = {
        main_version_id: mainVersion.model_id,
        main_version_content: mainVersion.content,
        main_version_name: mainVersion.display_name,
        other_versions: otherVersions,
        fusion_model_id: fusionModelId,
        custom_keys: getCustomKeys(),
    };

    // 商业版添加手动融合指令
    if (isCommercial) {
        var instructions = [];
        document.querySelectorAll("#instructionList .fusion-instruction").forEach(function(row) {
            var versionIdx = row.querySelector("select").value;
            var desc = row.querySelector("input").value.trim();
            if (versionIdx !== "" && desc) {
                var versionName = currentVersions[parseInt(versionIdx)].display_name;
                instructions.push("从【" + versionName + "】中吸收：" + desc);
            }
        });
        if (instructions.length === 0) { showError("请至少添加一个融合指令"); disableBtn("fusionPanel .btn-primary", false); return; }
        body.fusion_instructions = instructions;
    }

    fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        disableBtn("fusionPanel .btn-primary", false);
        if (data.error) { showError(data.error); return; }
        var resultDiv = document.getElementById("fusionResult");
        resultDiv.classList.add("show");
        var contentEl = document.getElementById("fusionResultContent");
        renderMarkdown(contentEl, data.fused_content);
        resultDiv.scrollIntoView({ behavior: "smooth" });
    })
    .catch(function(err) {
        disableBtn("fusionPanel .btn-primary", false);
        showError("融合请求失败: " + err.message);
    });
}

function copyFusionResult() {
    var text = document.getElementById("fusionResultContent").innerText;
    navigator.clipboard.writeText(text).then(function() { showError("✅ 已复制到剪贴板"); });
}

function copyVersion(idx) {
    navigator.clipboard.writeText(currentVersions[idx].content).then(function() { showError("✅ 已复制到剪贴板"); });
}

// ========== 工具函数 ==========
function showProgress(text) {
    document.getElementById("progressSection").classList.add("show");
    document.getElementById("progressText").textContent = text;
    document.getElementById("progressBar").style.width = "30%";
}

function hideProgress() {
    document.getElementById("progressSection").classList.remove("show");
}

function disableBtn(selector, disabled) {
    var el = document.querySelector(selector);
    if (el) {
        el.disabled = disabled;
        if (disabled) el.textContent = "处理中...";
    }
}

function showError(msg) {
    var toast = document.getElementById("errorToast");
    var msgEl = document.getElementById("toastMsg");
    msgEl.textContent = msg;
    toast.classList.add("show");
    clearTimeout(showError._timer);
    showError._timer = setTimeout(function() { toast.classList.remove("show"); }, 4000);
}

function hideError() {
    var toast = document.getElementById("errorToast");
    toast.classList.remove("show");
    clearTimeout(showError._timer);
}

// ========== 键盘快捷键 ==========
document.addEventListener("keydown", function(e) {
    if (e.ctrlKey && e.key === "Enter") {
        e.preventDefault();
        if (currentMode === "generate") startGenerate();
        else if (currentMode === "optimize") startOptimize();
        else if (currentMode === "review") startReview();
    }
    if (e.key === "Escape") {
        var panel = document.getElementById("byokPanel");
        if (panel.classList.contains("open")) {
            toggleByokPanel();
        }
    }
});

// ========== 暗黑模式 ==========
function toggleDarkMode() {
    document.body.classList.toggle("dark-mode");
    var isDark = document.body.classList.contains("dark-mode");
    localStorage.setItem("dark_mode", isDark ? "1" : "0");
    document.getElementById("darkModeBtn").textContent = isDark ? "☀️ 明亮模式" : "🌙 暗黑模式";
}

(function() {
    if (localStorage.getItem("dark_mode") === "1") {
        document.body.classList.add("dark-mode");
        document.addEventListener("DOMContentLoaded", function() {
            document.getElementById("darkModeBtn").textContent = "☀️ 明亮模式";
        });
    }
})();

function resetAll() {
    hideComparison();
    hideFusionPanel();
    hideProgress();
    window.scrollTo({ top: 0, behavior: "smooth" });
}

function confirmResetAll() {
    document.getElementById("confirmOverlay").classList.add("show");
}

function doResetAll() {
    document.getElementById("confirmOverlay").classList.remove("show");
    resetAll();
}

function cancelReset() {
    document.getElementById("confirmOverlay").classList.remove("show");
}

// ========== 字数统计 ==========
function updateWordCount(el, countId) {
    var countEl = document.getElementById(countId);
    if (!countEl) return;
    var len = el.value.length;
    countEl.textContent = len + " 字";
    countEl.className = "word-count" + (len > 50000 ? " over" : len > 30000 ? " warn" : "");
}

// ========== 复制所有版本 ==========
function copyAllVersions() {
    if (!currentVersions.length) { showError("没有可复制的版本"); return; }
    var text = currentVersions.map(function(v, i) {
        return "===== " + v.display_name + " =====\n" + v.content;
    }).join("\n\n");
    navigator.clipboard.writeText(text).then(function() { showError("✅ 已复制所有版本到剪贴板"); });
}

function downloadReviewResult(format) {
    if (!currentTaskId) { showError("没有可下载的结果"); return; }
    window.open("/api/download/" + currentTaskId + "/" + format, "_blank");
}

// ========== 品牌配置持久化 ==========
function persistConfig() {
    var config = {
        generate: {
            models: getSelectedModelIds("genModelSlots"),
            scene: selectedScene.generate,
        },
        optimize: {
            models: getSelectedModelIds("optModelSlots"),
            scene: selectedScene.optimize,
        },
        review: {
            models: getReviewModelIds(),
            scene: selectedScene.review,
            modules: getSelectedReviewModules(),
        },
        timestamp: Date.now(),
    };
    localStorage.setItem("copywriting_config", JSON.stringify(config));
}

function loadPersistedConfig() {
    try {
        var saved = JSON.parse(localStorage.getItem("copywriting_config") || "{}");
        if (!saved.timestamp) return;

        if (saved.generate && saved.generate.models && saved.generate.models.length > 0) {
            var genContainer = document.getElementById("genModelSlots");
            genContainer.innerHTML = "";
            saved.generate.models.forEach(function(modelId, idx) {
                addGenModelSlot();
                var select = genContainer.querySelectorAll("select")[idx];
                if (select) select.value = modelId;
            });
        }
        if (saved.generate && saved.generate.scene !== undefined) {
            selectScene("generate", saved.generate.scene);
        }

        if (saved.optimize && saved.optimize.models && saved.optimize.models.length > 0) {
            var optContainer = document.getElementById("optModelSlots");
            optContainer.innerHTML = "";
            saved.optimize.models.forEach(function(modelId, idx) {
                addOptModelSlot();
                var select = optContainer.querySelectorAll("select")[idx];
                if (select) select.value = modelId;
            });
        }
        if (saved.optimize && saved.optimize.scene !== undefined) {
            selectScene("optimize", saved.optimize.scene);
        }

        if (saved.review && saved.review.models && saved.review.models.length >= 2) {
            var revContainer = document.getElementById("reviewModelSlots");
            var revSelects = revContainer.querySelectorAll("select");
            if (revSelects.length >= 2) {
                revSelects[0].value = saved.review.models[0];
                revSelects[1].value = saved.review.models[1];
            }
        }
        if (saved.review && saved.review.scene !== undefined) {
            selectScene("review", saved.review.scene);
        }
        if (saved.review && saved.review.modules && saved.review.modules.length > 0) {
            var moduleSet = new Set(saved.review.modules);
            document.querySelectorAll("#reviewModuleGrid .module-item").forEach(function(el) {
                el.classList.toggle("checked", moduleSet.has(el.dataset.moduleId));
            });
        }
    } catch (e) {
        // localStorage 不可用或数据损坏
    }
}

function autoPersistOnChange() {
    document.querySelectorAll("#genModelSlots, #optModelSlots").forEach(function(container) {
        container.addEventListener("change", function() { persistConfig(); });
    });
    document.querySelectorAll("#genSceneSelector, #optSceneSelector, #reviewSceneSelector").forEach(function(container) {
        container.addEventListener("click", function() { setTimeout(persistConfig, 100); });
    });
    document.getElementById("reviewModelSlots") && document.getElementById("reviewModelSlots").addEventListener("change", function() { persistConfig(); });
    document.getElementById("reviewModuleGrid") && document.getElementById("reviewModuleGrid").addEventListener("click", function() { setTimeout(persistConfig, 100); });
}