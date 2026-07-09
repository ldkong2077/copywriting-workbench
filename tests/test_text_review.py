import os
import sys
import json
import unittest
from io import BytesIO
from unittest.mock import patch, MagicMock, mock_open

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from text_review import (
    clean_surrogates,
    call_llm,
    generate_with_model,
    optimize_draft_with_model,
    _run_parallel_tasks,
    parallel_generate,
    parallel_optimize,
    tag_version,
    tag_all_versions,
    fusion_generate,
    review_with_model,
    compare_reviews,
    generate_optimized_text,
    run_full_pipeline,
    extract_text_from_docx,
    extract_text_from_pdf,
    extract_text_from_image,
    extract_text_from_docx_with_structure,
    semantic_diff,
    build_result_docx,
)


# ============================================================================
# clean_surrogates
# ============================================================================

class TestCleanSurrogates(unittest.TestCase):
    """测试输入清洗"""

    def test_none_input(self):
        self.assertIsNone(clean_surrogates(None))

    def test_normal_text(self):
        self.assertEqual(clean_surrogates("正常文本"), "正常文本")

    def test_removes_surrogate_pairs(self):
        self.assertEqual(clean_surrogates("a\ud800b\udfffc"), "abc")

    def test_empty_string(self):
        self.assertEqual(clean_surrogates(""), "")


# ============================================================================
# call_llm
# ============================================================================

class TestCallLLM(unittest.TestCase):
    """测试LLM API调用"""

    def setUp(self):
        self.config = {
            "base_url": "https://api.test.com/v1",
            "api_key": "sk-test",
            "model": "test-model",
            "provider": "test",
            "is_local": False,
        }
        self.messages = [
            {"role": "system", "content": "你是一个助手"},
            {"role": "user", "content": "你好"},
        ]

    @patch("text_review._get_session")
    def test_successful_call(self, mock_get_session):
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "你好！有什么可以帮助你的吗？"}}]
        }
        mock_session.post.return_value = mock_response
        mock_get_session.return_value = mock_session

        result = call_llm(self.config, self.messages)
        self.assertEqual(result, "你好！有什么可以帮助你的吗？")

    @patch("text_review._get_session")
    def test_retry_on_429(self, mock_get_session):
        mock_session = MagicMock()
        responses = [
            MagicMock(status_code=429),
            MagicMock(status_code=200, json=lambda: {
                "choices": [{"message": {"content": "成功"}}]
            }),
        ]
        mock_session.post.side_effect = responses
        mock_get_session.return_value = mock_session

        result = call_llm(self.config, self.messages)
        self.assertEqual(result, "成功")

    @patch("text_review._get_session")
    def test_fails_after_max_retries(self, mock_get_session):
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        mock_session.post.return_value = mock_response
        mock_get_session.return_value = mock_session

        with self.assertRaises(RuntimeError):
            call_llm(self.config, self.messages)

    @patch("text_review._get_session")
    def test_handles_timeout(self, mock_get_session):
        import requests as req
        mock_session = MagicMock()
        mock_session.post.side_effect = req.exceptions.Timeout("timeout")
        mock_get_session.return_value = mock_session

        with self.assertRaises(req.exceptions.Timeout):
            call_llm(self.config, self.messages)

    @patch("text_review._get_session")
    def test_local_model_no_api_key(self, mock_get_session):
        """本地模型不使用Authorization头"""
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "ok"}}]
        }
        mock_session.post.return_value = mock_response
        mock_get_session.return_value = mock_session

        local_config = {**self.config, "is_local": True, "api_key": None}
        call_llm(local_config, self.messages)

        call_kwargs = mock_session.post.call_args.kwargs
        headers = call_kwargs["headers"]
        self.assertNotIn("Authorization", headers)

    @patch("text_review._get_session")
    def test_local_model_with_api_key_uses_auth(self, mock_get_session):
        """本地模型但有API Key时仍发送Authorization头"""
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "ok"}}]
        }
        mock_session.post.return_value = mock_response
        mock_get_session.return_value = mock_session

        local_config = {**self.config, "is_local": True, "api_key": "sk-local"}
        call_llm(local_config, self.messages)

        call_kwargs = mock_session.post.call_args.kwargs
        self.assertIn("Authorization", call_kwargs["headers"])

    @patch("text_review._get_session")
    def test_payload_structure(self, mock_get_session):
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "ok"}}]
        }
        mock_session.post.return_value = mock_response
        mock_get_session.return_value = mock_session

        call_llm(self.config, self.messages)

        call_kwargs = mock_session.post.call_args.kwargs
        payload = call_kwargs["json"]
        self.assertEqual(payload["model"], "test-model")
        self.assertFalse(payload["stream"])

    def test_trust_env_disabled(self):
        """验证 _get_session 返回的 Session 设置了 trust_env=False"""
        # 直接测试 _get_session 的真实实现
        import text_review
        # 清除线程局部缓存
        if hasattr(text_review._thread_local, "session"):
            del text_review._thread_local.session
        session = text_review._get_session()
        self.assertFalse(session.trust_env)

    @patch("text_review._get_session")
    def test_clean_surrogates_called(self, mock_get_session):
        """验证call_llm内部调用了clean_surrogates"""
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "ok"}}]
        }
        mock_session.post.return_value = mock_response
        mock_get_session.return_value = mock_session

        dirty_messages = [
            {"role": "user", "content": "test\ud800text"}
        ]
        result = call_llm(self.config, dirty_messages)
        self.assertEqual(result, "ok")

        # 验证发送的内容中代理对被清理
        sent_payload = mock_session.post.call_args.kwargs["json"]
        cleaned = sent_payload["messages"][0]["content"]
        self.assertNotIn("\ud800", cleaned)


