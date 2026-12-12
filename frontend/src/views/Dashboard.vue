<template>
  <div>
    <el-row :gutter="16">
      <el-col :xs="24" :xl="24">
        <div style="display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px;">
          <el-tag :type="monitorBusy ? 'success' : 'info'" round>
            {{ monitorStatusTagLabel }}
          </el-tag>
        </div>

        <el-card class="glass-card" shadow="hover" style="height: 100%;">
          <template #header>
            <div style="display: flex; align-items: center; justify-content: space-between;">
              <span class="section-title" style="font-size: 18px; margin: 0;">控制中心</span>
              <el-icon size="20"><Operation /></el-icon>
            </div>
          </template>

          <el-alert
            v-if="authWarningMessage"
            :title="authWarningMessage"
            type="warning"
            :closable="false"
            show-icon
            style="margin-bottom: 12px;"
          />

          <el-descriptions :column="1" border size="small">
            <el-descriptions-item label="当前状态">
              {{ monitorStateLabel }}
            </el-descriptions-item>
            <el-descriptions-item label="自动结束">
              {{ autoStopConfigLabel }}
            </el-descriptions-item>
            <el-descriptions-item label="预计结束">
              {{ monitorStatus.running ? formatTime(monitorExpectedEndAt) : '未启动' }}
            </el-descriptions-item>
            <el-descriptions-item label="剩余时长">
              {{ monitorStatus.running ? remainingRunDurationLabel : '未启动' }}
            </el-descriptions-item>
            <el-descriptions-item label="最近运行">
              {{ formatTime(monitorStatus.lastRunAt) }}
            </el-descriptions-item>
            <el-descriptions-item label="当前阶段">
              {{ livePhaseLabel }}
            </el-descriptions-item>
            <el-descriptions-item label="当前关键词">
              {{ liveKeywordLabel }}
            </el-descriptions-item>
            <el-descriptions-item label="本轮摘要">
              新增 {{ monitorSummary.newItems }} / 砍价 {{ monitorSummary.autoBargains }} / 锁单 {{ monitorSummary.autoLocks }}
            </el-descriptions-item>
          </el-descriptions>

          <el-alert
            v-if="monitorStatus.lastError"
            :title="monitorStatus.lastError"
            type="error"
            :closable="false"
            show-icon
            style="margin-top: 14px;"
          />
          <el-alert
            v-else-if="monitorBusy"
            :title="currentRunMessage"
            type="success"
            :closable="false"
            show-icon
            style="margin-top: 14px;"
          />
          <el-alert
            v-else-if="monitorConfig.monitorAutoStopMinutes > 0"
            :title="`已配置自动结束：启动后 ${monitorConfig.monitorAutoStopMinutes} 分钟自动停止，当前每轮翻页 ${monitorConfig.searchPageCount} 次。`"
            type="info"
            :closable="false"
            show-icon
            style="margin-top: 14px;"
          />

          <el-space wrap class="control-actions">
            <el-button :loading="loading" @click="refreshDashboard()">刷新数据</el-button>
            <el-button
              type="primary"
              :loading="runOnceLoading"
              :disabled="startMonitorLoading || stopMonitorLoading || monitorBusy"
              @click="runOnce"
            >
              执行一次轮询
            </el-button>
            <el-button
              v-if="!monitorBusy"
              type="success"
              :loading="startMonitorLoading"
              :disabled="runOnceLoading || stopMonitorLoading || monitorBusy"
              @click="startMonitor"
            >
              启动自动监控
            </el-button>
            <el-button
              v-else
              type="danger"
              :loading="stopMonitorLoading"
              :disabled="startMonitorLoading"
              @click="stopMonitor"
            >
              {{ runOnceActive ? '停止本次轮询' : '停止自动监控' }}
            </el-button>
          </el-space>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px;">
      <el-col :xs="24" :xl="24">
        <el-card class="glass-card" shadow="hover">
          <template #header>
            <div class="section-title" style="font-size: 18px;">监控大盘</div>
          </template>

          <el-row :gutter="16" class="dashboard-metric-grid">
            <el-col :xs="24" :sm="12" :xl="8" class="dashboard-metric-col">
              <el-card shadow="never" class="dashboard-metric-card">
                <div class="dashboard-metric-label">本轮规则</div>
                <div class="metric-value dashboard-metric-value">{{ rulesProgressValue }}</div>
                <div class="section-subtitle dashboard-metric-subtitle">{{ rulesProgressSubtitle }}</div>
              </el-card>
            </el-col>
            <el-col :xs="24" :sm="12" :xl="8" class="dashboard-metric-col">
              <el-card shadow="never" class="dashboard-metric-card">
                <div class="dashboard-metric-label">本轮抓取</div>
                <div class="metric-value dashboard-metric-value">{{ monitorSummary.itemsFetched }}</div>
                <div class="section-subtitle dashboard-metric-subtitle">最近一轮抓取量</div>
              </el-card>
            </el-col>
            <el-col :xs="24" :sm="12" :xl="8" class="dashboard-metric-col">
              <el-card shadow="never" class="dashboard-metric-card">
                <div class="dashboard-metric-label">本轮自动动作</div>
                <div class="metric-value dashboard-metric-value">{{ monitorSummary.autoBargains + monitorSummary.autoLocks }}</div>
                <div class="section-subtitle dashboard-metric-subtitle">自动砍价与锁单总数</div>
              </el-card>
            </el-col>
            <el-col :xs="24" :sm="12" :xl="8" class="dashboard-metric-col">
              <el-card shadow="never" class="dashboard-metric-card">
                <div class="dashboard-metric-head">
                  <div class="dashboard-metric-label">今日新增商品</div>
                  <el-icon class="dashboard-metric-icon"><DataAnalysis /></el-icon>
                </div>
                <div class="metric-value dashboard-metric-value">{{ stats.totalToday }}</div>
                <p class="section-subtitle dashboard-metric-subtitle">来源：今日首次入库商品数</p>
              </el-card>
            </el-col>
            <el-col :xs="24" :sm="12" :xl="8" class="dashboard-metric-col">
              <el-card shadow="never" class="dashboard-metric-card dashboard-metric-card--success">
                <div class="dashboard-metric-head">
                  <div class="dashboard-metric-label">累计 AI 命中</div>
                  <el-icon class="dashboard-metric-icon dashboard-metric-icon--success"><Aim /></el-icon>
                </div>
                <div class="metric-value dashboard-metric-value dashboard-metric-value--success">{{ stats.matched }}</div>
                <p class="section-subtitle dashboard-metric-subtitle">来源：AI 命中日志去重统计</p>
              </el-card>
            </el-col>
            <el-col :xs="24" :sm="12" :xl="8" class="dashboard-metric-col">
              <el-card shadow="never" class="dashboard-metric-card dashboard-metric-card--danger">
                <div class="dashboard-metric-head">
                  <div class="dashboard-metric-label">累计锁单成功</div>
                  <el-icon class="dashboard-metric-icon dashboard-metric-icon--danger"><Select /></el-icon>
                </div>
                <div class="metric-value dashboard-metric-value dashboard-metric-value--danger">{{ stats.locked }}</div>
                <p class="section-subtitle dashboard-metric-subtitle">来源：成功锁单日志去重统计</p>
              </el-card>
            </el-col>
          </el-row>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px;">
      <el-col :xs="24" :lg="24">
        <el-card class="glass-card" shadow="hover">
          <template #header>
            <div style="display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap;">
              <div>
                <div class="section-title" style="font-size: 18px;">趋势分析</div>
                <div class="section-subtitle">展示最近轮询的抓取量、AI 命中率和锁单率变化，用于评估规则质量和转化效率。</div>
              </div>
              <el-space wrap>
                <el-tag type="primary" effect="light">抓取量</el-tag>
                <el-tag type="success" effect="light">AI 命中率</el-tag>
                <el-tag type="danger" effect="light">锁单率</el-tag>
              </el-space>
            </div>
          </template>

          <el-row :gutter="16">
            <el-col :xs="24" :xl="18">
              <div v-if="trendPoints.length" style="height: 360px;">
                <TrendChart :option="trendChartOption" />
              </div>
              <el-empty v-else description="暂无趋势数据，执行几轮监控后这里会自动展示曲线。" />
            </el-col>
            <el-col :xs="24" :xl="6">
              <el-space direction="vertical" fill style="width: 100%;">
                <el-card shadow="never">
                  <div style="font-size: 12px; color: #94a3b8;">最近抓取量</div>
                  <div class="metric-value" style="margin-top: 10px;">{{ trendSummary.latestFetched }}</div>
                  <div class="section-subtitle" style="margin-top: 6px;">最近一轮抓取量</div>
                </el-card>
                <el-card shadow="never">
                  <div style="font-size: 12px; color: #94a3b8;">最近命中率</div>
                  <div class="metric-value" style="margin-top: 10px; color: #67c23a;">{{ trendSummary.latestHitRate }}%</div>
                  <div class="section-subtitle" style="margin-top: 6px;">最近一轮 AI 命中率</div>
                </el-card>
                <el-card shadow="never">
                  <div style="font-size: 12px; color: #94a3b8;">平均锁单率</div>
                  <div class="metric-value" style="margin-top: 10px; color: #f56c6c;">{{ trendSummary.averageLockRate }}%</div>
                  <div class="section-subtitle" style="margin-top: 6px;">近几轮平均锁单率</div>
                </el-card>
              </el-space>
            </el-col>
          </el-row>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px;">
      <el-col :xs="24" :xl="8">
        <el-card class="glass-card" shadow="hover">
            <template #header>
              <div style="display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap;">
                <div>
                <div class="section-title" style="font-size: 18px;">最近操作</div>
                <div class="section-subtitle">追踪砍价、锁单和通知行为。</div>
              </div>
              <el-button
                v-if="actionLogs.length > collapsedActionLimit"
                text
                type="primary"
                @click="actionLogsExpanded = !actionLogsExpanded"
              >
                {{ actionLogsExpanded ? '收起操作' : `展开全部 (${actionLogs.length})` }}
              </el-button>
            </div>
          </template>

          <el-alert
            v-if="dashboardLoadFailed"
            title="数据刷新失败，已保留上一次成功加载的数据。"
            type="warning"
            :closable="false"
            show-icon
            style="margin-bottom: 16px;"
          />

          <el-empty v-if="!actionLogs.length" description="暂无操作记录" />
          <el-timeline v-else class="dashboard-timeline">
            <el-timeline-item
              v-for="log in visibleActionLogs"
              :key="log.id"
              :timestamp="formatTime(log.createdAt)"
              :type="log.status === 'success' ? 'success' : 'danger'"
            >
              <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px;">
                <strong>{{ actionLabel(log.actionType) }}</strong>
                <el-tag :type="log.status === 'success' ? 'success' : 'danger'" size="small">
                  {{ log.status === 'success' ? '成功' : '失败' }}
                </el-tag>
              </div>
              <div style="margin-top: 6px; font-size: 13px; line-height: 1.7; color: #64748b;">{{ log.message }}</div>
            </el-timeline-item>
          </el-timeline>
          <div
            v-if="actionLogs.length > collapsedActionLimit"
            style="margin-top: 12px; text-align: center;"
          >
            <el-button text type="primary" @click="actionLogsExpanded = !actionLogsExpanded">
              {{ actionLogsExpanded ? '收起最近操作' : '查看更多最近操作' }}
            </el-button>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :xl="16">
        <el-card class="glass-card" shadow="hover">
          <template #header>
            <div style="display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap;">
              <div>
                <div class="section-title" style="font-size: 18px;">轮询历史</div>
                <div class="section-subtitle">关注每轮抓取质量和异常情况。</div>
              </div>
              <el-button text type="primary" @click="historyExpanded = !historyExpanded">
                {{ historyExpanded ? '收起历史' : `展开全部 (${monitorHistory.length})` }}
              </el-button>
            </div>
          </template>

          <el-empty v-if="!monitorHistory.length" description="暂无轮询历史" />
          <el-timeline v-else class="dashboard-timeline">
            <el-timeline-item
              v-for="run in visibleMonitorHistory"
              :key="run.id"
              :timestamp="formatTime(run.finishedAt || run.startedAt)"
              :type="run.errorMessage ? 'danger' : 'primary'"
            >
              <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px;">
                <strong>{{ run.status }}</strong>
                <el-tag size="small" :type="run.errorMessage ? 'danger' : 'info'">规则 {{ run.rulesChecked }}</el-tag>
              </div>
              <div style="margin-top: 6px; font-size: 13px; color: #64748b;">
                新增 {{ run.newItems }}，砍价 {{ run.autoBargains }}，锁单 {{ run.autoLocks }}
              </div>
              <div v-if="run.ruleStats?.length" style="margin-top: 10px; display: flex; flex-wrap: wrap; gap: 8px;">
                <el-tag
                  v-for="rule in run.ruleStats"
                  :key="`${run.id}-${rule.keyword}`"
                  size="small"
                  effect="plain"
                  style="height: auto; white-space: normal; line-height: 1.6; padding-top: 4px; padding-bottom: 4px;"
                >
                  {{ formatRuleHistoryTag(rule) }}
                </el-tag>
              </div>
              <div v-if="run.errorMessage" style="margin-top: 6px; font-size: 12px; color: #f56c6c;">
                {{ run.errorMessage }}
              </div>
            </el-timeline-item>
          </el-timeline>
          <div
            v-if="monitorHistory.length > collapsedHistoryLimit"
            style="margin-top: 12px; text-align: center;"
          >
            <el-button text type="primary" @click="historyExpanded = !historyExpanded">
              {{ historyExpanded ? '收起历史' : '查看更多轮询记录' }}
            </el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Aim,
  DataAnalysis,
  Operation,
  Select
} from '@element-plus/icons-vue'
import { actionService, authService, configService, itemService, monitorService } from '../utils/api'

