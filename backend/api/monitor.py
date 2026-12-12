import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.serializers import serialize_datetime
from core.auth import AuthStateError
from core.monitor import monitor_service
from database import get_db
import models

router = APIRouter()


def _deserialize_rule_stats(raw_value: str | None) -> list[dict]:
    if not raw_value:
        return []
    try:
        data = json.loads(raw_value)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


@router.get("/status")
def get_monitor_status():
    return monitor_service.status()


@router.post("/start")
async def start_monitor():
    try:
        data = await monitor_service.start()
    except AuthStateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "status": "success",
        "message": "监控已启动",
        "data": data,
    }


@router.post("/stop")
async def stop_monitor():
    return {
        "status": "success",
        "message": "监控已停止",
        "data": await monitor_service.stop(),
    }


@router.post("/run-once")
async def run_monitor_once():
    try:
        data = await monitor_service.trigger_run_once()
    except AuthStateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "status": "success",
        "message": "已开始一次监控轮询",
        "data": data,
    }


@router.get("/history")
def get_monitor_history(limit: int = 20, db: Session = Depends(get_db)):
    runs = (
        db.query(models.MonitorRun)
        .order_by(models.MonitorRun.started_at.desc())
        .limit(min(max(limit, 1), 200))
        .all()
    )
    return [
        {
            "id": run.id,
            "status": run.status,
            "rulesChecked": run.rules_checked,
            "itemsFetched": run.items_fetched,
            "newItems": run.new_items,
            "autoBargains": run.auto_bargains,
            "autoLocks": run.auto_locks,
            "ruleStats": _deserialize_rule_stats(run.rule_stats_json),
            "errorMessage": run.error_message,
            "startedAt": serialize_datetime(run.started_at),
            "finishedAt": serialize_datetime(run.finished_at),
        }
        for run in runs
    ]
