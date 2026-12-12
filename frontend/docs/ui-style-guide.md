# 闲鱼 AI 监控系统 UI 样式文档

## 1. 目标与问题分析

### 当前页面原始问题
- 组件体系不统一，手写按钮、表单、卡片较多，维护成本高。
- 信息密度较大但层次不稳定，页面扫描效率一般。
- 交互反馈依赖零散实现，加载、错误、确认操作缺少统一规范。
- 响应式布局主要依赖局部样式调整，缺乏系统性设计规则。

### 本次优化目标
- 统一切换到 `Element Plus` 作为 Vue 3 主组件库。
- 保持业务逻辑、接口入参和响应处理不变，仅重构视图层。
- 构建适合中后台的商务风视觉体系。
- 提升加载反馈、错误提示、确认操作和移动端可用性。

## 2. 组件映射规范

### 布局组件
- 页面骨架：`ElContainer` / `ElAside` / `ElHeader` / `ElMain`
- 分区布局：`ElRow` / `ElCol` / `ElSpace`
- 移动端导航：`ElDrawer`

### 信息展示组件
- 信息容器：`ElCard`
- 指标展示：`ElStatistic`
- 标签状态：`ElTag`
- 详情展示：`ElDescriptions`
- 时间线：`ElTimeline`
- 空状态：`ElEmpty`
- 提示信息：`ElAlert`

### 表单与操作组件
- 文本输入：`ElInput`
- 数值输入：`ElInputNumber`
- 选择器：`ElSelect` / `ElOption`
- 开关：`ElSwitch`
- 按钮：`ElButton`
- 确认弹窗：`ElMessageBox`
- 反馈消息：`ElMessage`
- 弹层详情：`ElDialog`

### 数据承载组件
- 商品列表：`ElTable`
- 图片展示：`ElImage`

## 3. 设计 Token 规范

### 颜色方案
- 品牌主色：`#409EFF`
- 成功色：`#67C23A`
- 警告色：`#E6A23C`
- 危险色：`#F56C6C`
- 主文本：`#1F2937`
- 常规文本：`#475569`
- 次级文本：`#64748B`
- 边框浅色：`#E5E7EB`
- 页面背景：浅灰蓝渐变 + 低透明网格纹理

### 圆角与阴影
- 基础圆角：`12px`
- 卡片圆角：`18px`
- 强调容器圆角：`24px`
- 统一阴影：`0 12px 40px rgba(15, 23, 42, 0.08)`

### 字体层级
- 页面主标题：`24px / 700`
- 分区标题：`18-20px / 600`
- 指标数值：`24-30px / 700`
- 正文：`14px`
- 辅助文本：`12-13px`

### 间距规则
- 基础单位：`8px`
- 组件内边距：`16px / 20px / 24px`
- 区块间距：`16px`
- 大区块留白：`20px+`

## 4. 响应式规范

### 断点策略
- `>= 1200px`：桌面端侧边导航常驻显示
- `< 1200px`：切换为 `ElDrawer` 抽屉导航
- `< 768px`：指标区和操作区自动折行，优先保证点击热区

### 响应式原则
- 重要操作按钮不隐藏，只换行或堆叠。
- 表格优先保留关键信息列，详细信息使用对话框承载。
- 长文案不强行并排，避免压缩导致可读性下降。

## 5. 反馈与状态规范

### 加载状态
- 页面级加载：`v-loading`
- 按钮级加载：`ElButton` 的 `loading`
- 图表空数据：`ElEmpty`

### 错误与成功反馈
- 成功提示：`ElMessage.success`
- 错误提示：`ElMessage.error`
- 风险提醒：`ElAlert`
- 高风险操作确认：`ElMessageBox.confirm`

## 6. 接口与视图边界

### 保持不变的内容
- `src/utils/api.js` 中接口路径和调用语义
- 页面中的数据流与核心业务逻辑
- 后端接口请求参数结构
- 保存配置时的 payload 结构

### 仅调整的内容
- 视图层组件
- 样式与布局
- 加载、错误、确认交互
- 移动端呈现方式

## 7. 接口回归测试规范

### 测试脚本
- 文件：`frontend/scripts/api-regression.mjs`
- 命令：`npm run test:api`

### 默认覆盖范围
- `GET /config`
- `POST /config`
- `GET /items`
- `GET /items/stats`
- `GET /items/hits`
- `GET /action/logs`
- `GET /monitor/status`
- `GET /monitor/history`
- `GET /auth/status`
- `GET /auth/accounts`

### 可选副作用测试
- 设置环境变量 `RUN_MUTATING_TESTS=true` 后执行：
  - `POST /monitor/start`
  - `POST /monitor/run-once`
  - `POST /monitor/stop`

### 跳过策略
- `POST /action` 默认跳过，因为需要真实商品数据且有业务副作用。

## 8. 后续扩展建议

- 增加暗色主题 `dark theme`
- 抽离统一状态标签组件与指标卡组件
- 接入 `Pinia` 管理全局状态与接口缓存
- 使用 `vite-plugin-style-import` 或按需引入方案进一步优化体积
