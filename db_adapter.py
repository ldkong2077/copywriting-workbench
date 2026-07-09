"""
文案工作台 - 数据库适配器
支持 SQLite 和 PostgreSQL 双后端，与 db.py 接口兼容。
"""

import os
import logging

logger = logging.getLogger(__name__)


def get_db_adapter(dsn=None):
    """
    根据 DSN 自动选择数据库后端适配器。
    SQLite DSN: copywriting.db (文件路径) 或 None（使用默认路径）
    PostgreSQL DSN: postgresql://user:pass@host:5432/dbname
    Returns:
        DatabaseAdapter 实例
    """
    dsn = dsn or os.environ.get("DATABASE_URL", "")
    if dsn.startswith("postgresql://") or dsn.startswith("postgres://"):
        return PostgresAdapter(dsn)
    return SQLiteAdapter()


class BaseAdapter:
    """数据库适配器基类"""

    def init_db(self):
        raise NotImplementedError

    def get_db(self):
        raise NotImplementedError

    def create_user(self, username, password_hash, tier="free"):
        raise NotImplementedError

    def authenticate_user(self, username, password):
        raise NotImplementedError

    def get_user_by_id(self, user_id):
        raise NotImplementedError

    def get_user_by_api_key(self, key):
        raise NotImplementedError

    def check_and_update_quota(self, user_id):
        raise NotImplementedError

    def increment_quota(self, user_id, chars):
        raise NotImplementedError

    def create_api_key(self, user_id, provider=None):
        raise NotImplementedError

    def get_user_api_keys(self, user_id):
        raise NotImplementedError

    def revoke_api_key(self, key_prefix, user_id):
        raise NotImplementedError

    def log_usage(self, user_id, request_id, operation, **kwargs):
        raise NotImplementedError

    def get_user_usage_summary(self, user_id, days=30):
        raise NotImplementedError

    def log_audit(self, user_id, request_id, action, **kwargs):
        raise NotImplementedError


class SQLiteAdapter(BaseAdapter):
    """SQLite 后端适配器（直接委托 db.py）"""

    def __init__(self, db_path=None):
        self.db_path = db_path

    def _patch_db_path(self):
        if self.db_path:
            import db
            from pathlib import Path
            db.DB_PATH = Path(self.db_path)

    def init_db(self):
        self._patch_db_path()
        import db
        db.init_db()

    def get_db(self):
        import db
        return db.get_db()

    def create_user(self, username, password_hash, tier="free"):
        self._patch_db_path()
        import db
        return db.create_user(username, password_hash, tier)

    def authenticate_user(self, username, password):
        self._patch_db_path()
        import db
        return db.authenticate_user(username, password)

    def get_user_by_id(self, user_id):
        import db
        return db.get_user_by_id(user_id)

    def get_user_by_api_key(self, key):
        import db
        return db.get_user_by_api_key(key)

    def check_and_update_quota(self, user_id):
        import db
        return db.check_and_update_quota(user_id)

    def increment_quota(self, user_id, chars):
        import db
        return db.increment_quota(user_id, chars)

    def create_api_key(self, user_id, provider=None):
        import db
        return db.create_api_key(user_id, provider)

    def get_user_api_keys(self, user_id):
        import db
        return db.get_user_api_keys(user_id)

    def revoke_api_key(self, key_prefix, user_id):
        import db
        return db.revoke_api_key(key_prefix, user_id)

    def log_usage(self, user_id, request_id, operation, **kwargs):
        import db
        db.log_usage(user_id, request_id, operation, **kwargs)

    def get_user_usage_summary(self, user_id, days=30):
        import db
        return db.get_user_usage_summary(user_id, days)

    def log_audit(self, user_id, request_id, action, **kwargs):
        import db
        db.log_audit(user_id, request_id, action, **kwargs)


