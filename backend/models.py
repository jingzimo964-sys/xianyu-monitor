from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text
from datetime import UTC, datetime

try:
    from .database import Base
except ImportError:
    from database import Base

class Item(Base):
    __tablename__ = "items"

    id = Column(String, primary_key=True, index=True) # 闲鱼 itemId
    title = Column(String)
    seller_name = Column(String)
    price = Column(Float)
    imageUrl = Column(String)
    videoUrl = Column(String)
    videoCoverUrl = Column(String)
    mediaType = Column(String, default="image")
    publishTime = Column(String)
    url = Column(String)
    keyword = Column(String)
    ai_score = Column(Integer, default=0) # AI 评分
    ai_reason = Column(Text) # AI 理由
    ai_action = Column(String, default="notify")
    ai_risk_level = Column(String, default="medium")
    bargain_message = Column(Text)
    status = Column(String, default="pending") # pending, bargained, locked
    chat_url = Column(String)
    order_url = Column(String)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC))
    first_seen_at = Column(DateTime, default=lambda: datetime.now(UTC))
    last_seen_at = Column(DateTime, default=lambda: datetime.now(UTC))
    seen_count = Column(Integer, default=1)
    last_action = Column(String)
    last_action_status = Column(String)
    last_action_at = Column(DateTime)


class ItemProfile(Base):
    __tablename__ = "item_profiles"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(String, unique=True, index=True, nullable=False)
    brand = Column(String)
    series = Column(String)
    model_no = Column(String)
    movement = Column(String)
    watch_type = Column(String)
    case_size = Column(String)
    accessories = Column(String)
    package_scope = Column(String)
    parse_status = Column(String, default="pending")
    parse_confidence = Column(Integer, default=0)
    parse_source = Column(String, default="title_ai")
    parse_version = Column(String, default="v1")
    parse_raw_json = Column(Text)
    parsed_at = Column(DateTime)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC))


class ModelCoverSelection(Base):
    __tablename__ = "model_cover_selections"

    id = Column(Integer, primary_key=True, index=True)
    canonical_model_key = Column(String, unique=True, index=True, nullable=False)
    brand = Column(String)
    series = Column(String)
    display_model_no = Column(String)
    cover_item_id = Column(String, nullable=False)
    cover_image_url = Column(String)
    source_type = Column(String, default="manual")
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC))


class ColleagueSeller(Base):
    __tablename__ = "colleague_sellers"

    id = Column(Integer, primary_key=True, index=True)
    seller_name = Column(String, unique=True, index=True, nullable=False)
    item_count = Column(Integer, default=2)
    source = Column(String, default="legacy")
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC))


class MonitoringRule(Base):
    __tablename__ = "monitoring_rules"

    id = Column(Integer, primary_key=True, index=True)
    keyword = Column(String, index=True)
    min_price = Column(Float, default=0)
    max_price = Column(Float)
    publish_time_filter = Column(String, default="3d")
    exclude_words = Column(String) # 逗号分隔的排除词
    auto_bargain = Column(Boolean, default=False)
    auto_lock = Column(Boolean, default=False)
    lock_strategy = Column(String, default="off") # off, personal, colleague, all
    is_active = Column(Boolean, default=True)

class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    cookie_str = Column(Text)
    storage_state_json = Column(Text)
    login_status = Column(String, default="unknown")
    status_message = Column(Text)
    risk_level = Column(String, default="unknown")
    last_checked_at = Column(DateTime)
    is_active = Column(Boolean, default=True)
    last_used = Column(DateTime)
    feishu_open_id = Column(String)
    feishu_user_name = Column(String)
    feishu_bind_token = Column(String)
    feishu_bind_token_expires_at = Column(DateTime)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC))

class SystemConfig(Base):
    __tablename__ = "system_config"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, unique=True)
    value = Column(Text)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC))


class ActionLog(Base):
    __tablename__ = "action_logs"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(String, index=True)
    keyword = Column(String, index=True)
    action_type = Column(String)
    status = Column(String)
    source = Column(String, default="manual")
    message = Column(Text)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))


class ItemHitLog(Base):
    __tablename__ = "item_hit_logs"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(String, index=True)
    keyword = Column(String, index=True)
    score = Column(Integer, default=0)
    recommended_action = Column(String, default="notify")
    risk_level = Column(String, default="medium")
    is_new = Column(Boolean, default=True)
    message = Column(Text)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))


class MonitorRun(Base):
    __tablename__ = "monitor_runs"

    id = Column(Integer, primary_key=True, index=True)
    status = Column(String, default="running")
    rules_checked = Column(Integer, default=0)
    items_fetched = Column(Integer, default=0)
    new_items = Column(Integer, default=0)
    auto_bargains = Column(Integer, default=0)
    auto_locks = Column(Integer, default=0)
    rule_stats_json = Column(Text)
    error_message = Column(Text)
    started_at = Column(DateTime, default=lambda: datetime.now(UTC))
    finished_at = Column(DateTime)
