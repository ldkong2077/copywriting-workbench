#!/usr/bin/env python3
"""
文案工作台 - 许可证管理模块
支持开源版(Community)和商业版(Commercial)功能区分
"""

import os
import hashlib
import hmac
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from enum import Enum

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent
LICENSE_FILE = BASE_DIR / ".license"

# ============================================================================
# 版本定义
# ============================================================================

class Edition(Enum):
    COMMUNITY = "community"
    COMMERCIAL = "commercial"

# ============================================================================
# 功能矩阵：定义各版本可用功能
# ============================================================================

FEATURE_MATRIX = {
    "multi_model_generate": {
        "community": True,
        "commercial": True,
        "description": "多模型并行生成（最多3个模型）",
    },
    "multi_model_optimize": {
        "community": True,
        "commercial": True,
        "description": "多模型并行优化草稿（最多3个模型）",
    },
    "dual_model_review": {
        "community": True,
        "commercial": True,
        "description": "双模型交叉验证审核",
    },
    "local_model_support": {
        "community": True,
        "commercial": True,
        "description": "Ollama 本地模型支持",
    },
    "byok_support": {
        "community": True,
        "commercial": True,
        "description": "BYOK（用户自带API Key）",
    },
    "file_upload": {
        "community": True,
        "commercial": True,
        "description": "文件上传（txt/docx/pdf/png/jpg）",
    },
    "multi_model_generate_extended": {
        "community": False,
        "commercial": True,
        "description": "多模型并行生成（最多4个模型）",
    },
    "multi_model_optimize_extended": {
        "community": False,
        "commercial": True,
        "description": "多模型并行优化（最多4个模型）",
    },
    "basic_fusion": {
        "community": True,
        "commercial": True,
        "description": "基础融合（自动融合所有版本精华）",
    },
    "advanced_fusion": {
        "community": False,
        "commercial": True,
        "description": "高级融合（手动指定融合指令，精准控制）",
    },
    "semantic_compare": {
        "community": False,
        "commercial": True,
        "description": "语义化文档比对",
    },
    "result_download_docx": {
        "community": False,
        "commercial": True,
        "description": "审核报告导出为 Word 文档",
    },
    "version_tagging": {
        "community": False,
        "commercial": True,
        "description": "特色标注（自动分析版本标签）",
    },
    "user_management": {
        "community": False,
        "commercial": True,
        "description": "用户注册/登录/配额管理",
    },
    "usage_statistics": {
        "community": False,
        "commercial": True,
        "description": "用量统计与分析",
    },
    "audit_logging": {
        "community": False,
        "commercial": True,
        "description": "审计日志记录",
    },
    "rate_limiting": {
        "community": False,
        "commercial": True,
        "description": "API 速率限制",
    },
    "only_local_mode": {
        "community": False,
        "commercial": True,
        "description": "ONLY_LOCAL_MODE 离线模式锁定",
    },
}

# ============================================================================
# 许可证验证
# ============================================================================

_LICENSE_SECRET = "cw_license_v2_2024"

# ⚠️ 安全声明：当前许可证机制仅用于功能分层演示和轻量约束。
# _LICENSE_SECRET 为公开常量，不能作为真正的商业授权保护。
# 商业版收费发布时，应将授权校验模块替换为服务端校验或闭源实现。


