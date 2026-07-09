#!/usr/bin/env python3
"""
文案工作台 - 模型配置
支持内置免费模型 + BYOK（用户自带API Key）
优先中文场景优化
"""

import os

# ========== API Base URLs ==========
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
ZHIPU_BASE = "https://open.bigmodel.cn/api/paas/v4"
DASHSCOPE_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEEPSEEK_BASE = "https://api.deepseek.com/v1"

# ========== 内置免费模型（无需用户配置Key） ==========
# 这些模型使用平台预置的免费额度，用户开箱即用
BUILTIN_FREE_MODELS = [
    {
        "provider": "zhipu",
        "model_id": "glm-4.7-flash",
        "display_name": "智谱 GLM-4.7-Flash",
        "short_name": "GLM-4.7",
        "base_url": ZHIPU_BASE,
        "api_key_env": "ZHIPU_API_KEY",
        "api_key": os.environ.get("ZHIPU_API_KEY", ""),
        "is_free": True,
        "free_tier": "永久免费",
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化", "审核"],
        "description": "智谱最新免费模型，中文能力强，200K上下文",
    },
    {
        "provider": "zhipu",
        "model_id": "glm-4-flash-250414",
        "display_name": "智谱 GLM-4-Flash",
        "short_name": "GLM-4",
        "base_url": ZHIPU_BASE,
        "api_key_env": "ZHIPU_API_KEY",
        "api_key": os.environ.get("ZHIPU_API_KEY", ""),
        "is_free": True,
        "free_tier": "永久免费",
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化", "审核"],
        "description": "智谱经典免费模型，支持128K长上下文",
    },
]

# ========== 需要用户自带Key的模型（BYOK） ==========
# 用户在前端配置自己的API Key后可以使用
BYOK_MODELS = [
    # --- OpenRouter 免费模型 ---
    {
        "provider": "openrouter",
        "model_id": "deepseek/deepseek-chat-v3-0324:free",
        "display_name": "DeepSeek V3 (免费)",
        "short_name": "DeepSeek",
        "base_url": OPENROUTER_BASE,
        "api_key_env": "OPENROUTER_API_KEY",
        "api_key": os.environ.get("OPENROUTER_API_KEY", ""),
        "is_free": True,
        "free_tier": "OpenRouter免费",
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化", "审核"],
        "description": "中文能力极强，OpenRouter免费接入",
    },
    {
        "provider": "openrouter",
        "model_id": "qwen/qwen-2.5-72b-instruct:free",
        "display_name": "Qwen 2.5 72B (免费)",
        "short_name": "Qwen 72B",
        "base_url": OPENROUTER_BASE,
        "api_key_env": "OPENROUTER_API_KEY",
        "api_key": os.environ.get("OPENROUTER_API_KEY", ""),
        "is_free": True,
        "free_tier": "OpenRouter免费",
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化", "审核"],
        "description": "阿里通义开源版，中文能力顶级",
    },
    {
        "provider": "openrouter",
        "model_id": "google/gemini-2.0-flash-exp:free",
        "display_name": "Gemini 2.0 Flash (免费)",
        "short_name": "Gemini",
        "base_url": OPENROUTER_BASE,
        "api_key_env": "OPENROUTER_API_KEY",
        "api_key": os.environ.get("OPENROUTER_API_KEY", ""),
        "is_free": True,
        "free_tier": "OpenRouter免费",
        "chinese_ability": 4,
        "recommended_for": ["生成", "审核"],
        "description": "Google Gemini，长文本处理能力强",
    },
    # --- OpenRouter 付费模型（用户自带Key） ---
    {
        "provider": "openrouter",
        "model_id": "anthropic/claude-sonnet-4",
        "display_name": "Claude Sonnet 4",
        "short_name": "Claude",
        "base_url": OPENROUTER_BASE,
        "api_key_env": "OPENROUTER_API_KEY",
        "api_key": os.environ.get("OPENROUTER_API_KEY", ""),
        "is_free": False,
        "free_tier": None,
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化"],
        "description": "文笔最自然，AI味最少，适合正文撰写",
    },
    {
        "provider": "openrouter",
        "model_id": "openai/gpt-4o",
        "display_name": "GPT-4o",
        "short_name": "GPT-4o",
        "base_url": OPENROUTER_BASE,
        "api_key_env": "OPENROUTER_API_KEY",
        "api_key": os.environ.get("OPENROUTER_API_KEY", ""),
        "is_free": False,
        "free_tier": None,
        "chinese_ability": 4,
        "recommended_for": ["生成", "优化"],
        "description": "标题/广告语强项，更有冲击力",
    },
    # --- 智谱付费模型 ---
    {
        "provider": "zhipu",
        "model_id": "glm-4-plus",
        "display_name": "智谱 GLM-4 Plus",
        "short_name": "GLM-4+",
        "base_url": ZHIPU_BASE,
        "api_key_env": "ZHIPU_API_KEY",
        "api_key": os.environ.get("ZHIPU_API_KEY", ""),
        "is_free": False,
        "free_tier": None,
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化", "审核"],
        "description": "智谱旗舰版，中文理解能力最强",
    },
    # --- 阿里通义（DashScope） ---
    {
        "provider": "dashscope",
        "model_id": "qwen-max",
        "display_name": "通义千问 Max",
        "short_name": "Qwen-Max",
        "base_url": DASHSCOPE_BASE,
        "api_key_env": "DASHSCOPE_API_KEY",
        "api_key": os.environ.get("DASHSCOPE_API_KEY", ""),
        "is_free": False,
        "free_tier": None,
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化"],
        "description": "阿里通义旗舰，广告文案能力强",
    },
    # --- DeepSeek 官方 ---
    {
        "provider": "deepseek",
        "model_id": "deepseek-chat",
        "display_name": "DeepSeek Chat (官方)",
        "short_name": "DeepSeek",
        "base_url": DEEPSEEK_BASE,
        "api_key_env": "DEEPSEEK_API_KEY",
        "api_key": os.environ.get("DEEPSEEK_API_KEY", ""),
        "is_free": False,
        "free_tier": None,
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化", "审核"],
        "description": "DeepSeek官方API，性价比高",
    },
]

