#!/usr/bin/env python3
"""
API 端点集成测试
验证核心API和配置端点可正常响应
"""

import sys
import os
import json
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["FLASK_SECRET_KEY"] = "test-secret-key-for-testing-32chars!!"

from app import app


class TestHealthEndpoint(unittest.TestCase):
    """健康检查端点测试"""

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
    """配置端点测试"""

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
    """页面端点测试"""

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


class TestAPIAuthAndGating(unittest.TestCase):
    """API认证和权限测试"""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_fusion_requires_license(self):
        """高级融合端点应返回402"""
        resp = self.client.post("/api/fusion",
                                data=json.dumps({"test": "data"}),
                                content_type="application/json")
        self.assertEqual(resp.status_code, 402)
        data = json.loads(resp.data)
        self.assertIn("error", data)

    def test_fusion_basic_available(self):
        """基础融合端点应可用（不要求商业版）"""
        resp = self.client.post("/api/fusion/basic",
                                data=json.dumps({"test": "data"}),
                                content_type="application/json")
        # 缺少参数应返回400，而非402
        self.assertEqual(resp.status_code, 400)

    def test_register_requires_license(self):
        """用户注册端点应返回402（商业版功能）"""
        resp = self.client.post("/api/auth/register",
                                data=json.dumps({"test": "data"}),
                                content_type="application/json")
        self.assertEqual(resp.status_code, 402)

    def test_login_requires_license(self):
        """用户登录端点应返回402（商业版功能）"""
        resp = self.client.post("/api/auth/login",
                                data=json.dumps({"test": "data"}),
                                content_type="application/json")
        self.assertEqual(resp.status_code, 402)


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


if __name__ == "__main__":
    unittest.main(verbosity=2)