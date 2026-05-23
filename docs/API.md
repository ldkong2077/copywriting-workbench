# 文案工作台 API 文档

> 版本：1.0 | 最后更新：2026-05-22

---

## 1. 概述

### 基本信息

| 项目 | 说明 |
|------|------|
| 服务名称 | 文案工作台 (Copywriting Workbench) |
| Base URL | `http://<host>:8080` |
| 协议 | HTTP/HTTPS |
| 数据格式 | JSON (`application/json`) |
| 字符编码 | UTF-8 |
| 最大请求体 | 16 MB |

### 认证方式

系统支持两种认证方式：

| 方式 | 说明 | 使用场景 |
|------|------|----------|
| **BYOK（自带密钥）** | 在请求体中通过 `custom_keys` 字段传入各供应商的 API Key | 生成/优化/审核/融合/比对等核心接口 |
| **平台 API Key** | 通过 `X-API-Key` 或 `Authorization: Bearer <key>` 请求头传入 | 用户认证、用量统计等接口 |

```http
# BYOK 方式示例
POST /api/generate
Content-Type: application/json

{
  "custom_keys": {
    "zhipu": "sk-xxx",
    "openrouter": "sk-or-v1-xxx"
  }
}

# 平台 API Key 方式示例
GET /api/auth/usage
X-API-Key: cw-xxxxxxxxxxxx
```

### 速率限制

当安装 `flask-limiter` 时启用，默认限制：

| 限制类型 | 频率 |
|----------|------|
| 全局默认 | 200 次/天，50 次/小时 |
| 生成/优化/审核 | 10 次/分钟 |
| 融合推荐 | 5 次/分钟 |

超出限制时返回 HTTP 429 状态码。

### 统一响应格式

**成功响应：**

```json
{
  "success": true,
  "message": "success",
  "data": {},
  "request_id": "a1b2c3d4",
  "timestamp": "2026-05-22T10:30:00.000000"
}
```

**错误响应：**

```json
{
  "error": "错误描述信息",
  "status": 400,
  "details": null,
  "request_id": "a1b2c3d4",
  "timestamp": "2026-05-22T10:30:00.000000"
}
```

### 安全响应头

所有响应均包含以下安全头：

| 头部 | 值 |
|------|-----|
| `X-Content-Type-Options` | nosniff |
| `X-Frame-Options` | DENY |
| `X-XSS-Protection` | 1; mode=block |
| `X-Response-Time-ms` | 请求处理耗时（毫秒） |

---

## 2. 生成模式

多模型并行生成文案，支持 2-4 个模型同时创作并对比。

```
POST /api/generate
```

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `topic` | string | 是 | 写作主题，最大 50000 字符 |
| `requirements` | string | 是 | 具体写作要求，最大 50000 字符 |
| `model_ids` | string[] | 否 | 模型ID列表，2-4个，默认取前3个默认模型 |
| `custom_keys` | object | 否 | BYOK 密钥，格式：`{"provider": "api_key"}` |
| `scene_id` | string | 否 | 场景模板ID，如 `social_media`、`business` |
| `word_count` | integer | 否 | 目标字数 |
| `must_include` | string[] | 否 | 必须包含的关键词列表 |
| `must_avoid` | string[] | 否 | 必须避免的词语列表 |
| `style_sample` | string | 否 | 风格参考文本，系统将模仿其语言风格 |

### 请求示例

```json
{
  "topic": "2026年人工智能发展趋势展望",
  "requirements": "从技术突破、产业应用、政策法规三个维度展开，面向科技行业从业者",
  "model_ids": ["glm-4.7-flash", "deepseek/deepseek-chat-v3-0324:free", "qwen/qwen-2.5-72b-instruct:free"],
  "custom_keys": {
    "zhipu": "sk-zhipu-xxx",
    "openrouter": "sk-or-v1-xxx"
  },
  "scene_id": "business",
  "word_count": 1500,
  "must_include": ["大语言模型", "多模态", "Agent"],
  "must_avoid": ["颠覆性", "革命性"],
  "style_sample": "技术不是冰冷的代码，而是人类想象力的延伸。每一次突破背后，都有无数个深夜的坚持。"
}
```