const TrendChart = defineAsyncComponent(() => import('../components/TrendChart.vue'))

const actionLogs = ref([])
const monitorHistory = ref([])
const hitLogs = ref([])
const hitSource = ref('logs')
const authStatus = ref(null)
const monitorConfig = ref({
  interval: 5,
  searchPageCount: 10,
  monitorAutoStopMinutes: 0
})
const loading = ref(false)
const runOnceLoading = ref(false)
const startMonitorLoading = ref(false)
const stopMonitorLoading = ref(false)
const liveRefreshing = ref(false)
const pollTimer = ref(null)
const countdownTimer = ref(null)
const runtimeNow = ref(Date.now())
const dashboardLoadFailed = ref(false)
const actionLogsExpanded = ref(false)
const historyExpanded = ref(false)
const collapsedActionLimit = 4
const collapsedHistoryLimit = 4

const stats = ref({
  totalToday: 0,
  matched: 0,
  bargained: 0,
  locked: 0,
  ignored: 0
})

const monitorStatus = ref({
  running: false,
  busy: false,
  runOnceActive: false,
  lastRunAt: null,
  lastError: null,
  summary: {},
  liveProgress: {}
})

const liveProgress = computed(() => monitorStatus.value.liveProgress || {})
const runOnceActive = computed(() => Boolean(monitorStatus.value.runOnceActive))
const monitorBusy = computed(() => Boolean(monitorStatus.value.busy || monitorStatus.value.running || runOnceActive.value))
const liveProgressActive = computed(() => Boolean(liveProgress.value.active))
const monitorStatusTagLabel = computed(() => {
  if (monitorStatus.value.running) return '监控运行中'
  if (runOnceActive.value) return '单次轮询中'
  return '监控已暂停'
})
const monitorStateLabel = computed(() => {
  if (monitorStatus.value.running) return '自动监控已开启'
  if (runOnceActive.value) return '正在执行一次轮询'
  return '等待手动启动'
})
const summarySource = computed(() => (
  liveProgressActive.value ? liveProgress.value : (monitorStatus.value.summary || {})
))
const monitorSummary = computed(() => ({
  rulesChecked: summarySource.value?.rulesChecked || summarySource.value?.totalRules || 0,
  itemsFetched: summarySource.value?.itemsFetched || 0,
  newItems: summarySource.value?.newItems || 0,
  autoBargains: summarySource.value?.autoBargains || 0,
  autoLocks: summarySource.value?.autoLocks || 0
}))
const livePhaseLabel = computed(() => {
  const phase = liveProgress.value?.phase || 'idle'
  const phaseMap = {
    idle: '空闲',
    waiting: '等待首轮',
    starting: '正在启动',
    preparing: '准备规则',
    refreshing: '抓取中',
    refreshed: '已完成当前规则抓取',
    acting: '执行自动动作',
    notifying: '发送飞书通知',
    halted: '动作已中断',
    completed: '本轮已完成',
    no_rules: '无可用规则',
    stopped: '已停止',
    failed: '执行失败'
  }
  return phaseMap[phase] || '运行中'
})
const liveKeywordLabel = computed(() => {
  const keyword = String(liveProgress.value?.currentKeyword || '').trim()
  if (keyword) return keyword
  return monitorBusy.value ? '等待下一步' : '无'
})
const rulesProgressValue = computed(() => {
  const total = Number(liveProgress.value?.totalRules || 0)
  if (!liveProgressActive.value || total <= 0) {
    return monitorSummary.value.rulesChecked
  }
  const processed = Number(liveProgress.value?.processedRules || 0)
  return `${processed}/${total}`
})
const rulesProgressSubtitle = computed(() => {
  if (!liveProgressActive.value) {
    return '最近一轮参与比对的规则数'
  }
  const total = Number(liveProgress.value?.totalRules || 0)
  return total > 0 ? '当前轮已完成规则数 / 总规则数' : '当前轮规则进度'
})
const autoStopConfigLabel = computed(() => (
  monitorConfig.value.monitorAutoStopMinutes > 0
    ? `${monitorConfig.value.monitorAutoStopMinutes} 分钟后自动结束`
    : '不自动结束'
))
const monitorStartedAtTimestamp = computed(() => {
  if (!monitorStatus.value.startedAt) return 0
  const parsed = new Date(monitorStatus.value.startedAt).getTime()
  return Number.isFinite(parsed) ? parsed : 0
})
const monitorExpectedEndAt = computed(() => {
  if (!monitorStatus.value.running || !monitorStartedAtTimestamp.value) return null
  if (monitorConfig.value.monitorAutoStopMinutes <= 0) return null
  return new Date(monitorStartedAtTimestamp.value + monitorConfig.value.monitorAutoStopMinutes * 60 * 1000).toISOString()
})
const remainingRunMs = computed(() => {
  if (!monitorStatus.value.running || !monitorExpectedEndAt.value) return 0
  return Math.max(0, new Date(monitorExpectedEndAt.value).getTime() - runtimeNow.value)
})
const remainingRunDurationLabel = computed(() => formatDuration(remainingRunMs.value))
const currentRun = computed(() => monitorHistory.value.find(run => run.status === 'running') || null)
const currentRunMessage = computed(() => {
  if (runOnceActive.value && liveProgressActive.value) {
    const processed = Number(liveProgress.value?.processedRules || 0)
    const total = Number(liveProgress.value?.totalRules || 0)
    const progressLabel = total > 0 ? `${processed}/${total}` : '--'
    const keyword = String(liveProgress.value?.currentKeyword || '').trim()
    const keywordText = keyword ? `，当前关键词：${keyword}` : ''
    return `单次轮询执行中，当前阶段：${livePhaseLabel.value}，规则进度：${progressLabel}${keywordText}`
  }
  if (monitorStatus.value.running && liveProgressActive.value) {
    const processed = Number(liveProgress.value?.processedRules || 0)
    const total = Number(liveProgress.value?.totalRules || 0)
    const progressLabel = total > 0 ? `${processed}/${total}` : '--'
    const keyword = String(liveProgress.value?.currentKeyword || '').trim()
    const keywordText = keyword ? `，当前关键词：${keyword}` : ''
    return `自动监控运行中，当前阶段：${livePhaseLabel.value}，规则进度：${progressLabel}${keywordText}，剩余 ${remainingRunDurationLabel.value}`
  }
  if (!currentRun.value) {
    return monitorStatus.value.lastRunAt
      ? `自动监控已开启，最近完成时间：${formatTime(monitorStatus.value.lastRunAt)}，剩余运行时长：${remainingRunDurationLabel.value}`
      : `自动监控已开启，正在等待首轮抓取完成，剩余运行时长：${remainingRunDurationLabel.value}`
  }
  return `自动监控运行中，本轮开始于 ${formatTime(currentRun.value.startedAt)}，预计 ${formatTime(monitorExpectedEndAt.value)} 自动结束，剩余 ${remainingRunDurationLabel.value}`
})
const visibleMonitorHistory = computed(() => (
  historyExpanded.value ? monitorHistory.value : monitorHistory.value.slice(0, collapsedHistoryLimit)
))
const visibleActionLogs = computed(() => (
  actionLogsExpanded.value ? actionLogs.value : actionLogs.value.slice(0, collapsedActionLimit)
))

