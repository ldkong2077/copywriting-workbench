# ============================================================================
# 文案工作台 - Dockerfile
# 商用部署 Docker 镜像
# ============================================================================

# 基于 Python 3.11-slim 镜像
FROM python:3.11-slim

# 维护者信息
LABEL maintainer="Copywriting Workbench"
LABEL description="Multi-Model Copywriting Review System"

# 设置环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    FLASK_ENV=production \
    GUNICORN_WORKERS=4 \
    APP_HOME=/app

# 安装系统依赖（开源版不需要 libpq-dev/gcc，无 psycopg2 依赖）
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# 创建非 root 运行用户
RUN groupadd --system copywriting \
    && useradd --system --gid copywriting --home-dir /app --shell /usr/sbin/nologin copywriting

# 创建应用目录
WORKDIR /app

# 复制依赖文件
COPY requirements.txt requirements-lock.txt ./

# 安装 Python 依赖
RUN pip install --no-cache-dir -r requirements-lock.txt

# 复制应用代码
COPY --chown=copywriting:copywriting . .

# 创建必要的目录
RUN mkdir -p /app/uploads /app/results /app/logs /app/data

# 设置目录权限
RUN chown -R copywriting:copywriting /app/uploads /app/results /app/logs /app/data \
    && chmod -R u+rwX,go-rwx /app/uploads /app/results /app/logs /app/data

USER copywriting

# 暴露端口
EXPOSE 8080

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8080/api/health || exit 1

# 启动命令
# 使用 Gunicorn 作为生产级 WSGI 服务器
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "4", "--threads", "2", "--timeout", "300", "--access-logfile", "-", "--error-logfile", "-", "app:app"]
