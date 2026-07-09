#!/usr/bin/env python3
"""
文案工作台 - SQLite数据库模块
用户管理、用量统计、API Key管理
"""

import sqlite3
import hashlib
import secrets
import logging
import os
from urllib.parse import unquote, urlparse
from datetime import datetime, timedelta
from pathlib import Path
from contextlib import contextmanager

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent


def _resolve_sqlite_path():
    """从 DATABASE_URL 解析 SQLite 路径；未配置时使用项目内默认数据库。"""
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if database_url.startswith("sqlite:///"):
        parsed = urlparse(database_url)
        if parsed.netloc:
            return Path(f"/{parsed.netloc}{unquote(parsed.path)}")
        parsed_path = unquote(parsed.path)
        if parsed_path.startswith("//"):
            parsed_path = "/" + parsed_path.lstrip("/")
        return Path(parsed_path)
    if database_url.startswith("sqlite://"):
        parsed = urlparse(database_url)
        if parsed.path:
            return Path(unquote(parsed.path))
    return BASE_DIR / "copywriting.db"


DB_PATH = _resolve_sqlite_path()


# ============================================================================
# 数据库初始化
# ============================================================================

def get_db():
    """获取数据库连接（每次请求创建新连接，SQLite线程安全）"""
    db_path = Path(DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES, timeout=10)
    conn.row_factory = sqlite3.Row
    # N1: 启用 WAL 模式提升并发写入能力，避免多 worker 下 database is locked
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


@contextmanager
def get_db_cursor():
    """上下文管理器：自动管理数据库连接和游标"""
    conn = get_db()
    try:
        cursor = conn.cursor()
        yield cursor
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"数据库错误: {e}")
        raise
    finally:
        conn.close()


