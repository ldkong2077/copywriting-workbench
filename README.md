<div align="center">

# 文案工作台

**多模型 AI 文案审核与生成系统**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)](https://www.docker.com/)

[功能介绍](#核心功能) · [快速开始](#快速开始) · [版本对比](#版本对比) · [配置说明](#配置说明) · [API文档](#api文档) · [部署指南](docs/DEPLOYMENT.md)

</div>

---

## 简介

文案工作台是一个面向中文场景的多模型 AI 文案审核与生成系统，核心理念是**多模型并行、交叉验证、择优融合**：

- **多模型并行生成** — 2-3 个模型同时写作，对比选优（商业版支持 4 个）
- **双模型交叉验证审核** — 两个模型独立审核后交叉比对，减少单一模型盲区
- **融合推荐** — 将多个版本的最佳片段融合为一篇更优文案（基础融合开源可用，高级融合商业版功能）
- **BYOK 支持** — 用户自带 API Key，浏览器本地存储，服务端不保存
- **本地部署** — 支持 Ollama 私有化部署，数据不出内网

## 核心功能

### 多模型并行生成

同时调用 2-3 个大模型（如 GLM-4、DeepSeek、Qwen、Gemini）生成文案，对比不同模型的写作风格，择优选用或融合最佳片段。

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

### 本地模型部署

通过 Ollama 在本地运行开源大模型（Qwen 2.5 72B、Llama 3 70B 等），数据完全不离开本地网络，适用于政企、金融、医疗等数据敏感场景。

## 版本对比

本项目提供**开源版（Community）**和**商业版（Commercial）**两个版本：

| 功能 | 开源版 | 商业版 |
|------|:---:|:---:|
| 多模型并行生成（最多3个模型） | ✓ | ✓ |
| 多模型并行优化草稿（最多3个模型） | ✓ | ✓ |
| 双模型交叉验证审核 | ✓ | ✓ |
| Ollama 本地模型支持 | ✓ | ✓ |
| BYOK（用户自带API Key） | ✓ | ✓ |
| 文件上传（txt/docx/pdf/png/jpg） | ✓ | ✓ |
| 多模型并行生成（最多4个模型） | ✗ | ✓ |
| 多模型并行优化（最多4个模型） | ✗ | ✓ |
| 基础融合（自动融合所有版本精华） | ✓ | ✓ |
| 高级融合（手动指定融合指令，精准控制） | ✗ | ✓ |
| 语义化文档比对 | ✗ | ✓ |
| 特色标注（自动分析版本标签） | ✗ | ✓ |
| 审核报告导出为 Word 文档 | ✗ | ✓ |
| 用户注册/登录/配额管理 | ✗ | ✓ |
| 用量统计与分析 | ✗ | ✓ |
| 审计日志记录 | ✗ | ✓ |
| API 速率限制 | ✗ | ✓ |
| ONLY_LOCAL_MODE 离线模式 | ✗ | ✓ |

### 获取商业版许可证

商业版需要有效的许可证密钥。请通过以下方式获取：

1. 联系商务团队获取商业版许可证
2. 将许可证密钥配置到 `.env` 文件中的 `LICENSE_KEY` 变量
3. 或直接放置在项目根目录的 `.license` 文件中

```bash
# .env 中配置
LICENSE_KEY=CW-XXXXXXXX-XXXX-XXXX-XXXXXXXX
```

## 快速开始

### 前置条件

- Python 3.10+
- pip
- （可选）[Ollama](https://ollama.com/download) — 用于本地模型部署

### 安装运行

```bash
# 克隆项目
git clone https://github.com/your-username/copywriting-workbench.git
cd copywriting-workbench

# 安装依赖
pip install -r requirements.txt

# 如需图片 OCR 识别功能（可选，含 easyocr + PyTorch，约 1-2GB）
pip install -r requirements-ocr.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入你的 API Key（不填则只能使用本地模型）

# 启动服务
python app.py
```

访问 http://localhost:8080 即可使用。

### 本地模型部署（Ollama）

如果你希望完全在本地处理文档，不将任何数据传输到云端：

```bash
# 1. 安装 Ollama
# macOS/Linux: curl -fsSL https://ollama.com/install.sh | sh
# Windows: 访问 https://ollama.com/download

# 2. 拉取中文模型（推荐 qwen2.5:72b 或 qwen2.5:14b）
ollama pull qwen2.5:14b

# 3. 启动项目
python app.py
```

在 Web 界面中选择「本地模型 (Ollama)」即可使用，数据完全不离开你的机器。

### Docker 部署

```bash
# 一键启动（含 Ollama 本地模型服务）
docker-compose up -d
```

访问 http://localhost:8080，默认使用 Ollama 本地模型，无需配置任何 API Key。

Docker Compose 中 Ollama 服务地址为 `http://ollama:11434/v1`（已通过 `OLLAMA_BASE_URL` 环境变量自动配置）。

## 凭证与安全配置

### 配置你的 API Key

**本项目不包含任何预置的 API Key。** 你需要自行获取并配置以下 API Key：

1. 复制配置模板：
   ```bash
   cp .env.example .env
   ```

2. 编辑 `.env` 文件，填入你从各平台获取的 API Key：

   ```bash
   # 智谱 AI（GLM-4 系列）— https://open.bigmodel.cn/
   ZHIPU_API_KEY=your_zhipu_api_key_here

   # OpenRouter（支持50+模型）— https://openrouter.ai/
   OPENROUTER_API_KEY=your_openrouter_api_key_here

   # 阿里通义（DashScope）— https://dashscope.console.aliyun.com/
   DASHSCOPE_API_KEY=your_dashscope_api_key_here

   # DeepSeek 官方 — https://platform.deepseek.com/
   DEEPSEEK_API_KEY=your_deepseek_api_key_here
   ```

3. 如果不配置任何云端 API Key，可以使用：
   - **本地模型**（Ollama）：在 Web 界面选择「本地模型」，无需任何 API Key
   - **BYOK 模式**：在 Web 界面的「模型配置」面板中临时填入 Key（Key 保存在浏览器 localStorage，不会发送到服务端存储）

### API Key 获取指南

| 供应商 | 获取地址 | 免费额度 |
|--------|----------|----------|
| 智谱 AI | https://open.bigmodel.cn/usercenter/proj-mgmt/apikeys | GLM-4-Flash 永久免费 |
| OpenRouter | https://openrouter.ai/settings/keys | 多款免费模型 |
| 阿里通义 | https://dashscope.console.aliyun.com/apiKey | 百万 Token 免费额度 |
| DeepSeek | https://platform.deepseek.com/api_keys | 注册赠送额度 |

### 安全最佳实践

1. **永远不要将 `.env` 文件提交到 Git** — 已在 `.gitignore` 中排除
2. **使用强随机的 `FLASK_SECRET_KEY`**：
   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
3. **生产环境务必设置 `FLASK_DEBUG=0`**
4. **定期轮换 API Key** — 建议每 90 天更换一次
5. **BYOK 模式** — 用户的第三方 API Key 仅存储在浏览器 localStorage，服务端不保存
6. **本地模型隔离** — 使用 `ONLY_LOCAL_MODE=true`（商业版功能）可确保所有请求仅走本地模型
7. **许可证密钥** — `.license` 文件已加入 `.gitignore`，切勿泄露
8. **敏感文档** — 建议使用本地模型处理含敏感信息的文档，避免数据传输到云端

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
| `LICENSE_KEY` | 商业版许可证密钥 | 否 | — |
| `ONLY_LOCAL_MODE` | 离线模式（仅使用本地模型，需商业版） | 否 | `false` |
| `OLLAMA_BASE_URL` | Ollama 服务地址 | 否 | `http://localhost:11434/v1` |
| `OLLAMA_DEFAULT_MODEL` | 默认本地模型 | 否 | `qwen2.5:72b` |
| `PIPELINE_STEP_DELAY` | 审核流水线步骤间延迟（秒） | 否 | `1.0` |
| `PORT` | Web 服务端口 | 否 | `8080` |

### BYOK 浏览器配置

在 Web 界面的「模型配置」面板中，选择供应商预设并填入 API Key。Key 仅保存在浏览器 `localStorage` 中，刷新页面后仍有效，清除浏览器数据即删除。

### 离线模式（商业版功能）

适用于数据敏感环境（政企、金融、医疗等），启用后系统将**拦截所有云端模型请求**，仅允许使用本地 Ollama 模型：

```bash
# .env 中设置（需要商业版许可证）
LICENSE_KEY=CW-XXXXXXXX-XXXX-XXXX-XXXXXXXX
ONLY_LOCAL_MODE=true
OLLAMA_DEFAULT_MODEL=qwen2.5:14b
```

## 项目结构

```
copywriting-workbench/
├── app.py                  # Flask Web 应用（主入口、路由、中间件、版本门控）
├── config.py               # 模型配置与供应商预设
├── db.py                   # SQLite 数据库（用户、API Key、用量、审计）
├── prompts.py              # 提示词系统（审核维度、场景模板、生成/优化/融合 prompt）
├── text_review.py          # 核心业务逻辑（LLM 调用、并行生成/优化、审核流水线）
├── license_manager.py      # 许可证管理（版本区分、功能门控、许可证验证）
├── requirements.txt        # Python 依赖（轻量版，不含 OCR）
├── requirements-ocr.txt    # OCR 可选依赖（easyocr + PyTorch）
├── requirements-dev.txt    # 开发依赖（pytest、ruff）
├── Dockerfile              # Docker 镜像配置
├── docker-compose.yml      # Docker Compose 编排
├── .env.example            # 环境变量模板
├── .gitignore
├── .license                # 商业版许可证文件（不提交到 Git）
├── templates/
│   └── index.html          # Web 前端界面
├── docs/
│   └── DEPLOYMENT.md       # 部署文档
├── data/                   # 数据目录（运行时）
├── uploads/                # 上传文件目录
└── results/                # 审核结果目录
```

## API文档

### 文案操作

| 方法 | 路径 | 说明 | 版本 |
|------|------|------|:---:|
| `POST` | `/api/generate` | 多模型并行生成文案 | 全部 |
| `POST` | `/api/optimize` | 多模型并行优化草稿 | 全部 |
| `POST` | `/api/review` | 双模型交叉验证审核 | 全部 |
| `POST` | `/api/fusion/basic` | 基础融合（自动融合所有版本精华） | 全部 |
| `POST` | `/api/fusion` | 高级融合（手动指定融合指令） | 商业 |
| `POST` | `/api/compare` | 语义化文档比对 | 商业 |

### 文件与连接

| 方法 | 路径 | 说明 | 版本 |
|------|------|------|:---:|
| `POST` | `/api/upload` | 上传文件（txt/docx/pdf/png/jpg） | 全部 |
| `POST` | `/api/test-connection` | 测试模型 API 连接 | 全部 |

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

### 用户认证（商业版）

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/auth/register` | 用户注册 |
| `POST` | `/api/auth/login` | 用户登录 |
| `POST` | `/api/auth/apikey` | 创建 API Key |
| `POST` | `/api/auth/apikey/revoke` | 吊销 API Key |
| `GET` | `/api/auth/usage` | 获取用量统计 |

### 请求示例

**多模型并行生成：**

```bash
curl -X POST http://localhost:8080/api/generate \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "产品发布会邀请函",
    "requirements": "正式商务风格，突出产品创新点",
    "model_ids": ["glm-4.7-flash", "deepseek/deepseek-chat-v3-0324:free"],
    "custom_keys": {"zhipu": "your-api-key"},
    "scene_id": "business",
    "word_count": 800
  }'
```

**双模型审核：**

```bash
curl -X POST http://localhost:8080/api/review \
  -H "Content-Type: application/json" \
  -d '{
    "content": "待审核的文案内容...",
    "model_a_id": "glm-4.7-flash",
    "model_b_id": "glm-4-flash-250414",
    "module_ids": ["ai_detect", "typo_check", "grammar_check", "polish"],
    "scene_id": "gov_doc",
    "custom_keys": {"zhipu": "your-api-key"}
  }'
```

## 技术栈

| 类别 | 技术 |
|------|------|
| Web 框架 | Flask 3.0+ |
| 数据库 | SQLite |
| 文档解析 | python-docx、pdfplumber |
| OCR 识别 | EasyOCR |
| 密码安全 | bcrypt（rounds=12） |
| 速率限制 | Flask-Limiter（商业版） |
| 许可证管理 | HMAC-SHA256 签名验证 |
| 生产服务器 | Gunicorn |
| 容器化 | Docker、Docker Compose |
| 本地模型 | Ollama |

## 安全说明

- **零预置凭证** — 项目不包含任何预置 API Key，所有凭证需用户自行配置
- **本地处理优先** — 支持通过 Ollama 在本地处理文档，数据不离开内网
- **BYOK 隐私** — 用户 API Key 仅存储在浏览器 localStorage，服务端不持久化
- **输入清洗** — 所有用户输入经过 `sanitize_input` 处理，截断超长输入、移除空字节
- **模型 ID 验证** — 校验模型 ID 是否在已知列表中，防止注入攻击
- **速率限制** — 商业版基于 Flask-Limiter 的请求频率控制
- **安全响应头** — CSP、X-Frame-Options、X-XSS-Protection、Referrer-Policy 等
- **密码安全** — bcrypt 哈希（rounds=12），不存储明文密码
- **API Key 安全** — 仅存储 Key 的 SHA-256 哈希，原始 Key 仅创建时可见一次
- **许可证保护** — `.license` 文件已加入 `.gitignore`，HMAC-SHA256 签名防篡改
- **审计日志** — 商业版记录关键操作（注册、登录、Key 创建/吊销），敏感字段脱敏
- **代理安全** — LLM 请求通过 `session.trust_env = False` 禁用代理，防止数据泄露

## 贡献指南

欢迎贡献！请确保：

1. 不要提交任何包含 API Key 或凭证的代码
2. 新增功能需考虑开源版和商业版的兼容性
3. 许可证相关代码需保持完整性

## 许可证

本项目基于 [MIT License](LICENSE) 开源。商业版功能需要额外的商业许可证。

## 致谢

感谢以下模型供应商提供的 API 服务和免费额度：

- [智谱 AI](https://open.bigmodel.cn/) — GLM-4 系列，中文能力出色，4.7-Flash 永久免费
- [OpenRouter](https://openrouter.ai/) — 一个 Key 接入 50+ 模型，含多款免费模型
- [DeepSeek](https://platform.deepseek.com/) — 性价比极高的中文大模型
- [阿里通义 DashScope](https://dashscope.console.aliyun.com/) — 通义千问系列，广告文案能力强
- [NVIDIA NIM](https://build.nvidia.com/) — Llama/Mistral 等开源模型推理服务
- [Ollama](https://ollama.com/) — 本地运行开源大模型，数据完全不外传