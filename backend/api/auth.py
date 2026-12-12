from __future__ import annotations

import uuid
from datetime import timedelta, datetime, UTC

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.auth import (
    AUTH_FILE,
    AuthStateError,
    activate_account_record,
    auto_import_auth_file_account,
    delete_account_record,
    import_auth_file_to_db,
    load_storage_state_file,
    refresh_account_health,
    refresh_all_account_health,
    rotate_active_account,
    serialize_account,
    summarize_storage_state,
    update_account_status,
)
from core.account_probe import refresh_account_web_health
from core.auth_center import auth_center_service
from database import get_db
import models

router = APIRouter()


class AccountStatusPayload(BaseModel):
    status: str


class ImportAuthFilePayload(BaseModel):
    name: str = "默认账号"
    activateAfterImport: bool = True


class LoginSessionPayload(BaseModel):
    name: str = "默认账号"
    activateAfterLogin: bool = False
    accountId: int | None = None


@router.get("/status")
def get_auth_status(db: Session = Depends(get_db)):
    auto_import_auth_file_account(db, refresh_existing=False)
    accounts = db.query(models.Account).order_by(models.Account.updated_at.desc()).all()
    file_summary = None
    file_error = None
    try:
        file_summary = summarize_storage_state(load_storage_state_file())
    except AuthStateError as exc:
        file_error = str(exc)

    active_account = next((account for account in accounts if account.is_active), None)
    return {
        "authFile": str(AUTH_FILE),
        "authFileUsable": bool(file_summary and file_summary["looksUsable"]),
        "authFileSummary": file_summary,
        "authFileError": file_error,
        "activeAccount": serialize_account(active_account) if active_account else None,
        "accounts": [serialize_account(account) for account in accounts],
    }


@router.post("/import-file")
def import_auth_file(payload: ImportAuthFilePayload, db: Session = Depends(get_db)):
    try:
        account = import_auth_file_to_db(db, name=payload.name, is_active=payload.activateAfterImport)
        if payload.activateAfterImport:
            account = activate_account_record(db, account)
    except AuthStateError as exc:
        return {"status": "error", "message": str(exc)}

    return {
        "status": "success",
        "message": "登录态已导入数据库",
        "data": serialize_account(account),
    }


@router.get("/accounts")
def list_accounts(db: Session = Depends(get_db)):
    auto_import_auth_file_account(db, refresh_existing=False)
    accounts = db.query(models.Account).order_by(models.Account.updated_at.desc()).all()
    return [serialize_account(account) for account in accounts]


@router.post("/login-sessions")
async def create_login_session(payload: LoginSessionPayload, db: Session = Depends(get_db)):
    if payload.accountId is not None:
        account = db.query(models.Account).filter(models.Account.id == payload.accountId).first()
        if not account:
            return {"status": "error", "message": "目标账号不存在，无法重新登录"}
    session = auth_center_service.create_login_session(
        payload.name,
        payload.activateAfterLogin,
        target_account_id=payload.accountId,
    )
    return {
        "status": "success",
        "message": "登录会话已创建，系统将打开闲鱼登录窗口",
        "data": session,
    }


@router.get("/login-sessions/{session_id}")
def get_login_session(session_id: str):
    session = auth_center_service.get_login_session(session_id)
    if not session:
        return {"status": "error", "message": "登录会话不存在"}
    return {"status": "success", "data": session}


@router.post("/login-sessions/{session_id}/cancel")
async def cancel_login_session(session_id: str):
    session = await auth_center_service.cancel_login_session(session_id)
    if not session:
        return {"status": "error", "message": "登录会话不存在"}
    return {"status": "success", "message": "登录会话已取消", "data": session}


@router.post("/accounts/{account_id}/activate")
def activate_account(account_id: int, db: Session = Depends(get_db)):
    account = db.query(models.Account).filter(models.Account.id == account_id).first()
    if not account:
        return {"status": "error", "message": "账号不存在"}

    account = activate_account_record(db, account)
    return {"status": "success", "message": "账号已启用", "data": serialize_account(account)}


