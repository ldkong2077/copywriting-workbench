#!/usr/bin/env python3
"""
文案工作台 - 核心业务逻辑
支持三种模式：
1. 生成模式：从零生成，多模型并行
2. 优化模式：草稿优化，多模型并行
3. 审核模式：双模型交叉比对审核
"""

import re
import sys
import os
import logging
import time
import threading
from datetime import datetime
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from docx import Document

from config import (
    TIMEOUT, MAX_RETRIES,
    get_model_config, get_model_by_id, is_local_model,
    DEFAULT_MODEL_IDS, DEFAULT_MODULES, DEFAULT_SCENE,
)

# 审核流水线中各步骤间的可配置延迟（秒）
PIPELINE_STEP_DELAY = float(os.environ.get("PIPELINE_STEP_DELAY", "1.0"))

from prompts import (
    build_review_prompt,
    build_generate_prompt,
    build_optimize_draft_prompt,
    build_fusion_prompt,
    build_tag_prompt,
    COMPARE_SYSTEM_PROMPT,
    OPTIMIZE_SYSTEM_PROMPT,
    get_modules_metadata,
    get_scenes_metadata,
    REVIEW_MODULES,
    SCENE_TEMPLATES,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# 线程局部 requests.Session 单例，复用 TCP 连接 / TLS 会话
_thread_local = threading.local()


def _get_session() -> requests.Session:
    """获取当前线程的 requests.Session 单例（线程安全，连接复用）"""
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.trust_env = False  # 防止代理劫持
        _thread_local.session = session
    return session


def clean_surrogates(text):
    """清除Unicode代理对字符"""
    if text is None:
        return None
    return re.sub(r'[\ud800-\udfff]', '', text)


def call_llm(config, messages, temperature=0.7, timeout=None):
    """
    调用LLM API
    Args:
        config: 模型配置 {"base_url", "api_key", "model", "provider"}
        messages: 消息列表 [{"role": "system/user", "content": "..."}]
        temperature: 温度参数
        timeout: 请求超时时间（秒），None则根据模型类型自动选择
    Returns:
        模型返回的文本内容
    """
    # 超时策略：本地模型使用更长超时
    if timeout is None:
        timeout = TIMEOUT * 2 if config.get("is_local", False) else TIMEOUT

    cleaned_messages = [
        {"role": msg["role"], "content": clean_surrogates(msg["content"])}
        for msg in messages
    ]

    url = f"{config['base_url']}/chat/completions"
    # 本地模型不需要API Key认证
    if config.get("is_local", False) and not config.get("api_key"):
        headers = {
            "Content-Type": "application/json"
        }
    else:
        headers = {
            "Authorization": f"Bearer {config['api_key']}",
            "Content-Type": "application/json"
        }
    payload = {
        "model": config["model"],
        "messages": cleaned_messages,
        "temperature": temperature,
        "stream": False
    }

    last_error = None
    # 复用线程局部 Session，提升 TCP 连接 / TLS 会话复用率
    session = _get_session()

    for attempt in range(MAX_RETRIES):
        try:
            response = session.post(
                url, headers=headers, json=payload,
                timeout=timeout
            )
            logger.info(f"API响应状态: {response.status_code} (尝试 {attempt + 1}/{MAX_RETRIES})")

            if response.status_code == 429:
                # 速率限制：指数退避重试
                wait_time = (2 ** attempt) * 10  # 10s, 20s, 40s
                logger.warning(f"触发速率限制(429)，等待 {wait_time} 秒后重试...")
                time.sleep(wait_time)
                if attempt < MAX_RETRIES - 1:
                    continue
                raise RuntimeError(f"HTTP 429: 超过最大重试次数，请稍后再试")

            if response.status_code != 200:
                last_error = f"HTTP {response.status_code}: {response.text[:300]}"
                if attempt < MAX_RETRIES - 1:
                    continue
                raise RuntimeError(last_error)

            result = response.json()
            if "choices" not in result or not result["choices"]:
                raise ValueError(f"无效API响应: {str(result)[:200]}")

            return result["choices"][0]["message"]["content"]

        except (requests.exceptions.JSONDecodeError, ValueError) as e:
            last_error = str(e)
            logger.warning(f"JSON解析失败 (尝试 {attempt + 1}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES - 1:
                continue
            raise
        except requests.exceptions.Timeout as e:
            last_error = str(e)
            logger.warning(f"请求超时 (尝试 {attempt + 1}/{MAX_RETRIES})")
            if attempt < MAX_RETRIES - 1:
                continue
            raise

    raise RuntimeError(f"超过最大重试次数: {last_error}")


# ============================================================================
# 生成模式：单模型生成
# ============================================================================

def generate_with_model(topic, requirements, model_config, scene_id=None,
                        word_count=None, must_include=None, must_avoid=None,
                        style_sample=None):
    """
    使用指定模型从零生成文案
    """
    system_prompt, user_prompt = build_generate_prompt(
        topic=topic,
        requirements=requirements,
        scene_id=scene_id,
        word_count=word_count,
        must_include=must_include,
        must_avoid=must_avoid,
        style_sample=style_sample,
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
    return call_llm(model_config, messages)


# ============================================================================
# 优化模式：单模型优化草稿
# ============================================================================

def optimize_draft_with_model(draft, requirements, model_config, scene_id=None,
                              style_sample=None):
    """
    使用指定模型优化已有草稿
    """
    system_prompt, user_prompt = build_optimize_draft_prompt(
        draft=draft,
        requirements=requirements,
        scene_id=scene_id,
        style_sample=style_sample,
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
    return call_llm(model_config, messages)


# ============================================================================
# 通用并行执行器（消除生成/优化模式的重复代码）
# ============================================================================

def _run_parallel_tasks(model_configs, task_name, worker_fn, progress_callback=None):
    """
    通用并行任务执行器
    Args:
        model_configs: 模型配置列表
        task_name: 任务名称（用于日志和错误提示）
        worker_fn: 工作函数，签名为 (idx, mc) -> result_dict
        progress_callback: 进度回调
    Returns:
        结果列表
    """
    results = []
    total = len(model_configs)

    def _wrapper(idx, mc):
        if progress_callback:
            progress_callback(idx + 1, total, f"正在{task_name}: {mc['display_name']}")
        return idx, worker_fn(idx, mc)

    with ThreadPoolExecutor(max_workers=total) as executor:
        futures = {executor.submit(_wrapper, idx, mc): idx for idx, mc in enumerate(model_configs)}
        for future in as_completed(futures):
            try:
                idx, result = future.result()
                results.append(result)
            except Exception as e:
                orig_idx = futures[future]
                logger.exception(f"模型 {model_configs[orig_idx]['display_name']} {task_name}失败")
                results.append({
                    "model_id": model_configs[orig_idx]["model_id"],
                    "display_name": model_configs[orig_idx]["display_name"],
                    "short_name": model_configs[orig_idx].get("short_name", ""),
                    "content": f"[{task_name}失败: {str(e)}]",
                    "tags": [],
                    "error": str(e),
                })

    # 按原始顺序排序
    results.sort(key=lambda r: next(
        (i for i, mc in enumerate(model_configs) if mc["model_id"] == r["model_id"]),
        999
    ))
    return results


# ============================================================================
# 并行生成：多模型同时生成
# ============================================================================

def parallel_generate(topic, requirements, model_configs, scene_id=None,
                      word_count=None, must_include=None, must_avoid=None,
                      style_sample=None, progress_callback=None):
    """
    多模型并行生成文案
    Args:
        model_configs: [{"model_id": "...", "config": {...}, "display_name": "..."}, ...]
    Returns:
        [{"model_id": "...", "display_name": "...", "content": "...", "tags": []}, ...]
    """
    total = len(model_configs)

    def _do_one(idx, mc):
        logger.info(f"[{idx + 1}/{total}] {mc['display_name']} 生成中...")
        content = generate_with_model(
            topic=topic,
            requirements=requirements,
            model_config=mc["config"],
            scene_id=scene_id,
            word_count=word_count,
            must_include=must_include,
            must_avoid=must_avoid,
            style_sample=style_sample,
        )
        logger.info(f"       {mc['display_name']} 完成")
        return {
            "model_id": mc["model_id"],
            "display_name": mc["display_name"],
            "short_name": mc.get("short_name", mc["display_name"]),
            "content": content,
            "tags": [],
        }

    return _run_parallel_tasks(model_configs, "生成", _do_one, progress_callback)


def parallel_optimize(draft, requirements, model_configs, scene_id=None,
                      style_sample=None, progress_callback=None):
    """
    多模型并行优化草稿
    接口与 parallel_generate 类似
    """
    total = len(model_configs)

    def _do_one(idx, mc):
        logger.info(f"[{idx + 1}/{total}] {mc['display_name']} 优化中...")
        content = optimize_draft_with_model(
            draft=draft,
            requirements=requirements,
            model_config=mc["config"],
            scene_id=scene_id,
            style_sample=style_sample,
        )
        logger.info(f"       {mc['display_name']} 完成")
        return {
            "model_id": mc["model_id"],
            "display_name": mc["display_name"],
            "short_name": mc.get("short_name", mc["display_name"]),
            "content": content,
            "tags": [],
        }

    return _run_parallel_tasks(model_configs, "优化", _do_one, progress_callback)


# ============================================================================
# 特色标注：分析各版本的特色标签
# ============================================================================

def tag_version(content, model_config):
    """
    分析文案的特色标签
    Returns: 标签列表，如 ["文笔自然", "逻辑严密", "数据详实"]
    """
    system_prompt, user_prompt = build_tag_prompt(content)
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
    try:
        result = call_llm(model_config, messages, temperature=0.3)
        # 解析标签：逗号或顿号分隔
        tags = [t.strip() for t in re.split(r'[,，、]', result) if t.strip()]
        return tags[:5]  # 最多5个标签
    except Exception as e:
        logger.warning(f"特色标注失败: {e}")
        return []


def tag_all_versions(versions, tag_model_config):
    """
    为所有版本并行标注特色标签
    """
    def _tag_one(idx, v):
        tags = tag_version(v["content"], tag_model_config)
        return idx, tags

    with ThreadPoolExecutor(max_workers=len(versions)) as executor:
        futures = {
            executor.submit(_tag_one, idx, v): idx
            for idx, v in enumerate(versions)
        }
        for future in as_completed(futures):
            idx, tags = future.result()
            versions[idx]["tags"] = tags

    return versions


# ============================================================================
# 融合推荐
# ============================================================================

def fusion_generate(main_version, main_version_name, fusion_instructions,
                    other_versions, model_config):
    """
    执行融合推荐
    Args:
        main_version: 主版本文案内容
        main_version_name: 主版本名称
        fusion_instructions: 融合指令列表
        other_versions: [{"name": "...", "content": "..."}, ...]
        model_config: 用于融合的模型配置
    """
    system_prompt, user_prompt = build_fusion_prompt(
        main_version=main_version,
        main_version_name=main_version_name,
        fusion_instructions=fusion_instructions,
        other_versions=other_versions,
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
    return call_llm(model_config, messages)


# ============================================================================
# 审核模式（保留原有逻辑）
# ============================================================================

def review_with_model(content, model_config, module_ids=None, scene_id=None):
    """使用指定模型进行多维度审核"""
    module_ids = module_ids or DEFAULT_MODULES
    scene_id = scene_id or DEFAULT_SCENE

    module_names = [REVIEW_MODULES[mid]["name"] for mid in module_ids if mid in REVIEW_MODULES]
    scene_name = SCENE_TEMPLATES.get(scene_id, {}).get("name", "通用") if scene_id else "通用"
    logger.info(f"审核维度: {', '.join(module_names)} | 场景: {scene_name}")

    system_prompt = build_review_prompt(module_ids, scene_id)
    user_prompt = f"请对以下文案进行多维度审核：\n\n{content}"

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
    return call_llm(model_config, messages)


def compare_reviews(review1, review2, model_config, model1_name="模型A", model2_name="模型B"):
    messages = [
        {"role": "system", "content": COMPARE_SYSTEM_PROMPT},
        {"role": "user", "content": f"""## {model1_name}审核报告
{review1}

## {model2_name}审核报告
{review2}

请进行对比分析："""}
    ]
    return call_llm(model_config, messages)


def generate_optimized_text(content, review1, review2, model_config,
                            model1_name="模型A", model2_name="模型B", scene_id=None):
    scene_name = SCENE_TEMPLATES.get(scene_id, {}).get("name", "通用") if scene_id else "通用"
    scene_hint = SCENE_TEMPLATES.get(scene_id, {}).get("description", "") if scene_id else ""

    user_prompt = f"""## 目标场景：{scene_name}（{scene_hint}）

## 原始文案
{content}

## {model1_name}审核报告
{review1}

## {model2_name}审核报告
{review2}

请基于以上两份审核报告，生成优化后的文案。请直接输出优化后的完整文案，不要加任何说明。"""

    messages = [
        {"role": "system", "content": OPTIMIZE_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt}
    ]
    return call_llm(model_config, messages)


def run_full_pipeline(content, model_a_id=None, model_b_id=None,
                      module_ids=None, scene_id=None, progress_callback=None,
                      config_a=None, config_b=None):
    """
    执行完整的审核流水线（保留原有功能）
    Args:
        config_a / config_b: 直接传入模型配置（BYOK模式），优先于 model_id 查询
    """
    model_a_id = model_a_id or DEFAULT_MODEL_IDS[0]
    model_b_id = model_b_id or DEFAULT_MODEL_IDS[1]
    module_ids = module_ids or DEFAULT_MODULES
    scene_id = scene_id or DEFAULT_SCENE

    # 优先使用传入的配置（BYOK），否则从环境变量查询
    config_a = config_a or get_model_config(model_a_id)
    config_b = config_b or get_model_config(model_b_id)

    if not config_a:
        raise ValueError(f"未找到模型A: {model_a_id}")
    if not config_b:
        raise ValueError(f"未找到模型B: {model_b_id}")
    if not config_a["api_key"]:
        raise ValueError(f"模型A未配置API Key")
    if not config_b["api_key"]:
        raise ValueError(f"模型B未配置API Key")

    model_a_info = get_model_by_id(model_a_id)
    model_b_info = get_model_by_id(model_b_id)

    if not model_a_info or not model_b_info:
        raise ValueError(f"模型信息获取失败")

    label_a = f"模型A ({model_a_info['display_name']})"
    label_b = f"模型B ({model_b_info['display_name']})"

    module_names = [REVIEW_MODULES[mid]["name"] for mid in module_ids if mid in REVIEW_MODULES]
    scene_name = SCENE_TEMPLATES.get(scene_id, {}).get("name", "通用") if scene_id else "通用"
    logger.info(f"审核维度({len(module_names)}): {', '.join(module_names)}")
    logger.info(f"目标场景: {scene_name}")

    if progress_callback:
        progress_callback(1, 4, f"正在执行: {label_a}")
    logger.info(f"[1/4] {label_a}...")
    review1 = review_with_model(content, config_a, module_ids, scene_id)
    logger.info(f"       {label_a} 完成")

    # 调用间加入可配置延迟
    time.sleep(PIPELINE_STEP_DELAY)

    if progress_callback:
        progress_callback(2, 4, f"正在执行: {label_b}")
    logger.info(f"[2/4] {label_b}...")
    review2 = review_with_model(content, config_b, module_ids, scene_id)
    logger.info(f"       {label_b} 完成")

    compare_config = config_b if config_b["api_key"] else config_a

    # 调用间加入可配置延迟
    time.sleep(PIPELINE_STEP_DELAY)

    if progress_callback:
        progress_callback(3, 4, "正在执行: 审核对比分析")
    logger.info("[3/4] 审核对比分析...")
    comparison = compare_reviews(
        review1, review2, compare_config,
        model1_name=model_a_info["display_name"],
        model2_name=model_b_info["display_name"]
    )
    logger.info("       对比分析完成")

    # 调用间加入可配置延迟
    time.sleep(PIPELINE_STEP_DELAY)

    if progress_callback:
        progress_callback(4, 4, "正在执行: 生成优化文案")
    logger.info("[4/4] 生成优化文案...")
    optimized = generate_optimized_text(
        content, review1, review2, compare_config,
        model1_name=model_a_info["display_name"],
        model2_name=model_b_info["display_name"],
        scene_id=scene_id
    )
    logger.info("       优化文案生成完成")

    return {
        "review1": review1,
        "review2": review2,
        "comparison": comparison,
        "optimized": optimized,
        "model1_name": model_a_info["display_name"],
        "model2_name": model_b_info["display_name"],
        "original": content,
        "modules_used": module_names,
        "scene_used": scene_name,
    }


# ============================================================================
# 文档处理
# ============================================================================

def extract_text_from_docx(file_bytes):
    """从docx提取纯文本"""
    doc = Document(BytesIO(file_bytes))
    paragraphs = []
    for para in doc.paragraphs:
        if para.text.strip():
            paragraphs.append(para.text)
    return "\n\n".join(paragraphs)


def extract_text_from_pdf(file_bytes):
    """
    从PDF提取文本（支持文字型和扫描件）
    优先提取文字层，若全为扫描件则返回空并标注需要OCR
    """
    try:
        import pdfplumber
        text_parts = []
        has_images = False

        with pdfplumber.open(BytesIO(file_bytes)) as pdf:
            for page_num, page in enumerate(pdf.pages, 1):
                # 尝试提取文字
                text = page.extract_text()
                if text and text.strip():
                    text_parts.append(f"[第{page_num}页]\n{text}")
                else:
                    # 检查是否有图像（可能是扫描件）
                    if page.images:
                        has_images = True

        full_text = "\n\n".join(text_parts)

        # 如果没有提取到文字但有图像，提示需要OCR
        if not full_text.strip() and has_images:
            return "[注意：此PDF为扫描件或图片型PDF，已启用OCR识别]\n\n请使用图片上传功能进行OCR识别。"

        return full_text

    except ImportError:
        logger.warning("pdfplumber 未安装，请运行: pip install pdfplumber")
        return "[PDF解析失败：缺少 pdfplumber 库]"
    except Exception as e:
        logger.warning(f"PDF解析失败: {e}")
        return f"[PDF解析失败: {str(e)}]"


def extract_text_from_image(file_bytes, languages=["ch_sim", "en"]):
    """
    OCR提取图片文字（支持中文和英文）
    Args:
        file_bytes: 图片字节数据
        languages: 识别语言列表，默认中文简体+英文
    Returns:
        提取的文本内容
    """
    try:
        import easyocr

        # 缓存Reader实例避免重复初始化
        if not hasattr(extract_text_from_image, "_reader"):
            extract_text_from_image._reader = None

        if extract_text_from_image._reader is None:
            logger.info("初始化EasyOCR识别器（首次运行需要下载模型）...")
            extract_text_from_image._reader = easyocr.Reader(
                languages,
                gpu=False,  # 设为True可启用GPU加速
                verbose=False
            )
            logger.info("EasyOCR识别器初始化完成")

        logger.info("开始OCR识别...")
        results = extract_text_from_image._reader.readtext(file_bytes)

        # 合并结果，按Y坐标排序（从上到下，从左到右）
        lines = []
        for bbox, text, confidence in results:
            if text.strip() and confidence > 0.3:
                lines.append(text.strip())

        full_text = "\n".join(lines)
        logger.info(f"OCR识别完成，提取 {len(full_text)} 字符")
        return full_text

    except ImportError:
        logger.warning("EasyOCR 未安装，请运行: pip install easyocr")
        return "[OCR识别失败：缺少 easyocr 库]"
    except Exception as e:
        logger.warning(f"OCR识别失败: {e}")
        return f"[OCR识别失败: {str(e)}]"


def semantic_diff(version_a, version_a_name, version_b, version_b_name, model_config):
    """
    语义化文档比对 - 分析两个版本的差异
    Args:
        version_a: 版本A文案
        version_b: 版本B文案
        version_a_name: 版本A名称
        version_b_name: 版本B名称
        model_config: 模型配置
    Returns:
        比对结果字典
    """
    from prompts import COMPARE_SYSTEM_PROMPT

    user_prompt = f"""## 文档A（{version_a_name}）
{version_a}

---

## 文档B（{version_b_name}）
{version_b}

---

请进行详细的语义比对分析，输出结构化报告。"""

    messages = [
        {"role": "system", "content": COMPARE_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt}
    ]
    return call_llm(model_config, messages)


def extract_text_from_docx_with_structure(file_bytes):
    """从docx提取带结构的文本（保留标题层级）"""
    doc = Document(BytesIO(file_bytes))
    parsed = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style else ""
        level = 0
        if style_name.startswith("Heading") or style_name.startswith("heading"):
            try:
                level = int(style_name.replace("Heading ", "").replace("heading ", ""))
            except ValueError:
                level = 1
        parsed.append({
            "text": text,
            "level": level,
            "style": style_name
        })
    return parsed


def build_result_docx(result):
    """构建审核报告docx（保留原有功能）"""
    doc = Document()
    doc.add_heading("文案审核报告 - 多维度智能审核", level=1)
    doc.add_paragraph(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    doc.add_paragraph(f"审核模型1：{result['model1_name']}")
    doc.add_paragraph(f"审核模型2：{result['model2_name']}")
    if result.get("scene_used"):
        doc.add_paragraph(f"目标场景：{result['scene_used']}")
    if result.get("modules_used"):
        doc.add_paragraph(f"审核维度：{'、'.join(result['modules_used'])}")
    doc.add_paragraph("")

    # 辅助函数：Markdown转docx段落
    def _add_markdown_content(doc, text, heading_offset=0):
        for line in text.split("\n"):
            if line.strip():
                if line.startswith("###"):
                    doc.add_heading(line.replace("#", "").strip(), level=min(3 + heading_offset, 4))
                elif line.startswith("##"):
                    doc.add_heading(line.replace("#", "").strip(), level=min(2 + heading_offset, 3))
                elif line.startswith("#"):
                    doc.add_heading(line.replace("#", "").strip(), level=min(1 + heading_offset, 2))
                else:
                    doc.add_paragraph(line.strip())

    doc.add_heading("原始文案", level=2)
    for line in result["original"].split("\n"):
        if line.strip():
            doc.add_paragraph(line.strip())

    doc.add_heading("模型1审核结果", level=2)
    _add_markdown_content(doc, result["review1"])

    doc.add_heading("模型2审核结果", level=2)
    _add_markdown_content(doc, result["review2"])

    doc.add_heading("审核对比分析", level=2)
    _add_markdown_content(doc, result["comparison"])

    doc.add_page_break()
    doc.add_heading("优化后文案", level=2)
    _add_markdown_content(doc, result["optimized"])

    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer


# ============================================================================
# CLI入口（保留原有功能）
# ============================================================================

def main():
    model_a_id = DEFAULT_MODEL_IDS[0]
    model_b_id = DEFAULT_MODEL_IDS[1]
    model_a_info = get_model_by_id(model_a_id)
    model_b_info = get_model_by_id(model_b_id)

    if not model_a_info or not model_a_info.get("api_key"):
        logger.error("模型A缺少API Key")
        sys.exit(1)
    if not model_b_info or not model_b_info.get("api_key"):
        logger.error("模型B缺少API Key")
        sys.exit(1)

    print("=" * 60)
    print("       文案工作台 - 多模型交叉比对")
    print("=" * 60)
    print(f"模型A: {model_a_info['display_name']}")
    print(f"模型B: {model_b_info['display_name']}")
    print("=" * 60)

    original_text = ""

    if len(sys.argv) > 1:
        file_path = sys.argv[1]
        try:
            ext = os.path.splitext(file_path)[1].lower()
            if ext == ".docx":
                with open(file_path, "rb") as f:
                    original_text = extract_text_from_docx(f.read())
                logger.info(f"已从Word文件导入: {file_path}")
            else:
                with open(file_path, "r", encoding="utf-8") as f:
                    original_text = f.read()
                logger.info(f"已从文本文件导入: {file_path}")
            print(f"\n已导入文案，共 {len(original_text)} 字符")
        except FileNotFoundError:
            logger.error(f"文件不存在: {file_path}")
            return
        except Exception as e:
            logger.error(f"读取文件失败: {e}")
            return
    else:
        print("\n请输入要审核的文案（输入完成后按 Ctrl+Z 然后回车结束）:\n")
        lines = []
        try:
            while True:
                line = input()
                lines.append(line)
        except EOFError:
            pass
        original_text = "\n".join(lines)

    if not original_text.strip():
        logger.error("文案不能为空")
        return

    result = run_full_pipeline(original_text,
                               model_a_id=model_a_id,
                               model_b_id=model_b_id)

    print("\n" + "=" * 60)
    print("                    审核报告")
    print("=" * 60)

    if result.get("scene_used"):
        print(f"\n目标场景: {result['scene_used']}")
    if result.get("modules_used"):
        print(f"审核维度: {', '.join(result['modules_used'])}")

    print(f"\n### 模型A审核结果 ({model_a_info['display_name']}) ###")
    print("-" * 60)
    print(result["review1"])

    print(f"\n### 模型B审核结果 ({model_b_info['display_name']}) ###")
    print("-" * 60)
    print(result["review2"])

    print("\n### 审核对比分析 ###")
    print("-" * 60)
    print(result["comparison"])

    print("\n" + "=" * 60)
    print("                  优化后文案")
    print("=" * 60)
    print(result["optimized"])

    print("\n" + "=" * 60)
    print("                    完成")
    print("=" * 60)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    result_file = f"review_result_{timestamp}.txt"
    with open(result_file, "w", encoding="utf-8") as f:
        f.write(f"{'=' * 60}\n")
        f.write(f"文案审核报告 - 多维度智能审核\n生成时间: {datetime.now()}\n")
        f.write(f"模型A: {model_a_info['display_name']}\n模型B: {model_b_info['display_name']}\n")
        if result.get("scene_used"):
            f.write(f"目标场景: {result['scene_used']}\n")
        if result.get("modules_used"):
            f.write(f"审核维度: {'、'.join(result['modules_used'])}\n")
        f.write(f"{'=' * 60}\n\n原始文案:\n{original_text}\n\n")
        f.write(f"### 模型1审核结果 ###\n{result['review1']}\n\n")
        f.write(f"### 模型2审核结果 ###\n{result['review2']}\n\n")
        f.write(f"### 对比分析 ###\n{result['comparison']}\n\n")
        f.write(f"=== 优化后文案 ===\n{result['optimized']}\n")

    print(f"\n文本报告已保存到: {result_file}")

    docx_buffer = build_result_docx(result)
    docx_file = f"review_result_{timestamp}.docx"
    with open(docx_file, "wb") as f:
        f.write(docx_buffer.getvalue())
    print(f"Word报告已保存到: {docx_file}")


if __name__ == "__main__":
    main()
