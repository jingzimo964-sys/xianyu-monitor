from __future__ import annotations

import json

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from core.feishu_callback import feishu_callback_service

router = APIRouter()


@router.get("/status")
def get_feishu_status():
    return feishu_callback_service.status()


@router.post("/reload")
async def reload_feishu_callback():
    return await feishu_callback_service.reload()


@router.post("/stop")
async def stop_feishu_callback():
    return await feishu_callback_service.stop()


@router.get("/open/xianyu-chat", response_class=HTMLResponse)
def open_xianyu_chat_bridge(
    itemId: str = "",
    peerUserId: str = "",
    chatUrl: str = "",
    itemUrl: str = "",
    itemScheme: str = "",
):
    candidates: list[dict[str, str]] = []
    if itemScheme:
        candidates.append({"label": "回退到商品详情页", "url": itemScheme})
    if chatUrl:
        candidates.append({"label": "回退到网页聊天页", "url": chatUrl})
    if itemUrl:
        candidates.append({"label": "回退到网页商品页", "url": itemUrl})

    page_data = json.dumps(
        {
            "itemId": itemId,
            "peerUserId": peerUserId,
            "candidates": candidates,
        },
        ensure_ascii=False,
    )
    return HTMLResponse(
        f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>正在打开闲鱼聊天</title>
  <style>
    :root {{
      color-scheme: light;
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif;
    }}
    body {{
      margin: 0;
      background: #f5f7fa;
      color: #1f2937;
    }}
    .wrap {{
      max-width: 560px;
      margin: 0 auto;
      padding: 32px 20px 40px;
    }}
    .card {{
      background: #fff;
      border-radius: 18px;
      padding: 24px 20px;
      box-shadow: 0 12px 30px rgba(15, 23, 42, 0.08);
    }}
    h1 {{
      margin: 0 0 12px;
      font-size: 22px;
    }}
    p {{
      margin: 0 0 12px;
      line-height: 1.6;
      color: #475569;
    }}
    .hint {{
      font-size: 14px;
      color: #64748b;
    }}
    .actions {{
      display: none;
      margin-top: 18px;
      gap: 10px;
      flex-direction: column;
    }}
    .btn {{
      display: block;
      text-decoration: none;
      text-align: center;
      border-radius: 12px;
      padding: 12px 14px;
      font-weight: 600;
    }}
    .btn-primary {{
      background: #1677ff;
      color: #fff;
    }}
    .btn-default {{
      background: #eef2ff;
      color: #1e3a8a;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>正在打开闲鱼聊天</h1>
      <p id="status">正在尝试拉起闲鱼 App 并进入聊天页面，请稍候。</p>
      <p class="hint">如果没有自动跳转，请手动点击下面的备用入口。</p>
      <div class="actions" id="actions"></div>
    </div>
  </div>
  <script>
    const payload = {page_data};
    const statusEl = document.getElementById('status');
    const actionsEl = document.getElementById('actions');
    const candidates = Array.isArray(payload.candidates) ? payload.candidates.filter(item => item && item.url) : [];

    for (const item of candidates) {{
      const link = document.createElement('a');
      link.href = item.url;
      link.textContent = item.label;
      link.className = item.url.startsWith('fleamarket://') ? 'btn btn-primary' : 'btn btn-default';
      actionsEl.appendChild(link);
    }}

    function openTarget(target) {{
      if (!target) return;
      window.location.href = target;
    }}

    function trySequentially(index) {{
      if (index >= candidates.length) {{
        statusEl.textContent = '未能自动跳转，请手动点击备用入口。';
        actionsEl.style.display = 'flex';
        return;
      }}
      const current = candidates[index];
      statusEl.textContent = `正在尝试：${{current.label}}`;
      openTarget(current.url);
      setTimeout(() => trySequentially(index + 1), index === 0 ? 1200 : 900);
    }}

    if (candidates.length > 0) {{
      trySequentially(0);
      setTimeout(() => {{
        actionsEl.style.display = 'flex';
      }}, 1500);
    }} else {{
      statusEl.textContent = '缺少可用的聊天跳转参数，请返回飞书后重试。';
      actionsEl.style.display = 'flex';
    }}
  </script>
</body>
</html>"""
    )