# 合并所有模型
ALL_MODELS = BUILTIN_FREE_MODELS + BYOK_MODELS

# ========== 本地部署模型（无需API Key）==========
# 企业私有部署场景，数据不出本地
# base_url 使用 OLLAMA_BASE_URL 环境变量，支持 Docker 等不同部署环境
# ⚠️ Docker 部署注意：在容器内 localhost 指向容器自身，需设置为 http://ollama:11434/v1
_LOCAL_OLLAMA_BASE = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1")

LOCAL_MODELS = [
    {
        "provider": "ollama",
        "model_id": "qwen2.5:72b",
        "display_name": "Qwen 2.5 72B (本地)",
        "short_name": "Qwen本地",
        "base_url": _LOCAL_OLLAMA_BASE,
        "api_key": "",
        "api_key_env": None,
        "is_free": True,
        "is_local": True,
        "free_tier": "本地部署",
        "chinese_ability": 5,
        "recommended_for": ["生成", "优化", "审核"],
        "description": "阿里通义千问，本地部署，数据完全不外传",
        "memory_required": "约8GB显存",
    },
    {
        "provider": "ollama",
        "model_id": "llama3:70b",
        "display_name": "Llama 3 70B (本地)",
        "short_name": "Llama本地",
        "base_url": _LOCAL_OLLAMA_BASE,
        "api_key": "",
        "api_key_env": None,
        "is_free": True,
        "is_local": True,
        "free_tier": "本地部署",
        "chinese_ability": 4,
        "recommended_for": ["生成", "优化", "审核"],
        "description": "Meta开源大模型，本地部署",
        "memory_required": "约16GB显存",
    },
    {
        "provider": "ollama",
        "model_id": "deepseek-coder:33b",
        "display_name": "DeepSeek Coder 33B (本地)",
        "short_name": "Coder本地",
        "base_url": _LOCAL_OLLAMA_BASE,
        "api_key": "",
        "api_key_env": None,
        "is_free": True,
        "is_local": True,
        "free_tier": "本地部署",
        "chinese_ability": 4,
        "recommended_for": ["优化", "审核"],
        "description": "代码能力强的本地模型",
        "memory_required": "约12GB显存",
    },
    {
        "provider": "ollama",
        "model_id": "mistral:7b",
        "display_name": "Mistral 7B (本地)",
        "short_name": "Mistral本地",
        "base_url": _LOCAL_OLLAMA_BASE,
        "api_key": "",
        "api_key_env": None,
        "is_free": True,
        "is_local": True,
        "free_tier": "本地部署",
        "chinese_ability": 3,
        "recommended_for": ["生成", "优化"],
        "description": "轻量级本地模型，内存需求低",
        "memory_required": "约4GB显存",
    },
]