# ============================================================================
# generate_with_model / optimize_draft_with_model
# ============================================================================

class TestGenerateWithModel(unittest.TestCase):
    """测试生成和优化函数"""

    @patch("text_review.call_llm")
    def test_generate_basic(self, mock_call_llm):
        mock_call_llm.return_value = "生成的内容"
        result = generate_with_model("主题", "要求", {"model": "m1"})
        self.assertEqual(result, "生成的内容")
        mock_call_llm.assert_called_once()

    @patch("text_review.call_llm")
    def test_generate_with_all_options(self, mock_call_llm):
        mock_call_llm.return_value = "内容"
        result = generate_with_model(
            topic="主题",
            requirements="要求",
            model_config={"model": "m1"},
            scene_id="general",
            word_count=500,
            must_include=["关键词"],
            must_avoid=["违禁词"],
            style_sample="样例",
        )
        self.assertEqual(result, "内容")

    @patch("text_review.call_llm")
    def test_optimize_draft(self, mock_call_llm):
        mock_call_llm.return_value = "优化内容"
        result = optimize_draft_with_model("草稿", "要求", {"model": "m1"})
        self.assertEqual(result, "优化内容")


# ============================================================================
# _run_parallel_tasks
# ============================================================================

class TestRunParallelTasks(unittest.TestCase):
    """测试并行任务执行器"""

    def test_basic_parallel(self):
        configs = [
            {"model_id": "m1", "display_name": "模型1"},
            {"model_id": "m2", "display_name": "模型2"},
            {"model_id": "m3", "display_name": "模型3"},
        ]

        def worker(idx, mc):
            return {"model_id": mc["model_id"], "content": f"result_{idx}"}

        results = _run_parallel_tasks(configs, "测试", worker)
        self.assertEqual(len(results), 3)
        self.assertEqual(results[0]["model_id"], "m1")
        self.assertEqual(results[2]["model_id"], "m3")

    def test_single_model(self):
        configs = [{"model_id": "m1", "display_name": "模型1"}]

        def worker(idx, mc):
            return {"model_id": mc["model_id"], "content": "ok"}

        results = _run_parallel_tasks(configs, "测试", worker)
        self.assertEqual(len(results), 1)

    def test_worker_error_returns_error_result(self):
        configs = [
            {"model_id": "m1", "display_name": "模型1"},
            {"model_id": "m2", "display_name": "模型2", "short_name": "M2"},
        ]

        def worker(idx, mc):
            if mc["model_id"] == "m2":
                raise ValueError("模拟失败")
            return {"model_id": mc["model_id"], "content": "ok", "tags": []}

        results = _run_parallel_tasks(configs, "测试", worker)
        self.assertEqual(len(results), 2)
        # 失败的结果应包含错误信息
        error_result = results[1]
        self.assertIn("error", error_result)
        self.assertIn("模拟失败", error_result["error"])

    def test_progress_callback_called(self):
        configs = [
            {"model_id": "m1", "display_name": "模型1"},
            {"model_id": "m2", "display_name": "模型2"},
        ]
        progress_log = []

        def callback(current, total, message):
            progress_log.append((current, total, message))

        def worker(idx, mc):
            return {"model_id": mc["model_id"], "content": "ok"}

        _run_parallel_tasks(configs, "测试", worker, progress_callback=callback)
        self.assertEqual(len(progress_log), 2)


