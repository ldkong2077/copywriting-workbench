#!/usr/bin/env python3
"""
文案工作台 - Web界面
支持三种模式：生成、优化、审核
支持BYOK（用户自带API Key）
"""

import os
import json
import logging
import uuid
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from flask import Flask, render_template, request, jsonify, send_file, g
from werkzeug.utils import secure_filename

from text_review import (
    run_full_pipeline, extract_text_from_docx,
    build_result_docx, parallel_generate, parallel_optimize,
    tag_all_versions, fusion_generate,
)
from db import (
    init_db, create_user, authenticate_user, get_user_by_api_key,
    create_api_key, get_user_api_keys, revoke_api_key,
    log_usage, log_audit, check_and_update_quota, get_user_usage_summary,
)
from config import (
    DEFAULT_MODEL_IDS, DEFAULT_MODULES, DEFAULT_SCENE,
    get_models_for_template, get_free_models_for_template, get_local_models_for_template,
    get_model_by_id, get_model_config, is_local_model,
    get_models_by_capability, PROVIDER_PRESETS, LOCAL_PROVIDER_PRESET,
    ONLY_LOCAL_MODE,
)
from prompts import (
    get_modules_metadata,
    get_scenes_metadata,
)
from license_manager import (
    check_feature, get_current_edition_info,
    get_feature_matrix_for_display, load_license,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    encoding='utf-8'
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent
UPLOAD_FOLDER = BASE_DIR / "uploads"
RESULT_FOLDER = BASE_DIR / "results"

UPLOAD_FOLDER.mkdir(exist_ok=True)
RESULT_FOLDER.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {"txt", "docx", "pdf", "png", "jpg", "jpeg"}

app = Flask(__name__)

# 安全加固：检测并更换弱默认密钥
_secret = os.environ.get("FLASK_SECRET_KEY", "")
if not _secret or _secret == "text-review-secret-key-change-me" or len(_secret) < 32:
    import secrets
    _secret = secrets.token_hex(32)
    logger.warning("[安全] FLASK_SECRET_KEY 为默认值或过短，已随机生成。请在生产环境中设置安全的密钥。")
app.secret_key = _secret

app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)


# ============================================================================
# 审计日志中间件
# ============================================================================

@app.before_request
def before_request():
    """为每个请求生成追踪ID并记录审计日志"""
    g.request_id = str(uuid.uuid4())[:8]
    g.request_time = datetime.now()

    # 审计日志（生产环境应写入文件或数据库）
    audit_log = {
        "request_id": g.request_id,
        "timestamp": datetime.now().isoformat(),
        "method": request.method,
        "path": request.path,
        "remote_addr": request.remote_addr,
        "user_agent": request.user_agent.string[:100] if request.user_agent else "",
    }

    # 不记录静态资源和健康检查
    if not request.path.startswith("/static") and request.path != "/api/health":
        # 脱敏处理：移除敏感信息
        safe_log = dict(audit_log)
        if request.is_json:
            body = request.get_json(silent=True)
            if body:
                safe_body = {k: ("***" if "key" in k.lower() or "password" in k.lower() else v)
                            for k, v in (body or {}).items()}
                safe_log["body_preview"] = str(safe_body)[:200]

        logger.info(f"[{g.request_id}] {request.method} {request.path} from {request.remote_addr}")

    # ONLY_LOCAL_MODE 检查：拦截使用云模型的请求（商业版功能）
    if ONLY_LOCAL_MODE and check_feature("only_local_mode") and request.is_json:
        body = request.get_json(silent=True)
        if body:
            # 检查所有可能的模型ID字段
            model_id_fields = ["model_id", "model_a_id", "model_b_id", "fusion_model_id"]
            for field in model_id_fields:
                mid = body.get(field)
                if mid and not is_local_model(mid):
                    return jsonify({"error": f"离线模式已启用，不允许使用云端模型: {mid}"}), 403
            # 检查 model_ids 列表
            model_ids = body.get("model_ids", [])
            if isinstance(model_ids, list):
                for mid in model_ids:
                    if not is_local_model(mid):
                        return jsonify({"error": f"离线模式已启用，不允许使用云端模型: {mid}"}), 403


