from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy.orm import Session

import models


def update_item_action_state(
    db: Session,
    item_id: str,
    *,
    action_type: str,
    status: str,
    chat_url: str | None = None,
    order_url: str | None = None,
) -> models.Item | None:
    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if not item:
        return None

    item.status = status
    item.last_action = action_type
    item.last_action_status = status
    item.last_action_at = datetime.now(UTC)
    item.updated_at = datetime.now(UTC)
    if chat_url:
        item.chat_url = chat_url
    if order_url:
        item.order_url = order_url
    return item


def create_action_log(
    db: Session,
    *,
    item_id: str,
    keyword: str = "",
    action_type: str,
    status: str,
    source: str,
    message: str,
) -> models.ActionLog:
    action_log = models.ActionLog(
        item_id=item_id,
        keyword=keyword,
        action_type=action_type,
        status=status,
        source=source,
        message=message,
    )
    db.add(action_log)
    return action_log


def create_item_hit_log(
    db: Session,
    *,
    item_id: str,
    keyword: str,
    score: int,
    recommended_action: str,
    risk_level: str,
    is_new: bool,
    message: str,
) -> models.ItemHitLog:
    hit_log = models.ItemHitLog(
        item_id=item_id,
        keyword=keyword,
        score=score,
        recommended_action=recommended_action,
        risk_level=risk_level,
        is_new=is_new,
        message=message,
    )
    db.add(hit_log)
    return hit_log


def create_monitor_run(db: Session) -> models.MonitorRun:
    monitor_run = models.MonitorRun(status="running", started_at=datetime.now(UTC))
    db.add(monitor_run)
    db.flush()
    return monitor_run


def complete_monitor_run(
    monitor_run: models.MonitorRun,
    *,
    summary: dict,
    status: str,
    error_message: str | None = None,
) -> None:
    monitor_run.status = status
    monitor_run.rules_checked = summary.get("rulesChecked", 0)
    monitor_run.items_fetched = summary.get("itemsFetched", 0)
    monitor_run.new_items = summary.get("newItems", 0)
    monitor_run.auto_bargains = summary.get("autoBargains", 0)
    monitor_run.auto_locks = summary.get("autoLocks", 0)
    monitor_run.rule_stats_json = json.dumps(summary.get("ruleStats") or [], ensure_ascii=False)
    monitor_run.error_message = error_message
    monitor_run.finished_at = datetime.now(UTC)
