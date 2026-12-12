from fastapi import APIRouter, Depends, HTTPException
from datetime import UTC, datetime
from pydantic import BaseModel, ConfigDict, Field
from typing import List, Optional
from sqlalchemy.orm import Session
from pathlib import Path
import json
from database import get_db
from core.ai_logic import DEFAULT_XIAOMI_MODEL, normalize_xiaomi_model_name
from core.colleague_seller_logic import (
    normalize_colleague_name_keywords,
    reconcile_auto_colleague_sellers,
    serialize_colleague_name_keywords,
)
from core.feishu_callback import feishu_callback_service
from core.monitor import monitor_service
import models

router = APIRouter()
BACKUP_DIR = Path(__file__).resolve().parent.parent / "config_backups"

class MonitoringRuleSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[int] = None
    keyword: str
    minPrice: float = 0
    maxPrice: Optional[float] = None
    publishTimeFilter: str = "3d"
    excludeWords: str = Field(default="", alias="exclude")
    autoBargain: bool = False
    autoLock: bool = False
    lockStrategy: str = "off"
    action: Optional[str] = None
    actions: Optional[List[str]] = None
    isActive: bool = True

class GlobalConfigSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    pollInterval: int = Field(default=5, alias="interval")
    searchPageCount: int = 10
    monitorAutoStopMinutes: int = 0
    deepseekKey: str = ""
    zhipuKey: str = ""
    zhipuModel: str = DEFAULT_XIAOMI_MODEL
    aiProvider: str = "xiaomi"
    webhookUrl: str = Field(default="", alias="webhook")
    feishuEnabled: bool = False
    feishuAppId: str = ""
    feishuAppSecret: str = ""
    feishuReceiveIdType: str = "chat_id"
    feishuReceiveId: str = ""
    feishuSplitBySellerTypeEnabled: bool = False
    feishuPersonalSellerChatId: str = ""
    feishuColleagueSellerChatId: str = ""
    feishuPersonalSellerMentionEnabled: bool = False
    feishuMentionUserIdType: str = "open_id"
    feishuMentionUserIds: str = ""
    feishuPersonalSellerCardTemplate: str = "orange"
    feishuCardActionPermissionEnabled: bool = True
    colleagueSellerNameKeywords: str = ""

class FullConfigSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    rules: List[MonitoringRuleSchema]
    globalConfig: GlobalConfigSchema = Field(alias="globalSettings")


def _backup_existing_rules(db: Session) -> None:
    existing_rules = db.query(models.MonitoringRule).order_by(models.MonitoringRule.id.asc()).all()
    if not existing_rules:
        return

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = BACKUP_DIR / f"monitoring_rules_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    payload = [
        {
            "id": rule.id,
            "keyword": rule.keyword,
            "minPrice": rule.min_price,
            "maxPrice": rule.max_price,
            "publishTimeFilter": rule.publish_time_filter or "3d",
            "exclude": rule.exclude_words or "",
            "autoBargain": bool(rule.auto_bargain),
            "autoLock": bool(rule.auto_lock),
            "lockStrategy": getattr(rule, "lock_strategy", "off") or "off",
            "isActive": bool(rule.is_active),
        }
        for rule in existing_rules
    ]
    backup_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

@router.get("")
@router.get("/")
def get_config(db: Session = Depends(get_db)):
    # 获取所有规则
    db_rules = db.query(models.MonitoringRule).all()
    rules = [
        {
            "id": r.id,
            "keyword": r.keyword,
            "minPrice": r.min_price,
            "maxPrice": r.max_price,
            "publishTimeFilter": r.publish_time_filter or "3d",
            "excludeWords": r.exclude_words,
            "autoBargain": r.auto_bargain,
            "autoLock": r.auto_lock,
            "lockStrategy": getattr(r, "lock_strategy", "off") or "off",
            "isActive": r.is_active
        } for r in db_rules
    ]
    
    # 获取全局配置
    db_configs = db.query(models.SystemConfig).all()
    config_dict = {c.key: c.value for c in db_configs}
    
    global_config = {
        "interval": int(config_dict.get("pollInterval", 5)),
        "searchPageCount": int(config_dict.get("searchPageCount", 10)),
        "monitorAutoStopMinutes": int(config_dict.get("monitorAutoStopMinutes", 0)),
        "deepseekKey": config_dict.get("deepseekKey", ""),
        "zhipuKey": config_dict.get("zhipuKey", ""),
        "zhipuModel": normalize_xiaomi_model_name(config_dict.get("zhipuModel", DEFAULT_XIAOMI_MODEL)),
        "aiProvider": config_dict.get("aiProvider", "xiaomi"),
        "webhook": config_dict.get("webhookUrl", ""),
        "feishuEnabled": str(config_dict.get("feishuEnabled", "false")).lower() == "true",
        "feishuAppId": config_dict.get("feishuAppId", ""),
        "feishuAppSecret": config_dict.get("feishuAppSecret", ""),
        "feishuReceiveIdType": config_dict.get("feishuReceiveIdType", "chat_id"),
        "feishuReceiveId": config_dict.get("feishuReceiveId", ""),
        "feishuSplitBySellerTypeEnabled": str(config_dict.get("feishuSplitBySellerTypeEnabled", "false")).lower() == "true",
        "feishuPersonalSellerChatId": config_dict.get("feishuPersonalSellerChatId", ""),
        "feishuColleagueSellerChatId": config_dict.get("feishuColleagueSellerChatId", ""),
        "feishuPersonalSellerMentionEnabled": str(config_dict.get("feishuPersonalSellerMentionEnabled", "false")).lower() == "true",
        "feishuMentionUserIdType": config_dict.get("feishuMentionUserIdType", "open_id"),
        "feishuMentionUserIds": config_dict.get("feishuMentionUserIds", ""),
        "feishuPersonalSellerCardTemplate": config_dict.get("feishuPersonalSellerCardTemplate", "orange"),
        "feishuCardActionPermissionEnabled": str(config_dict.get("feishuCardActionPermissionEnabled", "true")).lower() == "true",
        "colleagueSellerNameKeywords": serialize_colleague_name_keywords(
            normalize_colleague_name_keywords(config_dict.get("colleagueSellerNameKeywords", ""))
        ),
    }
    
    normalized_rules = []
    for rule in rules:
        auto_bargain = bool(rule.get("autoBargain", False))
        auto_lock = bool(rule.get("autoLock", False))
        lock_strategy = str(rule.get("lockStrategy") or ("all" if auto_lock else "off")).strip() or "off"
        normalized_rules.append(
            {
                "id": rule.get("id"),
                "keyword": rule.get("keyword", ""),
                "minPrice": rule.get("minPrice", 0),
                "maxPrice": rule.get("maxPrice"),
                "publishTimeFilter": rule.get("publishTimeFilter") or "3d",
                # 兼容旧前端/旧备份里使用 exclude 字段的结构
                "exclude": rule.get("excludeWords", rule.get("exclude", "")),
                "autoBargain": auto_bargain,
                "autoLock": auto_lock,
                "lockStrategy": lock_strategy,
                "action": "lock" if auto_lock else "bargain" if auto_bargain else "notify",
                "actions": (
                    ["bargain"] if auto_bargain else []
                ) + (
                    ["lock"] if auto_lock else []
                ) or ["notify"],
                "isActive": bool(rule.get("isActive", True)),
            }
        )

    return {"rules": normalized_rules, "globalSettings": global_config}

