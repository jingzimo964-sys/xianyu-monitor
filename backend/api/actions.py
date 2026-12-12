from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.serializers import serialize_datetime
from core.action_executor import execute_item_action
from database import get_db
import models

router = APIRouter()

class ActionPayload(BaseModel):
    item_id: str
    action_type: str
    custom_message: str | None = None

@router.post("")
@router.post("/")
async def perform_action(payload: ActionPayload, db: Session = Depends(get_db)):
    """
    对指定商品执行锁单或自动砍价操作
    在实际业务中，此处会调用 Playwright / Appium 脚本执行
    """
    result = await execute_item_action(
        db,
        payload.item_id,
        payload.action_type,
        source="manual",
        custom_message=payload.custom_message,
    )
    if not result.success:
        db.commit()
        return {
            "status": "error",
            "message": result.message,
            "detail": result.detail,
            "code": result.status,
            "data": {
                "itemId": result.item_id,
                "actionType": result.action_type,
                "targetUrl": result.target_url,
                "mobileTargetUrl": result.mobile_target_url,
            },
        }

    db.commit()
    return {
        "status": "success",
        "message": result.message,
        "data": {
            "itemId": result.item_id,
            "actionType": result.action_type,
            "targetUrl": result.target_url,
            "mobileTargetUrl": result.mobile_target_url,
        },
    }


@router.get("/logs")
def get_action_logs(limit: int = 50, db: Session = Depends(get_db)):
    logs = (
        db.query(models.ActionLog)
        .order_by(models.ActionLog.created_at.desc())
        .limit(min(max(limit, 1), 200))
        .all()
    )
    return [
        {
            "id": log.id,
            "itemId": log.item_id,
            "keyword": log.keyword,
            "actionType": log.action_type,
            "status": log.status,
            "source": log.source,
            "message": log.message,
            "createdAt": serialize_datetime(log.created_at),
        }
        for log in logs
    ]
