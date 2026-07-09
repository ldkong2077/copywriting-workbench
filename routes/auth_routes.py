"""
文案工作台 - 用户认证与 API Key 管理 API

⚠️ 已废弃 (DEPRECATED) ⚠️

此文件中的路由已被 commercial/routes_account.py 中的 Blueprint 替代。
保留本文件仅用于引用，不再注册到 Flask 应用。
请使用 commercial.register_routes(app) 注册新路由。

新路由:
  - POST /api/auth/register   → commercial/routes_account.py
  - POST /api/auth/login      → commercial/routes_account.py
  - POST /api/auth/logout     → commercial/routes_account.py
  - GET  /api/account/me      → commercial/routes_account.py
  - GET  /api/account/api-keys → commercial/routes_account.py
  - POST /api/account/api-keys → commercial/routes_account.py
  - POST /api/account/api-keys/revoke → commercial/routes_account.py
"""

import logging
from flask import Blueprint, request, jsonify

from middleware.auth import sanitize_input
from license_manager import check_feature
from config import (
    DEFAULT_MODEL_IDS, DEFAULT_MODULES, DEFAULT_SCENE,
    get_model_by_id,
)

logger = logging.getLogger(__name__)
bp = Blueprint("auth_routes", __name__)


@bp.route("/api/auth/register", methods=["POST"])
def api_register():
    if not check_feature("user_management"):
        return jsonify({"error": "用户管理功能需要商业版许可证"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    username = sanitize_input(data.get("username", ""), max_length=50)
    password = data.get("password", "")

    if not username or len(username) < 2:
        return jsonify({"error": "用户名至少2个字符"}), 400
    if not password or len(password) < 6:
        return jsonify({"error": "密码至少6个字符"}), 400

    try:
        from db import create_user
        user_id = create_user(username, password)
        return jsonify({"success": True, "user_id": user_id, "message": "注册成功"}), 201
    except Exception as e:
        error_msg = str(e)
        if "UNIQUE" in error_msg or "unique" in error_msg.lower():
            return jsonify({"error": "用户名已存在"}), 409
        logger.exception("用户注册失败")
        return jsonify({"error": "注册失败"}), 500


@bp.route("/api/auth/login", methods=["POST"])
def api_login():
    if not check_feature("user_management"):
        return jsonify({"error": "用户管理功能需要商业版许可证"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    username = sanitize_input(data.get("username", ""), max_length=50)
    password = data.get("password", "")

    if not username or not password:
        return jsonify({"error": "用户名和密码不能为空"}), 400

    from db import authenticate_user
    user = authenticate_user(username, password)
    if not user:
        return jsonify({"error": "用户名或密码错误"}), 401

    from db import create_api_key
    api_key, key_prefix = create_api_key(
        user["id"],
        provider="web_session",
    )

    return jsonify({
        "success": True,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "tier": user["tier"],
            "quota_monthly": user["quota_monthly"],
            "quota_used": user.get("quota_used", 0),
        },
        "api_key": api_key,
    })


@bp.route("/api/auth/apikey", methods=["POST"])
def api_create_apikey():
    if not check_feature("user_management"):
        return jsonify({"error": "用户管理功能需要商业版许可证"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    provider = sanitize_input(data.get("provider", "自定义"), max_length=50)
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"error": "user_id 不能为空"}), 400

    from db import create_api_key
    api_key, key_prefix = create_api_key(user_id, provider=provider)
    return jsonify({"success": True, "api_key": api_key, "key_prefix": key_prefix})


@bp.route("/api/auth/apikey/revoke", methods=["POST"])
def api_revoke_apikey():
    if not check_feature("user_management"):
        return jsonify({"error": "用户管理功能需要商业版许可证"}), 402

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    key_hash = data.get("key_hash")
    user_id = data.get("user_id")

    if not key_hash or not user_id:
        return jsonify({"error": "key_hash 和 user_id 不能为空"}), 400

    from db import revoke_api_key
    revoke_api_key(key_hash, user_id)
    return jsonify({"success": True, "message": "API Key 已吊销"})


@bp.route("/api/auth/usage", methods=["GET"])
def api_usage():
    if not check_feature("user_management"):
        return jsonify({"error": "用户管理功能需要商业版许可证"}), 402

    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id 不能为空"}), 400

    from db import get_user_usage_summary
    summary = get_user_usage_summary(int(user_id))
    return jsonify({"success": True, "usage": summary})