# 本地模型供应商预设
LOCAL_PROVIDER_PRESET = {
    "id": "ollama_local",
    "name": "本地模型 (Ollama)",
    "icon": "🏠",
    "base_url": _LOCAL_OLLAMA_BASE,
    "api_key_hint": "留空即可",
    "api_key_url": "https://ollama.com/download",
    "default_model": os.environ.get("OLLAMA_DEFAULT_MODEL", "qwen2.5:72b"),
    "models": [m["model_id"] for m in LOCAL_MODELS],
    "is_openai_compat": True,
    "description": "本地部署的 Ollama 模型，数据完全不外传，适合企业内部使用",
    "category": "本地部署",
}

# ========== 默认配置 ==========
# 默认使用两个智谱免费模型进行交叉比对
DEFAULT_MODEL_IDS = ["glm-4.7-flash", "glm-4-flash-250414"]

DEFAULT_MODULES = ["ai_detect", "typo_check", "grammar_check", "polish"]
DEFAULT_SCENE = None

# 生成模式默认选择的模型数量
DEFAULT_GENERATE_MODEL_COUNT = 3

# ========== 离线模式配置 ==========
# 当 ONLY_LOCAL_MODE = True 时，系统强制使用本地模型，不允许调用云端API
ONLY_LOCAL_MODE = os.environ.get("ONLY_LOCAL_MODE", "false").lower() == "true"

# 本地模型（Ollama）的默认配置
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1")
OLLAMA_DEFAULT_MODEL = os.environ.get("OLLAMA_DEFAULT_MODEL", "qwen2.5:72b")

# 版本号
APP_VERSION = "1.1.0"

# ========== 请求配置 ==========
TIMEOUT = 300
MAX_RETRIES = 3


def get_model_by_id(model_id):
    """根据model_id查找模型配置（搜索所有模型分类）"""
    for m in ALL_MODELS:
        if m["model_id"] == model_id:
            return m
    # 搜索本地模型
    for m in LOCAL_MODELS:
        if m["model_id"] == model_id:
            return m
    return None


def is_local_model(model_id):
    """判断是否为本地模型"""
    for m in LOCAL_MODELS:
        if m["model_id"] == model_id:
            return True
    return False


def get_model_config(model_id, custom_api_key=None):
    """
    获取模型调用配置
    Args:
        model_id: 模型ID
        custom_api_key: 用户自定义API Key（BYOK模式，优先级高于环境变量）
    """
    m = get_model_by_id(model_id)
    if m is None:
        return None

    # 本地模型：不需要API Key
    if m.get("is_local", False):
        return {
            "base_url": m["base_url"],
            "api_key": "",  # 本地模型不需要Key
            "model": m["model_id"],
            "provider": m["provider"],
            "is_local": True,
        }

    # BYOK模式：用户传入的Key优先
    api_key = custom_api_key or m["api_key"]

    return {
        "base_url": m["base_url"],
        "api_key": api_key,
        "model": m["model_id"],
        "provider": m["provider"],
    }


def get_models_for_template():
    """获取前端展示的模型列表"""
    result = []
    for m in ALL_MODELS:
        result.append({
            "model_id": m["model_id"],
            "display_name": m["display_name"],
            "short_name": m["short_name"],
            "provider": m["provider"],
            "is_free": m["is_free"],
            "free_tier": m.get("free_tier"),
            "chinese_ability": m.get("chinese_ability", 3),
            "recommended_for": m.get("recommended_for", []),
            "description": m.get("description", ""),
            "available": bool(m["api_key"]),  # 环境变量中是否有Key
        })
    return result