def init_db():
    """初始化数据库表结构"""
    with get_db_cursor() as cursor:
        # 用户表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                tier TEXT DEFAULT 'free',
                quota_monthly INTEGER DEFAULT 100,
                quota_used INTEGER DEFAULT 0,
                quota_reset_at TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_login TEXT
            )
        """)

        # API Keys表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                key_hash TEXT UNIQUE NOT NULL,
                key_prefix TEXT NOT NULL,
                provider TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_used_at TEXT,
                expires_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # 用量日志表（v1.1 增加 api_key_prefix, model_count, quota_cost）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                api_key_prefix TEXT,
                request_id TEXT,
                operation TEXT NOT NULL,
                model_used TEXT,
                model_count INTEGER DEFAULT 1,
                input_chars INTEGER DEFAULT 0,
                output_chars INTEGER DEFAULT 0,
                quota_cost INTEGER DEFAULT 0,
                duration_ms INTEGER DEFAULT 0,
                status TEXT NOT NULL,
                error_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # 审计日志表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                request_id TEXT,
                action TEXT NOT NULL,
                resource TEXT,
                ip_address TEXT,
                user_agent TEXT,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # 索引（v1.1 规范）
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_hash ON api_keys(key_hash)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usage_user_created ON usage_logs(user_id, created_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usage_operation ON usage_logs(operation)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_user_created ON audit_logs(user_id, created_at)")

        logger.info("[数据库] 初始化完成")

    _ensure_schema_compatibility()


def _get_table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row[1] for row in cursor.fetchall()}


def _ensure_schema_compatibility():
    """为旧版 SQLite 数据库补齐 v1.1 生产字段，保证平滑升级。"""
    with get_db_cursor() as cursor:
        usage_columns = _get_table_columns(cursor, "usage_logs")
        usage_additions = {
            "api_key_prefix": "TEXT",
            "model_count": "INTEGER DEFAULT 1",
            "quota_cost": "INTEGER DEFAULT 0",
        }
        for column, ddl in usage_additions.items():
            if column not in usage_columns:
                cursor.execute(f"ALTER TABLE usage_logs ADD COLUMN {column} {ddl}")

        user_columns = _get_table_columns(cursor, "users")
        user_additions = {
            "tier": "TEXT DEFAULT 'free'",
            "quota_monthly": "INTEGER DEFAULT 100",
            "quota_used": "INTEGER DEFAULT 0",
            "quota_reset_at": "TEXT",
            "is_active": "INTEGER DEFAULT 1",
            "last_login": "TEXT",
        }
        for column, ddl in user_additions.items():
            if column not in user_columns:
                cursor.execute(f"ALTER TABLE users ADD COLUMN {column} {ddl}")

        api_key_columns = _get_table_columns(cursor, "api_keys")
        api_key_additions = {
            "provider": "TEXT",
            "is_active": "INTEGER DEFAULT 1",
            "last_used_at": "TEXT",
            "expires_at": "TEXT",
        }
        for column, ddl in api_key_additions.items():
            if column not in api_key_columns:
                cursor.execute(f"ALTER TABLE api_keys ADD COLUMN {column} {ddl}")

        logger.info("[数据库] 兼容性迁移完成")


# ============================================================================
# 用户管理
# ============================================================================

def hash_password(password: str) -> str:
    """密码哈希 - 使用 bcrypt（商用级别安全）"""
    import bcrypt
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


def verify_password(password: str, stored_hash: str) -> bool:
    """验证密码"""
    import bcrypt
    try:
        return bcrypt.checkpw(password.encode('utf-8'), stored_hash.encode('utf-8'))
    except (ValueError, TypeError):
        return False


def create_user(username: str, password: str, tier: str = "free") -> int:
    """创建新用户"""
    password_hash = hash_password(password)
    with get_db_cursor() as cursor:
        cursor.execute("""
            INSERT INTO users (username, password_hash, tier, quota_reset_at)
            VALUES (?, ?, ?, ?)
        """, (username, password_hash, tier, datetime.now().strftime("%Y-%m-01")))
        return cursor.lastrowid


def authenticate_user(username: str, password: str) -> dict | None:
    """用户登录验证"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ? AND is_active = 1", (username,))
        user = cursor.fetchone()

        if user and verify_password(password, user["password_hash"]):
            # 更新最后登录时间
            cursor.execute("UPDATE users SET last_login = ? WHERE id = ?",
                          (datetime.now().isoformat(), user["id"]))
            return dict(user)
        return None


def get_user_by_id(user_id: int) -> dict | None:
    """根据ID获取用户"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_user_by_api_key(key: str) -> dict | None:
    """根据API Key获取用户"""
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.*, ak.expires_at FROM users u
            JOIN api_keys ak ON u.id = ak.user_id
            WHERE ak.key_hash = ? AND ak.is_active = 1 AND u.is_active = 1
        """, (key_hash,))
        row = cursor.fetchone()
        if row:
            # S4: 检查 API Key 是否已过期
            expires_at = row.get("expires_at") if isinstance(row, dict) else row["expires_at"]
            if expires_at:
                try:
                    from datetime import datetime as _dt
                    if _dt.now().isoformat() > expires_at:
                        logger.warning(f"[认证] API Key 已过期 (expires_at={expires_at})")
                        return None
                except Exception as e:
                    logger.warning(f"[认证] API Key 过期检查异常: {e}")
            # 更新最后使用时间
            cursor.execute("UPDATE api_keys SET last_used_at = ? WHERE key_hash = ?",
                          (datetime.now().isoformat(), key_hash))
        return dict(row) if row else None