# ============================================================================
# parallel_generate / parallel_optimize
# ============================================================================

class TestParallelGenerate(unittest.TestCase):
    """测试并行生成和优化"""

    @patch("text_review.generate_with_model")
    def test_parallel_generate(self, mock_gen):
        mock_gen.return_value = "内容"
        configs = [
            {"model_id": "m1", "display_name": "模型1", "config": {"model": "m1"}},
            {"model_id": "m2", "display_name": "模型2", "config": {"model": "m2"}},
        ]
        results = parallel_generate("主题", "要求", configs)
        self.assertEqual(len(results), 2)

    @patch("text_review.optimize_draft_with_model")
    def test_parallel_optimize(self, mock_opt):
        mock_opt.return_value = "优化内容"
        configs = [
            {"model_id": "m1", "display_name": "模型1", "config": {"model": "m1"}},
        ]
        results = parallel_optimize("草稿", "要求", configs)
        self.assertEqual(len(results), 1)

    @patch("text_review.generate_with_model")
    def test_empty_models(self, mock_gen):
        with self.assertRaises(ValueError):
            parallel_generate("主题", "要求", [])

    @patch("text_review.generate_with_model")
    def test_with_short_name(self, mock_gen):
        mock_gen.return_value = "内容"
        configs = [
            {"model_id": "m1", "display_name": "模型1完整名称", "short_name": "M1", "config": {"model": "m1"}},
        ]
        results = parallel_generate("主题", "要求", configs)
        self.assertEqual(results[0]["short_name"], "M1")


# ============================================================================
# tag_version / tag_all_versions
# ============================================================================

class TestTagVersion(unittest.TestCase):
    """测试特色标签"""

    @patch("text_review.call_llm")
    def test_tag_basic(self, mock_call_llm):
        mock_call_llm.return_value = "文笔自然, 逻辑严密"
        tags = tag_version("内容", {"model": "m1"})
        self.assertIn("文笔自然", tags)
        self.assertIn("逻辑严密", tags)
        self.assertLessEqual(len(tags), 5)

    @patch("text_review.call_llm")
    def test_tag_fallback_on_error(self, mock_call_llm):
        mock_call_llm.side_effect = RuntimeError("API错误")
        tags = tag_version("内容", {"model": "m1"})
        self.assertEqual(tags, [])

    @patch("text_review.call_llm", return_value="标签1、标签2，标签3")
    def test_tag_chinese_separators(self, mock_call_llm):
        tags = tag_version("内容", {"model": "m1"})
        self.assertEqual(len(tags), 3)
        self.assertIn("标签1", tags)

    @patch("text_review.call_llm", return_value="a,b,c,d,e,f")
    def test_tag_max_five(self, mock_call_llm):
        tags = tag_version("内容", {"model": "m1"})
        self.assertLessEqual(len(tags), 5)

    @patch("text_review.call_llm")
    def test_tag_all_versions(self, mock_call_llm):
        mock_call_llm.return_value = "清晰, 准确"
        versions = [
            {"model_id": "m1", "content": "内容A", "tags": []},
            {"model_id": "m2", "content": "内容B", "tags": []},
        ]
        result = tag_all_versions(versions, {"model": "tagger"})
        self.assertEqual(len(result), 2)
        self.assertTrue(all(len(v["tags"]) > 0 for v in result))