def get_free_models_for_template():
    """获取可用的免费模型列表（开箱即用）"""
    result = []
    for m in BUILTIN_FREE_MODELS:
        result.append({
            "model_id": m["model_id"],
            "display_name": m["display_name"],
            "short_name": m["short_name"],
            "provider": m["provider"],
            "is_free": True,
            "free_tier": m.get("free_tier"),
            "chinese_ability": m.get("chinese_ability", 3),
            "recommended_for": m.get("recommended_for", []),
            "description": m.get("description", ""),
            "available": bool(m["api_key"]),
        })
    return result


def get_local_models_for_template():
    """获取本地模型列表"""
    result = []
    for m in LOCAL_MODELS:
        result.append({
            "model_id": m["model_id"],
            "display_name": m["display_name"],
            "short_name": m["short_name"],
            "provider": m["provider"],
            "is_free": True,
            "is_local": True,
            "free_tier": m.get("free_tier", "本地部署"),
            "chinese_ability": m.get("chinese_ability", 3),
            "recommended_for": m.get("recommended_for", []),
            "description": m.get("description", ""),
            "memory_required": m.get("memory_required", ""),
            "available": True,  # 本地模型始终可用（假设服务已启动）
        })
    return result


def get_models_by_capability(capability):
    """
    根据能力推荐模型
    Args:
        capability: "生成" | "优化" | "审核"
    """
    result = []
    for m in ALL_MODELS:
        if capability in m.get("recommended_for", []):
            result.append({
                "model_id": m["model_id"],
                "display_name": m["display_name"],
                "short_name": m["short_name"],
                "is_free": m["is_free"],
                "is_local": m.get("is_local", False),
                "chinese_ability": m.get("chinese_ability", 3),
                "available": bool(m["api_key"]),
            })
    # 本地模型也加入
    for m in LOCAL_MODELS:
        if capability in m.get("recommended_for", []):
            result.append({
                "model_id": m["model_id"],
                "display_name": m["display_name"],
                "short_name": m["short_name"],
                "is_free": True,
                "is_local": True,
                "chinese_ability": m.get("chinese_ability", 3),
                "available": True,
            })
    # 按中文能力排序
    result.sort(key=lambda x: x["chinese_ability"], reverse=True)
    return result


# ============================================================================
# 供应商预设库（类似 CC Switch 的 Provider Presets）
# ============================================================================

