# 适配层接入说明

开源骨架把「平台对接」与「业务骨架」分开。业务层通过下列固定接口调用适配层，只需按签名实现，无需改动 `api/`、`core/` 中的其他代码。

## 1. 采集：`backend/crawler/parser.py`

```python
async def search_items(
    keyword: str,
    min_price: float | None = None,
    max_price: float | None = None,
    *,
    page_count: int = 1,
) -> list[dict]: ...
```

返回的商品字典会被 `core/item_pipeline.py` 直接消费，字段约定：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | str | 是 | 平台商品 ID，用于去重与关联 |
| `title` | str | 是 | 标题 |
| `price` | float | 是 | 当前价格 |
| `url` | str | 是 | 商品详情链接 |
| `image` | str | 否 | 主图 |
| `sellerName` | str | 否 | 卖家昵称 |
| `keyword` | str | 否 | 命中的关键词 |
| `publishTime` | str | 否 | 发布时间（ISO 格式） |

命中风控或验证页时抛出 `SearchRiskControlError`，监控任务会据此暂停并记录原因。

## 2. 浏览器会话：`backend/crawler/browser.py`

```python
class BrowserManager:
    def __init__(self, profile_namespace: str = "monitor") -> None: ...
    async def start(self, *, force_rebuild: bool = False) -> None: ...
    async def stop(self) -> None: ...
```

需要提供两个实例：`browser_manager`（采集专用）与 `action_browser_manager`（操作专用），两者使用独立 profile，避免操作行为影响采集会话。

## 3. 自动动作：`backend/crawler/actions.py`

```python
async def auto_bargain(item_id: str, message: str) -> ActionResult
async def quick_ask_via_im(item_id: str, message: str) -> ActionResult
async def open_chat_page(item_id: str) -> ActionResult
async def auto_lock_order(item_id: str) -> ActionResult
```

`ActionResult` 字段：`success`、`action_type`、`item_id`、`message`、`status`、`detail`、`target_url`、`mobile_target_url`。

`status` 建议使用以下约定值，业务层会据此决定是否暂停自动动作：

- `success`：执行成功
- `login_required`：登录态失效
- `risk_control`：命中风控
- `failed`：其他失败

## 4. 登录中心：`backend/core/auth_center.py`

需实现 `AuthCenterService` 的 `startup` / `shutdown` / `create_login_session` / `get_login_session` / `cancel_login_session` / `serialize_login_session`，会话字典字段与现有实现保持一致：`sessionId`、`accountName`、`activateAfterLogin`、`status`、`message`、`accountId`、`openedUrl`、`error`、`createdAt`、`updatedAt`、`completedAt`。

## 5. 账号探测：`backend/core/account_probe.py`

```python
async def refresh_account_web_health(db: Session, account: models.Account) -> AccountProbeResult
```

`AccountProbeResult.as_dict()` 返回 `status`、`riskLevel`、`message`、`url`、`matchedMarker`，前端账号页直接展示这些字段。

## 6. 动作编排：`backend/core/action_executor.py`

```python
async def execute_item_action(
    db: Session,
    item_id: str,
    action_type: str,
    *,
    source: str = "manual",
    custom_message: str | None = None,
) -> ItemActionExecution
```

负责把动作写入 `ActionLog`、更新商品动作状态，并调用 `crawler.actions`。

## 校验方式

替换占位实现后，用以下方式确认接线正确：

```bash
cd backend
python -c "import main; print(len(main.app.routes))"
uvicorn main:app --port 8000
curl -s http://127.0.0.1:8000/api/monitor/status
```

再在前端「系统配置」里建一条监控规则，点「执行一次」，观察 `logs/monitor.log` 与商品列表是否出现数据。
