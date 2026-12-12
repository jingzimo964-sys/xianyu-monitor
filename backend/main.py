import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from api import items, item_profiles, model_analytics, sellers, config, actions, monitor, auth, logs, feishu
from core.auth_center import auth_center_service
from crawler.browser import action_browser_manager, browser_manager
from core.error_handlers import register_error_handlers
from core.feishu_callback import feishu_callback_service
from core.logging_config import get_logger, setup_logging
from core.monitor import monitor_service
from database import init_database

# 初始化数据库表
setup_logging()
init_database()
app_logger = get_logger("app")
BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIST_DIR = BASE_DIR.parent / "frontend" / "dist"

@asynccontextmanager
async def lifespan(_app: FastAPI):
    app_logger.info("app_startup")
    await auth_center_service.startup()
    await feishu_callback_service.startup()
    if os.environ.get("PREWARM_BROWSER") == "1":
        try:
            await browser_manager.start()
        except Exception as exc:
            app_logger.warning("browser_startup_deferred error=%s", exc)
    else:
        app_logger.info("browser_startup_deferred")
    try:
        yield
    finally:
        await monitor_service.shutdown()
        await feishu_callback_service.shutdown()
        await auth_center_service.shutdown()
        await action_browser_manager.stop()
        await browser_manager.stop()
        app_logger.info("app_shutdown")


app = FastAPI(title="闲鱼 AI 监控系统 API", version="1.0.0", lifespan=lifespan)
register_error_handlers(app)

# 配置 CORS，允许前端跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境建议替换为具体的前端域名，如 ["http://localhost:5173"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册各个模块的路由
app.include_router(items.router, prefix="/api/items", tags=["商品列表"])
app.include_router(item_profiles.router, prefix="/api/item-profiles", tags=["商品详情列表"])
app.include_router(model_analytics.router, prefix="/api/model-analytics", tags=["型号分析管理"])
app.include_router(sellers.router, prefix="/api/sellers", tags=["卖家管理中心"])
app.include_router(config.router, prefix="/api/config", tags=["系统配置"])
app.include_router(actions.router, prefix="/api/action", tags=["操作指令"])
app.include_router(monitor.router, prefix="/api/monitor", tags=["监控调度"])
app.include_router(auth.router, prefix="/api/auth", tags=["登录态管理"])
app.include_router(logs.router, prefix="/api/logs", tags=["运行日志"])
app.include_router(feishu.router, prefix="/api/feishu", tags=["飞书回调"])

if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
    favicon_path = FRONTEND_DIST_DIR / "favicon.svg"


def serve_index_html():
    return FileResponse(
        FRONTEND_DIST_DIR / "index.html",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )

@app.get("/")
def read_root():
    if FRONTEND_DIST_DIR.exists():
        return serve_index_html()
    return {"status": "ok", "message": "Xianyu AI Sniper Backend is running"}


if FRONTEND_DIST_DIR.exists():
    @app.get("/favicon.svg")
    def read_favicon():
        if favicon_path.exists():
            return FileResponse(favicon_path)
        raise HTTPException(status_code=404, detail="favicon not found")


    @app.get("/{full_path:path}")
    def serve_frontend(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")

        requested_file = FRONTEND_DIST_DIR / full_path
        if requested_file.is_file():
            if requested_file.suffix == ".html":
                return serve_index_html()
            return FileResponse(requested_file)

        return serve_index_html()
