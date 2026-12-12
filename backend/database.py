from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool
import os

# 数据库文件路径
DB_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("XIANYU_DATABASE_PATH") or os.path.join(DB_DIR, "xianyu.db")
os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 15},
    # 本项目是本地 SQLite + FastAPI 异步/轮询混合场景，禁用连接池可避免连接被长时间占用后触发 QueuePool 超时。
    poolclass=NullPool,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def _get_table_columns(conn, table_name: str) -> set[str]:
    rows = conn.exec_driver_sql(f'PRAGMA table_info("{table_name}")').fetchall()
    return {row[1] for row in rows}


def _add_column_if_missing(conn, table_name: str, column_name: str, column_sql: str) -> None:
    columns = _get_table_columns(conn, table_name)
    if column_name not in columns:
        conn.exec_driver_sql(f'ALTER TABLE "{table_name}" ADD COLUMN {column_sql}')


def apply_sqlite_migrations() -> None:
    with engine.begin() as conn:
        table_names = {
            row[0]
            for row in conn.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

        items_columns = _get_table_columns(conn, "items") if "items" in table_names else set()
        if items_columns:
            _add_column_if_missing(conn, "items", "seller_name", "seller_name VARCHAR")
            _add_column_if_missing(conn, "items", "updated_at", "updated_at DATETIME")
            _add_column_if_missing(conn, "items", "first_seen_at", "first_seen_at DATETIME")
            _add_column_if_missing(conn, "items", "last_seen_at", "last_seen_at DATETIME")
            _add_column_if_missing(conn, "items", "seen_count", "seen_count INTEGER DEFAULT 1")
            _add_column_if_missing(conn, "items", "ai_action", "ai_action VARCHAR DEFAULT 'notify'")
            _add_column_if_missing(conn, "items", "ai_risk_level", "ai_risk_level VARCHAR DEFAULT 'medium'")
            _add_column_if_missing(conn, "items", "bargain_message", "bargain_message TEXT")
            _add_column_if_missing(conn, "items", "videoUrl", "videoUrl VARCHAR")
            _add_column_if_missing(conn, "items", "videoCoverUrl", "videoCoverUrl VARCHAR")
            _add_column_if_missing(conn, "items", "mediaType", "mediaType VARCHAR DEFAULT 'image'")
            _add_column_if_missing(conn, "items", "last_action", "last_action VARCHAR")
            _add_column_if_missing(conn, "items", "last_action_status", "last_action_status VARCHAR")
            _add_column_if_missing(conn, "items", "last_action_at", "last_action_at DATETIME")
            _add_column_if_missing(conn, "items", "chat_url", "chat_url VARCHAR")
            _add_column_if_missing(conn, "items", "order_url", "order_url VARCHAR")
            conn.exec_driver_sql(
                """
                UPDATE items
                SET
                    updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP),
                    first_seen_at = COALESCE(first_seen_at, created_at, CURRENT_TIMESTAMP),
                    last_seen_at = COALESCE(last_seen_at, created_at, CURRENT_TIMESTAMP),
                    seen_count = COALESCE(seen_count, 1),
                    ai_action = COALESCE(ai_action, 'notify'),
                    ai_risk_level = COALESCE(ai_risk_level, 'medium'),
                    mediaType = COALESCE(mediaType, CASE
                        WHEN COALESCE(videoUrl, '') != '' THEN 'video'
                        WHEN COALESCE(imageUrl, '') != '' THEN 'image'
                        ELSE 'unknown'
                    END)
                """
            )

        monitoring_rule_columns = _get_table_columns(conn, "monitoring_rules") if "monitoring_rules" in table_names else set()
        if monitoring_rule_columns:
            _add_column_if_missing(
                conn,
                "monitoring_rules",
                "publish_time_filter",
                "publish_time_filter VARCHAR DEFAULT '3d'",
            )
            _add_column_if_missing(
                conn,
                "monitoring_rules",
                "lock_strategy",
                "lock_strategy VARCHAR DEFAULT 'off'",
            )
            conn.exec_driver_sql(
                """
                UPDATE monitoring_rules
                SET publish_time_filter = CASE
                    WHEN publish_time_filter IS NULL OR publish_time_filter = '' OR publish_time_filter = 'latest' THEN '3d'
                    ELSE publish_time_filter
                END,
                lock_strategy = CASE
                    WHEN auto_lock = 1 THEN 'all'
                    ELSE COALESCE(lock_strategy, 'off')
                END
                """
            )

        accounts_columns = _get_table_columns(conn, "accounts") if "accounts" in table_names else set()
        if accounts_columns:
            _add_column_if_missing(conn, "accounts", "created_at", "created_at DATETIME")
            _add_column_if_missing(conn, "accounts", "updated_at", "updated_at DATETIME")
            _add_column_if_missing(conn, "accounts", "storage_state_json", "storage_state_json TEXT")
            _add_column_if_missing(conn, "accounts", "login_status", "login_status VARCHAR DEFAULT 'unknown'")
            _add_column_if_missing(conn, "accounts", "status_message", "status_message TEXT")
            _add_column_if_missing(conn, "accounts", "risk_level", "risk_level VARCHAR DEFAULT 'unknown'")
            _add_column_if_missing(conn, "accounts", "last_checked_at", "last_checked_at DATETIME")
            _add_column_if_missing(conn, "accounts", "feishu_open_id", "feishu_open_id VARCHAR")
            _add_column_if_missing(conn, "accounts", "feishu_user_name", "feishu_user_name VARCHAR")
            _add_column_if_missing(conn, "accounts", "feishu_bind_token", "feishu_bind_token VARCHAR")
            _add_column_if_missing(conn, "accounts", "feishu_bind_token_expires_at", "feishu_bind_token_expires_at DATETIME")
            conn.exec_driver_sql(
                """
                UPDATE accounts
                SET
                    created_at = COALESCE(created_at, CURRENT_TIMESTAMP),
                    updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP),
                    login_status = COALESCE(login_status, 'unknown'),
                    risk_level = COALESCE(risk_level, 'unknown')
                """
            )

        system_config_columns = _get_table_columns(conn, "system_config") if "system_config" in table_names else set()
        if system_config_columns:
            _add_column_if_missing(conn, "system_config", "updated_at", "updated_at DATETIME")
            conn.exec_driver_sql(
                """
                UPDATE system_config
                SET updated_at = COALESCE(updated_at, CURRENT_TIMESTAMP)
                """
            )

        monitor_run_columns = _get_table_columns(conn, "monitor_runs") if "monitor_runs" in table_names else set()
        if monitor_run_columns:
            _add_column_if_missing(conn, "monitor_runs", "rule_stats_json", "rule_stats_json TEXT")

        if "item_profiles" not in table_names:
            conn.exec_driver_sql(
                """
                CREATE TABLE item_profiles (
                    id INTEGER PRIMARY KEY,
                    item_id VARCHAR NOT NULL UNIQUE,
                    brand VARCHAR,
                    series VARCHAR,
                    model_no VARCHAR,
                    movement VARCHAR,
                    watch_type VARCHAR,
                    case_size VARCHAR,
                    accessories VARCHAR,
                    package_scope VARCHAR,
                    parse_status VARCHAR DEFAULT 'pending',
                    parse_confidence INTEGER DEFAULT 0,
                    parse_source VARCHAR DEFAULT 'title_ai',
                    parse_version VARCHAR DEFAULT 'v1',
                    parse_raw_json TEXT,
                    parsed_at DATETIME,
                    created_at DATETIME,
                    updated_at DATETIME
                )
                """
            )
            conn.exec_driver_sql(
                'CREATE UNIQUE INDEX IF NOT EXISTS ix_item_profiles_item_id ON item_profiles (item_id)'
            )
        else:
            _add_column_if_missing(conn, "item_profiles", "brand", "brand VARCHAR")
            _add_column_if_missing(conn, "item_profiles", "series", "series VARCHAR")
            _add_column_if_missing(conn, "item_profiles", "model_no", "model_no VARCHAR")
            _add_column_if_missing(conn, "item_profiles", "movement", "movement VARCHAR")
            _add_column_if_missing(conn, "item_profiles", "watch_type", "watch_type VARCHAR")
            _add_column_if_missing(conn, "item_profiles", "case_size", "case_size VARCHAR")
            _add_column_if_missing(conn, "item_profiles", "accessories", "accessories VARCHAR")
            _add_column_if_missing(conn, "item_profiles", "package_scope", "package_scope VARCHAR")
            _add_column_if_missing(conn, "item_profiles", "parse_status", "parse_status VARCHAR DEFAULT 'pending'")
            _add_column_if_missing(conn, "item_profiles", "parse_confidence", "parse_confidence INTEGER DEFAULT 0")
            _add_column_if_missing(conn, "item_profiles", "parse_source", "parse_source VARCHAR DEFAULT 'title_ai'")
            _add_column_if_missing(conn, "item_profiles", "parse_version", "parse_version VARCHAR DEFAULT 'v1'")
            _add_column_if_missing(conn, "item_profiles", "parse_raw_json", "parse_raw_json TEXT")
            _add_column_if_missing(conn, "item_profiles", "parsed_at", "parsed_at DATETIME")
            _add_column_if_missing(conn, "item_profiles", "created_at", "created_at DATETIME")
            _add_column_if_missing(conn, "item_profiles", "updated_at", "updated_at DATETIME")
            conn.exec_driver_sql(
                """
                UPDATE item_profiles
                SET
                    parse_status = COALESCE(parse_status, 'pending'),
                    parse_confidence = COALESCE(parse_confidence, 0),
                    parse_source = COALESCE(parse_source, 'title_ai'),
                    parse_version = COALESCE(parse_version, 'v1'),
                    created_at = COALESCE(created_at, CURRENT_TIMESTAMP),
                    updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)
                """
            )
            conn.exec_driver_sql(
                'CREATE UNIQUE INDEX IF NOT EXISTS ix_item_profiles_item_id ON item_profiles (item_id)'
            )

        if "colleague_sellers" not in table_names:
            conn.exec_driver_sql(
                """
                CREATE TABLE colleague_sellers (
                    id INTEGER PRIMARY KEY,
                    seller_name VARCHAR NOT NULL UNIQUE,
                    item_count INTEGER DEFAULT 2,
                    source VARCHAR DEFAULT 'legacy',
                    created_at DATETIME,
                    updated_at DATETIME
                )
                """
            )
            conn.exec_driver_sql(
                'CREATE UNIQUE INDEX IF NOT EXISTS ix_colleague_sellers_seller_name ON colleague_sellers (seller_name)'
            )
        else:
            _add_column_if_missing(conn, "colleague_sellers", "item_count", "item_count INTEGER DEFAULT 2")
            _add_column_if_missing(conn, "colleague_sellers", "source", "source VARCHAR DEFAULT 'legacy'")
            _add_column_if_missing(conn, "colleague_sellers", "created_at", "created_at DATETIME")
            _add_column_if_missing(conn, "colleague_sellers", "updated_at", "updated_at DATETIME")
            conn.exec_driver_sql(
                """
                UPDATE colleague_sellers
                SET
                    item_count = COALESCE(item_count, 2),
                    source = COALESCE(source, 'legacy'),
                    created_at = COALESCE(created_at, CURRENT_TIMESTAMP),
                    updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)
                """
            )
            conn.exec_driver_sql(
                'CREATE UNIQUE INDEX IF NOT EXISTS ix_colleague_sellers_seller_name ON colleague_sellers (seller_name)'
            )

        if "model_cover_selections" not in table_names:
            conn.exec_driver_sql(
                """
                CREATE TABLE model_cover_selections (
                    id INTEGER PRIMARY KEY,
                    canonical_model_key VARCHAR NOT NULL UNIQUE,
                    brand VARCHAR,
                    series VARCHAR,
                    display_model_no VARCHAR,
                    cover_item_id VARCHAR NOT NULL,
                    cover_image_url VARCHAR,
                    source_type VARCHAR DEFAULT 'manual',
                    created_at DATETIME,
                    updated_at DATETIME
                )
                """
            )
            conn.exec_driver_sql(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS ix_model_cover_selections_canonical_model_key
                ON model_cover_selections (canonical_model_key)
                """
            )
        else:
            _add_column_if_missing(
                conn,
                "model_cover_selections",
                "brand",
                "brand VARCHAR",
            )
            _add_column_if_missing(
                conn,
                "model_cover_selections",
                "series",
                "series VARCHAR",
            )
            _add_column_if_missing(
                conn,
                "model_cover_selections",
                "display_model_no",
                "display_model_no VARCHAR",
            )
            _add_column_if_missing(
                conn,
                "model_cover_selections",
                "cover_item_id",
                "cover_item_id VARCHAR",
            )
            _add_column_if_missing(
                conn,
                "model_cover_selections",
                "cover_image_url",
                "cover_image_url VARCHAR",
            )
            _add_column_if_missing(
                conn,
                "model_cover_selections",
                "source_type",
                "source_type VARCHAR DEFAULT 'manual'",
            )
            _add_column_if_missing(
                conn,
                "model_cover_selections",
                "created_at",
                "created_at DATETIME",
            )
            _add_column_if_missing(
                conn,
                "model_cover_selections",
                "updated_at",
                "updated_at DATETIME",
            )
            conn.exec_driver_sql(
                """
                UPDATE model_cover_selections
                SET
                    source_type = COALESCE(source_type, 'manual'),
                    created_at = COALESCE(created_at, CURRENT_TIMESTAMP),
                    updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)
                """
            )
            conn.exec_driver_sql(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS ix_model_cover_selections_canonical_model_key
                ON model_cover_selections (canonical_model_key)
                """
            )


