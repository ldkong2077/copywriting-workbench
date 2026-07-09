#!/usr/bin/env python3
"""
API 端点集成测试
验证核心API可正常响应，认证和配额中间件正常工作
"""

import sys
import os
import json
import unittest
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["FLASK_SECRET_KEY"] = "test-secret-key-for-testing-32chars!!"

# 使用临时数据库，不污染真实数据
import db as db_module
db_module.DB_PATH = os.path.join(tempfile.gettempdir(), "test_copywriting.db")

# 清理可能存在的旧测试数据库
if os.path.exists(db_module.DB_PATH):
    os.remove(db_module.DB_PATH)

# 初始化数据库
db_module.init_db()

# 创建测试用户和 API Key
_TEST_USER = "testuser"
_TEST_PASS = "testpass123"
_TEST_USER_ID = db_module.create_user(_TEST_USER, _TEST_PASS, tier="premium")
_TEST_API_KEY = db_module.create_api_key(_TEST_USER_ID)

from app import app


class TestHealthEndpoint(unittest.TestCase):
    """健康检查端点测试（公开）"""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_health_returns_200(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertEqual(data["status"], "ok")

    def test_health_has_model_info(self):
        resp = self.client.get("/api/health")
        data = json.loads(resp.data)
        self.assertIn("status", data)
        self.assertIn("all_models", data)


class TestConfigEndpoints(unittest.TestCase):
    """配置端点测试（公开）"""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_models_returns_data(self):
        resp = self.client.get("/api/models")
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("models", data)
        self.assertIsInstance(data["models"], list)

    def test_modules_returns_data(self):
        resp = self.client.get("/api/modules")
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("modules", data)

    def test_scenes_returns_data(self):
        resp = self.client.get("/api/scenes")
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("scenes", data)

    def test_providers_returns_data(self):
        resp = self.client.get("/api/providers")
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("providers", data)

    def test_version_returns_data(self):
        resp = self.client.get("/api/version")
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("edition", data)
        self.assertIn("edition_name", data)
        self.assertIn("features", data)
        self.assertIn("feature_matrix", data)


class TestPageEndpoints(unittest.TestCase):
    """页面端点测试（公开）"""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_index_returns_200(self):
        resp = self.client.get("/")
        self.assertIn(resp.status_code, [200, 302])

    def test_index_content_type(self):
        resp = self.client.get("/")
        if resp.status_code == 200:
            self.assertIn("text/html", resp.content_type)


class TestAuthRequired(unittest.TestCase):
    """认证保护测试 — 业务路由必须提供有效API Key"""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def _headers(self):
        return {"Content-Type": "application/json"}

    def test_generate_requires_auth(self):
        resp = self.client.post("/api/generate", data=json.dumps({"topic": "t", "requirements": "r", "model_ids": ["glm-4.7-flash", "glm-4-flash-250414"]}), content_type="application/json")
        self.assertEqual(resp.status_code, 401)
        data = json.loads(resp.data)
        self.assertIn("error", data)

    def test_optimize_requires_auth(self):
        resp = self.client.post("/api/optimize", data=json.dumps({"draft": "test", "requirements": "r", "model_ids": ["glm-4.7-flash", "glm-4-flash-250414"]}), content_type="application/json")
        self.assertEqual(resp.status_code, 401)

    def test_review_requires_auth(self):
        resp = self.client.post("/api/review", data=json.dumps({"content": "test"}), content_type="application/json")
        self.assertEqual(resp.status_code, 401)

    def test_fusion_requires_auth(self):
        resp = self.client.post("/api/fusion", data=json.dumps({"test": "data"}), content_type="application/json")
        self.assertEqual(resp.status_code, 401)

    def test_fusion_basic_requires_auth(self):
        resp = self.client.post("/api/fusion/basic", data=json.dumps({"test": "data"}), content_type="application/json")
        self.assertEqual(resp.status_code, 401)

    def test_compare_requires_auth(self):
        resp = self.client.post("/api/compare", data=json.dumps({"test": "data"}), content_type="application/json")
        self.assertEqual(resp.status_code, 401)

    def test_invalid_api_key_rejected(self):
        resp = self.client.post("/api/generate",
                                data=json.dumps({"topic": "t", "requirements": "r", "model_ids": ["glm-4.7-flash", "glm-4-flash-250414"]}),
                                content_type="application/json",
                                headers={"X-API-Key": "invalid-key-12345"})
        self.assertEqual(resp.status_code, 401)

    def test_valid_api_key_accepted(self):
        resp = self.client.post("/api/generate",
                                data=json.dumps({"topic": "t", "requirements": "r", "model_ids": ["glm-4.7-flash", "glm-4-flash-250414"]}),
                                content_type="application/json",
                                headers={"X-API-Key": _TEST_API_KEY})
        # 认证通过但缺少参数，应返回400而非401
        self.assertEqual(resp.status_code, 400)

    def test_download_requires_auth(self):
        resp = self.client.get("/api/download/foo/docx")
        self.assertEqual(resp.status_code, 401)


class TestAPILicenseGating(unittest.TestCase):
    """功能权限测试 — 使用有效API Key时的许可证门控"""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.headers = {"Content-Type": "application/json", "X-API-Key": _TEST_API_KEY}

    def test_fusion_requires_commercial_license(self):
        """高级融合端点应返回402（需要商业许可证）"""
        resp = self.client.post("/api/fusion",
                                data=json.dumps({"test": "data"}),
                                content_type="application/json",
                                headers=self.headers)
        self.assertEqual(resp.status_code, 402)

    def test_fusion_basic_missing_params(self):
        """基础融合端点缺少参数应返回400（而非402）"""
        resp = self.client.post("/api/fusion/basic",
                                data=json.dumps({"test": "data"}),
                                content_type="application/json",
                                headers=self.headers)
        self.assertEqual(resp.status_code, 400)

    def test_compare_requires_commercial_license(self):
        """语义比对端点应返回402"""
        resp = self.client.post("/api/compare",
                                data=json.dumps({"version_a": "a", "version_b": "b"}),
                                content_type="application/json",
                                headers=self.headers)
        self.assertEqual(resp.status_code, 402)

    def test_register_requires_commercial_license(self):
        """用户注册端点应返回402"""
        resp = self.client.post("/api/auth/register",
                                data=json.dumps({"username": "newuser", "password": "pass123"}),
                                content_type="application/json",
                                headers=self.headers)
        self.assertEqual(resp.status_code, 402)

    def test_login_requires_commercial_license(self):
        """用户登录端点应返回402"""
        resp = self.client.post("/api/auth/login",
                                data=json.dumps({"username": "test", "password": "test"}),
                                content_type="application/json",
                                headers=self.headers)
        self.assertEqual(resp.status_code, 402)


class TestQuotaEnforcement(unittest.TestCase):
    """配额中间件测试"""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.headers = {"Content-Type": "application/json", "X-API-Key": _TEST_API_KEY}

    def test_generate_with_custom_keys_bypasses_quota(self):
        """BYOK模式（提供custom_keys）应跳过配额检查"""
        resp = self.client.post("/api/generate",
                                data=json.dumps({
                                    "topic": "test topic",
                                    "requirements": "test req",
                                    "model_ids": ["glm-4.7-flash", "glm-4-flash-250414"],
                                    "custom_keys": {"zhipu": "test-key-for-byok"},
                                }),
                                content_type="application/json",
                                headers=self.headers)
        # BYOK模式跳过配额，请求被正常处理（LLM调用失败返回带错误内容的200）
        data = json.loads(resp.data)
        err_msg = data.get("error", "") or data.get("result", {}).get("error", "")
        self.assertNotIn("配额", err_msg, "不应出现配额错误信息")


class TestStaticAssets(unittest.TestCase):
    """静态资源测试"""

    def setUp(self):
        self.client = app.test_client()

    def test_css_served(self):
        resp = self.client.get("/static/style.css")
        self.assertIn(resp.status_code, [200, 304])

    def test_js_served(self):
        resp = self.client.get("/static/app.js")
        self.assertIn(resp.status_code, [200, 304])


class TestAuthMiddleware(unittest.TestCase):
    """认证中间件单元测试"""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_auth_via_x_api_key_header(self):
        resp = self.client.post("/api/generate",
                                data=json.dumps({"topic": "t", "requirements": "r", "model_ids": ["glm-4.7-flash", "glm-4-flash-250414"]}),
                                content_type="application/json",
                                headers={"X-API-Key": _TEST_API_KEY})
        self.assertNotEqual(resp.status_code, 401)

    def test_auth_via_bearer_token(self):
        resp = self.client.post("/api/generate",
                                data=json.dumps({"topic": "t", "requirements": "r", "model_ids": ["glm-4.7-flash", "glm-4-flash-250414"]}),
                                content_type="application/json",
                                headers={"Authorization": f"Bearer {_TEST_API_KEY}"})
        self.assertNotEqual(resp.status_code, 401)

    def test_public_routes_no_auth(self):
        """健康检查等公开路由不需要认证"""
        for path in ["/api/health", "/api/version", "/api/models", "/api/modules", "/api/scenes"]:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, f"{path} 应返回200")


if __name__ == "__main__":
    unittest.main(verbosity=2)