@router.post("/accounts/{account_id}/deactivate")
def deactivate_account(account_id: int, db: Session = Depends(get_db)):
    account = db.query(models.Account).filter(models.Account.id == account_id).first()
    if not account:
        return {"status": "error", "message": "账号不存在"}

    account.is_active = False
    db.commit()
    db.refresh(account)
    return {"status": "success", "message": "账号已停用", "data": serialize_account(account)}


@router.delete("/accounts/{account_id}")
def delete_account(account_id: int, db: Session = Depends(get_db)):
    account = db.query(models.Account).filter(models.Account.id == account_id).first()
    if not account:
        return {"status": "error", "message": "账号不存在"}

    replacement = delete_account_record(db, account)
    return {
        "status": "success",
        "message": "账号已删除",
        "data": serialize_account(replacement) if replacement else None,
    }


@router.post("/accounts/{account_id}/check")
async def check_account(account_id: int, db: Session = Depends(get_db)):
    account = db.query(models.Account).filter(models.Account.id == account_id).first()
    if not account:
        return {"status": "error", "message": "账号不存在"}

    refresh_account_health(db, account)
    db.commit()
    db.refresh(account)
    result = await refresh_account_web_health(db, account)
    return {"status": "success", "message": result.message, "data": serialize_account(account), "probe": result.as_dict()}


@router.post("/accounts/check")
async def check_all_accounts(db: Session = Depends(get_db)):
    accounts = refresh_all_account_health(db)
    probe_results = []
    for account in accounts:
        result = await refresh_account_web_health(db, account)
        probe_results.append({"accountId": account.id, **result.as_dict()})
    return {
        "status": "success",
        "message": "账号状态已刷新",
        "data": [serialize_account(account) for account in accounts],
        "probes": probe_results,
    }


@router.post("/accounts/rotate")
def rotate_accounts(db: Session = Depends(get_db)):
    account = rotate_active_account(db)
    if not account:
        return {"status": "error", "message": "没有可用账号可供轮换"}
    return {"status": "success", "message": "已切换到下一个可用账号", "data": serialize_account(account)}


from core.notifier import send_feishu_bind_card

@router.post("/accounts/{account_id}/request-feishu-bind")
def request_feishu_bind(account_id: int, db: Session = Depends(get_db)):
    account = db.query(models.Account).filter(models.Account.id == account_id).first()
    if not account:
        return {"status": "error", "message": "账号不存在"}

    token = str(uuid.uuid4())
    account.feishu_bind_token = token
    account.feishu_bind_token_expires_at = datetime.now(UTC) + timedelta(minutes=15)
    db.commit()
    db.refresh(account)

    success = send_feishu_bind_card(account.id, account.name, token)
    if not success:
        return {"status": "error", "message": "发送飞书绑定卡片失败，请检查飞书配置"}

    return {"status": "success", "message": "绑定卡片已发送到飞书", "data": serialize_account(account)}


@router.post("/accounts/{account_id}/unbind-feishu")
def unbind_feishu(account_id: int, db: Session = Depends(get_db)):
    account = db.query(models.Account).filter(models.Account.id == account_id).first()
    if not account:
        return {"status": "error", "message": "账号不存在"}

    account.feishu_open_id = None
    account.feishu_user_name = None
    account.feishu_bind_token = None
    account.feishu_bind_token_expires_at = None
    db.commit()
    db.refresh(account)

    return {"status": "success", "message": "飞书账号已解绑", "data": serialize_account(account)}

@router.post("/accounts/{account_id}/status")
def set_account_status(account_id: int, payload: AccountStatusPayload, db: Session = Depends(get_db)):
    account = db.query(models.Account).filter(models.Account.id == account_id).first()
    if not account:
        return {"status": "error", "message": "账号不存在"}

    update_account_status(db, account, payload.status)
    db.refresh(account)
    return {"status": "success", "message": "账号状态已更新", "data": serialize_account(account)}