PROVIDER_PRESETS = [
    {
        "id": "zhipu",
        "name": "智谱 AI",
        "icon": "🇨🇳",
        "base_url": ZHIPU_BASE,
        "api_key_hint": "xxx.xxx",
        "api_key_url": "https://open.bigmodel.cn/usercenter/proj-mgmt/apikeys",
        "default_model": "glm-4.7-flash",
        "models": ["glm-4.7-flash", "glm-4-flash-250414", "glm-4.7-flashx", "glm-4-plus", "glm-4.7"],
        "is_openai_compat": True,
        "description": "GLM-4系列，中文能力强，4.7-Flash永久免费",
        "category": "国内免费",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "icon": "🌐",
        "base_url": OPENROUTER_BASE,
        "api_key_hint": "sk-or-v1-...",
        "api_key_url": "https://openrouter.ai/settings/keys",
        "default_model": "deepseek/deepseek-chat-v3-0324:free",
        "models": [
            "deepseek/deepseek-chat-v3-0324:free",
            "qwen/qwen-2.5-72b-instruct:free",
            "google/gemini-2.0-flash-exp:free",
            "anthropic/claude-sonnet-4",
            "openai/gpt-4o",
        ],
        "is_openai_compat": True,
        "description": "一个Key接入50+模型，含多款免费模型",
        "category": "聚合平台",
    },
    {
        "id": "deepseek",
        "name": "DeepSeek 官方",
        "icon": "🔬",
        "base_url": DEEPSEEK_BASE,
        "api_key_hint": "sk-...",
        "api_key_url": "https://platform.deepseek.com/api_keys",
        "default_model": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "is_openai_compat": True,
        "description": "DeepSeek官方API，性价比高",
        "category": "国内免费",
    },
    {
        "id": "dashscope",
        "name": "阿里通义 DashScope",
        "icon": "☁️",
        "base_url": DASHSCOPE_BASE,
        "api_key_hint": "sk-...",
        "api_key_url": "https://dashscope.console.aliyun.com/apiKey",
        "default_model": "qwen-max",
        "models": ["qwen-max", "qwen-plus", "qwen-turbo", "qwen-long"],
        "is_openai_compat": True,
        "description": "通义千问系列，广告文案能力强",
        "category": "国内付费",
    },
    {
        "id": "nvidia",
        "name": "NVIDIA NIM",
        "icon": "🟢",
        "base_url": NVIDIA_BASE,
        "api_key_hint": "nvapi-...",
        "api_key_url": "https://build.nvidia.com/explore/discover",
        "default_model": "meta/llama-3.3-70b-instruct",
        "models": ["meta/llama-4-maverick-17b-128e-instruct", "meta/llama-3.3-70b-instruct", "mistralai/mixtral-8x7b-instruct-v0.1"],
        "is_openai_compat": True,
        "description": "Llama/Mistral等开源模型，有免费额度",
        "category": "海外免费",
    },
    {
        "id": "siliconflow",
        "name": "硅基流动 SiliconFlow",
        "icon": "🔶",
        "base_url": "https://api.siliconflow.cn/v1",
        "api_key_hint": "sk-...",
        "api_key_url": "https://cloud.siliconflow.cn/account/ak",
        "default_model": "Qwen/Qwen2.5-72B-Instruct",
        "models": ["Qwen/Qwen2.5-72B-Instruct", "deepseek-ai/DeepSeek-V3", "THUDM/glm-4-9b-chat"],
        "is_openai_compat": True,
        "description": "国产推理平台，Qwen/DeepSeek/GLM均有免费额度",
        "category": "国内免费",
    },
    {
        "id": "volcengine",
        "name": "火山引擎（豆包）",
        "icon": "🔥",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "api_key_hint": "...",
        "api_key_url": "https://console.volcengine.com/ark/region:ark+cn-beijing/api",
        "default_model": "ep-20241215144829-hzprk",
        "models": [],
        "is_openai_compat": True,
        "description": "字节跳动豆包大模型，有免费额度",
        "category": "国内免费",
    },
    {
        "id": "minimax",
        "name": "MiniMax",
        "icon": "🤖",
        "base_url": "https://api.minimax.chat/v1",
        "api_key_hint": "...",
        "api_key_url": "https://platform.minimaxi.com/user-center/basic-information/interface-key",
        "default_model": "abab6.5s-chat",
        "models": ["abab6.5s-chat", "abab6.5g-chat", "abab6.5t-chat"],
        "is_openai_compat": True,
        "description": "MiniMax大模型，适合对话生成",
        "category": "国内付费",
    },
    {
        "id": "moonshot",
        "name": "月之暗面 Kimi",
        "icon": "🌙",
        "base_url": "https://api.moonshot.cn/v1",
        "api_key_hint": "sk-...",
        "api_key_url": "https://platform.moonshot.cn/console/api-keys",
        "default_model": "moonshot-v1-8k",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"],
        "is_openai_compat": True,
        "description": "Kimi大模型，长文本处理能力强",
        "category": "国内付费",
    },
    {
        "id": "ollama",
        "name": "Ollama（本地）",
        "icon": "🏠",
        "base_url": _LOCAL_OLLAMA_BASE,
        "api_key_hint": "留空即可",
        "api_key_url": "",
        "default_model": os.environ.get("OLLAMA_DEFAULT_MODEL", "qwen2.5:72b"),
        "models": [],
        "is_openai_compat": True,
        "description": "本地运行的开源模型，无需API Key",
        "category": "本地部署",
    },
]
