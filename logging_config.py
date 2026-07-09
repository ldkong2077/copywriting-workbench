#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
文案工作台 - 结构化日志配置模块

特性：
- 支持 JSON / 文本两种日志格式（由环境变量 LOG_FORMAT 控制：json 或 text）
- 支持日志级别环境变量 LOG_LEVEL（默认 INFO）
- 文件日志使用 RotatingFileHandler（滚动 10MB，保留 5 份）
  日志文件路径由环境变量 LOG_FILE 控制（默认 /app/logs/app.log）
- 每条日志包含：timestamp、level、module、message、request_id
- 提供 setup_logging(app=None) 在应用启动时调用
- 仅使用 Python 标准库（logging、logging.handlers、json、os）
"""

import os
import json
import logging
import logging.handlers
from datetime import datetime, timezone


# ============================================================================
# Flask 请求上下文缓存（可选依赖，未安装 Flask 时降级为不附加 request_id）
# ============================================================================

_FLASK_G = None
_FLASK_PROBED = False


def _get_flask_g():
    """惰性探测并缓存 Flask 的 g 对象，避免在未安装 Flask 的环境报错。"""
    global _FLASK_G, _FLASK_PROBED
    if not _FLASK_PROBED:
        try:
            from flask import g  # noqa: WPS433（惰性导入，可选依赖）
            _FLASK_G = g
        except Exception:
            _FLASK_G = None
        _FLASK_PROBED = True
    return _FLASK_G


def _current_request_id():
    """获取当前请求 ID：优先取记录自带字段，其次取 Flask 请求上下文中的 g.request_id。"""
    flask_g = _get_flask_g()
    if flask_g is not None:
        try:
            rid = getattr(flask_g, "request_id", None)
            if rid:
                return rid
        except Exception:
            # 处于请求上下文之外时访问 g 的属性可能抛出 RuntimeError，忽略即可
            pass
    return None


# ============================================================================
# 日志过滤器：为每条记录附加 request_id
# ============================================================================


class RequestContextFilter(logging.Filter):
    """日志过滤器：注入 request_id 字段，便于结构化追踪。"""

    def filter(self, record):
        rid = getattr(record, "request_id", None) or _current_request_id() or "-"
        record.request_id = rid
        return True


# ============================================================================
# 日志格式器
# ============================================================================

# 这些字段属于 LogRecord 的内置属性，合并额外字段时需要排除
_RESERVED_RECORD_KEYS = {
    "args", "msg", "levelname", "levelno", "pathname", "filename", "module",
    "exc_info", "exc_text", "stack_info", "lineno", "funcName", "created",
    "msecs", "relativeCreated", "thread", "threadName", "processName",
    "process", "name", "request_id", "message", "taskName",
}


class JsonFormatter(logging.Formatter):
    """JSON 结构化日志格式器，输出包含 timestamp/level/module/message/request_id 等字段。"""

    def format(self, record):
        # 时间戳使用 ISO8601（UTC），便于日志聚合系统解析
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat()
        log_obj = {
            "timestamp": ts,
            "level": record.levelname,
            "module": record.module,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        # 异常信息单独输出为字段
        if record.exc_info:
            log_obj["exception"] = self.formatException(record.exc_info)
        # 合并调用方通过 extra= 传入的额外字段
        for key, value in record.__dict__.items():
            if key not in _RESERVED_RECORD_KEYS:
                log_obj[key] = value
        return json.dumps(log_obj, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    """可读性更强的文本日志格式器。"""

    DEFAULT_FORMAT = "%(asctime)s [%(levelname)s] [%(request_id)s] %(name)s: %(message)s"

    def __init__(self):
        super().__init__(fmt=self.DEFAULT_FORMAT, datefmt="%Y-%m-%d %H:%M:%S")


# ============================================================================
# 日志初始化入口
# ============================================================================


def setup_logging(app=None):
    """
    初始化全局日志配置，应在应用启动时调用。

    环境变量：
        LOG_FORMAT: "json" 或 "text"（默认 text）
        LOG_LEVEL:  日志级别（默认 INFO）
        LOG_FILE:   日志文件路径（默认 /app/logs/app.log）

    参数：
        app: 可选的 Flask 应用对象。传入时会自动注入每请求的 request_id 与访问日志。
    返回：
        配置好的根 logger。
    """
    log_format = os.environ.get("LOG_FORMAT", "text").strip().lower()
    log_level = os.environ.get("LOG_LEVEL", "INFO").strip().upper()
    log_file = os.environ.get("LOG_FILE", "/app/logs/app.log").strip()

    level = getattr(logging, log_level, logging.INFO)
    formatter = JsonFormatter() if log_format == "json" else TextFormatter()

    root = logging.getLogger()
    root.setLevel(level)

    # 清除已存在的 handler，避免重复输出（如 logging.basicConfig 已配置过）
    for handler in list(root.handlers):
        root.removeHandler(handler)

    # 1. 控制台输出（StreamHandler）
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.addFilter(RequestContextFilter())
    root.addHandler(console_handler)

    # 2. 文件输出（RotatingFileHandler：单文件 10MB，保留 5 份备份）
    try:
        log_dir = os.path.dirname(log_file)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=10 * 1024 * 1024,  # 10 MB
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(RequestContextFilter())
        root.addHandler(file_handler)
    except OSError:
        # 文件日志不可用（如只读文件系统）时，回退为仅控制台输出
        root.warning("无法创建文件日志处理器（路径: %s），仅启用控制台日志。", log_file)

    root.info(
        "日志系统已初始化：format=%s, level=%s, file=%s",
        log_format, log_level, log_file,
    )

    # 可选：集成 Flask 请求级别的 request_id 与访问日志
    if app is not None:
        _attach_flask_hooks(app)

    return root


def _attach_flask_hooks(app):
    """为 Flask 应用注入 request_id 生成与访问日志记录逻辑。"""
    try:
        from flask import g, request  # noqa: WPS433
    except Exception:
        # 未安装 Flask，跳过集成
        return

    access_logger = logging.getLogger("app.access")

    @app.before_request
    def _ensure_request_id():
        # 兼容应用已自行设置 request_id 的情况
        if not getattr(g, "request_id", None):
            import uuid
            g.request_id = str(uuid.uuid4())[:8]

    @app.after_request
    def _log_access(response):
        try:
            rid = getattr(g, "request_id", "-")
            access_logger.info(
                "%s %s -> %s",
                request.method, request.path, response.status_code,
                extra={"request_id": rid, "status": response.status_code},
            )
        except Exception:
            # 日志记录失败不应影响响应
            pass
        return response


def get_logger(name=None):
    """获取已配置好的 logger 实例。"""
    return logging.getLogger(name)


# 当作为脚本直接运行时，输出一条示例日志便于调试
if __name__ == "__main__":
    setup_logging()
    logger = get_logger("logging_config")
    logger.info("日志配置自检通过")
    logger.warning("这是一条警告示例")
    try:
        raise ValueError("模拟异常")
    except ValueError:
        logger.exception("捕获到异常示例")
