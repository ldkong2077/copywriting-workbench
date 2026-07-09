# 文案工作台 - 部署指南

## 📋 快速部署清单

在开始前，请确认您已完成以下准备工作：

| 检查项 | 说明 |
|--------|------|
| ✅ 已拷贝项目文件夹 | 将 `文案审核` 文件夹完整拷贝到目标电脑 |
| ✅ 目标电脑网络正常 | 能够访问 GitHub 和互联网 |
| ✅ 已安装 Python | 推荐 Python 3.10+ |
| ✅ 已安装 Git | 用于上传到 GitHub |

---

## 🚀 步骤一：本地运行测试

在上传到 GitHub 之前，建议先在本地测试运行。

### 1.1 安装依赖

```bash
# 进入项目目录
cd /path/to/文案审核

# 安装 Python 依赖
pip install -r requirements.txt
```

### 1.2 启动服务

```bash
# 启动 Flask 服务
python app.py
```

### 1.3 验证运行

打开浏览器访问：http://localhost:8080

如果看到文案工作台界面，说明本地运行正常！

---

## 📦 步骤二：上传到 GitHub

### 2.1 准备工作

1. 在 GitHub 上创建一个新的空仓库
2. 仓库命名建议：`copywriting-workbench`（或您喜欢的名称）
3. 获取仓库地址：`https://github.com/your-username/your-repo-name.git`

### 2.2 初始化 Git 仓库

```bash
# 进入项目目录
cd /path/to/文案审核

# 初始化 Git（如果还没有 .git 文件夹）
git init

# 配置用户信息（首次使用）
git config user.name "Your Name"
git config user.email "your.email@example.com"
```

### 2.3 添加并提交代码

```bash
# 添加所有文件
git add .

# 查看已添加的文件（可选）
git status

# 提交代码
git commit -m "Initial commit - 文案工作台 v1.0"
```

### 2.4 推送到 GitHub

```bash
# 关联远程仓库（替换为您的仓库地址）
git remote add origin https://github.com/your-username/copywriting-workbench.git

# 推送到 GitHub（首次推送）
git push -u origin main
```

---

## ⚠️ 重要提醒

### 不要上传的文件

以下文件已在 `.gitignore` 中排除，不会被上传：

| 文件/文件夹 | 说明 |
|-------------|------|
| `archive/` | 测试文件、缓存、旧数据库 |
| `__pycache__/` | Python 编译缓存 |
| `.env` | 包含敏感的 API Key（⚠️ 切勿上传！） |
| `*.db` | SQLite 数据库文件 |
| `uploads/` | 用户上传的文件 |
| `results/` | 审核结果文件 |

### 配置 API Key（可选）

如需使用云端模型（如智谱 AI），请在目标电脑上创建 `.env` 文件：

```bash
# 复制模板文件
cp .env.example .env

# 编辑 .env 文件，填入您的 API Key
# 使用记事本或代码编辑器打开 .env
```

`.env` 文件格式示例：

```ini
# Flask 配置
FLASK_SECRET_KEY=your-secret-key-here-32-characters-minimum
FLASK_DEBUG=0
PORT=8080

# 模型 API Key（按需配置）
ZHIPU_API_KEY=your-zhipu-api-key
OPENROUTER_API_KEY=your-openrouter-api-key

# 离线模式（仅使用本地模型）
ONLY_LOCAL_MODE=false
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_DEFAULT_MODEL=qwen2.5:72b
```

---

## 🐳 Docker 部署（可选）

如果目标电脑安装了 Docker，可以使用 Docker 一键部署：

```bash
# 进入项目目录
cd /path/to/文案审核

# 启动服务（包含 Ollama 本地模型）
docker-compose up -d
```

访问 http://localhost:8080 即可使用。

---

## 📁 项目结构说明

```
文案审核/
├── app.py              # Flask Web 应用主入口
├── config.py           # 模型配置与供应商预设
├── db.py               # SQLite 数据库操作
├── prompts.py          # 提示词系统
├── text_review.py      # 核心业务逻辑
├── version.py          # 版本信息
├── requirements.txt    # Python 依赖列表
├── Dockerfile          # Docker 镜像配置
├── docker-compose.yml  # Docker Compose 编排
├── .env.example        # 环境变量模板（安全）
├── .gitignore          # Git 忽略规则
├── LICENSE             # MIT 许可证
├── README.md           # 项目说明文档
├── DEPLOYMENT.md       # 本部署指南
├── docs/               # 文档目录
├── templates/          # 前端模板
└── data/               # 数据目录（运行时创建）
```

---

## 🛠️ 常见问题

### Q1: 上传失败 - 提示权限不足

**解决方案：**
```bash
# 检查远程仓库地址是否正确
git remote -v

# 如果地址错误，更新远程地址
git remote set-url origin https://github.com/your-username/your-repo.git

# 重新推送
git push -u origin main
```

### Q2: 依赖安装失败

**解决方案：**
```bash
# 更新 pip
pip install --upgrade pip

# 重试安装
pip install -r requirements.txt
```

### Q3: 服务启动后无法访问

**解决方案：**
- 检查端口是否被占用：`netstat -ano | findstr :8080`
- 尝试使用其他端口：`PORT=8081 python app.py`
- 检查防火墙是否允许访问 8080 端口

---

## 📞 技术支持

如果遇到问题，请参考：
- [README.md](README.md) - 项目详细说明
- [docs/API.md](docs/API.md) - API 文档
- 在 GitHub 仓库提交 Issue

---

**文档版本**: v1.0  
**生成时间**: 2026-05-22  
**适用版本**: 文案工作台 v1.0