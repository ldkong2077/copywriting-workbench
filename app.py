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

import db as db_module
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
from middleware.auth import (
    init_auth_hook, require_quota, record_usage, sanitize_input,
)
from middleware.ratelimit import init_limiter, rate_limit

# N4: 结构化日志配置（支持 JSON 格式、文件轮转）
from logging_config import setup_logging
setup_logging()
logger = logging.getLogger(__name__)

# ============================================================================
# 开源版：不集成商业模块
# ============================================================================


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

# S4: 会话过期配置（防止会话永不过期）
from datetime import timedelta
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=24)
app.config["SESSION_REFRESH_EACH_REQUEST"] = True

app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)

try:
    init_db()
except Exception:
    logger.exception("[启动自检] 数据库初始化失败")
    raise

init_auth_hook(app)


# ============================================================================
# S6: 启动时关键环境变量校验
# ============================================================================
def _validate_production_config():
    """生产环境启动前校验关键配置，缺失则拒绝启动"""
    is_production = os.environ.get("FLASK_ENV", "").lower() == "production"
    errors = []

    if is_production:
        # SECRET_KEY 不能为默认值
        secret = os.environ.get("FLASK_SECRET_KEY", "")
        if not secret or secret == "text-review-secret-key-change-me" or len(secret) < 32:
            errors.append("FLASK_SECRET_KEY 未设置或过短（需≥32字符），生产环境必须配置")

        # 检查 ONLY_LOCAL_MODE 时 OLLAMA_BASE_URL 可达性提示
        if os.environ.get("ONLY_LOCAL_MODE", "false").lower() == "true":
            ollama_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1")
            logger.info(f"[启动校验] ONLY_LOCAL_MODE 已启用，Ollama 地址: {ollama_url}")

    if errors:
        for err in errors:
            logger.error(f"[启动校验] {err}")
        raise SystemExit(f"生产环境配置校验失败: {len(errors)} 项错误，请修复后重启")

    logger.info("[启动校验] 关键配置校验通过")

_validate_production_config()


# ============================================================================
# 安全响应头（全局注入 CSP 等）
# ============================================================================


# ============================================================================
# CORS 配置
# ============================================================================

# 允许跨域访问的来源，逗号分隔。留空为仅同源，* 为允许所有。
# 示例: https://admin.example.com,https://app.example.com
_CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "").strip()


def _is_cors_origin_allowed(origin):
    if not origin:
        return False
    if _CORS_ORIGINS == "*":
        return True
    allowed = [o.strip() for o in _CORS_ORIGINS.split(",") if o.strip()]
    return origin in allowed


@app.after_request
def add_security_headers(response):
    """CORS + CSP + 安全头（由 CORS_ORIGINS 环境变量控制跨域）"""
    origin = request.headers.get("Origin", "")
    if _is_cors_origin_allowed(origin):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-API-Key"
        response.headers["Access-Control-Max-Age"] = "86400"
    return response


