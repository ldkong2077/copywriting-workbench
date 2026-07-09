#!/usr/bin/env python3
"""
文案工作台 - SQLite 到 PostgreSQL 数据迁移脚本

用法:
    python migrate_to_postgresql.py \\
        --from-sqlite /path/to/copywriting.db \\
        --to-postgresql postgresql://user:pass@localhost:5432/copywriting

    python migrate_to_postgresql.py --dry-run \\
        --from-sqlite copywriting.db \\
        --to-postgresql postgresql://user:pass@localhost:5432/copywriting
"""

import argparse
import logging
import sqlite3
import sys
import time
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("migrate")

# 表定义（用于校验和迁移）
TABLES = {
    "users": {
        "schema": """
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
            )
        """,
        "columns": [
            "id", "username", "password_hash", "tier", "quota_monthly",
            "quota_used", "quota_reset_at", "is_active", "created_at", "last_login",
        ],
    },
    "api_keys": {
        "schema": """
            CREATE TABLE IF NOT EXISTS api_keys (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                key_hash VARCHAR(64) UNIQUE NOT NULL,
                key_prefix VARCHAR(12) NOT NULL,
                provider VARCHAR(50),
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_used_at TIMESTAMP
            )
        """,
        "columns": [
            "id", "user_id", "key_hash", "key_prefix", "provider",
            "is_active", "created_at", "last_used_at",
        ],
    },
    "usage_logs": {
        "schema": """
            CREATE TABLE IF NOT EXISTS usage_logs (
                id SERIAL PRIMARY KEY,
                user_id INTEGER REFERENCES users(id),
                request_id TEXT,
                operation VARCHAR(50) NOT NULL,
                model_used VARCHAR(100),
                input_chars INTEGER,
                output_chars INTEGER,
                duration_ms INTEGER,
                status VARCHAR(20),
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """,
        "columns": [
            "id", "user_id", "request_id", "operation", "model_used",
            "input_chars", "output_chars", "duration_ms", "status",
            "error_message", "created_at",
        ],
    },
    "audit_logs": {
        "schema": """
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
            )
        """,
        "columns": [
            "id", "user_id", "request_id", "action", "resource",
            "ip_address", "user_agent", "details", "created_at",
        ],
    },
}


def connect_sqlite(db_path):
    """连接 SQLite 数据库"""
    path = Path(db_path)
    if not path.exists():
        logger.error(f"SQLite 数据库文件不存在: {path}")
        sys.exit(1)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def connect_postgresql(dsn):
    """连接 PostgreSQL 数据库"""
    try:
        import psycopg2
        conn = psycopg2.connect(dsn)
        conn.autocommit = False
        return conn
    except ImportError:
        logger.error("需要安装 psycopg2: pip install psycopg2")
        sys.exit(1)
    except Exception as e:
        logger.error(f"PostgreSQL 连接失败: {e}")
        sys.exit(1)


def validate_source(sqlite_conn):
    """验证源数据库包含所有必要表"""
    cursor = sqlite_conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    existing = {row["name"] for row in cursor.fetchall()}
    required = set(TABLES.keys())
    missing = required - existing
    if missing:
        logger.error(f"源数据库缺少表: {', '.join(missing)}")
        sys.exit(1)
    logger.info(f"源数据库验证通过，包含 {len(existing)} 个表")


def create_pg_tables(pg_conn):
    """在 PostgreSQL 中创建表结构"""
    with pg_conn.cursor() as cur:
        for name, info in TABLES.items():
            logger.info(f"创建表: {name}")
            cur.execute(info["schema"])
    pg_conn.commit()
    logger.info("PostgreSQL 表结构创建完成")


def count_rows(sqlite_conn, table):
    cursor = sqlite_conn.cursor()
    cursor.execute(f"SELECT COUNT(*) as cnt FROM {table}")
    return cursor.fetchone()["cnt"]