@app.after_request
def after_request(response):
    """记录响应状态并添加安全响应头"""
    if hasattr(g, "request_id"):
        duration = (datetime.now() - g.request_time).total_seconds() * 1000
        response.headers["X-Response-Time-ms"] = f"{duration:.0f}"
        logger.info(f"[{g.request_id}] {request.method} {request.path} - {response.status_code} ({duration:.0f}ms)")

    # 安全响应头
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "connect-src 'self'"
    )
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

    return response


# ============================================================================
# 全局错误处理
# ============================================================================

@app.errorhandler(404)
def not_found(error):
    """处理404错误"""
    return make_error_response("请求的资源不存在", 404)


@app.errorhandler(500)
def internal_error(error):
    """处理500错误"""
    logger.exception(f"[{getattr(g, 'request_id', 'unknown')}] 服务器内部错误")
    return make_error_response("服务器内部错误", 500)


# ============================================================================
# 速率限制（可选，生产环境建议启用）
# ============================================================================
try:
    from flask_limiter import Limiter
    from flask_limiter.util import get_remote_address

    limiter = Limiter(
        app=app,
        key_func=get_remote_address,
        default_limits=["200 per day", "50 per hour"],
        storage_uri="memory://",  # 生产环境应使用 Redis
    )
    logger.info("[限流] Flask-Limiter 已启用")

except ImportError:
    logger.warning("[限流] flask-limiter 未安装，速率限制功能不可用。运行: pip install flask-limiter")
    limiter = None


def rate_limit(limit_string):
    """条件限流装饰器：商业版且limiter可用时生效，否则为空操作"""
    def decorator(f):
        if limiter and check_feature("rate_limiting"):
            return limiter.limit(limit_string)(f)
        return f
    return decorator


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def sanitize_input(text, max_length=50000):
    """
    输入清洗：去除首尾空白、截断超长输入、移除空字节
    Args:
        text: 待清洗的文本
        max_length: 最大允许长度，默认50000
    Returns:
        清洗后的字符串
    """
    if not isinstance(text, str):
        return ""
    text = text.strip()
    text = text.replace("\x00", "")
    if len(text) > max_length:
        text = text[:max_length]
    return text


def validate_model_id(model_id):
    """
    验证模型ID是否在已知模型列表中，防止注入
    Args:
        model_id: 待验证的模型ID
    Returns:
        (bool, str): (是否有效, 错误信息)
    """
    if not isinstance(model_id, str) or not model_id.strip():
        return False, "模型ID不能为空"
    # 检查是否包含可疑字符
    if any(c in model_id for c in (";", "&", "|", "`", "$", "(", ")", "{", "}", "<", ">", "\n", "\r", "\x00")):
        return False, f"模型ID包含非法字符: {model_id}"
    # 检查是否在已知模型列表中
    if get_model_by_id(model_id):
        return True, ""
    return False, f"未找到模型: {model_id}"


# ============================================================================
# 统一响应格式
# ============================================================================

def make_error_response(message, status_code, details=None):
    """统一错误响应格式"""
    return jsonify({
        "error": message,
        "status": status_code,
        "details": details,
        "request_id": getattr(g, "request_id", None),
        "timestamp": datetime.now().isoformat(),
    }), status_code


def make_success_response(data, message="success"):
    """统一成功响应格式"""
    return jsonify({
        "success": True,
        "message": message,
        "data": data,
        "request_id": getattr(g, "request_id", None),
        "timestamp": datetime.now().isoformat(),
    })


def resolve_model_config(model_id, custom_keys):
    """
    解析模型配置，支持BYOK和本地模型
    Args:
        model_id: 模型ID
        custom_keys: 用户自定义Key字典，支持两种格式：
            - {"provider_id": "api_key"} (新格式)
            - {"provider": "api_key"} (旧格式)
    Returns:
        模型配置字典
    """
    model_info = get_model_by_id(model_id)

    if model_info:
        # 本地模型：不需要API Key
        if model_info.get("is_local", False):
            config = get_model_config(model_id)
            return config, None

        # 内置模型：查找对应的Key
        custom_key = None
        if custom_keys:
            custom_key = custom_keys.get(model_info["provider"]) or custom_keys.get(model_id)
        config = get_model_config(model_id, custom_api_key=custom_key)

        if not config:
            return None, f"模型配置获取失败: {model_id}"
        if not config["api_key"]:
            return None, f"未配置 {model_info['display_name']} 的API Key"

        return config, None
    else:
        # 自定义模型：从 custom_keys 中查找（model_id 作为 key）
        if custom_keys and model_id in custom_keys:
            # 尝试从所有供应商中查找 base_url
            from config import PROVIDER_PRESETS
            for preset in PROVIDER_PRESETS:
                if model_id in preset.get("models", []):
                    return {
                        "base_url": preset["base_url"],
                        "api_key": custom_keys[model_id],
                        "model": model_id,
                        "provider": preset["id"],
                    }, None

            # 如果找不到预设，尝试从 model_id 推断
            return {
                "base_url": "",  # 需要用户提供
                "api_key": custom_keys[model_id],
                "model": model_id,
                "provider": "custom",
            }, None

        return None, f"未找到模型: {model_id}"