@app.before_request
def handle_preflight():
    """S1: 处理 CORS 预检请求（OPTIONS 方法），直接返回 204"""
    if request.method == "OPTIONS" and _is_cors_origin_allowed(request.headers.get("Origin", "")):
        response = jsonify({})
        response.status_code = 204
        return response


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

    # 安全响应头（CSP 已移除 CDN 和 unsafe-eval，改用本地 vendor/）
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "0"
    # CSP: 移除 'unsafe-eval'（前端无 eval/new Function 调用）
    # 保留 'unsafe-inline' 因 HTML 中有 onclick 内联事件处理器
    response.headers["Content-Security-Policy"] = (
        "default-src 'self';"
        "script-src 'self' 'unsafe-inline';"
        "style-src 'self' 'unsafe-inline';"
        "img-src 'self' data: blob:;"
        "font-src 'self';"
        "connect-src 'self' https://api.openai.com https://openrouter.ai https://api.zhipu.ai;"
        "form-action 'self';"
        "frame-ancestors 'none';"
        "base-uri 'self';"
        "object-src 'none'"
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
init_limiter(app)




# ============================================================================
# 文件上传安全（MIME 校验 + 魔数检测）
# ============================================================================

# MIME 类型白名单
MIME_TYPE_MAP = {
    "txt": {"text/plain"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
             "application/zip"},  # docx 传输时可能为 application/zip
    "pdf": {"application/pdf"},
    "png": {"image/png"},
    "jpg": {"image/jpeg"},
    "jpeg": {"image/jpeg"},
}

# 魔数签名（文件头部十六进制）
FILE_MAGIC_SIGNATURES = {
    "pdf": [b"%PDF"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "docx": [b"PK\x03\x04"],  # ZIP 容器头
}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def validate_file_content(file_storage):
    """
    对上传文件进行多层安全校验（扩展名 + MIME 类型 + 魔数签名）
    Args:
        file_storage: werkzeug FileStorage 对象
    Returns:
        (bool, str, bytes): (是否通过, 错误信息, 文件字节内容)
    """
    filename = file_storage.filename or ""
    ext = filename.rsplit(".", 1)[1].lower() if "." in filename else ""

    # 1. 扩展名检查
    if not ext or ext not in ALLOWED_EXTENSIONS:
        return False, f"不支持的文件格式: {ext or '未知'}", b""

    # 2. MIME 类型检查
    content_type = (file_storage.content_type or "").lower()
    allowed_mimes = MIME_TYPE_MAP.get(ext, set())
    if allowed_mimes and content_type and content_type not in allowed_mimes:
        return False, f"文件 MIME 类型不匹配: 期望 {allowed_mimes}，实际 {content_type}", b""

    # 3. 读取文件内容做魔数检测
    file_bytes = file_storage.read()

    if ext in FILE_MAGIC_SIGNATURES:
        sig_match = any(file_bytes.startswith(sig) for sig in FILE_MAGIC_SIGNATURES[ext])
        if not sig_match:
            hex_preview = file_bytes[:16].hex()
            return False, f"文件魔数签名校验失败: 扩展名 {ext} 与实际内容不匹配 ({hex_preview})", b""

    return True, "", file_bytes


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
# 配置API（从 routes/config Blueprint 注册）
# ============================================================================

from routes.config import bp as config_bp
app.register_blueprint(config_bp)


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

    # 文件内容安全校验（MIME + 魔数）
    is_valid, err_msg, file_bytes = validate_file_content(file)
    if not is_valid:
        return jsonify({"error": err_msg}), 400

    try:
        filename = file.filename or "upload"
        filename = secure_filename(filename)
        ext = filename.rsplit(".", 1)[1].lower() if "." in filename else "txt"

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

@app.route("/api/generate", methods=["POST"])
@rate_limit("10 per minute")
@require_quota
def api_generate():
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

        if check_feature("version_tagging"):
            tag_config = model_configs[0]["config"]
            versions = tag_all_versions(versions, tag_config)

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        # 用量记录
        input_chars = len(topic) + len(requirements)
        output_chars = sum(len(v.get("content", "")) for v in versions)
        record_usage(
            operation="generate",
            model_used=",".join(model_ids[:3]),
            input_chars=input_chars,
            output_chars=output_chars,
            status="success",
        )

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

@app.route("/api/optimize", methods=["POST"])
@rate_limit("10 per minute")
@require_quota
def api_optimize():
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

        if check_feature("version_tagging"):
            tag_config = model_configs[0]["config"]
            versions = tag_all_versions(versions, tag_config)

        task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        input_chars = len(draft) + len(requirements)
        output_chars = sum(len(v.get("content", "")) for v in versions)
        record_usage(
            operation="optimize",
            model_used=",".join(model_ids[:3]),
            input_chars=input_chars,
            output_chars=output_chars,
            status="success",
        )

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

@app.route("/api/fusion", methods=["POST"])
@rate_limit("5 per minute")
@require_quota
def api_fusion():
    """高级融合推荐（商业版功能）"""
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

        record_usage(
            operation="fusion",
            model_used=fusion_model_id,
            input_chars=len(main_version_content) + sum(len(v.get("content", "")) for v in other_versions),
            output_chars=len(fused_content),
            status="success",
        )

        return jsonify({
            "task_id": task_id,
            "success": True,
            "mode": "fusion",
            "fused_content": fused_content,
        })

    except Exception:
        logger.exception("融合失败")
        return jsonify({"error": "融合过程出错，详见服务器日志"}), 500


@app.route("/api/fusion/basic", methods=["POST"])
@rate_limit("10 per minute")
@require_quota
def api_fusion_basic():
    """基础融合（开源版可用）"""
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

        record_usage(
            operation="fusion_basic",
            model_used=fusion_model_id,
            input_chars=len(main_version_content) + sum(len(v.get("content", "")) for v in other_versions),
            output_chars=len(fused_content),
            status="success",
        )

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

@app.route("/api/review", methods=["POST"])
@rate_limit("10 per minute")
@require_quota
def api_review():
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

        output_chars = len(result.get("review1", "")) + len(result.get("review2", "")) \
                     + len(result.get("comparison", "")) + len(result.get("optimized", ""))
        record_usage(
            operation="review",
            model_used=f"{model_a_id},{model_b_id}",
            input_chars=len(content),
            output_chars=output_chars,
            status="success",
        )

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
@require_quota
def api_compare():
    """语义化文档比对（商业版功能）"""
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

        record_usage(
            operation="compare",
            model_used=model_id,
            input_chars=len(version_a) + len(version_b),
            output_chars=len(result),
            status="success",
        )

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
    # N9: 路径穿越防护 — task_id 仅允许字母数字下划线
    import re
    if not re.match(r'^[a-zA-Z0-9_]+$', task_id):
        return jsonify({"error": "无效的任务ID"}), 400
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
# 商业功能端点（开源版统一返回 402 Payment Required）
# ============================================================================

@app.route("/api/auth/register", methods=["POST"])
def api_register():
    """用户注册（商业版功能）"""
    return jsonify({"error": "用户管理为商业版功能，请升级许可证"}), 402


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    """用户登录（商业版功能）"""
    return jsonify({"error": "用户管理为商业版功能，请升级许可证"}), 402


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    """用户登出（商业版功能）"""
    return jsonify({"error": "用户管理为商业版功能，请升级许可证"}), 402


@app.route("/api/account/me", methods=["GET"])
def api_account_me():
    """账户信息（商业版功能）"""
    return jsonify({"error": "账户管理为商业版功能，请升级许可证"}), 402


@app.route("/api/account/api-keys", methods=["GET", "POST"])
def api_account_api_keys():
    """API Key 管理（商业版功能）"""
    return jsonify({"error": "API Key 管理为商业版功能，请升级许可证"}), 402


@app.route("/api/account/api-keys/revoke", methods=["POST"])
def api_account_api_keys_revoke():
    """吊销 API Key（商业版功能）"""
    return jsonify({"error": "API Key 管理为商业版功能，请升级许可证"}), 402


@app.route("/api/account/usage", methods=["GET"])
def api_account_usage():
    """用量统计（商业版功能）"""
    return jsonify({"error": "用量统计为商业版功能，请升级许可证"}), 402


@app.route("/api/account/usage/recent", methods=["GET"])
def api_account_usage_recent():
    """最近用量（商业版功能）"""
    return jsonify({"error": "用量统计为商业版功能，请升级许可证"}), 402


# ============================================================================
# 健康检查 / 版本
# ============================================================================


if __name__ == "__main__":
    logger.info("启动文案工作台Web服务...")

    # 初始化数据库
    init_db()

    port = int(os.environ.get("PORT", 8080))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"

    app.run(host="0.0.0.0", port=port, debug=debug)
