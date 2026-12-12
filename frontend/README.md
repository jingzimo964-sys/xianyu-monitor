# 闲鱼 AI 监控系统 - 前端 (Frontend)

本目录包含闲鱼监控系统的前端控制台代码，基于 **Vue 3 + Vite + Tailwind CSS** 搭建。

## 🛠 技术栈
- **框架**: Vue 3 (Composition API)
- **构建工具**: Vite
- **样式**: Tailwind CSS
- **路由**: Vue Router
- **图标**: Lucide Vue Next

## 📂 目录结构
```text
frontend/
├── src/
│   ├── assets/        # 静态资源
│   ├── components/    # 共享组件
│   │   └── ItemCard.vue   # 商品展示卡片组件
│   ├── layout/        # 页面布局
│   │   └── MainLayout.vue # 包含侧边栏的主布局
│   ├── router/        # 路由配置
│   │   └── index.js
│   ├── views/         # 页面视图
│   │   ├── Dashboard.vue  # 监控大盘 (展示抓取数据)
│   │   └── Settings.vue   # 系统设置 (配置规则、API等)
│   ├── App.vue        # 根组件
│   └── main.js        # 入口文件
├── tailwind.config.js # Tailwind 配置文件
└── vite.config.js     # Vite 配置文件
```

## 🚀 快速开始

1. **安装依赖**
   ```bash
   npm install
   ```

2. **启动开发服务器**
   ```bash
   npm run dev
   ```

3. **构建生产版本**
   ```bash
   npm run build
   ```

## 🧩 核心组件说明

### `ItemCard.vue`
负责展示抓取到的闲鱼商品信息，包括：
- **图片与基础信息**: 标题、价格、原价、发布时间。
- **AI 评分标签**: 根据后端传入的 `aiScore` 动态改变颜色（绿/蓝/橙）。
- **AI 评价**: 展示 DeepSeek 对商品的语义分析摘要。
- **交互动作**: 提供“砍价”和“锁单”按钮，点击后向父组件抛出 `bargain` 和 `lock` 事件，以便统一与后端 API 交互。

### `Dashboard.vue`
监控系统的大盘页面：
- **统计卡片**: 实时展示今日抓取量、符合要求数、自动砍价数和成功锁单数。
- **筛选器**: 可根据配置的关键词过滤展示的商品列表。
- **响应式网格**: 使用 Tailwind CSS 的 Grid 布局，自动适配手机、平板和桌面端展示商品卡片。

### `Settings.vue`
系统配置页面，包含两个主要区块：
1. **监控规则配置**: 动态表单，可添加/删除多个关键词规则，包括：关键词、排除词、价格区间和命中后的自动动作（推送/砍价/锁单）。
2. **全局配置**: 设置底层爬虫的轮询频率、DeepSeek API Key 以及飞书/钉钉的 Webhook URL。

## 🔗 后端对接规范 (TODO)
前端目前使用 Mock 数据，后续需接入后端 FastAPI 接口：
- `GET /api/items` - 获取商品列表 (Dashboard.vue)
- `POST /api/action` - 发送砍价/锁单指令 (ItemCard.vue 事件)
- `GET /api/config` - 加载系统配置 (Settings.vue)
- `POST /api/config` - 保存系统配置 (Settings.vue)