# ============================================================================
# 页面路由
# ============================================================================

@app.route("/")
def index():
    edition_info = get_current_edition_info()
    return render_template("index.html",
                           models=get_models_for_template(),
                           free_models=get_free_models_for_template(),
                           local_models=get_local_models_for_template(),
                           modules=get_modules_metadata(),
                           scenes=get_scenes_metadata(),
                           provider_presets=PROVIDER_PRESETS + [LOCAL_PROVIDER_PRESET],
                           default_model_ids=DEFAULT_MODEL_IDS,
                           default_modules=DEFAULT_MODULES,
                           default_scene=DEFAULT_SCENE or "",
                           edition_info=edition_info,
                           feature_matrix=get_feature_matrix_for_display())


# ============================================================================
# 配置API
# ============================================================================

@app.route("/api/models")
def api_models():
    """获取所有可用模型"""
    return jsonify({"models": get_models_for_template()})


@app.route("/api/models/free")
def api_free_models():
    """获取免费模型"""
    return jsonify({"models": get_free_models_for_template()})


@app.route("/api/models/recommended/<capability>")
def api_recommended_models(capability):
    """根据能力推荐模型"""
    return jsonify({"models": get_models_by_capability(capability)})


@app.route("/api/modules")
def api_modules():
    return jsonify({"modules": get_modules_metadata()})


@app.route("/api/scenes")
def api_scenes():
    return jsonify({"scenes": get_scenes_metadata()})


@app.route("/api/providers")
def api_providers():
    """获取供应商预设列表"""
    return jsonify({"providers": PROVIDER_PRESETS})


@app.route("/api/test-connection", methods=["POST"])
def api_test_connection():
    """
    测试模型连接
    Request body:
    {
        "base_url": "https://...",
        "api_key": "sk-...",
        "model": "glm-4-flash"
    }
    """
    import requests as req

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    base_url = sanitize_input(data.get("base_url", ""), max_length=500)
    api_key = sanitize_input(data.get("api_key", ""), max_length=200)
    model = sanitize_input(data.get("model", ""), max_length=100)

    if not base_url:
        return jsonify({"error": "API地址不能为空"}), 400

    # 本地模型（localhost）允许空API Key
    is_localhost = base_url.startswith("http://localhost") or base_url.startswith("http://127.0.0.1")
    if not api_key and not is_localhost:
        return jsonify({"error": "API Key不能为空"}), 400

    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "你好"}],
        "max_tokens": 10,
    }

    try:
        session = req.Session()
        session.trust_env = False
        response = session.post(url, headers=headers, json=payload, timeout=30)

        if response.status_code == 200:
            result = response.json()
            usage = result.get("usage", {})
            return jsonify({
                "success": True,
                "message": "连接成功！",
                "model": result.get("model", model),
                "usage": usage,
            })
        else:
            error_text = response.text[:200]
            try:
                error_json = response.json()
                error_msg = error_json.get("error", {}).get("message", error_text)
            except Exception:
                error_msg = error_text
            return jsonify({
                "success": False,
                "message": f"连接失败 (HTTP {response.status_code}): {error_msg}",
            })

    except req.exceptions.Timeout:
        return jsonify({"success": False, "message": "连接超时，请检查网络或API地址"})
    except req.exceptions.ConnectionError:
        return jsonify({"success": False, "message": "无法连接到服务器，请检查API地址"})
    except Exception as e:
        return jsonify({"success": False, "message": f"测试失败: {str(e)}"})


# ============================================================================
# 文件上传
# ============================================================================