def _generate_signature(payload_str, secret):
    return hmac.new(
        secret.encode("utf-8"),
        payload_str.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()


def validate_license_key(license_key):
    """
    验证商业版许可证密钥
    格式: CW-XXXX-XXXX-XXXX-XXXX
    返回: (bool, dict) - (是否有效, 许可证信息或错误信息)
    """
    if not license_key or license_key == "CHANGE_ME":
        return False, {"error": "未配置有效的许可证密钥"}

    parts = license_key.split("-")
    if len(parts) != 5 or parts[0] != "CW":
        return False, {"error": "许可证密钥格式无效"}

    # 验证签名
    payload_part = "-".join(parts[1:4])
    signature = parts[4]
    expected = _generate_signature(payload_part, _LICENSE_SECRET)[:16].upper()

    if signature != expected:
        return False, {"error": "许可证密钥验证失败"}

    # 解析有效期
    try:
        expiry_hex = parts[1]
        expiry_ts = int(expiry_hex, 16)
        expiry_date = datetime.fromtimestamp(expiry_ts)
    except (ValueError, OverflowError):
        return False, {"error": "许可证密钥格式无效"}

    if datetime.now() > expiry_date:
        return False, {"error": f"许可证已过期（有效期至 {expiry_date.strftime('%Y-%m-%d')}）"}

    # 解析用户数
    try:
        seats = int(parts[2], 16)
    except ValueError:
        seats = 1

    return True, {
        "edition": "commercial",
        "expiry_date": expiry_date.strftime("%Y-%m-%d"),
        "seats": seats,
        "licensee": f"Licensed-{parts[3]}",
    }


def generate_license_key(expiry_date, seats=1):
    """
    生成商业版许可证密钥（仅供内部管理使用）
    Args:
        expiry_date: datetime 过期日期
        seats: 用户席位数
    Returns:
        许可证密钥字符串
    """
    expiry_hex = format(int(expiry_date.timestamp()), "x").upper()
    seats_hex = format(seats, "x").upper()
    user_hash = hashlib.md5(f"{expiry_hex}:{seats}".encode()).hexdigest()[:8].upper()

    payload = f"{expiry_hex}-{seats_hex}-{user_hash}"
    signature = _generate_signature(payload, _LICENSE_SECRET)[:16].upper()

    return f"CW-{payload}-{signature}"


def load_license():
    """
    加载并验证许可证
    优先从 LICENSE_KEY 环境变量读取，其次从 .license 文件读取
    Returns:
        dict: 包含 edition 和 features 的许可证状态
    """
    license_key = os.environ.get("LICENSE_KEY", "").strip()

    if not license_key:
        if LICENSE_FILE.exists():
            try:
                data = json.loads(LICENSE_FILE.read_text(encoding="utf-8"))
                license_key = data.get("license_key", "")
            except (json.JSONDecodeError, IOError):
                logger.warning("许可证文件读取失败，使用开源版")
                return _community_license()

    if not license_key:
        return _community_license()

    is_valid, info = validate_license_key(license_key)
    if is_valid:
        logger.info(f"商业版许可证已激活，有效期至 {info['expiry_date']}，席位: {info['seats']}")
        return {
            "edition": Edition.COMMERCIAL.value,
            "valid": True,
            "expiry_date": info["expiry_date"],
            "seats": info["seats"],
            "features": {
                k: v["commercial"]
                for k, v in FEATURE_MATRIX.items()
            },
        }
    else:
        logger.warning(f"许可证验证失败: {info.get('error', '未知错误')}，回退到开源版")
        return _community_license()


def _community_license():
    return {
        "edition": Edition.COMMUNITY.value,
        "valid": True,
        "expiry_date": None,
        "seats": 1,
        "features": {
            k: v["community"]
            for k, v in FEATURE_MATRIX.items()
        },
    }


def check_feature(feature_id):
    """
    检查当前许可证是否支持某项功能
    Args:
        feature_id: 功能ID（参见 FEATURE_MATRIX）
    Returns:
        bool: 是否可用
    """
    if feature_id not in FEATURE_MATRIX:
        logger.warning(f"未知功能ID: {feature_id}")
        return False

    license_info = load_license()
    edition = license_info["edition"]
    allowed = FEATURE_MATRIX[feature_id].get(edition, False)

    if not allowed:
        logger.info(f"功能 '{feature_id}' 需要商业版许可证")

    return allowed


def get_feature_matrix_for_display():
    """获取功能矩阵（用于前端展示和文档）"""
    categories = {
        "core_generation": {
            "name": "核心生成能力",
            "features": [
                "multi_model_generate",
                "multi_model_optimize",
                "dual_model_review",
            ],
        },
        "deployment": {
            "name": "部署与接入",
            "features": [
                "local_model_support",
                "byok_support",
                "only_local_mode",
            ],
        },
        "advanced_features": {
            "name": "高级功能",
            "features": [
                "multi_model_generate_extended",
                "multi_model_optimize_extended",
                "basic_fusion",
                "advanced_fusion",
                "semantic_compare",
                "version_tagging",
            ],
        },
        "enterprise": {
            "name": "企业级功能",
            "features": [
                "user_management",
                "usage_statistics",
                "audit_logging",
                "rate_limiting",
                "result_download_docx",
                "file_upload",
            ],
        },
    }

    result = {}
    for cat_id, cat_info in categories.items():
        result[cat_id] = {
            "name": cat_info["name"],
            "items": [
                {
                    "id": fid,
                    "description": FEATURE_MATRIX[fid]["description"],
                    "community": FEATURE_MATRIX[fid]["community"],
                    "commercial": FEATURE_MATRIX[fid]["commercial"],
                }
                for fid in cat_info["features"]
            ],
        }

    return result


def get_current_edition_info():
    """获取当前版本信息"""
    license_info = load_license()
    return {
        "edition": license_info["edition"],
        "edition_name": "商业版" if license_info["edition"] == Edition.COMMERCIAL.value else "开源版",
        "expiry_date": license_info.get("expiry_date"),
        "seats": license_info.get("seats", 1),
        "features": license_info["features"],
    }


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "generate":
        expiry = datetime.now() + timedelta(days=365)
        key = generate_license_key(expiry, seats=5)
        print(f"许可证密钥: {key}")
        print(f"有效期至: {expiry.strftime('%Y-%m-%d')}")
        print(f"席位数: 5")

        is_valid, info = validate_license_key(key)
        print(f"验证结果: {'有效' if is_valid else '无效'}")
        if is_valid:
            print(f"  信息: {info}")
    else:
        info = get_current_edition_info()
        print(f"当前版本: {info['edition_name']}")
        print(f"有效期: {info['expiry_date'] or '无限制'}")
        print(f"席位数: {info['seats']}")
        print("\n功能列表:")
        for fid, enabled in info["features"].items():
            desc = FEATURE_MATRIX.get(fid, {}).get("description", fid)
            status = "✓" if enabled else "✗"
            print(f"  [{status}] {fid}: {desc}")