def check_and_update_quota(user_id: int) -> tuple[bool, str]:
    """
    检查用户配额并更新
    Returns: (can_proceed, message)
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            return False, "用户不存在"
        user = dict(row)

        # 检查配额重置周期
        quota_reset_at = user.get("quota_reset_at") or datetime.now().strftime("%Y-%m-01")
        try:
            reset_at = datetime.strptime(quota_reset_at, "%Y-%m-%d")
            if datetime.now() > reset_at + timedelta(days=31):
                cursor.execute("""
                    UPDATE users SET quota_used = 0, quota_reset_at = ?
                    WHERE id = ?
                """, (datetime.now().strftime("%Y-%m-01"), user_id))
                return True, "配额已重置"
        except ValueError:
            cursor.execute("""
                UPDATE users SET quota_reset_at = ?
                WHERE id = ?
            """, (datetime.now().strftime("%Y-%m-01"), user_id))

        # 检查配额限制
        if user["quota_used"] >= user["quota_monthly"]:
            return False, f"本月配额已用完（{user['quota_used']}/{user['quota_monthly']}）"

        return True, f"配额充足（{user['quota_used']}/{user['quota_monthly']}）"


def increment_quota(user_id: int, chars: int):
    """增加配额使用量"""
    with get_db_cursor() as cursor:
        cursor.execute("""
            UPDATE users SET quota_used = quota_used + ?
            WHERE id = ?
        """, (chars, user_id))


# ============================================================================
# API Key管理
# ============================================================================

def create_api_key(user_id: int, provider: str = None) -> str:
    """
    为用户创建新的API Key
    Returns: 原始API Key（仅此时可见）
    """
    raw_key = f"cw_{secrets.token_hex(24)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key_prefix = raw_key[:12]

    with get_db_cursor() as cursor:
        cursor.execute("""
            INSERT INTO api_keys (user_id, key_hash, key_prefix, provider)
            VALUES (?, ?, ?, ?)
        """, (user_id, key_hash, key_prefix, provider))

    return raw_key


def get_user_api_keys(user_id: int) -> list[dict]:
    """获取用户的所有API Key（不包含实际Key）"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, key_prefix, provider, is_active, created_at, last_used_at
            FROM api_keys WHERE user_id = ?
            ORDER BY created_at DESC
        """, (user_id,))
        return [dict(row) for row in cursor.fetchall()]


def revoke_api_key(key_prefix: str, user_id: int) -> bool:
    """吊销API Key"""
    with get_db_cursor() as cursor:
        cursor.execute("""
            UPDATE api_keys SET is_active = 0
            WHERE key_prefix = ? AND user_id = ?
        """, (key_prefix, user_id))
        return cursor.rowcount > 0


# ============================================================================
# 用量日志
# ============================================================================

def log_usage(user_id: int, request_id: str, operation: str,
             model_used: str = None, model_count: int = 1,
             input_chars: int = 0, output_chars: int = 0,
             quota_cost: int = 0, duration_ms: int = 0,
             status: str = "success", error_message: str = None,
             api_key_prefix: str = None):
    """记录API使用日志（v1.1 增加 model_count, quota_cost, api_key_prefix）"""
    with get_db_cursor() as cursor:
        cursor.execute("""
            INSERT INTO usage_logs
            (user_id, request_id, operation, model_used, model_count,
             input_chars, output_chars, quota_cost, duration_ms,
             status, error_message, api_key_prefix)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, request_id, operation, model_used, model_count,
              input_chars, output_chars, quota_cost, duration_ms,
              status, error_message, api_key_prefix))


def get_user_usage_summary(user_id: int, days: int = 30) -> dict:
    """获取用户用量汇总"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                operation,
                COUNT(*) as count,
                SUM(input_chars) as total_input,
                SUM(output_chars) as total_output,
                AVG(duration_ms) as avg_duration
            FROM usage_logs
            WHERE user_id = ? AND created_at >= datetime('now', '-' || ? || ' days')
            GROUP BY operation
        """, (user_id, days))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


# ============================================================================
# 审计日志
# ============================================================================

def log_audit(user_id: int, request_id: str, action: str,
              resource: str = None, ip_address: str = None,
              user_agent: str = None, details: str = None):
    """记录审计日志"""
    with get_db_cursor() as cursor:
        cursor.execute("""
            INSERT INTO audit_logs
            (user_id, request_id, action, resource, ip_address, user_agent, details)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, request_id, action, resource, ip_address, user_agent, details))


# ============================================================================
# 初始化
# ============================================================================

if not DB_PATH.exists():
    init_db()
