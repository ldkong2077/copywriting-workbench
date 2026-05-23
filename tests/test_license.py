#!/usr/bin/env python3
"""
许可证模块测试
验证版本区分、功能矩阵、许可证验证等核心机制
"""

import sys
import os
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from license_manager import (
    Edition,
    FEATURE_MATRIX,
    validate_license_key,
    generate_license_key,
    load_license,
    check_feature,
    get_current_edition_info,
    get_feature_matrix_for_display,
)


class TestEditionEnum(unittest.TestCase):
    """版本枚举测试"""

    def test_editions_exist(self):
        self.assertEqual(Edition.COMMUNITY.value, "community")
        self.assertEqual(Edition.COMMERCIAL.value, "commercial")


class TestFeatureMatrix(unittest.TestCase):
    """功能矩阵测试"""

    def test_core_features_community(self):
        """核心功能在开源版中应可用"""
        for fid in ["multi_model_generate", "multi_model_optimize",
                     "dual_model_review", "local_model_support",
                     "byok_support", "file_upload"]:
            with self.subTest(feature=fid):
                self.assertTrue(FEATURE_MATRIX[fid]["community"],
                                f"功能 {fid} 应在开源版中可用")

    def test_basic_fusion_in_community(self):
        """基础融合在开源版中应可用"""
        self.assertTrue(FEATURE_MATRIX["basic_fusion"]["community"],
                        "基础融合应在开源版中可用")

    def test_advanced_fusion_commercial_only(self):
        """高级融合仅商业版可用"""
        self.assertTrue(FEATURE_MATRIX["advanced_fusion"]["commercial"])
        self.assertFalse(FEATURE_MATRIX["advanced_fusion"]["community"])

    def test_commercial_only_features(self):
        """商业版专有功能验证"""
        commercial_only = [
            "multi_model_generate_extended",
            "multi_model_optimize_extended",
            "advanced_fusion",
            "semantic_compare",
            "result_download_docx",
            "version_tagging",
            "user_management",
            "usage_statistics",
            "audit_logging",
            "rate_limiting",
            "only_local_mode",
        ]
        for fid in commercial_only:
            with self.subTest(feature=fid):
                self.assertTrue(FEATURE_MATRIX[fid]["commercial"],
                                f"功能 {fid} 应在商业版中可用")
                self.assertFalse(FEATURE_MATRIX[fid]["community"],
                                 f"功能 {fid} 不应在开源版中可用")

    def test_all_features_defined(self):
        """确保所有功能在两个版本中都有定义"""
        for fid, defn in FEATURE_MATRIX.items():
            with self.subTest(feature=fid):
                self.assertIn("community", defn)
                self.assertIn("commercial", defn)
                self.assertIn("description", defn)


class TestLicenseValidation(unittest.TestCase):
    """许可证验证测试"""

    def test_empty_key_rejected(self):
        is_valid, info = validate_license_key("")
        self.assertFalse(is_valid)

    def test_change_me_rejected(self):
        is_valid, info = validate_license_key("CHANGE_ME")
        self.assertFalse(is_valid)

    def test_invalid_format_rejected(self):
        is_valid, info = validate_license_key("INVALID-KEY-FORMAT")
        self.assertFalse(is_valid)

    def test_wrong_prefix_rejected(self):
        is_valid, info = validate_license_key("XX-AAAA-BBBB-CCCC-DDDD")
        self.assertFalse(is_valid)

    def test_generate_and_validate(self):
        """生成许可证密钥并验证"""
        expiry = datetime.now() + timedelta(days=365)
        key = generate_license_key(expiry, seats=5)
        self.assertTrue(key.startswith("CW-"))

        is_valid, info = validate_license_key(key)
        self.assertTrue(is_valid)
        self.assertEqual(info["edition"], "commercial")
        self.assertEqual(info["seats"], 5)

    def test_expired_license_rejected(self):
        """过期许可证应被拒绝"""
        expiry = datetime.now() - timedelta(days=1)
        key = generate_license_key(expiry)
        is_valid, info = validate_license_key(key)
        self.assertFalse(is_valid)
        self.assertIn("已过期", info.get("error", ""))


class TestCommunityLicense(unittest.TestCase):
    """开源版许可证行为测试"""

    def setUp(self):
        self._orig_key = os.environ.get("LICENSE_KEY")
        os.environ.pop("LICENSE_KEY", None)

    def tearDown(self):
        if self._orig_key:
            os.environ["LICENSE_KEY"] = self._orig_key

    def test_no_license_returns_community(self):
        """无许可证时应返回开源版"""
        info = load_license()
        self.assertEqual(info["edition"], Edition.COMMUNITY.value)

    def test_no_license_check_feature(self):
        """无许可证时核心功能应可用"""
        self.assertTrue(check_feature("multi_model_generate"))
        self.assertTrue(check_feature("basic_fusion"))
        self.assertFalse(check_feature("advanced_fusion"))
        self.assertFalse(check_feature("semantic_compare"))


class TestFeatureMatrixDisplay(unittest.TestCase):
    """功能矩阵展示测试"""

    def test_matrix_has_categories(self):
        matrix = get_feature_matrix_for_display()
        expected = ["core_generation", "deployment", "advanced_features", "enterprise"]
        for cat in expected:
            with self.subTest(category=cat):
                self.assertIn(cat, matrix)
                self.assertIn("name", matrix[cat])
                self.assertIn("items", matrix[cat])

    def test_basic_fusion_in_display(self):
        """基础融合应在展示矩阵的advanced_features中"""
        matrix = get_feature_matrix_for_display()
        af = matrix.get("advanced_features", {})
        feat_ids = [item["id"] for item in af.get("items", [])]
        self.assertIn("basic_fusion", feat_ids)
        self.assertIn("advanced_fusion", feat_ids)


if __name__ == "__main__":
    unittest.main(verbosity=2)