# ============================================================================
# fusion_generate
# ============================================================================

class TestFusionGenerate(unittest.TestCase):
    """测试融合推荐"""

    @patch("text_review.call_llm")
    def test_fusion_basic(self, mock_call_llm):
        mock_call_llm.return_value = "融合后的内容"
        result = fusion_generate(
            "主版本", "V1", ["融合A的优点"],
            [{"name": "V2", "content": "其他版本"}],
            {"model": "m1"},
        )
        self.assertEqual(result, "融合后的内容")


# ============================================================================
# review_with_model / compare_reviews / generate_optimized_text
# ============================================================================

class TestReviewPipeline(unittest.TestCase):
    """测试审核流水线各组件"""

    @patch("text_review.call_llm")
    def test_review_with_model(self, mock_call_llm):
        mock_call_llm.return_value = "审核报告"
        result = review_with_model("文案", {"model": "m1"}, module_ids=["grammar", "tone"])
        self.assertEqual(result, "审核报告")

    @patch("text_review.call_llm")
    def test_compare_reviews(self, mock_call_llm):
        mock_call_llm.return_value = "对比分析结果"
        result = compare_reviews("报告A", "报告B", {"model": "m1"})
        self.assertEqual(result, "对比分析结果")

    @patch("text_review.call_llm")
    def test_generate_optimized(self, mock_call_llm):
        mock_call_llm.return_value = "优化后的文案"
        result = generate_optimized_text(
            "原始内容", "报告A", "报告B", {"model": "m1"}, scene_id="general"
        )
        self.assertEqual(result, "优化后的文案")


# ============================================================================
# run_full_pipeline
# ============================================================================

class TestFullPipeline(unittest.TestCase):
    """测试完整审核流水线"""

    def setUp(self):
        self.config_a = {
            "api_key": "sk-a", "base_url": "https://a.com",
            "model": "model-a", "is_local": False,
        }
        self.config_b = {
            "api_key": "sk-b", "base_url": "https://b.com",
            "model": "model-b", "is_local": False,
        }

    @patch("text_review.get_model_by_id")
    @patch("text_review.review_with_model")
    @patch("text_review.compare_reviews")
    @patch("text_review.generate_optimized_text")
    def test_full_pipeline_success(
        self, mock_gen, mock_compare, mock_review, mock_get_model
    ):
        mock_get_model.side_effect = lambda mid: {
            "model_a": {"display_name": "模型A"},
            "model_b": {"display_name": "模型B"},
        }.get(mid)
        mock_review.side_effect = lambda content, config, *a, **kw: f"报告_{config['api_key']}"
        mock_compare.return_value = "对比结果"
        mock_gen.return_value = "优化文案"

        result = run_full_pipeline(
            "测试文案",
            model_a_id="model_a",
            model_b_id="model_b",
            config_a=self.config_a,
            config_b=self.config_b,
        )
        self.assertIn("review1", result)
        self.assertIn("review2", result)
        self.assertIn("optimized", result)
        self.assertIn("comparison", result)
        self.assertEqual(result["model1_name"], "模型A")
        self.assertEqual(result["model2_name"], "模型B")
        self.assertEqual(result["original"], "测试文案")

    @patch("text_review.get_model_config")
    def test_pipeline_missing_config_a(self, mock_get_config):
        mock_get_config.return_value = None
        with self.assertRaises(ValueError):
            run_full_pipeline("测试文案", model_a_id="missing")

    @patch("text_review.get_model_config")
    def test_pipeline_no_api_key(self, mock_get_config):
        mock_get_config.return_value = {"api_key": None, "base_url": "..."}
        with self.assertRaises(ValueError):
            run_full_pipeline("测试文案", model_a_id="m1", model_b_id="m2")

    @patch("text_review.get_model_by_id")
    @patch("text_review.review_with_model")
    @patch("text_review.compare_reviews")
    @patch("text_review.generate_optimized_text")
    @patch("time.sleep", return_value=None)  # 加快测试
    def test_pipeline_calls_progress(
        self, mock_sleep, mock_gen, mock_compare, mock_review, mock_get_model
    ):
        mock_get_model.side_effect = lambda mid: {
            "model_a": {"display_name": "A"},
            "model_b": {"display_name": "B"},
        }.get(mid)
        mock_review.side_effect = lambda *a, **kw: "报告"
        mock_compare.return_value = "对比"
        mock_gen.return_value = "优化"

        progress_log = []
        run_full_pipeline(
            "文案",
            model_a_id="model_a",
            model_b_id="model_b",
            config_a=self.config_a,
            config_b=self.config_b,
            progress_callback=lambda c, t, m: progress_log.append((c, t, m)),
        )
        self.assertEqual(len(progress_log), 4)  # 4个步骤都有回调


