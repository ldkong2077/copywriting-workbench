#!/usr/bin/env python3
"""
文案工作台 - 许可证管理模块
开源版(Community)功能矩阵与商业版升级提示。
开源仓库不包含商业许可证签发或验签逻辑；商业功能请使用商业版发行包。
"""

import logging
from enum import Enum

logger = logging.getLogger(__name__)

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

def validate_license_key(license_key):
    """
    开源版不处理商业许可证。
    保留该函数是为了兼容旧测试和旧调用方，始终返回无商业授权。
    """
    return False, {"error": "开源版不包含商业许可证验证逻辑，请使用商业版发行包"}


def load_license():
    """
    开源版始终以 Community 模式运行。
    Returns:
        dict: 包含 edition 和 features 的许可证状态
    """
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
    info = get_current_edition_info()
    print(f"当前版本: {info['edition_name']}")
    print(f"有效期: {info['expiry_date'] or '无限制'}")
    print(f"席位数: {info['seats']}")
    print("\n功能列表:")
    for fid, enabled in info["features"].items():
        desc = FEATURE_MATRIX.get(fid, {}).get("description", fid)
        status = "✓" if enabled else "✗"
        print(f"  [{status}] {fid}: {desc}")