const authWarningMessage = computed(() => {
  if (!authStatus.value) return ''
  if (authStatus.value.activeAccount?.looksUsable) return ''
  if (authStatus.value.activeAccount) {
    return `当前账号“${authStatus.value.activeAccount.name}”未在闲鱼网页端真正登录成功，请前往账号中心重新登录后再启动自动监控。`
  }
  return authStatus.value.authFileError || '未检测到可用登录态，请前往账号中心添加并登录闲鱼账号，否则自动监控无法实际抓取数据。'
})

const normalizeErrorMessage = (error, fallback) => error?.response?.data?.detail || error?.message || fallback

const getSettledValue = (result, fallback = null) => (
  result?.status === 'fulfilled' ? result.value : fallback
)

const fetchDashboardSnapshot = async () => {
  const results = await Promise.allSettled([
    configService.getConfig(),
    monitorService.getStatus(),
    itemService.getStats(),
    actionService.getLogs(20),
    monitorService.getHistory(12),
    itemService.getHits(200),
    authService.getStatus()
  ])

  return {
    config: getSettledValue(results[0]),
    status: getSettledValue(results[1]),
    stats: getSettledValue(results[2]),
    logs: getSettledValue(results[3]),
    history: getSettledValue(results[4]),
    hits: getSettledValue(results[5]),
    auth: getSettledValue(results[6]),
    hasCriticalFailure: results[0].status === 'rejected' && results[1].status === 'rejected',
    hasAnyFailure: results.some(result => result.status === 'rejected')
  }
}

