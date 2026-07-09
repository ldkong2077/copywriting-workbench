#!/usr/bin/env python3
"""
文案工作台 - 认证与配额中间件

提供三层保护：
1. API Key 身份验证（before_request 全局钩子）
2. 配额检查与扣除（装饰器，按路由粒度控制）
3. 用量日志记录（请求完成后自动上报）

路由分级：
- PUBLIC: 健康检查、静态资源、配置查询 — 免认证
- BYOK: 用户自带LLM Key — 需认证 + 速率限制 + 用量追踪，不扣配额
- PLATFORM: 消耗平台API资源 — 需认证 + 配额检查 + 配额扣除
"""

import functools
import logging
import time
from pathlib import Path
from flask import request, jsonify, g, current_app

logger = logging.getLogger(__name__)


# ============================================================================
# 路由白名单（免认证）
# ============================================================================

PUBLIC_ROUTES = frozenset({
    "/",
    "/api/health",
    "/api/version",
    "/api/models",
    "/api/models/free",
    "/api/modules",
    "/api/scenes",
    "/api/providers",
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/logout",
})

PUBLIC_PREFIXES = ("/static/",)

PUBLIC_API_PREFIXES = ("/api/account/",)


def _get_api_key_from_request() -> str:
    """从请求头中提取 API Key（支持 X-API-Key 和 Authorization: Bearer 两种格式）"""
    api_key = (request.headers.get("X-API-Key") or "").strip()
    if not api_key:
        auth_header = (request.headers.get("Authorization") or "").strip()
        if auth_header.startswith("Bearer "):
            api_key = auth_header[7:].strip()
    return api_key


def _is_public_route(path: str) -> bool:
    """判断是否为公开路由（v1.1:/api/account/ 让路由层自行鉴权）"""
    if path in PUBLIC_ROUTES:
        return True
    for prefix in PUBLIC_PREFIXES:
        if path.startswith(prefix):
            return True
    for prefix in PUBLIC_API_PREFIXES:
        if path.startswith(prefix):
            return True
    return False


# ============================================================================
# 全局认证钩子（before_request）
# ============================================================================

def init_auth_hook(app):
    """注册认证钩子到Flask应用"""
    
    @app.before_request
    def _authenticate():
        """
        在请求处理前执行认证。
        - 公开路由：跳过认证，g.current_user = None
        - 非公开路由：必须提供有效API Key
        """
        g.current_user = None
        g.auth_identity = None  # "user" | "byok" | None

        if request.method == "OPTIONS":
            return
        
        if _is_public_route(request.path):
            return
        
        api_key = _get_api_key_from_request()
        if not api_key:
            return jsonify({
                "error": "需要API Key认证。请通过 X-API-Key 或 Authorization: Bearer <key> 请求头提供。",
                "code": "AUTH_MISSING_KEY",
            }), 401
        
        # 验证API Key
        from db import get_user_by_api_key
        app_db_path = current_app.config.get("DB_PATH")
        if app_db_path:
            import db as db_module
            db_module.DB_PATH = Path(app_db_path)
        user = get_user_by_api_key(api_key)
        if not user:
            return jsonify({
                "error": "API Key 无效或已吊销",
                "code": "AUTH_INVALID_KEY",
            }), 401
        
        if not user.get("is_active", 1):
            return jsonify({
                "error": "账户已停用",
                "code": "AUTH_USER_DISABLED",
            }), 403
        
        g.current_user = user
        
        # 判断是否为BYOK请求（用户自带LLM Key）
        if request.is_json:
            try:
                data = request.get_json(silent=True) or {}
                custom_keys = data.get("custom_keys") or {}
                if isinstance(custom_keys, dict) and len(custom_keys) > 0:
                    g.auth_identity = "byok"
                else:
                    g.auth_identity = "user"
            except Exception:
                g.auth_identity = "user"
        else:
            g.auth_identity = "user"


# ============================================================================
# 配额检查装饰器
# ============================================================================

def require_quota(f):
    """
    配额检查装饰器
    用于消耗平台资源的API路由（非BYOK模式）
    自动根据请求模式决定是否扣减配额：
    - BYOK模式：不扣减，仅做速率统计
    - 平台模式：检查配额是否充足，充足则标记待扣减
    
    Usage:
        @app.route("/api/generate", methods=["POST"])
        @require_quota
        def api_generate():
            ...
    """
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        user = getattr(g, "current_user", None)
        
        # BYOK模式：不检查配额，跳过（但仍需认证）
        if g.auth_identity == "byok":
            return f(*args, **kwargs)
        
        # 平台模式：需要配额
        if not user:
            return jsonify({
                "error": "需要API Key认证才能使用平台资源",
                "code": "QUOTA_NEEDS_AUTH",
            }), 401
        
        from db import check_and_update_quota
        can_proceed, message = check_and_update_quota(user["id"])
        if not can_proceed:
            logger.warning(f"[配额] 用户 {user['id']}/{user['username']} 配额不足: {message}")
            return jsonify({
                "error": message,
                "code": "QUOTA_EXCEEDED",
            }), 429
        
        # 标记请求结束后需要扣除配额
        g._needs_quota_deduction = True
        g._quota_user_id = user["id"]
        
        return f(*args, **kwargs)
    
    return decorated


# ============================================================================
# 用量记录工具函数
# ============================================================================

def record_usage(operation: str, model_used: str = None,
                 input_chars: int = 0, output_chars: int = 0,
                 duration_ms: int = 0, status: str = "success",
                 error_message: str = None):
    """
    记录API调用用量并扣除配额
    
    应在每个业务路由处理完成后调用。
    
    Args:
        operation: 操作类型 (generate/optimize/review/fusion/compare)
        model_used: 使用的模型ID
        input_chars: 输入字符数
        output_chars: 输出字符数
        duration_ms: 耗时（毫秒）
        status: 状态 (success/error)
        error_message: 错误信息
    """
    user = getattr(g, "current_user", None)
    if not user:
        return
    
    from db import log_usage, increment_quota
    
    request_id = getattr(g, "request_id", "")
    is_byok = g.auth_identity == "byok"
    
    log_usage(
        user_id=user["id"],
        request_id=request_id,
        operation=operation,
        model_used=model_used,
        input_chars=input_chars,
        output_chars=output_chars,
        duration_ms=duration_ms,
        status=status,
        error_message=error_message,
    )
    
    # 平台模式扣除配额
    if not is_byok and status == "success":
        try:
            chars = input_chars + output_chars
            increment_quota(user["id"], max(chars, 1))
            logger.debug(f"[配额] 用户 {user['id']} 扣除 {max(chars, 1)} 字符")
        except Exception as e:
            logger.error(f"[配额] 扣除失败: {e}")


def sanitize_input(text, max_length=50000):
    """输入清洗：去除空白、截断超长输入、移除空字节"""
    if not isinstance(text, str):
        return ""
    text = text.strip()
    text = text.replace("\x00", "")
    if len(text) > max_length:
        text = text[:max_length]
    return text