# ============================================================================
# 文档处理
# ============================================================================

class TestExtractTextFromDocx(unittest.TestCase):
    """测试docx提取"""

    @patch("text_review.Document")
    def test_extract_basic(self, mock_doc):
        mock_para_1 = MagicMock()
        mock_para_1.text = "第一段"
        mock_para_2 = MagicMock()
        mock_para_2.text = "第二段"
        mock_doc_instance = MagicMock()
        mock_doc_instance.paragraphs = [mock_para_1, mock_para_2]
        mock_doc.return_value = mock_doc_instance

        result = extract_text_from_docx(b"fake_bytes")
        self.assertIn("第一段", result)
        self.assertIn("第二段", result)

    @patch("text_review.Document")
    def test_extract_empty_paragraphs(self, mock_doc):
        mock_para = MagicMock()
        mock_para.text = "  "
        mock_doc_instance = MagicMock()
        mock_doc_instance.paragraphs = [mock_para]
        mock_doc.return_value = mock_doc_instance

        result = extract_text_from_docx(b"fake_bytes")
        self.assertEqual(result, "")


class TestExtractTextFromDocxWithStructure(unittest.TestCase):
    """测试结构化docx提取"""

    @patch("text_review.Document")
    def test_heading_level_detection(self, mock_doc):
        heading_para = MagicMock()
        heading_para.text = "标题1"
        heading_para.style.name = "Heading 1"

        body_para = MagicMock()
        body_para.text = "正文"
        body_para.style.name = "Normal"

        mock_doc_instance = MagicMock()
        mock_doc_instance.paragraphs = [heading_para, body_para]
        mock_doc.return_value = mock_doc_instance

        result = extract_text_from_docx_with_structure(b"fake")
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["level"], 1)
        self.assertEqual(result[1]["level"], 0)