class PostgresAdapter(BaseAdapter):
    """PostgreSQL 后端适配器"""

    def __init__(self, dsn):
        self.dsn = dsn
        self._pool = None

    def _get_pool(self):
        if self._pool is None:
            import psycopg2
            from psycopg2.pool import ThreadedConnectionPool
            self._pool = ThreadedConnectionPool(minconn=1, maxconn=10, dsn=self.dsn)
        return self._pool

    def _execute(self, query, params=None, fetch=False, fetch_one=False):
        pool = self._get_pool()
        conn = pool.getconn()
        try:
            with conn.cursor() as cur:
                cur.execute(query, params or ())
                if fetch:
                    rows = cur.fetchall()
                    if rows:
                        cols = [desc[0] for desc in cur.description]
                        result = [dict(zip(cols, row)) for row in rows]
                        return result[0] if fetch_one else result
                    return None if fetch_one else []
                conn.commit()
                return cur.rowcount
        finally:
            pool.putconn(conn)

    def init_db(self):
        queries = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(255) UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                tier VARCHAR(50) DEFAULT 'free',
                quota_monthly INTEGER DEFAULT 100,
                quota_used INTEGER DEFAULT 0,
                quota_reset_at TIMESTAMP,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_login TIMESTAMP
            )""",
            """
            CREATE TABLE IF NOT EXISTS api_keys (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                key_hash VARCHAR(64) UNIQUE NOT NULL,
                key_prefix VARCHAR(12) NOT NULL,
                provider VARCHAR(50),
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_used_at TIMESTAMP
            )""",
            """
            CREATE TABLE IF NOT EXISTS usage_logs (
                id SERIAL PRIMARY KEY,
                user_id INTEGER REFERENCES users(id),
                api_key_prefix VARCHAR(12),
                request_id TEXT,
                operation VARCHAR(50) NOT NULL,
                model_used VARCHAR(100),
                model_count INTEGER DEFAULT 1,
                input_chars INTEGER DEFAULT 0,
                output_chars INTEGER DEFAULT 0,
                quota_cost INTEGER DEFAULT 0,
                duration_ms INTEGER DEFAULT 0,
                status VARCHAR(20) NOT NULL,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""",
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id SERIAL PRIMARY KEY,
                user_id INTEGER REFERENCES users(id),
                request_id TEXT,
                action VARCHAR(50) NOT NULL,
                resource TEXT,
                ip_address VARCHAR(45),
                user_agent TEXT,
                details JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""",
            "CREATE INDEX IF NOT EXISTS idx_api_keys_hash ON api_keys(key_hash)",
            "CREATE INDEX IF NOT EXISTS idx_usage_logs_user ON usage_logs(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_audit_logs_user ON audit_logs(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at)",
        ]
        for q in queries:
            self._execute(q)
        logger.info("[PostgreSQL] 数据库初始化完成")

    def create_user(self, username, password_hash, tier="free"):
        import bcrypt
        from datetime import datetime
        salt = bcrypt.gensalt(rounds=12)
        pw_hash = bcrypt.hashpw(password_hash.encode("utf-8"), salt).decode("utf-8")
        row = self._execute(
            """INSERT INTO users (username, password_hash, tier, quota_reset_at)
               VALUES (%s, %s, %s, %s) RETURNING id""",
            (username, pw_hash, tier, datetime.now().strftime("%Y-%m-01")),
            fetch_one=True,
        )
        return row["id"] if row else None

    def authenticate_user(self, username, password):
        import bcrypt
        row = self._execute(
            "SELECT * FROM users WHERE username = %s AND is_active = 1",
            (username,),
            fetch_one=True,
        )
        if row and bcrypt.checkpw(password.encode("utf-8"), row["password_hash"].encode("utf-8")):
            self._execute(
                "UPDATE users SET last_login = %s WHERE id = %s",
                (__import__("datetime").datetime.now().isoformat(), row["id"]),
            )
            return row
        return None

    def get_user_by_id(self, user_id):
        return self._execute(
            "SELECT * FROM users WHERE id = %s", (user_id,), fetch_one=True
        )

    def get_user_by_api_key(self, key):
        import hashlib
        key_hash = hashlib.sha256(key.encode()).hexdigest()
        row = self._execute(
            """SELECT u.* FROM users u
               JOIN api_keys ak ON u.id = ak.user_id
               WHERE ak.key_hash = %s AND ak.is_active = 1 AND u.is_active = 1""",
            (key_hash,),
            fetch_one=True,
        )
        if row:
            self._execute(
                "UPDATE api_keys SET last_used_at = %s WHERE key_hash = %s",
                (__import__("datetime").datetime.now().isoformat(), key_hash),
            )
        return row

    def check_and_update_quota(self, user_id):
        from datetime import datetime, timedelta
        user = self._execute(
            "SELECT * FROM users WHERE id = %s", (user_id,), fetch_one=True
        )
        if not user:
            return False, "用户不存在"
        reset_at = datetime.strptime(user["quota_reset_at"].strftime("%Y-%m-%d") if hasattr(user["quota_reset_at"], "strftime") else user["quota_reset_at"], "%Y-%m-%d")
        if datetime.now() > reset_at + timedelta(days=31):
            self._execute(
                "UPDATE users SET quota_used = 0, quota_reset_at = %s WHERE id = %s",
                (datetime.now().strftime("%Y-%m-01"), user_id),
            )
            return True, "配额已重置"
        if user["quota_used"] >= user["quota_monthly"]:
            return False, f"本月配额已用完（{user['quota_used']}/{user['quota_monthly']}）"
        return True, f"配额充足（{user['quota_used']}/{user['quota_monthly']}）"

    def increment_quota(self, user_id, chars):
        self._execute(
            "UPDATE users SET quota_used = quota_used + %s WHERE id = %s",
            (chars, user_id),
        )

    def create_api_key(self, user_id, provider=None):
        import secrets
        import hashlib
        raw_key = f"cw_{secrets.token_hex(24)}"
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        key_prefix = raw_key[:12]
        self._execute(
            "INSERT INTO api_keys (user_id, key_hash, key_prefix, provider) VALUES (%s, %s, %s, %s)",
            (user_id, key_hash, key_prefix, provider),
        )
        return raw_key

    def get_user_api_keys(self, user_id):
        return self._execute(
            """SELECT id, key_prefix, provider, is_active, created_at, last_used_at
               FROM api_keys WHERE user_id = %s ORDER BY created_at DESC""",
            (user_id,),
            fetch=True,
        )

    def revoke_api_key(self, key_prefix, user_id):
        count = self._execute(
            "UPDATE api_keys SET is_active = 0 WHERE key_prefix = %s AND user_id = %s",
            (key_prefix, user_id),
        )
        return count > 0

    def log_usage(self, user_id, request_id, operation, **kwargs):
        self._execute(
            """INSERT INTO usage_logs
               (user_id, api_key_prefix, request_id, operation, model_used, model_count,
                input_chars, output_chars, quota_cost, duration_ms, status, error_message)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (user_id, kwargs.get("api_key_prefix"), request_id, operation,
             kwargs.get("model_used"), kwargs.get("model_count", 1),
             kwargs.get("input_chars", 0), kwargs.get("output_chars", 0),
             kwargs.get("quota_cost", 0), kwargs.get("duration_ms", 0),
             kwargs.get("status", "success"), kwargs.get("error_message")),
        )

    def get_user_usage_summary(self, user_id, days=30):
        return self._execute(
            """SELECT operation, COUNT(*) as count,
                      COALESCE(SUM(input_chars), 0) as total_input,
                      COALESCE(SUM(output_chars), 0) as total_output,
                      AVG(duration_ms) as avg_duration
               FROM usage_logs
               WHERE user_id = %s AND created_at >= CURRENT_TIMESTAMP - make_interval(days => %s)
               GROUP BY operation""",
            (user_id, days),
            fetch=True,
        )

    def log_audit(self, user_id, request_id, action, **kwargs):
        import json
        details = kwargs.get("details")
        if details and isinstance(details, str):
            try:
                details = json.loads(details)
            except (json.JSONDecodeError, TypeError):
                pass
        self._execute(
            """INSERT INTO audit_logs
               (user_id, request_id, action, resource, ip_address, user_agent, details)
               VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)""",
            (user_id, request_id, action,
             kwargs.get("resource"), kwargs.get("ip_address"),
             kwargs.get("user_agent"),
             __import__("json").dumps(details, ensure_ascii=False) if details else None),
        )
