"""
文案工作台 - 配置查询 API（公开路由）
"""

import logging
import os
import shutil
import time
from datetime import datetime

from flask import Blueprint, jsonify, request
from config import (
    APP_VERSION,
    get_models_for_template, get_free_models_for_template,
    get_local_models_for_template, get_models_by_capability,
    PROVIDER_PRESETS,
)
from prompts import get_modules_metadata, get_scenes_metadata
from license_manager import (
    get_current_edition_info,
    get_feature_matrix_for_display,
)
from middleware.auth import sanitize_input

logger = logging.getLogger(__name__)
bp = Blueprint("config", __name__)

# 服务器启动时间戳（用于计算运行时长）
_server_start_time = time.time()


def _get_uptime():
    elapsed = time.time() - _server_start_time
    days, rem = divmod(int(elapsed), 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}天")
    if hours:
        parts.append(f"{hours}小时")
    if minutes:
        parts.append(f"{minutes}分")
    parts.append(f"{seconds}秒")
    return "".join(parts)


def _check_db_health():
    try:
        from db import get_db
        t0 = time.perf_counter()
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        conn.close()
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {"status": "ok", "latency_ms": latency_ms}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def _check_license():
    try:
        info = get_current_edition_info()
        return {
            "status": "ok",
            "edition": info["edition"],
            "edition_name": info["edition_name"],
            "expiry_date": info.get("expiry_date"),
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def _check_disk_space():
    warnings = []
    base_dir = os.environ.get("APP_BASE_DIR") or os.getcwd()
    fallback_paths = {
        "UPLOAD_FOLDER": os.environ.get("UPLOAD_FOLDER", os.path.join(base_dir, "uploads")),
        "RESULT_FOLDER": os.environ.get("RESULT_FOLDER", os.path.join(base_dir, "results")),
    }
    for path_key, label in [("UPLOAD_FOLDER", "上传目录"), ("RESULT_FOLDER", "结果目录")]:
        try:
            import config as cfg
            folder = getattr(cfg, path_key, None) or fallback_paths[path_key]
            if not folder:
                continue
            os.makedirs(folder, exist_ok=True)
            usage = shutil.disk_usage(folder)
            free_mb = usage.free / (1024 * 1024)
            if free_mb < 100:
                warnings.append(f"{label}仅剩{round(free_mb, 1)}MB可用空间")
        except Exception:
            pass
    return {"status": "ok" if not warnings else "warning", "warnings": warnings}


@bp.route("/api/models")
def api_models():
    return jsonify({"models": get_models_for_template()})


@bp.route("/api/models/free")
def api_free_models():
    return jsonify({"models": get_free_models_for_template()})


@bp.route("/api/models/recommended/<capability>")
def api_recommended_models(capability):
    return jsonify({"models": get_models_by_capability(capability)})


@bp.route("/api/modules")
def api_modules():
    return jsonify({"modules": get_modules_metadata()})


@bp.route("/api/scenes")
def api_scenes():
    return jsonify({"scenes": get_scenes_metadata()})


@bp.route("/api/providers")
def api_providers():
    return jsonify({"providers": PROVIDER_PRESETS})


@bp.route("/api/health")
def health():
    edition_info = get_current_edition_info()
    db_check = _check_db_health()
    license_check = _check_license()
    disk_check = _check_disk_space()

    checks = {
        "database": db_check,
        "license": license_check,
        "disk": disk_check,
        "uptime": _get_uptime(),
    }
    all_critical_ok = db_check["status"] == "ok"
    overall = "ok" if all_critical_ok else "degraded"
    http_status = 200 if all_critical_ok else 503

    return jsonify({
        "status": overall,
        "timestamp": datetime.now().isoformat(),
        "version": APP_VERSION,
        "checks": checks,
        "free_models": get_free_models_for_template(),
        "local_models": get_local_models_for_template(),
        "all_models": get_models_for_template(),
    }), http_status


@bp.route("/api/version")
def api_version():
    edition_info = get_current_edition_info()
    return jsonify({
        "edition": edition_info["edition"],
        "edition_name": edition_info["edition_name"],
        "expiry_date": edition_info.get("expiry_date"),
        "seats": edition_info.get("seats"),
        "features": edition_info["features"],
        "feature_matrix": get_feature_matrix_for_display(),
    })


@bp.route("/api/test-connection", methods=["POST"])
def api_test_connection():
    import requests as req
    from urllib.parse import urlparse
    import ipaddress

    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    base_url = sanitize_input(data.get("base_url", ""), max_length=500)
    api_key = sanitize_input(data.get("api_key", ""), max_length=200)
    model = sanitize_input(data.get("model", ""), max_length=100)

    if not base_url:
        return jsonify({"error": "API地址不能为空"}), 400

    # N2: SSRF 防护 — 校验 URL scheme 和目标地址
    try:
        parsed = urlparse(base_url)
        if parsed.scheme not in ("http", "https"):
            return jsonify({"error": "仅支持 http/https 协议"}), 400
        hostname = parsed.hostname or ""
        if not hostname:
            return jsonify({"error": "无效的 URL"}), 400
        # 拒绝内网/保留 IP 段（允许 127.0.0.1/localhost 用于本地 Ollama）
        is_localhost = hostname in ("localhost", "127.0.0.1", "::1")
        try:
            ip = ipaddress.ip_address(hostname)
            if ip.is_private and not is_localhost:
                return jsonify({"error": "不允许访问内网地址"}), 400
            if ip.is_link_local:
                return jsonify({"error": "不允许访问链路本地地址"}), 400
        except ValueError:
            pass  # 非 IP 格式（域名），放行由 DNS 解析
        # 限制端口
        port = parsed.port
        if port and port not in (80, 443, 11434, 8000, 8080, 8888, 9997, 5000, 3000):
            return jsonify({"error": f"不允许的端口: {port}"}), 400
    except Exception as e:
        return jsonify({"error": f"URL 解析失败: {e}"}), 400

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