def migrate_table(sqlite_conn, pg_conn, table, chunk_size=500):
    """迁移单个表的数据"""
    columns = TABLES[table]["columns"]
    placeholders = ", ".join(["%s"] * len(columns))
    col_names = ", ".join(columns)

    # 读取 SQLite 数据
    sqlite_cur = sqlite_conn.cursor()
    sqlite_cur.execute(f"SELECT * FROM {table}")

    # 清空目标表（安全迁移）
    with pg_conn.cursor() as cur:
        cur.execute(f"TRUNCATE TABLE {table} RESTART IDENTITY CASCADE")

    total = 0
    while True:
        rows = sqlite_cur.fetchmany(chunk_size)
        if not rows:
            break
        with pg_conn.cursor() as cur:
            for row in rows:
                values = [row[col] for col in columns]
                # JSONB 转换：details 字段是 JSON 字符串
                if table in ("usage_logs", "audit_logs") and "details" in columns:
                    idx = columns.index("details")
                    if values[idx] and isinstance(values[idx], str):
                        try:
                            import json
                            json.loads(values[idx])
                        except (json.JSONDecodeError, TypeError):
                            values[idx] = None
                try:
                    cur.execute(
                        f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})",
                        values,
                    )
                except Exception as e:
                    logger.warning(f"  行插入失败 ({table}): {e}")
                    logger.warning(f"  值: {values[:4]}...")
                    pg_conn.rollback()
                    # 单独重试
                    with pg_conn.cursor() as cur2:
                        cur2.execute(
                            f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})",
                            values,
                        )

        pg_conn.commit()
        total += len(rows)
        logger.info(f"  {table}: 已迁移 {total} 行")

    return total


def main():
    parser = argparse.ArgumentParser(
        description="文案工作台 - SQLite 到 PostgreSQL 数据迁移"
    )
    parser.add_argument(
        "--from-sqlite", required=True,
        help="SQLite 数据库文件路径",
    )
    parser.add_argument(
        "--to-postgresql", required=True,
        help="PostgreSQL 连接字符串 (postgresql://user:pass@host:5432/dbname)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="仅打印迁移计划，不实际执行",
    )
    parser.add_argument(
        "--chunk-size", type=int, default=500,
        help="每批插入行数（默认: 500）",
    )
    args = parser.parse_args()

    start_time = time.time()

    # 验证源数据库
    sqlite_conn = connect_sqlite(args.from_sqlite)
    validate_source(sqlite_conn)

    if args.dry_run:
        logger.info("=" * 50)
        logger.info("DRY RUN 模式 - 仅打印迁移计划")
        logger.info(f"源数据库: {args.from_sqlite}")
        logger.info(f"目标数据库: {args.to_postgresql}")
        logger.info("")
        for table in TABLES:
            count = count_rows(sqlite_conn, table)
            logger.info(f"  {table}: {count} 行")
        logger.info("")
        logger.info("将创建 PostgreSQL 表结构并迁移数据")
        logger.info("=" * 50)
        sqlite_conn.close()
        return

    # 连接 PostgreSQL
    pg_conn = connect_postgresql(args.to_postgresql)

    try:
        # 创建表结构
        logger.info("=" * 50)
        logger.info("步骤 1/3: 创建 PostgreSQL 表结构")
        create_pg_tables(pg_conn)

        # 迁移数据
        logger.info("步骤 2/3: 迁移数据")
        total_rows = 0
        for table in TABLES:
            count = count_rows(sqlite_conn, table)
            logger.info(f"  开始迁移 {table}（{count} 行）...")
            migrated = migrate_table(
                sqlite_conn, pg_conn, table, chunk_size=args.chunk_size
            )
            total_rows += migrated
            logger.info(f"  ✓ {table}: {migrated}/{count} 行迁移完成")

        # 创建索引
        logger.info("步骤 3/3: 创建索引")
        index_queries = [
            "CREATE INDEX IF NOT EXISTS idx_api_keys_hash ON api_keys(key_hash)",
            "CREATE INDEX IF NOT EXISTS idx_usage_logs_user ON usage_logs(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_audit_logs_user ON audit_logs(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at)",
        ]
        with pg_conn.cursor() as cur:
            for q in index_queries:
                cur.execute(q)
        pg_conn.commit()

        elapsed = time.time() - start_time
        logger.info("=" * 50)
        logger.info(f"迁移完成！共迁移 {total_rows} 行")
        logger.info(f"耗时: {elapsed:.1f} 秒")

    except Exception as e:
        pg_conn.rollback()
        logger.error(f"迁移失败: {e}")
        sys.exit(1)
    finally:
        sqlite_conn.close()
        pg_conn.close()


if __name__ == "__main__":
    main()
