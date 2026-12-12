# 闲鱼监控系统（开源骨架版）

基于 **FastAPI + Vue 3** 的闲鱼商品监控与运营平台骨架：包含完整的数据模型、API 层、前端界面、监控调度、飞书通知与 AI 研判流程。

[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](backend/requirements.txt)
[![Vue](https://img.shields.io/badge/vue-3-42b883.svg)](frontend/package.json)

> 本仓库**不包含**采集实现与自动操作实现（登录、页面解析、下单、砍价、发起会话），这些位于独立的适配层，由部署方自行接入。因此开箱即可启动、可看界面、可配置规则，但不会产生真实抓取数据。

## 界面预览

商品列表：多条件筛选、图片状态、订单/聊天入口与批量操作。

![商品列表](docs/screenshots/items.png)

型号分析：按型号聚合近 30 天均价、在售数量与封面。

![型号分析](docs/screenshots/model-analytics.png)

## 能力矩阵

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| 商品库 / 命中记录 | 可用 | 数据模型、增删改查、批量操作、飞书推送 |
| 监控调度 | 可用 | 间隔调度、单次执行、暂停/恢复、进度与统计、异常暂停 |
| 前端管理台 | 可用 | 商品、详情画像、卖家中心、型号分析、系统配置、运行日志 |
| 飞书集成 | 可用 | 通知卡片、按钮回调、绑定流程 |
| AI 研判 | 可用 | 支持 OpenAI 兼容接口与多家模型，规则化过滤 + 模型打分 |
| 关键词采集 | 适配层 | 需实现 `crawler.parser.search_items` |
| 账号登录 / 探测 | 适配层 | 需实现 `core.auth_center`、`core.account_probe` |
| 自动动作 | 适配层 | 需实现 `crawler.actions`、`core.action_executor` |

接口契约与实现清单见 [docs/ADAPTER.md](docs/ADAPTER.md)。

## 目录结构

```
backend/
  api/         HTTP 接口层
  core/        业务逻辑（监控调度、通知、研判、持久化）
  crawler/     采集适配层接口（骨架中为占位实现）
  main.py      应用入口
  database.py  SQLite 连接与建表
  models.py    数据模型
frontend/      Vue 3 + Vite 管理台
config/        本地配置（凭证不入库）
docs/          文档
```

## 快速开始

后端（Python 3.10+）：

```bash
cd backend
python -m venv ../venv && source ../venv/bin/activate
pip install -r ../requirements.txt
uvicorn main:app --reload --port 8000
```

前端（Node 18+）：

```bash
cd frontend
npm install
cp .env.example .env.local   # 默认 VITE_API_BASE_URL=/api
npm run dev
```

前端默认请求 `/api`，本地联调时在 `vite.config.js` 里配置代理，或把 `VITE_API_BASE_URL` 指向 `http://127.0.0.1:8000/api`。

数据库默认落在 `backend/xianyu.db`，可用 `XIANYU_DATABASE_PATH` 指定其他路径。

## 配置

环境变量（参见根目录 `.env.example`）：

| 变量 | 作用 | 默认 |
| --- | --- | --- |
| `XIANYU_DATABASE_PATH` | SQLite 文件路径 | `backend/xianyu.db` |
| `XIANYU_PUBLIC_BASE_URL` | 生成外部可访问链接的基地址 | 空 |
| `PREWARM_BROWSER` | 启动时预热浏览器（适配层接入后可用） | 关闭 |

模型密钥、飞书应用凭证、通知 Webhook 通过前端「系统配置」页写入数据库，不放在代码里。

## 安全

- 本项目不接收任何真实账号凭证，也不要提交 `config/auth.json`、`.env*`、`*.db`。
- 若你从其他仓库迁移代码，请先用 `git filter-repo` 清理历史中的凭证，并轮换已泄露的 Cookie / Token。
- 漏洞与安全问题请按 [SECURITY.md](SECURITY.md) 的方式反馈。

## 许可证

[GNU AGPL-3.0](LICENSE)。你可以自由使用、修改、分发；若以网络服务形式对外提供修改后的版本，需同样以 AGPL 开放对应源码。商业闭源授权请联系维护者。

## 免责声明

见 [DISCLAIMER.md](DISCLAIMER.md)。本项目仅用于技术学习与研究，使用前请自行确认目标平台的用户协议与所在地法律法规。
