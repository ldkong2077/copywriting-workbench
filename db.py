#!/usr/bin/env python3
"""
文案工作台 - SQLite数据库模块
用户管理、用量统计、API Key管理
"""

import sqlite3
import hashlib
import secrets
import logging
from datetime import datetime, timedelta
from pathlib import Path
from contextlib import contextmanager

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "copywriting.db"


# ============================================================================
# 数据库初始化
# ============================================================================

def get_db():
    """获取数据库连接（每次请求创建新连接，SQLite线程安全）"""
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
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
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # 用量日志表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                request_id TEXT,
                operation TEXT NOT NULL,
                model_used TEXT,
                input_chars INTEGER,
                output_chars INTEGER,
                duration_ms INTEGER,
                status TEXT,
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

        # 索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_hash ON api_keys(key_hash)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usage_logs_user ON usage_logs(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_user ON audit_logs(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at)")

        logger.info("[数据库] 初始化完成")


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
            SELECT u.* FROM users u
            JOIN api_keys ak ON u.id = ak.user_id
            WHERE ak.key_hash = ? AND ak.is_active = 1 AND u.is_active = 1
        """, (key_hash,))
        row = cursor.fetchone()
        if row:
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
        user = dict(cursor.fetchone())

        if not user:
            return False, "用户不存在"

        # 检查配额重置周期
        reset_at = datetime.strptime(user["quota_reset_at"], "%Y-%m-%d")
        if datetime.now() > reset_at + timedelta(days=31):
            # 重置配额
            cursor.execute("""
                UPDATE users SET quota_used = 0, quota_reset_at = ?
                WHERE id = ?
            """, (datetime.now().strftime("%Y-%m-01"), user_id))
            return True, "配额已重置"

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
             model_used: str = None, input_chars: int = 0,
             output_chars: int = 0, duration_ms: int = 0,
             status: str = "success", error_message: str = None):
    """记录API使用日志"""
    with get_db_cursor() as cursor:
        cursor.execute("""
            INSERT INTO usage_logs
            (user_id, request_id, operation, model_used, input_chars, output_chars, duration_ms, status, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, request_id, operation, model_used, input_chars, output_chars, duration_ms, status, error_message))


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