const applyDashboardSnapshot = (snapshot) => {
  if (snapshot.config) {
    monitorConfig.value = {
      interval: Number(snapshot.config?.globalSettings?.interval) || 5,
      searchPageCount: Number(snapshot.config?.globalSettings?.searchPageCount) || 0,
      monitorAutoStopMinutes: Number(snapshot.config?.globalSettings?.monitorAutoStopMinutes) || 0
    }
  }
  if (snapshot.status) {
    monitorStatus.value = snapshot.status
  }
  if (snapshot.stats) {
    stats.value = snapshot.stats
  }
  if (Array.isArray(snapshot.logs)) {
    actionLogs.value = snapshot.logs
  }
  if (Array.isArray(snapshot.history)) {
    monitorHistory.value = snapshot.history
  }
  if (Array.isArray(snapshot.hits)) {
    hitLogs.value = snapshot.hits
    hitSource.value = 'logs'
  } else if (snapshot.hits === null) {
    hitSource.value = 'fallback'
  }
  if (snapshot.auth) {
    authStatus.value = snapshot.auth
  }
}

const formatAxisTime = (value) => {
  if (!value) return '--'
  return new Date(value).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).replace(',', '\n')
}

const formatTime = (value) => {
  if (!value) return '暂无'
  return new Date(value).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

const formatDuration = (ms) => {
  if (!ms || ms <= 0) return '不足 1 秒'
  const totalSeconds = Math.max(0, Math.ceil(ms / 1000))
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  if (hours > 0) {
    return `${hours}小时 ${String(minutes).padStart(2, '0')}分 ${String(seconds).padStart(2, '0')}秒`
  }
  if (minutes > 0) {
    return `${minutes}分 ${String(seconds).padStart(2, '0')}秒`
  }
  return `${seconds}秒`
}

const formatRuleHistoryTag = (rule) => {
  const keyword = rule?.keyword || '未命名规则'
  const fetched = Number(rule?.fetched || 0)
  const matched = Number(rule?.matched || 0)
  const newItems = Number(rule?.new || 0)
  const filtered = Number(rule?.filtered || 0)
  return `${keyword} · 抓取 ${fetched} / 命中 ${matched} / 新增 ${newItems} / 过滤 ${filtered}`
}

const toPercent = (value) => {
  if (!Number.isFinite(value)) return 0
  return Number(Math.max(0, Math.min(100, value)).toFixed(1))
}

const actionLabel = (type) => ({
  bargain: '砍价',
  lock: '锁单',
  notify: '通知',
  ignore: '忽略'
}[type] || type)

const trendPoints = computed(() => {
  const orderedRuns = [...monitorHistory.value]
    .filter(run => run.startedAt)
    .slice(0, 8)
    .sort((a, b) => new Date(a.startedAt).getTime() - new Date(b.startedAt).getTime())

  return orderedRuns.map((run, index) => {
    const start = new Date(run.startedAt).getTime()
    const nextStart = orderedRuns[index + 1]?.startedAt ? new Date(orderedRuns[index + 1].startedAt).getTime() : null
    const finished = run.finishedAt ? new Date(run.finishedAt).getTime() : null
    const end = nextStart ?? finished ?? start + 5 * 60 * 1000

    const matchedHits = hitLogs.value.reduce((count, log) => {
      if (!log.createdAt) return count
      const current = new Date(log.createdAt).getTime()
      return current >= start && current < end ? count + 1 : count
    }, 0)

    const fetched = Number(run.itemsFetched || 0)
    const locks = Number(run.autoLocks || 0)
    const estimatedHits = hitSource.value === 'logs' ? matchedHits : Number(run.newItems || 0)

    return {
      label: formatAxisTime(run.finishedAt || run.startedAt),
      fetched,
      hitRate: fetched ? toPercent((estimatedHits / fetched) * 100) : 0,
      lockRate: fetched ? toPercent((locks / fetched) * 100) : 0
    }
  })
})

const trendSummary = computed(() => {
  const latest = trendPoints.value.at(-1)
  const averageLockRate = trendPoints.value.length
    ? toPercent(trendPoints.value.reduce((sum, item) => sum + item.lockRate, 0) / trendPoints.value.length)
    : 0

  return {
    latestFetched: latest?.fetched ?? 0,
    latestHitRate: latest?.hitRate ?? 0,
    averageLockRate
  }
})

const trendChartOption = computed(() => ({
  backgroundColor: 'transparent',
  grid: {
    left: 12,
    right: 12,
    top: 40,
    bottom: 10,
    containLabel: true
  },
  legend: {
    top: 0,
    textStyle: {
      color: '#64748b',
      fontSize: 12
    }
  },
  tooltip: {
    trigger: 'axis',
    backgroundColor: 'rgba(31, 45, 61, 0.94)',
    borderWidth: 0,
    textStyle: {
      color: '#f8fafc'
    }
  },
  xAxis: {
    type: 'category',
    data: trendPoints.value.map(item => item.label),
    axisLabel: {
      color: '#94a3b8',
      fontSize: 11,
      lineHeight: 16,
      interval: 0
    },
    axisLine: {
      lineStyle: {
        color: '#e5e7eb'
      }
    }
  },
  yAxis: [
    {
      type: 'value',
      name: '抓取量',
      nameTextStyle: {
        color: '#94a3b8'
      },
      axisLabel: {
        color: '#94a3b8'
      },
      splitLine: {
        lineStyle: {
          color: '#eef2f7',
          type: 'dashed'
        }
      }
    },
    {
      type: 'value',
      name: '比率',
      min: 0,
      max: 100,
      axisLabel: {
        color: '#94a3b8',
        formatter: '{value}%'
      },
      splitLine: { show: false }
    }
  ],
  series: [
    {
      name: '抓取量',
      type: 'bar',
      barMaxWidth: 28,
      data: trendPoints.value.map(item => item.fetched),
      itemStyle: {
        color: '#409eff',
        borderRadius: [10, 10, 0, 0]
      }
    },
    {
      name: 'AI 命中率',
      type: 'line',
      yAxisIndex: 1,
      smooth: true,
      symbolSize: 8,
      data: trendPoints.value.map(item => item.hitRate),
      itemStyle: { color: '#67c23a' },
      lineStyle: { width: 3, color: '#67c23a' },
      areaStyle: { color: 'rgba(103, 194, 58, 0.12)' }
    },
    {
      name: '锁单率',
      type: 'line',
      yAxisIndex: 1,
      smooth: true,
      symbolSize: 8,
      data: trendPoints.value.map(item => item.lockRate),
      itemStyle: { color: '#f56c6c' },
      lineStyle: { width: 3, color: '#f56c6c' }
    }
  ]
}))

const refreshDashboard = async ({ silent = false } = {}) => {
  loading.value = true
  try {
    const snapshot = await fetchDashboardSnapshot()
    applyDashboardSnapshot(snapshot)
    dashboardLoadFailed.value = snapshot.hasCriticalFailure
    if (snapshot.hasCriticalFailure && !silent) {
      ElMessage.error('仪表盘核心数据加载失败，请检查后端服务')
    }
  } catch (error) {
    console.error('获取仪表盘数据失败:', error)
    dashboardLoadFailed.value = true
    if (!silent) {
      ElMessage.error(normalizeErrorMessage(error, '仪表盘数据加载失败，请检查后端服务'))
    }
  } finally {
    loading.value = false
  }
}

const refreshLiveSections = async () => {
  if (liveRefreshing.value) {
    return
  }
  liveRefreshing.value = true
  try {
    const snapshot = await fetchDashboardSnapshot()
    applyDashboardSnapshot(snapshot)
    dashboardLoadFailed.value = snapshot.hasCriticalFailure
  } catch (error) {
    console.error('刷新监控状态失败:', error)
  } finally {
    liveRefreshing.value = false
  }
}

const startMonitor = async () => {
  startMonitorLoading.value = true
  try {
    const res = await monitorService.start()
    ElMessage.success(res?.message || '监控已启动')
    await refreshDashboard({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '启动监控失败，请检查后端服务'))
  } finally {
    startMonitorLoading.value = false
  }
}

const stopMonitor = async () => {
  try {
    await ElMessageBox.confirm(
      runOnceActive.value
        ? '停止后将中断本次单次轮询和当前自动动作执行，是否继续？'
        : '停止后将暂停自动轮询和自动动作执行，是否继续？',
      runOnceActive.value ? '停止本次轮询' : '停止监控',
      {
      type: 'warning'
      }
    )
  } catch {
    return
  }

  stopMonitorLoading.value = true
  try {
    const res = await monitorService.stop()
    ElMessage.success(res?.message || '监控已停止')
    await refreshDashboard({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '停止监控失败，请检查后端服务'))
  } finally {
    stopMonitorLoading.value = false
  }
}

const runOnce = async () => {
  runOnceLoading.value = true
  try {
    const res = await monitorService.runOnce()
    ElMessage.success(res?.message || '已开始执行一次轮询')
    await refreshDashboard({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '执行轮询失败，请检查规则、登录态或后端日志'))
  } finally {
    runOnceLoading.value = false
  }
}

onMounted(async () => {
  await refreshDashboard()
  countdownTimer.value = window.setInterval(() => {
    runtimeNow.value = Date.now()
  }, 1000)
  pollTimer.value = window.setInterval(() => {
    refreshLiveSections()
  }, 5000)
})

onUnmounted(() => {
  if (countdownTimer.value) {
    window.clearInterval(countdownTimer.value)
  }
  if (pollTimer.value) {
    window.clearInterval(pollTimer.value)
  }
})
</script>

<style scoped>
.control-actions {
  margin-top: 16px;
}

.dashboard-metric-grid {
  margin-top: -8px;
}

.dashboard-metric-col {
  margin-top: 16px;
}

.dashboard-metric-card {
  height: 100%;
  border-radius: 18px;
  border: 1px solid rgba(148, 163, 184, 0.18);
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.92) 0%, rgba(248, 250, 252, 0.96) 100%);
}

.dashboard-metric-card :deep(.el-card__body) {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 142px;
  padding: 18px 20px;
}

.dashboard-metric-card--success {
  border-color: rgba(103, 194, 58, 0.18);
}

.dashboard-metric-card--danger {
  border-color: rgba(245, 108, 108, 0.2);
}

.dashboard-metric-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.dashboard-metric-label {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.4;
  color: #64748b;
}

.dashboard-metric-icon {
  font-size: 18px;
  color: #409eff;
}

.dashboard-metric-icon--success {
  color: #67c23a;
}

.dashboard-metric-icon--danger {
  color: #f56c6c;
}

.dashboard-metric-value {
  margin-top: 4px;
  font-size: 30px;
  line-height: 1.15;
}

.dashboard-metric-value--success {
  color: #67c23a;
}

.dashboard-metric-value--danger {
  color: #f56c6c;
}

.dashboard-metric-subtitle {
  margin-top: auto;
  margin-bottom: 0;
  font-size: 13px;
  line-height: 1.6;
}
</style>