@app.route("/api/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error": "没有上传文件"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "文件名为空"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": f"不支持的文件格式，仅支持: {', '.join(ALLOWED_EXTENSIONS)}"}), 400

    try:
        filename = file.filename or "upload"
        filename = secure_filename(filename)
        ext = filename.rsplit(".", 1)[1].lower() if "." in filename else "txt"
        file_bytes = file.read()

        if ext == "docx":
            content = extract_text_from_docx(file_bytes)
        elif ext == "pdf":
            from text_review import extract_text_from_pdf
            content = extract_text_from_pdf(file_bytes)
        elif ext in ("png", "jpg", "jpeg"):
            from text_review import extract_text_from_image
            content = extract_text_from_image(file_bytes)
        else:
            content = file_bytes.decode("utf-8")

        if not content.strip():
            return jsonify({"error": "文档内容为空"}), 400

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = UPLOAD_FOLDER / f"{task_id}_{filename}"
        with open(filepath, "wb") as f:
            f.write(file_bytes)

        char_count = len(content)
        preview = content[:300] + ("..." if len(content) > 300 else "")

        return jsonify({
            "task_id": task_id,
            "filename": filename,
            "char_count": char_count,
            "preview": preview,
            "content": content
        })

    except Exception:
        logger.exception("文件上传失败")
        return jsonify({"error": "文件处理失败，请检查文件格式"}), 500


# ============================================================================
# 生成模式API
# ============================================================================

@rate_limit("10 per minute")
@app.route("/api/generate", methods=["POST"])
def api_generate():
    """
    多模型并行生成
    Request body:
    {
        "topic": "写作主题",
        "requirements": "具体要求",
        "model_ids": ["glm-4-flash", "deepseek/..."],
        "custom_keys": {"zhipu": "sk-xxx", "openrouter": "sk-xxx"},  // BYOK
        "scene_id": "social_media",
        "word_count": 1500,
        "must_include": ["关键词1", "关键词2"],
        "must_avoid": ["避免词"],
        "style_sample": "风格参考文本"
    }
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    topic = sanitize_input(data.get("topic", ""))
    requirements = sanitize_input(data.get("requirements", ""))
    model_ids = data.get("model_ids", DEFAULT_MODEL_IDS[:3])
    custom_keys = data.get("custom_keys", {})
    scene_id = data.get("scene_id")
    word_count = data.get("word_count")
    must_include = data.get("must_include")
    must_avoid = data.get("must_avoid")
    style_sample = sanitize_input(data.get("style_sample")) if data.get("style_sample") else None

    if not topic:
        return jsonify({"error": "写作主题不能为空"}), 400
    if not requirements:
        return jsonify({"error": "具体要求不能为空"}), 400

    max_models = 4 if check_feature("multi_model_generate_extended") else 3
    if len(model_ids) < 2:
        return jsonify({"error": "请至少选择2个模型进行对比"}), 400
    if len(model_ids) > max_models:
        return jsonify({"error": f"当前版本最多支持{max_models}个模型同时生成"}), 400

    # 解析模型配置
    model_configs = []
    for mid in model_ids:
        config, error = resolve_model_config(mid, custom_keys)
        if error:
            return jsonify({"error": error}), 400
        model_info = get_model_by_id(mid)
        if not model_info:
            return jsonify({"error": f"模型信息获取失败: {mid}"}), 400
        model_configs.append({
            "model_id": mid,
            "config": config,
            "display_name": model_info["display_name"],
            "short_name": model_info.get("short_name", model_info["display_name"]),
        })

    try:
        # 并行生成
        versions = parallel_generate(
            topic=topic,
            requirements=requirements,
            model_configs=model_configs,
            scene_id=scene_id,
            word_count=word_count,
            must_include=must_include,
            must_avoid=must_avoid,
            style_sample=style_sample,
        )

        # 特色标注（商业版功能）
        if check_feature("version_tagging"):
            tag_config = model_configs[0]["config"]
            versions = tag_all_versions(versions, tag_config)

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        return jsonify({
            "task_id": task_id,
            "success": True,
            "mode": "generate",
            "topic": topic,
            "versions": versions,
            "scene_used": scene_id or "",
        })

    except Exception:
        logger.exception("生成失败")
        return jsonify({"error": "生成过程出错，详见服务器日志"}), 500


# ============================================================================
# 优化模式API
# ============================================================================

@rate_limit("10 per minute")
@app.route("/api/optimize", methods=["POST"])
def api_optimize():
    """
    多模型并行优化草稿
    Request body:
    {
        "draft": "原始草稿内容",
        "requirements": "优化要求",
        "model_ids": ["glm-4-flash", "deepseek/..."],
        "custom_keys": {"zhipu": "sk-xxx"},
        "scene_id": "business",
        "style_sample": "风格参考"
    }
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    draft = sanitize_input(data.get("draft", ""))
    requirements = sanitize_input(data.get("requirements", ""))
    model_ids = data.get("model_ids", DEFAULT_MODEL_IDS[:3])
    custom_keys = data.get("custom_keys", {})
    scene_id = data.get("scene_id")
    style_sample = sanitize_input(data.get("style_sample")) if data.get("style_sample") else None

    if not draft:
        return jsonify({"error": "草稿内容不能为空"}), 400
    if len(draft) > 50000:
        return jsonify({"error": "草稿长度超过限制（50000字符）"}), 400

    max_models = 4 if check_feature("multi_model_optimize_extended") else 3
    if len(model_ids) < 2:
        return jsonify({"error": "请至少选择2个模型进行对比"}), 400
    if len(model_ids) > max_models:
        return jsonify({"error": f"当前版本最多支持{max_models}个模型同时优化"}), 400

    model_configs = []
    for mid in model_ids:
        config, error = resolve_model_config(mid, custom_keys)
        if error:
            return jsonify({"error": error}), 400
        model_info = get_model_by_id(mid)
        if not model_info:
            return jsonify({"error": f"模型信息获取失败: {mid}"}), 400
        model_configs.append({
            "model_id": mid,
            "config": config,
            "display_name": model_info["display_name"],
            "short_name": model_info.get("short_name", model_info["display_name"]),
        })

    try:
        versions = parallel_optimize(
            draft=draft,
            requirements=requirements,
            model_configs=model_configs,
            scene_id=scene_id,
            style_sample=style_sample,
        )

        # 特色标注（商业版功能）
        if check_feature("version_tagging"):
            tag_config = model_configs[0]["config"]
            versions = tag_all_versions(versions, tag_config)

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        return jsonify({
            "task_id": task_id,
            "success": True,
            "mode": "optimize",
            "versions": versions,
            "scene_used": scene_id or "",
        })

    except Exception:
        logger.exception("优化失败")
        return jsonify({"error": "优化过程出错，详见服务器日志"}), 500


# ============================================================================
# 融合推荐API
# ============================================================================

@rate_limit("5 per minute")
@app.route("/api/fusion", methods=["POST"])
def api_fusion():
    """
    高级融合推荐（商业版功能）
    支持手动指定每条融合指令的来源版本和吸收内容
    """
    if not check_feature("advanced_fusion"):
        return jsonify({"error": "高级融合为商业版功能，请升级许可证。开源版可使用基础融合: /api/fusion/basic"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    main_version_content = sanitize_input(data.get("main_version_content", ""))
    main_version_name = sanitize_input(data.get("main_version_name", "主版本"), max_length=100)
    fusion_instructions = data.get("fusion_instructions", [])
    other_versions = data.get("other_versions", [])
    fusion_model_id = data.get("fusion_model_id")
    custom_keys = data.get("custom_keys", {})

    if not main_version_content:
        return jsonify({"error": "主版本内容不能为空"}), 400
    if not fusion_instructions:
        return jsonify({"error": "请至少指定一个融合指令"}), 400
    if not fusion_model_id:
        return jsonify({"error": "请选择用于融合的模型"}), 400

    config, error = resolve_model_config(fusion_model_id, custom_keys)
    if error:
        return jsonify({"error": error}), 400

    try:
        fused_content = fusion_generate(
            main_version=main_version_content,
            main_version_name=main_version_name,
            fusion_instructions=fusion_instructions,
            other_versions=other_versions,
            model_config=config,
        )

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        return jsonify({
            "task_id": task_id,
            "success": True,
            "mode": "fusion",
            "fused_content": fused_content,
        })

    except Exception:
        logger.exception("融合失败")
        return jsonify({"error": "融合过程出错，详见服务器日志"}), 500


@rate_limit("10 per minute")
@app.route("/api/fusion/basic", methods=["POST"])
def api_fusion_basic():
    """
    基础融合（开源版可用）
    自动吸收所有版本的精华，生成一个融合版本
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    main_version_content = sanitize_input(data.get("main_version_content", ""))
    main_version_name = sanitize_input(data.get("main_version_name", "主版本"), max_length=100)
    other_versions = data.get("other_versions", [])
    fusion_model_id = data.get("fusion_model_id")
    custom_keys = data.get("custom_keys", {})

    if not main_version_content:
        return jsonify({"error": "主版本内容不能为空"}), 400
    if not other_versions:
        return jsonify({"error": "至少需要一个其他版本"}), 400
    if not fusion_model_id:
        return jsonify({"error": "请选择用于融合的模型"}), 400

    config, error = resolve_model_config(fusion_model_id, custom_keys)
    if error:
        return jsonify({"error": error}), 400

    try:
        # 基础融合：自动生成融合指令，吸收所有其他版本的精华
        auto_instructions = []
        for v in other_versions:
            auto_instructions.append(
                f"从【{v.get('name', '其他版本')}】中吸收：该版本的所有优点和精华内容"
            )

        fused_content = fusion_generate(
            main_version=main_version_content,
            main_version_name=main_version_name,
            fusion_instructions=auto_instructions,
            other_versions=other_versions,
            model_config=config,
        )

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        return jsonify({
            "task_id": task_id,
            "success": True,
            "mode": "fusion_basic",
            "fused_content": fused_content,
        })

    except Exception:
        logger.exception("基础融合失败")
        return jsonify({"error": "融合过程出错，详见服务器日志"}), 500


# ============================================================================
# 审核模式API（保留原有功能）
# ============================================================================

@rate_limit("10 per minute")
@app.route("/api/review", methods=["POST"])
def api_review():
    """审核模式（保留原有功能）"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    content = sanitize_input(data.get("content", ""))
    if not content:
        return jsonify({"error": "文案内容不能为空"}), 400
    if len(content) > 50000:
        return jsonify({"error": "文案长度超过限制（50000字符）"}), 400

    model_a_id = data.get("model_a_id") or DEFAULT_MODEL_IDS[0]
    model_b_id = data.get("model_b_id") or DEFAULT_MODEL_IDS[1]
    module_ids = data.get("module_ids") or DEFAULT_MODULES
    scene_id = data.get("scene_id") or DEFAULT_SCENE
    custom_keys = data.get("custom_keys", {})

    config_a, error_a = resolve_model_config(model_a_id, custom_keys)
    if error_a:
        return jsonify({"error": error_a}), 400
    config_b, error_b = resolve_model_config(model_b_id, custom_keys)
    if error_b:
        return jsonify({"error": error_b}), 400

    try:
        result = run_full_pipeline(content,
                                   model_a_id=model_a_id,
                                   model_b_id=model_b_id,
                                   module_ids=module_ids,
                                   scene_id=scene_id,
                                   config_a=config_a,
                                   config_b=config_b)

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        result_path = RESULT_FOLDER / f"{task_id}_result.json"
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        return jsonify({
            "task_id": task_id,
            "success": True,
            "result": {
                "model1_name": result["model1_name"],
                "model2_name": result["model2_name"],
                "review1": result["review1"],
                "review2": result["review2"],
                "comparison": result["comparison"],
                "optimized": result["optimized"],
                "original": result["original"],
                "modules_used": result.get("modules_used", []),
                "scene_used": result.get("scene_used", ""),
            }
        })

    except Exception:
        logger.exception("审核失败")
        return jsonify({"error": "审核过程出错，详见服务器日志"}), 500


# ============================================================================
# 文档比对API
# ============================================================================

@app.route("/api/compare", methods=["POST"])
def api_compare():
    """
    语义化文档比对（商业版功能）
    """
    if not check_feature("semantic_compare"):
        return jsonify({"error": "语义化文档比对为商业版功能，请升级许可证"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    version_a = sanitize_input(data.get("version_a", ""))
    version_b = sanitize_input(data.get("version_b", ""))
    version_a_name = sanitize_input(data.get("version_a_name", "版本A"), max_length=100)
    version_b_name = sanitize_input(data.get("version_b_name", "版本B"), max_length=100)
    model_id = data.get("model_id") or "glm-4-flash"
    custom_keys = data.get("custom_keys", {})

    if not version_a:
        return jsonify({"error": "版本A内容不能为空"}), 400
    if not version_b:
        return jsonify({"error": "版本B内容不能为空"}), 400

    config, error = resolve_model_config(model_id, custom_keys)
    if error:
        return jsonify({"error": error}), 400

    try:
        from text_review import semantic_diff
        result = semantic_diff(
            version_a=version_a,
            version_a_name=version_a_name,
            version_b=version_b,
            version_b_name=version_b_name,
            model_config=config,
        )

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        return jsonify({
            "task_id": task_id,
            "success": True,
            "result": result,
            "versions": {
                "a": {"name": version_a_name, "length": len(version_a)},
                "b": {"name": version_b_name, "length": len(version_b)},
            }
        })

    except Exception:
        logger.exception("比对失败")
        return jsonify({"error": "比对过程出错，详见服务器日志"}), 500


# ============================================================================
# 下载API
# ============================================================================

@app.route("/api/download/<task_id>/<format_type>")
def download_result(task_id, format_type):
    result_path = RESULT_FOLDER / f"{task_id}_result.json"
    if not result_path.exists():
        return jsonify({"error": "结果文件不存在，请重新审核"}), 404

    with open(result_path, "r", encoding="utf-8") as f:
        result = json.load(f)

    if format_type == "docx":
        if not check_feature("result_download_docx"):
            return jsonify({"error": "Word文档导出为商业版功能，请升级许可证"}), 402
        buffer = build_result_docx(result)
        return send_file(
            buffer,
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=f"审核报告_{task_id}.docx"
        )
    elif format_type == "txt":
        import io
        output = io.StringIO()
        output.write(f"{'=' * 60}\n")
        output.write(f"文案审核报告 - 多维度智能审核\n")
        output.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        output.write(f"模型A: {result['model1_name']}\n模型B: {result['model2_name']}\n")
        if result.get("scene_used"):
            output.write(f"目标场景: {result['scene_used']}\n")
        if result.get("modules_used"):
            output.write(f"审核维度: {'、'.join(result['modules_used'])}\n")
        output.write(f"{'=' * 60}\n\n")
        output.write(f"原始文案:\n{result['original']}\n\n")
        output.write(f"### 模型A审核结果 ###\n{result['review1']}\n\n")
        output.write(f"### 模型B审核结果 ###\n{result['review2']}\n\n")
        output.write(f"### 对比分析 ###\n{result['comparison']}\n\n")
        output.write(f"=== 优化后文案 ===\n{result['optimized']}\n")

        buffer = io.BytesIO(output.getvalue().encode("utf-8"))
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype="text/plain; charset=utf-8",
            as_attachment=True,
            download_name=f"审核报告_{task_id}.txt"
        )
    else:
        return jsonify({"error": f"不支持的格式: {format_type}"}), 400


# ============================================================================
# 用户认证API
# ============================================================================

@app.route("/api/auth/register", methods=["POST"])
def api_register():
    """用户注册（商业版功能）"""
    if not check_feature("user_management"):
        return jsonify({"error": "用户管理为商业版功能，请升级许可证"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    username = sanitize_input(data.get("username", ""), max_length=50)
    password = data.get("password", "").strip()

    if not username or not password:
        return jsonify({"error": "用户名和密码不能为空"}), 400
    if len(username) < 3:
        return jsonify({"error": "用户名至少3个字符"}), 400
    if len(password) < 6:
        return jsonify({"error": "密码至少6个字符"}), 400

    try:
        user_id = create_user(username, password)
        api_key = create_api_key(user_id)
        log_audit(user_id, getattr(g, "request_id", ""), "register",
                 ip_address=request.remote_addr)
        logger.info(f"新用户注册: {username}")
        return jsonify({
            "success": True,
            "user_id": user_id,
            "username": username,
            "tier": "free",
            "api_key": api_key,
            "message": "注册成功，请妥善保管您的API Key"
        })
    except Exception as e:
        if "UNIQUE constraint" in str(e):
            return jsonify({"error": "用户名已存在"}), 400
        logger.exception("注册失败")
        return jsonify({"error": "注册失败"}), 500


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    """用户登录（商业版功能）"""
    if not check_feature("user_management"):
        return jsonify({"error": "用户管理为商业版功能，请升级许可证"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    username = sanitize_input(data.get("username", ""), max_length=50)
    password = data.get("password", "").strip()

    if not username or not password:
        return jsonify({"error": "用户名和密码不能为空"}), 400

    user = authenticate_user(username, password)
    if not user:
        return jsonify({"error": "用户名或密码错误"}), 401

    api_keys = get_user_api_keys(user["id"])
    quota_info = {
        "tier": user["tier"],
        "quota_monthly": user["quota_monthly"],
        "quota_used": user["quota_used"],
        "quota_remaining": user["quota_monthly"] - user["quota_used"],
    }

    log_audit(user["id"], getattr(g, "request_id", ""), "login",
             ip_address=request.remote_addr)

    return jsonify({
        "success": True,
        "user_id": user["id"],
        "username": user["username"],
        "tier": user["tier"],
        "api_keys": api_keys,
        "quota": quota_info,
    })


@app.route("/api/auth/apikey", methods=["POST"])
def api_create_apikey():
    """创建新的API Key"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    if not check_feature("user_management"):
        return jsonify({"error": "用户管理为商业版功能，请升级许可证"}), 402

    api_key_header = request.headers.get("X-API-Key") or request.headers.get("Authorization", "").replace("Bearer ", "")
    if not api_key_header:
        return jsonify({"error": "未提供API Key"}), 401

    user = get_user_by_api_key(api_key_header)
    if not user:
        return jsonify({"error": "无效的API Key"}), 401

    provider = data.get("provider")
    new_key = create_api_key(user["id"], provider)

    log_audit(user["id"], getattr(g, "request_id", ""), "create_apikey",
             resource=provider, ip_address=request.remote_addr)

    return jsonify({
        "success": True,
        "api_key": new_key,
        "message": "API Key创建成功，请妥善保管"
    })


@app.route("/api/auth/apikey/revoke", methods=["POST"])
def api_revoke_apikey():
    """吊销API Key（商业版功能）"""
    if not check_feature("user_management"):
        return jsonify({"error": "用户管理为商业版功能，请升级许可证"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    api_key_header = request.headers.get("X-API-Key") or request.headers.get("Authorization", "").replace("Bearer ", "")
    if not api_key_header:
        return jsonify({"error": "未提供API Key"}), 401

    user = get_user_by_api_key(api_key_header)
    if not user:
        return jsonify({"error": "无效的API Key"}), 401

    key_prefix = data.get("key_prefix")
    if not key_prefix:
        return jsonify({"error": "未指定要吊销的Key"}), 400

    if revoke_api_key(key_prefix, user["id"]):
        log_audit(user["id"], getattr(g, "request_id", ""), "revoke_apikey",
                 resource=key_prefix, ip_address=request.remote_addr)
        return jsonify({"success": True, "message": "API Key已吊销"})
    return jsonify({"error": "Key不存在或已吊销"}), 404


@app.route("/api/auth/usage", methods=["GET"])
def api_usage():
    """获取用量统计（商业版功能）"""
    if not check_feature("user_management"):
        return jsonify({"error": "用量统计为商业版功能，请升级许可证"}), 402

    api_key_header = request.headers.get("X-API-Key") or request.headers.get("Authorization", "").replace("Bearer ", "")
    if not api_key_header:
        return jsonify({"error": "未提供API Key"}), 401

    user = get_user_by_api_key(api_key_header)
    if not user:
        return jsonify({"error": "无效的API Key"}), 401

    days = request.args.get("days", 30, type=int)
    summary = get_user_usage_summary(user["id"], days)

    return jsonify({
        "success": True,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "tier": user["tier"],
            "quota_monthly": user["quota_monthly"],
            "quota_used": user["quota_used"],
        },
        "usage": summary,
    })


# ============================================================================
# 健康检查
# ============================================================================

@app.route("/api/health")
def health():
    edition_info = get_current_edition_info()
    return jsonify({
        "status": "ok",
        "edition": edition_info["edition"],
        "edition_name": edition_info["edition_name"],
        "free_models": get_free_models_for_template(),
        "local_models": get_local_models_for_template(),
        "all_models": get_models_for_template()
    })


@app.route("/api/version")
def api_version():
    """获取当前版本信息和功能矩阵"""
    edition_info = get_current_edition_info()
    return jsonify({
        "edition": edition_info["edition"],
        "edition_name": edition_info["edition_name"],
        "expiry_date": edition_info.get("expiry_date"),
        "seats": edition_info.get("seats"),
        "features": edition_info["features"],
        "feature_matrix": get_feature_matrix_for_display(),
    })


if __name__ == "__main__":
    logger.info("启动文案工作台Web服务...")

    # 初始化数据库
    init_db()

    port = int(os.environ.get("PORT", 8080))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"

    app.run(host="0.0.0.0", port=port, debug=debug)
