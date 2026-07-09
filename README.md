<div align="center">

# 文案工作台（开源社区版）

**多模型 AI 文案审核与生成系统 — Open-Source Community Edition**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)](https://www.docker.com/)

[功能介绍](#核心功能) · [快速开始](#快速开始) · [与商业版的区别](#与商业版的区别) · [配置说明](#配置说明) · [API文档](#api文档) · [部署指南](docs/DEPLOYMENT.md)

</div>

---

> 📌 **版本说明**：本仓库为**文案工作台 · 开源社区版（Open-Source Community Edition）**，基于 [MIT License](LICENSE) 发布，你可自由使用、修改与再分发。
> 需要多模型（4 个）、高级融合、语义化比对、用户/配额/审计管理、API 限流、离线模式等企业能力时，请升级到[商业版](#与商业版的区别)。

---

## 简介

文案工作台是一个面向中文场景的多模型 AI 文案审核与生成系统，核心理念是**多模型并行、交叉验证、择优融合**。开源社区版提供完整的本地化、隐私优先的文案审核与生成能力：

- **多模型并行生成** — 最多 3 个模型同时写作，对比选优
- **双模型交叉验证审核** — 两个模型独立审核后交叉比对，减少单一模型盲区
- **基础融合推荐** — 自动吸收所有版本精华，AI 择优融合
- **BYOK 支持** — 用户自带 API Key，浏览器本地存储，服务端不保存
- **本地部署** — 支持 Ollama 私有化部署，数据不出内网
- **文件解析** — 支持 txt / docx / pdf / png / jpg 上传与处理

## 核心功能

### 多模型并行生成

同时调用最多 3 个大模型（如 GLM-4、DeepSeek、Qwen、Gemini）生成文案，对比不同模型的写作风格，择优选用或融合最佳片段。

### 双模型交叉验证审核

两个模型独立对同一文案进行多维度审核，然后交叉比对审核结果，找出共识与分歧，生成综合评估和优化建议。

**10 大审核维度：**

| 维度 | 说明 |
|------|------|
| 🤖 AI味检测 | 识别模板化表达、套路化开场、空洞修饰词堆砌 |
| 🔍 错别字检测 | 同音字、形近字、多字漏字 |
| 📝 语法错误检测 | 主谓宾搭配、语序混乱、成分残缺 |
| ✏️ 标点符号检测 | 中英文标点混用、引号使用不当 |
| ✨ 专业润色 | 词汇升级、句式优化、表达精炼 |
| 🏗️ 结构优化 | 段落重组、层次调整、信息密度评估 |
| 🔗 逻辑梳理 | 因果关系错误、论证缺陷、前后矛盾 |
| 🎨 风格统一 | 语气一致性、人称一致性、语体一致性 |
| 💡 内容增强 | 论据补充、观点深化、信息缺口标注 |
| 📄 扫描件质量检测 | OCR 识别问题、版式问题、图像质量标记 |

### 基础融合

自动吸收所有版本精华，AI 择优融合为最优版本，无需手动编写融合指令。

### 本地模型部署

通过 Ollama 在本地运行开源大模型，所有请求仅在本地网络内完成，适用于对数据隐私敏感的场景。

## 与商业版的区别

| 功能 | 开源社区版 | 商业版 |
|------|:---:|:---:|
| 多模型并行生成（最多3个模型） | ✓ | ✓ |
| 多模型并行优化草稿（最多3个模型） | ✓ | ✓ |
| 双模型交叉验证审核 | ✓ | ✓ |
| Ollama 本地模型支持 | ✓ | ✓ |
| BYOK（用户自带API Key） | ✓ | ✓ |
| 文件上传（txt/docx/pdf/png/jpg） | ✓ | ✓ |
| 基础融合（自动融合所有版本精华） | ✓ | ✓ |
| **多模型并行生成（最多4个模型）** | ✗ | **✓** |
| **多模型并行优化（最多4个模型）** | ✗ | **✓** |
| **高级融合（手动指定融合指令）** | ✗ | **✓** |
| **语义化文档比对** | ✗ | **✓** |
| **特色标注（自动分析版本标签）** | ✗ | **✓** |
| **审核报告导出为 Word 文档** | ✗ | **✓** |
| **用户注册/登录/配额管理** | ✗ | **✓** |
| **用量统计与分析** | ✗ | **✓** |
| **审计日志记录** | ✗ | **✓** |
| **API 速率限制** | ✗ | **✓** |
| **ONLY_LOCAL_MODE 离线模式** | ✗ | **✓** |

> 商业增强功能在代码中以特性开关（`check_feature()`）保留，但默认未授权。如需启用，请获取有效的商业版许可证（受独立《商业版最终用户许可协议》约束）。

## 快速开始

### 前置条件

- Python 3.10+
- pip
- （可选）[Ollama](https://ollama.com/download) — 用于本地模型部署

### 安装运行

```bash
# 进入开源版目录
cd open-source-release

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入 API Key（支持 ZHIPU / OPENROUTER / DASHSCOPE / DEEPSEEK / NVIDIA 等）

# 启动服务
python app.py
```

访问 http://localhost:8080 即可使用。

### Docker 部署

```bash
# 一键启动
docker-compose up -d
```

访问 http://localhost:8080。

## 配置说明

### 环境变量（.env 文件）

| 变量 | 说明 | 必填 | 默认值 |
|------|------|------|--------|
| `FLASK_SECRET_KEY` | Flask 会话密钥（至少32位随机字符串） | 是 | 自动生成 |
| `FLASK_DEBUG` | 调试模式（生产环境设为 0） | 否 | `0` |
| `ZHIPU_API_KEY` | 智谱 AI API Key | 否 | — |
| `OPENROUTER_API_KEY` | OpenRouter API Key | 否 | — |
| `DASHSCOPE_API_KEY` | 阿里通义 DashScope API Key | 否 | — |
| `DEEPSEEK_API_KEY` | DeepSeek 官方 API Key | 否 | — |
| `NVIDIA_API_KEY` | NVIDIA NIM API Key | 否 | — |
| `ONLY_LOCAL_MODE` | 离线模式（仅使用本地模型，需商业版） | 否 | `false` |
| `OLLAMA_BASE_URL` | Ollama 服务地址 | 否 | `http://localhost:11434/v1` |
| `OLLAMA_DEFAULT_MODEL` | 默认本地模型 | 否 | `qwen2.5:72b` |
| `PIPELINE_STEP_DELAY` | 审核流水线步骤间延迟（秒） | 否 | `1.0` |
| `PORT` | Web 服务端口 | 否 | `8080` |

## 项目结构

```
open-source-release/
├── app.py                  # Flask Web 应用（主入口、路由、中间件、版本门控）
├── config.py               # 模型配置与供应商预设
├── db.py                   # SQLite 数据库（用量、任务等本地数据）
├── prompts.py              # 提示词系统（审核维度、场景模板、生成/优化/融合 prompt）
├── text_review.py          # 核心业务逻辑（LLM 调用、并行生成/优化、审核流水线）
├── license_manager.py      # 版本门控（社区版默认，特性开关 check_feature）
├── requirements.txt        # Python 依赖（含 OCR）
├── Dockerfile              # Docker 镜像配置
├── docker-compose.yml      # Docker Compose 编排
├── .env.example            # 环境变量模板
├── .gitignore
├── middleware/
│   ├── auth.py             # 认证中间件
│   ├── ratelimit.py        # 速率限制
│   └── __init__.py
├── routes/
│   ├── config.py           # 配置路由 Blueprint
│   └── auth_routes.py
├── templates/
│   └── index.html          # Web 前端界面
├── static/
│   ├── app.js              # 前端核心 JS 逻辑
│   ├── style.css           # 前端样式
│   └── vendor/             # 前端第三方库（marked, purify）
├── docs/
│   ├── API.md              # API 接口文档
│   ├── DEPLOYMENT.md       # 部署文档
│   └── VERSION_COMPARISON.md  # 版本功能对比
└── tests/
    ├── conftest.py
    ├── test_license.py          # 许可证兼容性测试
    ├── test_db.py               # 数据库操作测试
    ├── test_api.py              # API 接口测试
    └── test_text_review.py      # 文本审核流程测试
```

## API文档

### 文案操作

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/generate` | 多模型并行生成文案（最多3个模型） |
| `POST` | `/api/optimize` | 多模型并行优化草稿（最多3个模型） |
| `POST` | `/api/review` | 双模型交叉验证审核 |
| `POST` | `/api/fusion/basic` | 基础融合（自动融合所有版本精华） |

### 模型与配置

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/models` | 获取所有可用模型 |
| `GET` | `/api/models/free` | 获取免费模型列表 |
| `GET` | `/api/models/recommended/<capability>` | 按能力推荐模型 |
| `GET` | `/api/modules` | 获取审核维度列表 |
| `GET` | `/api/scenes` | 获取场景模板列表 |
| `GET` | `/api/providers` | 获取供应商预设列表 |
| `GET` | `/api/health` | 健康检查（含版本信息） |
| `GET` | `/api/version` | 版本信息与功能矩阵 |
| `POST` | `/api/test-connection` | 测试模型 API 连接 |
| `POST` | `/api/upload` | 上传文件（txt/docx/pdf/png/jpg） |
| `GET` | `/api/download/<task_id>/<format>` | 下载审核结果（txt） |

> 商业增强接口（如 `/api/fusion` 高级融合、`/api/compare` 语义比对、`/api/auth/*` 账户体系）在开源版中默认返回 `402 Payment Required`，需商业许可证激活。

## 技术栈

| 类别 | 技术 |
|------|------|
| Web 框架 | Flask 3.0+ |
| 数据库 | SQLite |
| 文档解析 | python-docx、pdfplumber |
| OCR 识别 | EasyOCR |
| 本地模型 | Ollama |
| 容器化 | Docker、Docker Compose |

## 安全说明

- **零预置凭证** — 项目不包含任何预置 API Key，所有凭证需用户自行配置
- **本地处理优先** — 支持通过 Ollama 在本地处理文档，数据不离开内网
- **BYOK 隐私** — 用户 API Key 仅存储在浏览器 localStorage，服务端不持久化
- **输入清洗** — 所有用户输入经过 `sanitize_input` 处理，截断超长输入、移除空字节
- **模型 ID 验证** — 校验模型 ID 是否在已知列表中，防止注入攻击
- **速率限制** — 基于 Flask-Limiter 的请求频率控制
- **安全响应头** — CSP、X-Frame-Options、X-XSS-Protection、Referrer-Policy 等
- **代理安全** — LLM 请求通过 `session.trust_env = False` 禁用代理，防止数据泄露

## 许可证

本项目以 **MIT License** 开源，详见 [LICENSE](LICENSE) 文件。

商业增强功能不在此 MIT 许可范围内，其使用受独立的《文案工作台商业版最终用户许可协议》约束。如需启用，请联系作者获取商业许可证。

## 致谢

感谢以下模型供应商提供的 API 服务和免费额度：

- [智谱 AI](https://open.bigmodel.cn/) — GLM-4 系列，中文能力出色，4.7-Flash 永久免费
- [OpenRouter](https://openrouter.ai/) — 一个 Key 接入 50+ 模型，含多款免费模型
- [DeepSeek](https://platform.deepseek.com/) — 性价比极高的中文大模型
- [阿里通义 DashScope](https://dashscope.console.aliyun.com/) — 通义千问系列，广告文案能力强
- [NVIDIA NIM](https://build.nvidia.com/) — Llama/Mistral 等开源模型推理服务
- [Ollama](https://ollama.com/) — 本地运行开源大模型，数据完全不外传