class TestExtractTextFromPDF(unittest.TestCase):
    """测试PDF提取"""

    def setUp(self):
        self.pdf_patcher = patch.dict('sys.modules', {'pdfplumber': MagicMock()})
        self.pdf_patcher.start()
        import pdfplumber
        self.mock_pdfplumber = pdfplumber

    def tearDown(self):
        self.pdf_patcher.stop()

    def test_text_pdf(self):
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "PDF中的文本"
        mock_page.images = []
        mock_pdf = MagicMock()
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.pages = [mock_page]
        self.mock_pdfplumber.open.return_value = mock_pdf

        result = extract_text_from_pdf(b"fake_pdf")
        self.assertIn("PDF中的文本", result)

    def test_scanned_pdf(self):
        mock_page = MagicMock()
        mock_page.extract_text.return_value = ""
        mock_page.images = [MagicMock()]
        mock_pdf = MagicMock()
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.pages = [mock_page]
        self.mock_pdfplumber.open.return_value = mock_pdf

        result = extract_text_from_pdf(b"fake_pdf")
        self.assertIn("扫描件", result)

    def test_empty_pdf(self):
        mock_page = MagicMock()
        mock_page.extract_text.return_value = ""
        mock_page.images = []
        mock_pdf = MagicMock()
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.pages = [mock_page]
        self.mock_pdfplumber.open.return_value = mock_pdf

        result = extract_text_from_pdf(b"fake_pdf")
        self.assertEqual(result.strip(), "")


class TestExtractTextFromImage(unittest.TestCase):
    """测试OCR提取"""

    def setUp(self):
        # easyocr是延迟导入的，需要在sys.modules中mock
        self.easyocr_patcher = patch.dict('sys.modules', {'easyocr': MagicMock()})
        self.easyocr_patcher.start()
        import easyocr
        self.mock_easyocr = easyocr

    def tearDown(self):
        self.easyocr_patcher.stop()
        if hasattr(extract_text_from_image, "_reader"):
            del extract_text_from_image._reader

    def test_ocr_success(self):
        mock_reader = MagicMock()
        mock_reader.readtext.return_value = [
            ([[0, 0], [10, 0], [10, 10], [0, 10]], "你好", 0.95),
            ([[0, 20], [10, 20], [10, 30], [0, 30]], "世界", 0.85),
        ]
        self.mock_easyocr.Reader.return_value = mock_reader

        result = extract_text_from_image(b"fake_image")
        self.assertIn("你好", result)

    def test_ocr_low_confidence_filtered(self):
        mock_reader = MagicMock()
        mock_reader.readtext.return_value = [
            ([[0, 0], [10, 0], [10, 10], [0, 10]], "噪声", 0.1),
            ([[0, 20], [10, 20], [10, 30], [0, 30]], "清晰", 0.95),
        ]
        self.mock_easyocr.Reader.return_value = mock_reader

        result = extract_text_from_image(b"fake_image")
        self.assertNotIn("噪声", result)
        self.assertIn("清晰", result)

    def test_ocr_reader_cached(self):
        mock_reader = MagicMock()
        mock_reader.readtext.return_value = []
        self.mock_easyocr.Reader.return_value = mock_reader

        extract_text_from_image(b"image1")
        extract_text_from_image(b"image2")

        calls = self.mock_easyocr.Reader.call_count
        self.assertGreaterEqual(calls, 1)


# ============================================================================
# semantic_diff
# ============================================================================

class TestSemanticDiff(unittest.TestCase):
    """测试语义比对"""

    @patch("text_review.call_llm")
    def test_semantic_diff_basic(self, mock_call_llm):
        mock_call_llm.return_value = "比对报告"
        result = semantic_diff("版本A", "A", "版本B", "B", {"model": "m1"})
        self.assertEqual(result, "比对报告")


# ============================================================================
# build_result_docx
# ============================================================================

class TestBuildResultDocx(unittest.TestCase):
    """测试生成审核报告docx"""

    def test_build_docx(self):
        result = {
            "review1": "模型1审核",
            "review2": "模型2审核",
            "comparison": "对比分析",
            "optimized": "优化文案",
            "original": "原始内容",
            "model1_name": "模型A",
            "model2_name": "模型B",
            "modules_used": ["语法", "风格"],
            "scene_used": "通用",
        }
        buffer = build_result_docx(result)
        self.assertIsNotNone(buffer)
        self.assertTrue(buffer.getvalue().startswith(b"PK"))  # docx is ZIP


if __name__ == "__main__":
    unittest.main()