def seed_system_config_defaults() -> None:
    default_configs = {
        "pollInterval": "5",
        "searchPageCount": "10",
        "monitorAutoStopMinutes": "0",
        "deepseekKey": "",
        "zhipuKey": "",
        "zhipuModel": "mimo-v2.5-pro",
        "aiProvider": "xiaomi",
        "webhookUrl": "",
        "feishuEnabled": "false",
        "feishuAppId": "",
        "feishuAppSecret": "",
        "feishuReceiveIdType": "chat_id",
        "feishuReceiveId": "",
        "feishuSplitBySellerTypeEnabled": "false",
        "feishuPersonalSellerChatId": "",
        "feishuColleagueSellerChatId": "",
        "feishuPersonalSellerMentionEnabled": "false",
        "feishuMentionUserIdType": "open_id",
        "feishuMentionUserIds": "",
        "feishuPersonalSellerCardTemplate": "orange",
        "colleagueSellerNameKeywords": "",
    }
    with engine.begin() as conn:
        for key, value in default_configs.items():
            conn.exec_driver_sql(
                """
                INSERT INTO system_config ("key", value, updated_at)
                SELECT ?, ?, CURRENT_TIMESTAMP
                WHERE NOT EXISTS (
                    SELECT 1 FROM system_config WHERE "key" = ?
                )
                """,
                (key, value, key),
            )


def init_database() -> None:
    __import__("models")
    from core.colleague_seller_logic import backfill_colleague_sellers

    Base.metadata.create_all(bind=engine)
    apply_sqlite_migrations()
    seed_system_config_defaults()
    db = SessionLocal()
    try:
        backfill_colleague_sellers(db)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

# 获取数据库会话的依赖项
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
