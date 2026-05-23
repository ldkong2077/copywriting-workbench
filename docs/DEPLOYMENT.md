# 文案工作台 - 商用部署文档

## 目录

- [1. 产品概述](#1-产品概述)
- [2. 环境要求](#2-环境要求)
- [3. 部署模式](#3-部署模式)
- [4. 安装步骤](#4-安装步骤)
- [5. 配置说明](#5-配置说明)
- [6. 离线模式配置](#6-离线模式配置)
- [7. 故障排除](#7-故障排除)
- [8. 安全建议](#8-安全建议)
- [9. 升级与维护](#9-升级与维护)

---

## 1. 产品概述

### 1.1 核心功能

文案工作台是一款基于大语言模型的智能文案审核系统，具备以下核心能力：

| 功能 | 说明 |
|------|------|
| 双模型交叉比对 | 两个模型同时审核，相互验证提高准确性 |
| 多模型并行生成 | 最多4个模型同时生成文案，对比选优 |
| 10大审核维度 | AI味检测、错别字、语法、标点、润色、结构、逻辑、风格、增强、扫描件质量 |
| 8大场景适配 | 学术、商业、社交媒体、政务、新闻、创意、技术文档、文档比对 |
| 本地部署支持 | 支持Ollama私有部署，数据完全不外传 |
| BYOK模式 | 用户自带API Key，降低使用门槛 |

### 1.2 适用场景

- **政企单位**：敏感数据不出内网，私有化部署
- **金融机构**：合规审计要求，完整日志追溯
- **内容审核机构**：批量审核，效率提升
- **创作团队**：多模型对比，融合最优结果

---

## 2. 环境要求

### 2.1 硬件要求

#### 最小配置（仅云端模式）

| 资源 | 要求 |
|------|------|
| CPU | 2核 |
| 内存 | 4GB |
| 硬盘 | 10GB |
| 网络 | 稳定的互联网连接 |

#### 推荐配置（本地模型模式）

| 资源 | 要求 |
|------|------|
| CPU | 8核+ |
| 内存 | 16GB+ |
| 硬盘 | 50GB+ |
| GPU | NVIDIA GPU（可选，用于加速） |
| 网络 | 稳定的互联网连接（下载模型用） |

### 2.2 软件要求

| 软件 | 版本要求 |
|------|----------|
| 操作系统 | Ubuntu 20.04+ / Debian 11+ / Windows 10+ / macOS 12+ |
| Docker | 20.10+ |
| Docker Compose | 2.0+ |
| Python（裸机部署） | 3.10+ |

### 2.3 网络要求

- 访问云端模型API需要互联网连接
- 本地模型模式可完全离线运行
- 建议配置固定IP地址

---

## 3. 部署模式

### 3.1 云端模式（默认）

```
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
│   用户浏览器    │─────▶│  Docker 容器    │─────▶│   云端模型API   │
│                 │◀────│  (Flask+Gunicorn)│◀────│  (智谱/OpenRouter)│
└─────────────────┘      └─────────────────┘      └─────────────────┘
                               │
                               ▼
                        ┌─────────────────┐
                        │   SQLite 数据库  │
                        └─────────────────┘
```

适用场景：通用场景，快速部署

### 3.2 本地模型模式（私有化部署）

```
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
│   用户浏览器    │─────▶│  Docker 容器    │─────▶│   Ollama 本地   │
│                 │◀────│  (Flask+Gunicorn)│◀────│   模型服务       │
└─────────────────┘      └─────────────────┘      └─────────────────┘
                               │
                               ▼
                        ┌─────────────────┐
                        │   SQLite 数据库  │
                        └─────────────────┘
```

适用场景：政企、金融、医疗等数据敏感单位

### 3.3 混合模式（降级方案）

当本地模型不可用时，自动切换到云端API作为备用。

---

## 4. 安装步骤

### 4.1 方式一：Docker 部署（推荐）

#### 步骤1：准备环境

```bash
# 检查 Docker 版本
docker --version
docker compose version

# 如果没有安装 Docker，请参考官方文档安装
# https://docs.docker.com/engine/install/
```

#### 步骤2：下载项目

```bash
# 克隆或下载项目到本地目录
cd /path/to/copywriting-workbench

# 项目结构应如下：
# copywriting-workbench/
# ├── app.py
# ├── config.py
# ├── db.py
# ├── prompts.py
# ├── text_review.py
# ├── Dockerfile
# ├── docker-compose.yml
# ├── requirements.txt
# └── ...
```

#### 步骤3：配置文件

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件，配置您的 API Keys
nano .env
```

`.env` 文件示例：

```bash
# 安全配置（必填）
FLASK_SECRET_KEY=your-super-secret-key-at-least-32-chars

# 云端 API Keys（可选，不配置则使用本地模型）
ZHIPU_API_KEY=your-zhipu-api-key
OPENROUTER_API_KEY=your-openrouter-api-key

# 离线模式（数据敏感场景设为 true）
ONLY_LOCAL_MODE=false

# Ollama 配置（本地模型模式）
OLLAMA_BASE_URL=http://ollama:11434/v1
OLLAMA_DEFAULT_MODEL=qwen2.5:72b
```

#### 步骤4：启动服务

```bash
# 构建并启动所有服务
docker compose up -d

# 查看服务状态
docker compose ps

# 查看日志
docker compose logs -f
```

#### 步骤5：验证部署

```bash
# 访问健康检查端点
curl http://localhost:8080/api/health

# 应该返回类似：
# {"status":"ok","free_models":[...],"local_models":[...],"all_models":[...]}
```

### 4.2 方式二：裸机部署

#### 步骤1：安装 Python 依赖

```bash
# 创建虚拟环境（推荐）
python -m venv venv
source venv/bin/activate  # Linux/macOS
venv\Scripts\activate     # Windows

# 安装依赖
pip install -r requirements.txt
```

#### 步骤2：配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件
nano .env
```

#### 步骤3：初始化数据库

```bash
# 首次运行会自动初始化数据库
python app.py
```

#### 步骤4：使用 Gunicorn 运行（生产环境）

```bash
# 安装 Gunicorn
pip install gunicorn

# 启动服务
gunicorn --bind 0.0.0.0:8080 --workers 4 --threads 2 --timeout 300 app:app
```

---

## 5. 配置说明

### 5.1 环境变量

| 变量名 | 必填 | 默认值 | 说明 |
|--------|------|--------|------|
| `FLASK_SECRET_KEY` | 是 | - | Flask会话密钥，至少32字符 |
| `FLASK_DEBUG` | 否 | 0 | 设为1启用调试模式 |
| `PORT` | 否 | 8080 | Web服务端口 |
| `ZHIPU_API_KEY` | 否 | - | 智谱AI API Key |
| `OPENROUTER_API_KEY` | 否 | - | OpenRouter API Key |
| `DASHSCOPE_API_KEY` | 否 | - | 阿里通义API Key |
| `ONLY_LOCAL_MODE` | 否 | false | true=强制使用本地模型 |
| `OLLAMA_BASE_URL` | 否 | http://localhost:11434/v1 | Ollama服务地址 |
| `OLLAMA_DEFAULT_MODEL` | 否 | qwen2.5:72b | 默认本地模型 |

### 5.2 速率限制

系统默认启用了速率限制：

- 全局限制：200次/天，50次/小时
- 审核接口：10次/分钟

如需调整，请修改 `app.py` 中的 Limiter 配置。

### 5.3 数据库

默认使用 SQLite 数据库，文件位于 `data/copywriting.db`。

如需使用 MySQL/PostgreSQL，请修改 `db.py` 中的连接逻辑。

---

## 6. 离线模式配置

### 6.1 启用纯离线模式

在 `.env` 文件中设置：

```bash
ONLY_LOCAL_MODE=true
```

这将强制系统使用本地Ollama模型，完全不调用任何云端API。

### 6.2 配置 Ollama

#### 安装 Ollama

```bash
# Linux/macOS
curl -fsSL https://ollama.com/install.sh | sh

# Windows: 从 https://ollama.com/download 下载安装
```

#### 下载模型

```bash
# 下载中文模型（推荐）
ollama pull qwen2.5:72b

# 查看可用模型
ollama list
```

#### 验证连接

```bash
# 测试 Ollama 服务
curl http://localhost:11434/api/tags

# 应该返回模型列表
```

### 6.3 Docker Compose 配置

编辑 `docker-compose.yml`：

```yaml
services:
  ollama:
    image: ollama/ollama:latest
    ports:
      - "11434:11434"
    volumes:
      - ollama-data:/root/.ollama
    # 启用 GPU 支持（如有）
    # deploy:
    #   resources:
    #     reservations:
    #       devices:
    #         - driver: nvidia
    #           count: all
    #           capabilities: [gpu]
```

---

## 7. 故障排除

### 7.1 常见问题

#### Q1: Docker 容器启动失败

**排查步骤：**

```bash
# 查看容器日志
docker compose logs -f copywriting

# 检查端口占用
netstat -tulpn | grep 8080

# 解决方法：修改端口或停止占用进程
```

#### Q2: 无法连接云端 API

**排查步骤：**

```bash
# 检查网络连通性
curl -I https://open.bigmodel.cn/api/paas/v4

# 检查 API Key 是否正确
# 验证 .env 文件中的 ZHIPU_API_KEY

# 查看详细错误日志
docker compose logs -f copywriting | grep ERROR
```

#### Q3: 本地模型响应慢

**原因分析：**

- 内存不足（建议16GB+）
- 没有GPU加速
- 模型未完全加载到内存

**解决方法：**

```bash
# 重启 Ollama 服务
docker compose restart ollama

# 检查资源使用
docker stats
```

#### Q4: 数据库锁定

**原因：** 多个容器同时写入 SQLite

**解决方法：**

```bash
# 停止所有服务
docker compose down

# 删除锁文件
rm -f data/copywriting.db-journal

# 重启服务
docker compose up -d
```

### 7.2 日志位置

| 日志类型 | 位置 |
|----------|------|
| 应用日志 | `logs/` 目录或容器日志 |
| 审计日志 | 数据库 `audit_logs` 表 |
| 访问日志 | Gunicorn stdout |

### 7.3 健康检查

```bash
# 端点健康检查
curl http://localhost:8080/api/health

# 模型连接测试
curl -X POST http://localhost:8080/api/test-connection \
  -H "Content-Type: application/json" \
  -d '{"base_url":"https://open.bigmodel.cn/api/paas/v4","api_key":"your-key","model":"glm-4-flash"}'
```

---

## 8. 安全建议

### 8.1 生产环境检查清单

- [ ] 修改默认的 `FLASK_SECRET_KEY`
- [ ] 启用 HTTPS（通过 Nginx 反向代理）
- [ ] 配置防火墙，仅允许必要端口访问
- [ ] 定期备份数据库
- [ ] 监控日志，排查异常访问

### 8.2 防火墙配置

```bash
# 仅允许特定IP访问
iptables -A INPUT -p tcp -s 192.168.1.0/24 --dport 8080 -j ACCEPT
iptables -A INPUT -p tcp --dport 8080 -j DROP
```

### 8.3 HTTPS 配置（Nginx 反向代理）

```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

---

## 9. 升级与维护

### 9.1 版本升级

```bash
# 拉取最新代码
git pull

# 重新构建镜像
docker compose build

# 重启服务
docker compose up -d
```

### 9.2 数据备份

```bash
# 备份数据库
cp data/copywriting.db data/backup_$(date +%Y%m%d).db

# 备份上传文件
tar -czf uploads_backup_$(date +%Y%m%d).tar.gz uploads/
```

### 9.3 日志管理

```bash
# 查看最近100行日志
docker compose logs --tail=100

# 日志轮转（配置 logrotate）
/var/log/copywriting/*.log {
    daily
    rotate 14
    compress
    delaycompress
}
```

---

## 附录 A：API 文档

### A.1 认证接口

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/auth/register` | POST | 用户注册 |
| `/api/auth/login` | POST | 用户登录 |
| `/api/auth/apikey` | POST | 创建 API Key |
| `/api/auth/apikey/revoke` | POST | 吊销 API Key |
| `/api/auth/usage` | GET | 用量统计 |

### A.2 业务接口

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/generate` | POST | 多模型并行生成 |
| `/api/optimize` | POST | 多模型并行优化 |
| `/api/review` | POST | 双模型交叉审核 |
| `/api/compare` | POST | 语义化文档比对 |
| `/api/fusion/basic` | POST | 基础融合（开源版） |
| `/api/fusion` | POST | 高级融合（商业版） |
| `/api/upload` | POST | 文件上传 |

### A.3 系统接口

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/health` | GET | 健康检查 |
| `/api/models` | GET | 模型列表 |
| `/api/modules` | GET | 审核维度 |
| `/api/scenes` | GET | 场景模板 |
| `/api/test-connection` | POST | 连接测试 |

---

## 附录 B：联系与支持

如有问题，请联系技术支持。

---

*文档版本：1.0*
*最后更新：2026-05-22*