### 响应示例

```json
{
  "task_id": "20260522_103000",
  "success": true,
  "mode": "generate",
  "topic": "2026年人工智能发展趋势展望",
  "versions": [
    {
      "model_id": "glm-4.7-flash",
      "model_name": "智谱 GLM-4.7-Flash",
      "short_name": "GLM-4.7",
      "content": "生成的文案内容...",
      "tags": ["数据丰富", "逻辑清晰"]
    },
    {
      "model_id": "deepseek/deepseek-chat-v3-0324:free",
      "model_name": "DeepSeek V3 (免费)",
      "short_name": "DeepSeek",
      "content": "生成的文案内容...",
      "tags": ["观点犀利", "案例生动"]
    },
    {
      "model_id": "qwen/qwen-2.5-72b-instruct:free",
      "model_name": "Qwen 2.5 72B (免费)",
      "short_name": "Qwen 72B",
      "content": "生成的文案内容...",
      "tags": ["表达流畅", "结构完整"]
    }
  ],
  "scene_used": "business"
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 写作主题不能为空 |
| 400 | 具体要求不能为空 |
| 400 | 请至少选择2个模型进行对比 |
| 400 | 最多支持4个模型同时生成 |
| 400 | 未配置 XX 的API Key |
| 500 | 生成过程出错，详见服务器日志 |

---

## 3. 优化模式

多模型并行优化已有草稿，支持 2-4 个模型同时优化并对比。

```
POST /api/optimize
```

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `draft` | string | 是 | 原始草稿内容，最大 50000 字符 |
| `requirements` | string | 否 | 优化要求说明 |
| `model_ids` | string[] | 否 | 模型ID列表，2-4个，默认取前3个默认模型 |
| `custom_keys` | object | 否 | BYOK 密钥 |
| `scene_id` | string | 否 | 场景模板ID |
| `style_sample` | string | 否 | 风格参考文本 |

### 请求示例

```json
{
  "draft": "随着人工智能的发展，AI技术在各个领域得到了广泛的应用。在当今数字化时代，企业需要高效、精准、智能地赋能业务增长……",
  "requirements": "去除AI味，让文案更自然、更有温度，增加具体案例和数据支撑",
  "model_ids": ["glm-4.7-flash", "deepseek/deepseek-chat-v3-0324:free"],
  "custom_keys": {
    "zhipu": "sk-zhipu-xxx",
    "openrouter": "sk-or-v1-xxx"
  },
  "scene_id": "business",
  "style_sample": "好的文案不是写出来的，是改出来的。每个字都经得起推敲。"
}
```

### 响应示例

```json
{
  "task_id": "20260522_103500",
  "success": true,
  "mode": "optimize",
  "versions": [
    {
      "model_id": "glm-4.7-flash",
      "model_name": "智谱 GLM-4.7-Flash",
      "short_name": "GLM-4.7",
      "content": "优化后的文案内容...",
      "tags": ["去AI味彻底", "数据充实"]
    },
    {
      "model_id": "deepseek/deepseek-chat-v3-0324:free",
      "model_name": "DeepSeek V3 (免费)",
      "short_name": "DeepSeek",
      "content": "优化后的文案内容...",
      "tags": ["表达自然", "逻辑增强"]
    }
  ],
  "scene_used": "business"
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 草稿内容不能为空 |
| 400 | 草稿长度超过限制（50000字符） |
| 400 | 请至少选择2个模型进行对比 |
| 400 | 最多支持4个模型同时优化 |
| 500 | 优化过程出错，详见服务器日志 |

---

## 4. 审核模式

双模型交叉审核文案，支持多维度审核和场景适配。

```
POST /api/review
```

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `content` | string | 是 | 待审核文案内容，最大 50000 字符 |
| `model_a_id` | string | 否 | 审核模型A的ID，默认 `glm-4.7-flash` |
| `model_b_id` | string | 否 | 审核模型B的ID，默认 `glm-4-flash-250414` |
| `module_ids` | string[] | 否 | 审核维度ID列表，默认 `["ai_detect", "typo_check", "grammar_check", "polish"]` |
| `scene_id` | string | 否 | 场景模板ID |
| `custom_keys` | object | 否 | BYOK 密钥 |

### 可用审核维度

| 维度ID | 名称 | 说明 |
|--------|------|------|
| `ai_detect` | AI味检测 | 识别AI生成痕迹和模板化表达 |
| `typo_check` | 错别字检测 | 检测同音字、形近字、多字漏字 |
| `grammar_check` | 语法错误检测 | 检测主谓宾搭配不当、语序混乱等 |
| `punctuation_check` | 标点符号检测 | 检测中英文标点混用、引号使用不当 |
| `polish` | 专业润色 | 提升表达流畅度、专业性和可读性 |
| `structure_optimize` | 结构优化 | 段落重组、结构调整、层次优化 |
| `logic_check` | 逻辑梳理 | 检测逻辑漏洞、论证缺陷、因果混乱 |
| `style_unify` | 风格统一 | 确保全文语气、人称、文体风格一致 |
| `content_enhance` | 内容增强 | 补充信息、扩展论据、深化观点 |
| `scan_quality_check` | 扫描件质量检测 | 检测扫描件/图片型文档的图像质量问题 |

### 请求示例

```json
{
  "content": "在当今数字化时代，随着人工智能技术的不断发展，AI已经做出了重大贡献。企业需要高效、精准、智能地赋能业务增长，综上所述，AI技术具有不可替代的重要意义。",
  "model_a_id": "glm-4.7-flash",
  "model_b_id": "deepseek/deepseek-chat-v3-0324:free",
  "module_ids": ["ai_detect", "typo_check", "grammar_check", "polish", "logic_check"],
  "scene_id": "business",
  "custom_keys": {
    "zhipu": "sk-zhipu-xxx",
    "openrouter": "sk-or-v1-xxx"
  }
}
```

### 响应示例

```json
{
  "task_id": "20260522_104000",
  "success": true,
  "result": {
    "model1_name": "智谱 GLM-4.7-Flash",
    "model2_name": "DeepSeek V3 (免费)",
    "review1": "模型A的审核结果，包含各维度的详细分析...",
    "review2": "模型B的审核结果，包含各维度的详细分析...",
    "comparison": "两个模型审核结果的对比分析...",
    "optimized": "优化后的文案内容...",
    "original": "原始文案内容",
    "modules_used": ["ai_detect", "typo_check", "grammar_check", "polish", "logic_check"],
    "scene_used": "business"
  }
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 文案内容不能为空 |
| 400 | 文案长度超过限制（50000字符） |
| 400 | 未配置 XX 的API Key |
| 500 | 审核过程出错，详见服务器日志 |

---

## 5. 高级融合（商业版）

将多个模型生成的版本进行智能融合，用户可手动指定融合指令精准控制融合方向。

```
POST /api/fusion
```

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `main_version_content` | string | 是 | 主版本文案内容 |
| `main_version_name` | string | 否 | 主版本名称，默认"主版本"，最大100字符 |
| `fusion_instructions` | string[] | 是 | 融合指令列表，至少1条 |
| `other_versions` | object[] | 否 | 其他版本列表，格式：`[{"name": "版本名", "content": "..."}]` |
| `fusion_model_id` | string | 是 | 用于执行融合的模型ID |
| `custom_keys` | object | 否 | BYOK 密钥 |

### 请求示例

```json
{
  "main_version_content": "人工智能正在重塑各行各业。从医疗诊断到金融风控，AI的应用场景不断拓展……",
  "main_version_name": "GLM-4版",
  "fusion_instructions": [
    "采用DeepSeek版的标题和开头，更有冲击力",
    "吸收Qwen版中关于政策法规的段落",
    "保留GLM-4版的数据和案例部分"
  ],
  "other_versions": [
    {
      "name": "DeepSeek版",
      "content": "当AI走进手术室，当算法开始读财报——2026年，人工智能不再是概念，而是你我身边的日常……"
    },
    {
      "name": "Qwen版",
      "content": "值得注意的是，各国对AI的监管框架正在加速成型。欧盟AI法案已进入实施阶段……"
    }
  ],
  "fusion_model_id": "glm-4.7-flash",
  "custom_keys": {
    "zhipu": "sk-zhipu-xxx"
  }
}
```

### 响应示例

```json
{
  "task_id": "20260522_104500",
  "success": true,
  "mode": "fusion",
  "fused_content": "当AI走进手术室，当算法开始读财报——2026年，人工智能不再是概念，而是你我身边的日常。\n\n从医疗诊断到金融风控，AI的应用场景不断拓展……\n\n值得注意的是，各国对AI的监管框架正在加速成型。欧盟AI法案已进入实施阶段……"
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 主版本内容不能为空 |
| 400 | 请至少指定一个融合指令 |
| 400 | 请选择用于融合的模型 |
| 402 | 高级融合为商业版功能，请升级许可证 |
| 500 | 融合过程出错，详见服务器日志 |

---

## 6. 基础融合（开源版可用）

自动吸收所有版本的精华，生成一个融合版本。融合指令由系统自动生成，无需手动指定。

```
POST /api/fusion/basic
```

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `main_version_content` | string | 是 | 主版本文案内容 |
| `main_version_name` | string | 否 | 主版本名称，默认"主版本"，最大100字符 |
| `other_versions` | object[] | 是 | 其他版本列表，格式：`[{"name": "版本名", "content": "..."}]` |
| `fusion_model_id` | string | 是 | 用于执行融合的模型ID |
| `custom_keys` | object | 否 | BYOK 密钥 |

> **与高级融合的区别：** 基础融合不需要 `fusion_instructions`，系统会自动为每个版本生成"吸收该版本所有优点"的指令，将所有版本的精华融合到主版本中。

### 请求示例

```json
{
  "main_version_content": "人工智能正在重塑各行各业。从医疗诊断到金融风控，AI的应用场景不断拓展……",
  "main_version_name": "GLM-4版",
  "other_versions": [
    {
      "name": "DeepSeek版",
      "content": "当AI走进手术室，当算法开始读财报——2026年，人工智能不再是概念，而是你我身边的日常……"
    },
    {
      "name": "Qwen版",
      "content": "值得注意的是，各国对AI的监管框架正在加速成型。欧盟AI法案已进入实施阶段……"
    }
  ],
  "fusion_model_id": "glm-4.7-flash",
  "custom_keys": {
    "zhipu": "sk-zhipu-xxx"
  }
}
```

### 响应示例

```json
{
  "task_id": "20260522_104500",
  "success": true,
  "mode": "fusion_basic",
  "fused_content": "当AI走进手术室，当算法开始读财报——2026年，人工智能不再是概念，而是你我身边的日常。\n\n从医疗诊断到金融风控，AI的应用场景不断拓展……\n\n值得注意的是，各国对AI的监管框架正在加速成型。欧盟AI法案已进入实施阶段……"
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 主版本内容不能为空 |
| 400 | 至少需要一个其他版本 |
| 400 | 请选择用于融合的模型 |
| 500 | 融合过程出错，详见服务器日志 |

---

## 7. 文件上传

上传文档并提取文本内容，支持多种文件格式。

```
POST /api/upload
```

### 请求格式

`multipart/form-data`

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file` | File | 是 | 上传的文件 |

### 支持的文件格式

| 格式 | 扩展名 | 说明 |
|------|--------|------|
| Word | `.docx` | 提取文档文本内容 |
| PDF | `.pdf` | 提取PDF文本内容 |
| 图片 | `.png`, `.jpg`, `.jpeg` | OCR识别图片中的文字 |
| 纯文本 | `.txt` | 直接读取文本内容 |

### 请求示例

```http
POST /api/upload
Content-Type: multipart/form-data

file=@document.docx
```

### 响应示例

```json
{
  "task_id": "20260522_105000",
  "filename": "document.docx",
  "char_count": 3520,
  "preview": "这是文档的前300字预览内容...",
  "content": "文档的完整提取文本内容..."
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 没有上传文件 |
| 400 | 文件名为空 |
| 400 | 不支持的文件格式，仅支持: txt, docx, pdf, png, jpg, jpeg |
| 400 | 文档内容为空 |
| 500 | 文件处理失败，请检查文件格式 |

---

## 8. 连接测试

测试模型 API 连接是否正常。

```
POST /api/test-connection
```

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `base_url` | string | 是 | API 地址，最大 500 字符 |
| `api_key` | string | 条件必填 | API Key，本地模型（localhost）可留空，最大 200 字符 |
| `model` | string | 否 | 模型名称，最大 100 字符 |

### 请求示例

```json
{
  "base_url": "https://open.bigmodel.cn/api/paas/v4",
  "api_key": "sk-zhipu-xxx",
  "model": "glm-4.7-flash"
}
```

### 响应示例

**连接成功：**

```json
{
  "success": true,
  "message": "连接成功！",
  "model": "glm-4.7-flash",
  "usage": {
    "prompt_tokens": 5,
    "completion_tokens": 10,
    "total_tokens": 15
  }
}
```

**连接失败：**

```json
{
  "success": false,
  "message": "连接失败 (HTTP 401): Invalid API key"
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 请求数据为空 |
| 400 | API地址不能为空 |
| 400 | API Key不能为空 |

---

## 9. 文档比对

对两个版本的文案进行语义化差异比对。

```
POST /api/compare
```

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `version_a` | string | 是 | 版本A文案内容 |
| `version_b` | string | 是 | 版本B文案内容 |
| `version_a_name` | string | 否 | 版本A名称，默认"版本A"，最大100字符 |
| `version_b_name` | string | 否 | 版本B名称，默认"版本B"，最大100字符 |
| `model_id` | string | 否 | 用于比对的模型ID，默认 `glm-4-flash` |
| `custom_keys` | object | 否 | BYOK 密钥 |

### 请求示例

```json
{
  "version_a": "人工智能正在重塑各行各业。从医疗到金融，AI的应用场景不断拓展。2026年，AI不再是概念，而是日常。",
  "version_b": "当AI走进手术室，当算法开始读财报——2026年，人工智能已经从概念走向现实，深入你我生活的每个角落。",
  "version_a_name": "初稿",
  "version_b_name": "修改稿",
  "model_id": "glm-4.7-flash",
  "custom_keys": {
    "zhipu": "sk-zhipu-xxx"
  }
}
```

### 响应示例

```json
{
  "task_id": "20260522_105500",
  "success": true,
  "result": {
    "diff_summary": "两版本在开头风格、表达方式上存在显著差异...",
    "semantic_changes": [
      {
        "type": "风格变化",
        "description": "初稿采用平铺直叙，修改稿使用排比开场，更具冲击力",
        "position": "开头段"
      }
    ],
    "content_diff": "详细的差异分析内容..."
  },
  "versions": {
    "a": {
      "name": "初稿",
      "length": 52
    },
    "b": {
      "name": "修改稿",
      "length": 48
    }
  }
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 版本A内容不能为空 |
| 400 | 版本B内容不能为空 |
| 500 | 比对过程出错，详见服务器日志 |

---

## 10. 模型查询

### 获取所有可用模型

```
GET /api/models
```

#### 响应示例

```json
{
  "models": [
    {
      "model_id": "glm-4.7-flash",
      "display_name": "智谱 GLM-4.7-Flash",
      "short_name": "GLM-4.7",
      "provider": "zhipu",
      "is_free": true,
      "free_tier": "永久免费",
      "chinese_ability": 5,
      "recommended_for": ["生成", "优化", "审核"],
      "description": "智谱最新免费模型，中文能力强，200K上下文",
      "available": true
    },
    {
      "model_id": "anthropic/claude-sonnet-4",
      "display_name": "Claude Sonnet 4",
      "short_name": "Claude",
      "provider": "openrouter",
      "is_free": false,
      "free_tier": null,
      "chinese_ability": 5,
      "recommended_for": ["生成", "优化"],
      "description": "文笔最自然，AI味最少，适合正文撰写",
      "available": false
    }
  ]
}
```

### 获取免费模型

```
GET /api/models/free
```

#### 响应示例

```json
{
  "models": [
    {
      "model_id": "glm-4.7-flash",
      "display_name": "智谱 GLM-4.7-Flash",
      "short_name": "GLM-4.7",
      "provider": "zhipu",
      "is_free": true,
      "free_tier": "永久免费",
      "chinese_ability": 5,
      "recommended_for": ["生成", "优化", "审核"],
      "description": "智谱最新免费模型，中文能力强，200K上下文",
      "available": true
    },
    {
      "model_id": "glm-4-flash-250414",
      "display_name": "智谱 GLM-4-Flash",
      "short_name": "GLM-4",
      "provider": "zhipu",
      "is_free": true,
      "free_tier": "永久免费",
      "chinese_ability": 5,
      "recommended_for": ["生成", "优化", "审核"],
      "description": "智谱经典免费模型，支持128K长上下文",
      "available": true
    }
  ]
}
```

### 按能力推荐模型

```
GET /api/models/recommended/<capability>
```

#### 路径参数

| 参数 | 说明 |
|------|------|
| `capability` | 能力类型：`生成`、`优化`、`审核` |

#### 请求示例

```
GET /api/models/recommended/生成
```

#### 响应示例

```json
{
  "models": [
    {
      "model_id": "glm-4.7-flash",
      "display_name": "智谱 GLM-4.7-Flash",
      "short_name": "GLM-4.7",
      "is_free": true,
      "is_local": false,
      "chinese_ability": 5,
      "available": true
    },
    {
      "model_id": "qwen2.5:72b",
      "display_name": "Qwen 2.5 72B (本地)",
      "short_name": "Qwen本地",
      "is_free": true,
      "is_local": true,
      "chinese_ability": 5,
      "available": true
    }
  ]
}
```

> 结果按 `chinese_ability` 降序排列。

---

## 11. 场景与维度

### 获取审核维度

```
GET /api/modules
```

#### 响应示例

```json
{
  "modules": [
    {
      "id": "ai_detect",
      "name": "AI味检测",
      "icon": "🤖",
      "description": "识别文案中的AI生成痕迹和模板化表达",
      "priority": 1
    },
    {
      "id": "typo_check",
      "name": "错别字检测",
      "icon": "🔍",
      "description": "检测同音字、形近字、多字漏字等错误",
      "priority": 2
    }
  ]
}
```

### 获取场景模板

```
GET /api/scenes
```

#### 响应示例

```json
{
  "scenes": [
    {
      "id": "academic",
      "name": "学术写作",
      "icon": "🎓",
      "description": "论文、学术报告、研究综述"
    },
    {
      "id": "business",
      "name": "商业文案",
      "icon": "💼",
      "description": "商业计划书、营销文案、品牌宣传"
    },
    {
      "id": "social_media",
      "name": "社交媒体",
      "icon": "📱",
      "description": "公众号、小红书、微博、抖音文案"
    },
    {
      "id": "gov_doc",
      "name": "政务公文",
      "icon": "🏛️",
      "description": "政府公文、工作报告、党建材料"
    },
    {
      "id": "news",
      "name": "新闻稿件",
      "icon": "📰",
      "description": "新闻稿、通讯报道、媒体通稿"
    },
    {
      "id": "creative",
      "name": "创意写作",
      "icon": "🎭",
      "description": "散文、随笔、故事、文学创作"
    },
    {
      "id": "tech_doc",
      "name": "技术文档",
      "icon": "⚙️",
      "description": "技术手册、API文档、产品说明书"
    },
    {
      "id": "doc_compare",
      "name": "文档比对",
      "icon": "📋",
      "description": "对比两个版本的文档，找出差异和优劣"
    }
  ]
}
```

---

## 12. 用户认证

### 用户注册

```
POST /api/auth/register
```

#### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `username` | string | 是 | 用户名，最少3个字符，最大50字符 |
| `password` | string | 是 | 密码，最少6个字符 |

#### 请求示例

```json
{
  "username": "zhangsan",
  "password": "mysecure123"
}
```

#### 响应示例

```json
{
  "success": true,
  "user_id": 1,
  "username": "zhangsan",
  "tier": "free",
  "api_key": "cw-a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6",
  "message": "注册成功，请妥善保管您的API Key"
}
```

#### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 用户名和密码不能为空 |
| 400 | 用户名至少3个字符 |
| 400 | 密码至少6个字符 |
| 400 | 用户名已存在 |

### 用户登录

```
POST /api/auth/login
```

#### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `username` | string | 是 | 用户名，最大50字符 |
| `password` | string | 是 | 密码 |

#### 请求示例

```json
{
  "username": "zhangsan",
  "password": "mysecure123"
}
```

#### 响应示例

```json
{
  "success": true,
  "user_id": 1,
  "username": "zhangsan",
  "tier": "free",
  "api_keys": [
    {
      "key_prefix": "cw-a1b2",
      "provider": null,
      "created_at": "2026-05-22T10:00:00"
    }
  ],
  "quota": {
    "tier": "free",
    "quota_monthly": 100,
    "quota_used": 12,
    "quota_remaining": 88
  }
}
```

#### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 用户名和密码不能为空 |
| 401 | 用户名或密码错误 |

### 创建 API Key

```
POST /api/auth/apikey
```

需要通过请求头提供有效的 API Key 进行身份验证。

#### 请求头

| 头部 | 说明 |
|------|------|
| `X-API-Key` | 有效的平台 API Key |
| `Authorization` | `Bearer <api_key>` 格式 |

#### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `provider` | string | 否 | 供应商标识 |

#### 请求示例

```http
POST /api/auth/apikey
X-API-Key: cw-a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6
Content-Type: application/json

{
  "provider": "zhipu"
}
```

#### 响应示例

```json
{
  "success": true,
  "api_key": "cw-x9y8z7w6v5u4t3s2r1q0p9o8n7m6l5k4",
  "message": "API Key创建成功，请妥善保管"
}
```

#### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 400 | 请求数据为空 |
| 401 | 未提供API Key |
| 401 | 无效的API Key |

---

## 13. 用量统计

查询当前用户的配额和使用情况。

```
GET /api/auth/usage
```

### 请求头

| 头部 | 说明 |
|------|------|
| `X-API-Key` | 有效的平台 API Key |
| `Authorization` | `Bearer <api_key>` 格式 |

### 查询参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `days` | integer | 否 | 统计天数，默认 30 |

### 请求示例

```http
GET /api/auth/usage?days=7
X-API-Key: cw-a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6
```

### 响应示例

```json
{
  "success": true,
  "user": {
    "id": 1,
    "username": "zhangsan",
    "tier": "free",
    "quota_monthly": 100,
    "quota_used": 12
  },
  "usage": {
    "total_calls": 12,
    "by_mode": {
      "generate": 5,
      "optimize": 3,
      "review": 4
    },
    "by_day": [
      {
        "date": "2026-05-22",
        "calls": 3
      },
      {
        "date": "2026-05-21",
        "calls": 5
      }
    ]
  }
}
```

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 401 | 未提供API Key |
| 401 | 无效的API Key |

---

## 14. 下载结果

下载审核结果报告，支持 Word 和纯文本格式。

```
GET /api/download/<task_id>/<format>
```

### 路径参数

| 参数 | 说明 |
|------|------|
| `task_id` | 任务ID，由审核接口返回 |
| `format` | 下载格式：`docx` 或 `txt` |

### 请求示例

```http
GET /api/download/20260522_104000/docx
```

### 响应

**docx 格式：**

- Content-Type: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
- 文件名: `审核报告_20260522_104000.docx`

**txt 格式：**

- Content-Type: `text/plain; charset=utf-8`
- 文件名: `审核报告_20260522_104000.txt`

### 错误码

| 状态码 | 错误信息 |
|--------|----------|
| 404 | 结果文件不存在，请重新审核 |
| 400 | 不支持的格式: xxx |

---

## 15. 健康检查

检查服务运行状态和可用模型。

```
GET /api/health
```

### 响应示例

```json
{
  "status": "ok",
  "free_models": [
    {
      "model_id": "glm-4.7-flash",
      "display_name": "智谱 GLM-4.7-Flash",
      "available": true
    }
  ],
  "local_models": [
    {
      "model_id": "qwen2.5:72b",
      "display_name": "Qwen 2.5 72B (本地)",
      "available": true
    }
  ],
  "all_models": [
    {
      "model_id": "glm-4.7-flash",
      "display_name": "智谱 GLM-4.7-Flash",
      "available": true
    }
  ]
}
```

---

## 16. 错误码参考

### HTTP 状态码

| 状态码 | 含义 | 说明 |
|--------|------|------|
| 200 | 成功 | 请求处理成功 |
| 400 | 请求错误 | 参数缺失、格式错误、验证失败 |
| 401 | 未授权 | API Key 缺失或无效 |
| 403 | 禁止访问 | 离线模式下使用云端模型 |
| 404 | 未找到 | 资源不存在 |
| 429 | 请求过多 | 超出速率限制 |
| 500 | 服务器错误 | 内部处理异常 |

### 常见业务错误

| 错误信息 | 触发场景 | 解决方案 |
|----------|----------|----------|
| `请求数据为空` | POST 请求体为空或非 JSON | 检查请求体格式 |
| `写作主题不能为空` | 生成模式未提供 topic | 补充 topic 参数 |
| `草稿内容不能为空` | 优化模式未提供 draft | 补充 draft 参数 |
| `文案内容不能为空` | 审核模式未提供 content | 补充 content 参数 |
| `文案长度超过限制（50000字符）` | 文本超过最大长度限制 | 截断文本或分段处理 |
| `请至少选择2个模型进行对比` | 生成/优化模式模型数不足 | 至少选择2个模型 |
| `最多支持4个模型同时生成` | 模型数超过上限 | 减少模型数量至4个以内 |
| `未配置 XX 的API Key` | BYOK 模型缺少密钥 | 在 custom_keys 中提供对应供应商的 Key |
| `未找到模型: xxx` | 模型ID不存在 | 检查模型ID是否正确 |
| `模型ID包含非法字符` | 模型ID含注入字符 | 使用合法的模型ID |
| `离线模式已启用，不允许使用云端模型: xxx` | ONLY_LOCAL_MODE 下调用云模型 | 切换为本地模型 |
| `没有上传文件` | 上传接口未提供文件 | 检查 multipart 表单 |
| `不支持的文件格式` | 文件扩展名不在允许列表 | 使用 txt/docx/pdf/png/jpg/jpeg |
| `文档内容为空` | 提取的文本为空 | 检查文件内容 |
| `用户名已存在` | 注册时用户名重复 | 更换用户名 |
| `用户名或密码错误` | 登录凭证无效 | 检查用户名和密码 |
| `未提供API Key` | 认证接口缺少 Key | 在请求头中提供 X-API-Key |
| `无效的API Key` | 提供的 Key 不存在或已吊销 | 检查 Key 是否正确 |
| `结果文件不存在，请重新审核` | 下载时 task_id 无对应结果 | 重新执行审核获取新 task_id |
| `连接超时，请检查网络或API地址` | 模型连接测试超时 | 检查网络和 API 地址 |
| `无法连接到服务器，请检查API地址` | 模型服务不可达 | 确认 API 服务是否正常运行 |

### 离线模式

当环境变量 `ONLY_LOCAL_MODE=true` 时，系统进入离线模式：

- 所有使用云端模型的请求将被拦截，返回 HTTP 403
- 仅允许使用本地部署的模型（如 Ollama）
- 检查范围包括：`model_id`、`model_a_id`、`model_b_id`、`fusion_model_id`、`model_ids` 列表中的所有模型ID
