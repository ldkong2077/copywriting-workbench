"""
文案工作台 - 速率限制中间件
条件限流：商业版且 flask-limiter 安装时生效
"""

import logging
import os
from license_manager import check_feature

logger = logging.getLogger(__name__)

# limiter 实例由 init_limiter(app) 初始化
limiter = None


def init_limiter(app):
    """初始化速率限制器（必须在 app 创建后调用）"""
    global limiter
    try:
        from flask_limiter import Limiter
        from flask_limiter.util import get_remote_address

        storage_uri = os.environ.get("RATE_LIMIT_STORAGE_URI", "memory://")
        default_limits_str = os.environ.get("RATE_LIMIT_DEFAULT", "200 per day, 50 per hour")
        default_limits = [s.strip() for s in default_limits_str.split(",")]

        limiter = Limiter(
            app=app,
            key_func=get_remote_address,
            default_limits=default_limits,
            storage_uri=storage_uri,
        )

        # 多实例部署警告
        if storage_uri == "memory://" and int(os.environ.get("GUNICORN_WORKERS", "1")) > 1:
            logger.warning(
                "[限流] 检测到多 worker 部署但使用内存存储，限流状态不共享。"
                "请设置 RATE_LIMIT_STORAGE_URI=redis://... 以保证多实例限流生效。"
            )

        logger.info("[限流] Flask-Limiter 已启用（storage=%s）", storage_uri)
    except ImportError:
        logger.warning("[限流] flask-limiter 未安装，速率限制不可用。运行: pip install flask-limiter")
        limiter = None


def rate_limit(limit_string):
    """条件限流装饰器：商业版且 limiter 可用时生效，否则为空操作"""
    def decorator(f):
        if limiter and check_feature("rate_limiting"):
            return limiter.limit(limit_string)(f)
        return f
    return decorator