@router.post("")
@router.post("/")
def update_config(config: FullConfigSchema, db: Session = Depends(get_db)):
    if monitor_service.status().get("running"):
        raise HTTPException(status_code=400, detail="请停止自动监控后再保存配置")

    existing_rule_count = db.query(models.MonitoringRule).count()
    if existing_rule_count > 0 and not config.rules:
        raise HTTPException(status_code=400, detail="当前规则列表为空，为避免误清空，至少保留一条规则后再保存。")

    normalized_colleague_keywords = normalize_colleague_name_keywords(
        config.globalConfig.colleagueSellerNameKeywords
    )

    # 1. 更新规则 (简单处理：全量覆盖或增量更新)
    # 这里为了演示简单，先清空再写入 (生产环境建议按 ID 更新)
    _backup_existing_rules(db)
    db.query(models.MonitoringRule).delete()
    for r in config.rules:
        selected_actions = set(r.actions or ([r.action] if r.action else []))
        auto_bargain = r.autoBargain or "bargain" in selected_actions
        auto_lock = r.lockStrategy != "off" or r.autoLock or "lock" in selected_actions
        new_rule = models.MonitoringRule(
            keyword=r.keyword,
            min_price=r.minPrice,
            max_price=r.maxPrice,
            publish_time_filter=r.publishTimeFilter or "3d",
            exclude_words=r.excludeWords,
            auto_bargain=auto_bargain,
            auto_lock=auto_lock,
            lock_strategy=r.lockStrategy,
            is_active=r.isActive
        )
        db.add(new_rule)
    
    # 2. 更新全局配置
    g = config.globalConfig
    configs_to_update = {
        "pollInterval": str(g.pollInterval),
        "searchPageCount": str(max(0, g.searchPageCount)),
        "monitorAutoStopMinutes": str(max(0, g.monitorAutoStopMinutes)),
        "deepseekKey": g.deepseekKey,
        "zhipuKey": g.zhipuKey,
        "zhipuModel": normalize_xiaomi_model_name(g.zhipuModel),
        "aiProvider": g.aiProvider or "xiaomi",
        "webhookUrl": g.webhookUrl,
        "feishuEnabled": "true" if g.feishuEnabled else "false",
        "feishuAppId": g.feishuAppId,
        "feishuAppSecret": g.feishuAppSecret,
        "feishuReceiveIdType": g.feishuReceiveIdType or "chat_id",
        "feishuReceiveId": g.feishuReceiveId,
        "feishuSplitBySellerTypeEnabled": "true" if g.feishuSplitBySellerTypeEnabled else "false",
        "feishuPersonalSellerChatId": g.feishuPersonalSellerChatId,
        "feishuColleagueSellerChatId": g.feishuColleagueSellerChatId,
        "feishuPersonalSellerMentionEnabled": "true" if g.feishuPersonalSellerMentionEnabled else "false",
        "feishuMentionUserIdType": g.feishuMentionUserIdType or "open_id",
        "feishuMentionUserIds": g.feishuMentionUserIds,
        "feishuPersonalSellerCardTemplate": g.feishuPersonalSellerCardTemplate or "orange",
        "feishuCardActionPermissionEnabled": "true" if g.feishuCardActionPermissionEnabled else "false",
        "colleagueSellerNameKeywords": serialize_colleague_name_keywords(normalized_colleague_keywords),
    }
    
    for key, value in configs_to_update.items():
        db_config = db.query(models.SystemConfig).filter(models.SystemConfig.key == key).first()
        if db_config:
            db_config.value = value
            db_config.updated_at = datetime.now(UTC)
        else:
            db.add(models.SystemConfig(key=key, value=value, updated_at=datetime.now(UTC)))

    reconcile_auto_colleague_sellers(db)
    db.commit()
    feishu_callback_service.request_reload()
    return {"status": "success", "message": "配置已同步至数据库"}
