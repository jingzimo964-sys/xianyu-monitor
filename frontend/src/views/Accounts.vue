<template>
  <div>
    <el-row :gutter="16">
      <el-col :xs="24" :xl="24">
        <el-card class="glass-card" shadow="hover">
          <div style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap;">
            <div style="max-width: 760px;">
              <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                <el-tag type="primary" round>账号管理中心</el-tag>
                <el-tag type="success" effect="light" round>多账号登录态管理</el-tag>
              </div>
              <h2 class="section-title" style="margin-top: 16px;">闲鱼账号中心</h2>
              <p class="section-subtitle">
                在系统内发起闲鱼登录、自动保存登录态、管理多账号、定期检测 Cookie 有效性，并支持手动激活或轮换抓取账号。
              </p>
            </div>

            <el-space wrap>
              <el-button type="primary" @click="openAddAccountDialog">
                <el-icon><Plus /></el-icon>
                添加账号
              </el-button>
              <el-button @click="checkAllAccounts" :loading="checkingAll">
                <el-icon><Refresh /></el-icon>
                深度检测全部
              </el-button>
              <el-button @click="rotateAccounts" :loading="rotatingAccounts">
                <el-icon><Switch /></el-icon>
                轮换账号
              </el-button>
            </el-space>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px;">
      <el-col :xs="24" :xl="24">
        <el-card class="glass-card" shadow="hover" v-loading="loading">
          <template #header>
            <div style="display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap;">
              <div>
                <div class="section-title" style="font-size: 18px;">账号列表</div>
                <div class="section-subtitle">展示账号名、激活状态、Cookie 情况、网页登录态、风险提示与最近检测结果。</div>
              </div>
              <el-tag type="info" effect="plain">共 {{ accounts.length }} 个账号</el-tag>
            </div>
          </template>

          <el-empty v-if="!accounts.length" description="暂无账号，点击“添加账号”开始登录。" />

          <el-table v-else :data="accounts" stripe table-layout="auto">
            <el-table-column label="账号" min-width="180">
              <template #default="{ row }">
                <div class="account-cell">
                  <el-avatar class="account-avatar">{{ row.name.slice(0, 1).toUpperCase() }}</el-avatar>
                  <div class="account-meta">
                    <div style="font-weight: 600; color: #1f2937;">{{ row.name }}</div>
                    <div style="font-size: 12px; color: #94a3b8;">创建于 {{ formatTime(row.createdAt) }}</div>
                  </div>
                </div>
              </template>
            </el-table-column>

            <el-table-column label="激活状态" width="110" align="center">
              <template #default="{ row }">
                <el-tag :type="row.isActive ? 'success' : 'info'">{{ row.isActive ? '使用中' : '未激活' }}</el-tag>
              </template>
            </el-table-column>

            <el-table-column label="Cookie" width="110" align="center">
              <template #default="{ row }">
                <el-tag :type="row.hasCookie ? 'success' : 'warning'" effect="light">
                  {{ row.hasCookie ? `${row.cookieCount} 个` : '缺失' }}
                </el-tag>
              </template>
            </el-table-column>

            <el-table-column label="网页状态" width="140" align="center">
              <template #default="{ row }">
                <el-tag :type="statusTagType(row.loginStatus)">{{ statusText(row.loginStatus) }}</el-tag>
              </template>
            </el-table-column>

            <el-table-column label="风险" width="110" align="center">
              <template #default="{ row }">
                <el-tag :type="riskTagType(row.riskLevel)" effect="light">{{ riskText(row.riskLevel) }}</el-tag>
              </template>
            </el-table-column>

            <el-table-column label="最近使用" width="170">
              <template #default="{ row }">{{ formatTime(row.lastUsed) }}</template>
            </el-table-column>

            <el-table-column label="最近检测" width="170">
              <template #default="{ row }">{{ formatTime(row.lastCheckedAt) }}</template>
            </el-table-column>

            <el-table-column label="飞书绑定" width="140" align="center">
              <template #default="{ row }">
                <div v-if="row.feishuBound" style="color: #10b981; font-size: 12px; display: flex; align-items: center; justify-content: center; gap: 4px;">
                  <el-icon><Check /></el-icon> {{ row.feishuUser }}
                </div>
                <el-tag v-else-if="row.feishuBindPending" type="info" size="small">绑定中</el-tag>
                <el-tag v-else type="info" effect="plain" size="small">未绑定</el-tag>
              </template>
            </el-table-column>

            <el-table-column label="检测说明" min-width="260">
              <template #default="{ row }">{{ row.statusMessage || '暂无' }}</template>
            </el-table-column>

            <el-table-column label="操作" min-width="420" fixed="right">
              <template #default="{ row }">
                <el-space wrap>
                  <el-button
                    v-if="!row.feishuBound"
                    size="small"
                    type="primary"
                    plain
                    :loading="rowActionLoading === `request-bind-${row.id}`"
                    @click="requestFeishuBind(row)"
                  >
                    发起飞书绑定
                  </el-button>
                  <el-button
                    v-else
                    size="small"
                    type="warning"
                    plain
                    :loading="rowActionLoading === `unbind-${row.id}`"
                    @click="unbindFeishu(row)"
                  >
                    解绑飞书
                  </el-button>
                  <el-button
                    size="small"
                    type="warning"
                    plain
                    :loading="rowActionLoading === `relogin-${row.id}`"
                    @click="reloginAccount(row)"
                  >
                    重新登录
                  </el-button>
                  <el-button
                    size="small"
                    type="primary"
                    plain
                    :disabled="row.isActive"
                    :loading="rowActionLoading === `activate-${row.id}`"
                    @click="activateAccount(row)"
                  >
                    激活
                  </el-button>
                  <el-button
                    size="small"
                    :disabled="!row.isActive"
                    :loading="rowActionLoading === `deactivate-${row.id}`"
                    @click="deactivateAccount(row)"
                  >
                    停用
                  </el-button>
                  <el-button
                    size="small"
                    type="success"
                    plain
                    :loading="rowActionLoading === `check-${row.id}`"
                    @click="checkAccount(row)"
                  >
                    检测
                  </el-button>
                  <el-button
                    size="small"
                    type="danger"
                    plain
                    :loading="rowActionLoading === `delete-${row.id}`"
                    @click="deleteAccount(row)"
                  >
                    删除
                  </el-button>
                </el-space>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px;">
      <el-col :xs="24" :xl="8">
        <el-card class="glass-card" shadow="hover" v-loading="loading">
          <template #header>
            <div>
              <div class="section-title" style="font-size: 18px;">登录态概览</div>
              <div class="section-subtitle">展示本地登录态文件和当前激活账号状态。</div>
            </div>
          </template>

          <el-alert
            :title="authStatus?.authFileUsable ? '已检测到可用 auth.json，可作为兜底导入源。' : '当前未检测到可用 auth.json，建议通过“添加账号”完成系统内登录。'"
            :type="authStatus?.authFileUsable ? 'success' : 'warning'"
            :closable="false"
            show-icon
          />

          <el-alert
            v-if="activeAccountStatusAlert"
            :title="activeAccountStatusAlert"
            type="error"
            :closable="false"
            show-icon
            style="margin-top: 12px;"
          />

          <el-alert
            v-if="monitorHaltAlert"
            :title="monitorHaltAlert"
            type="warning"
            :closable="false"
            show-icon
            style="margin-top: 12px;"
          />

          <el-descriptions :column="1" border style="margin-top: 16px;">
            <el-descriptions-item label="登录态文件">{{ authStatus?.authFile || '暂无' }}</el-descriptions-item>
            <el-descriptions-item label="文件检测结果">
              {{ authStatus?.authFileError || '正常' }}
            </el-descriptions-item>
            <el-descriptions-item label="当前激活账号">
              {{ activeAccount?.name || '暂无' }}
            </el-descriptions-item>
            <el-descriptions-item label="账号状态">
              <el-tag :type="statusTagType(activeAccount?.loginStatus)">{{ statusText(activeAccount?.loginStatus) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="风险状态">
              <el-tag :type="riskTagType(activeAccount?.riskLevel)">{{ riskText(activeAccount?.riskLevel) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="检测说明">
              {{ activeAccount?.statusMessage || '暂无' }}
            </el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>

      <el-col :xs="24" :xl="16">
        <el-card class="glass-card" shadow="hover" v-loading="loading">
          <template #header>
            <div>
              <div class="section-title" style="font-size: 18px;">运行日志</div>
              <div class="section-subtitle">查看账号检测、搜索抓取与锁单动作的最近日志。</div>
            </div>
          </template>

          <el-space wrap style="margin-bottom: 12px;">
            <el-radio-group v-model="activeLogName" size="small" @change="loadLogs">
              <el-radio-button label="monitor">监控</el-radio-button>
              <el-radio-button label="crawler">抓取/动作</el-radio-button>
              <el-radio-button label="api">接口</el-radio-button>
              <el-radio-button label="app">系统</el-radio-button>
            </el-radio-group>
            <el-button size="small" :loading="logsLoading" @click="loadLogs">
              <el-icon><Refresh /></el-icon>
              刷新日志
            </el-button>
          </el-space>

          <pre class="log-viewer">{{ logLines.length ? logLines.join('\n') : '暂无日志' }}</pre>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="addAccountDialogVisible" title="添加账号" width="min(92vw, 560px)">
      <el-form label-position="top">
        <el-form-item label="账号名称">
          <el-input v-model="newAccountForm.name" placeholder="例如：主号 / 备用号 A" maxlength="30" show-word-limit />
        </el-form-item>
        <el-form-item>
          <el-switch v-model="newAccountForm.activateAfterLogin" inline-prompt active-text="登录后激活" inactive-text="仅保存" />
        </el-form-item>
      </el-form>

      <el-alert
        title="系统会在本机打开一个闲鱼登录窗口，请在弹出的浏览器中完成扫码或账号登录。"
        type="info"
        :closable="false"
        show-icon
      />

      <template #footer>
        <el-space>
          <el-button @click="addAccountDialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="creatingSession" @click="startAddAccountSession">开始登录</el-button>
        </el-space>
      </template>
    </el-dialog>

    <el-dialog v-model="sessionDialogVisible" title="账号登录中" width="min(92vw, 620px)" :close-on-click-modal="false">
      <el-steps :active="sessionStep" finish-status="success" align-center>
        <el-step title="打开登录窗口" />
        <el-step title="扫码/登录" />
        <el-step title="保存账号" />
      </el-steps>

      <el-alert
        :title="loginSession?.message || '正在处理登录会话'"
        :type="sessionAlertType"
        :closable="false"
        show-icon
        style="margin-top: 20px;"
      />

      <el-descriptions :column="1" border style="margin-top: 16px;">
        <el-descriptions-item label="账号名称">{{ loginSession?.accountName || '-' }}</el-descriptions-item>
        <el-descriptions-item label="会话状态">{{ sessionStatusText(loginSession?.status) }}</el-descriptions-item>
        <el-descriptions-item label="打开地址">{{ loginSession?.openedUrl || '-' }}</el-descriptions-item>
        <el-descriptions-item label="错误信息">{{ loginSession?.error || '无' }}</el-descriptions-item>
      </el-descriptions>

      <template #footer>
        <el-space>
          <el-button v-if="!isSessionTerminal" @click="cancelLoginSession">取消登录</el-button>
          <el-button type="primary" @click="closeSessionDialog">{{ isSessionTerminal ? '关闭' : '后台继续' }}</el-button>
        </el-space>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Plus,
  Refresh,
  Switch
} from '@element-plus/icons-vue'
import { authService, logService, monitorService } from '../utils/api'

const loading = ref(false)
const checkingAll = ref(false)
const rotatingAccounts = ref(false)
const creatingSession = ref(false)
const rowActionLoading = ref('')
const authStatus = ref(null)
const accounts = ref([])
const monitorState = ref(null)
const logsLoading = ref(false)
const activeLogName = ref('monitor')
const logLines = ref([])
const addAccountDialogVisible = ref(false)
const sessionDialogVisible = ref(false)
const loginSession = ref(null)
const sessionPollTimer = ref(null)
const autoRefreshTimer = ref(null)

const newAccountForm = ref({
  accountId: null,
  name: '',
  activateAfterLogin: true
})

const activeAccount = computed(() => accounts.value.find(account => account.isActive) || authStatus.value?.activeAccount || null)
const activeAccountStatusAlert = computed(() => {
  if (!activeAccount.value) return ''
  if (activeAccount.value.loginStatus === 'expired') {
    return `当前激活账号已失效：${activeAccount.value.statusMessage || '请重新扫码登录后再执行自动操作'}`
  }
  if (activeAccount.value.loginStatus === 'risk_control') {
    return `当前激活账号触发风控：${activeAccount.value.statusMessage || '建议暂停自动操作并稍后复核'}`
  }
  return ''
})
const monitorHaltAlert = computed(() => {
  if (!monitorState.value?.lastError || monitorState.value?.running) return ''
  return `自动监控当前未运行，最近一次停止原因：${monitorState.value.lastError}`
})
const isSessionTerminal = computed(() => ['success', 'failed', 'cancelled', 'timeout'].includes(loginSession.value?.status))
const sessionStep = computed(() => {
  const status = loginSession.value?.status
  if (status === 'success') return 3
  if (status === 'waiting_login') return 2
  if (status === 'opening') return 1
  return 1
})

const sessionAlertType = computed(() => {
  const status = loginSession.value?.status
  if (status === 'success') return 'success'
  if (status === 'failed' || status === 'timeout' || status === 'cancelled') return 'warning'
  return 'info'
})

const normalizeError = (error, fallback) => error?.response?.data?.detail || error?.response?.data?.message || error?.message || fallback

const statusText = (status) => ({
  valid: '有效',
  expired: '已过期',
  risk_control: '风控中',
  unknown: '待确认',
  invalid: '无效'
}[status] || '未知')

const riskText = (riskLevel) => ({
  low: '低',
  medium: '中',
  high: '高',
  unknown: '未知'
}[riskLevel] || '未知')

const sessionStatusText = (status) => ({
  pending: '准备中',
  opening: '打开窗口中',
  waiting_login: '等待登录',
  success: '已完成',
  failed: '失败',
  timeout: '超时',
  cancelled: '已取消'
}[status] || '未知')

const statusTagType = (status) => ({
  valid: 'success',
  expired: 'danger',
  risk_control: 'danger',
  unknown: 'warning',
  invalid: 'info'
}[status] || 'info')

const riskTagType = (riskLevel) => ({
  low: 'success',
  medium: 'warning',
  high: 'danger',
  unknown: 'info'
}[riskLevel] || 'info')

const formatTime = (value) => {
  if (!value) return '暂无'
  return new Date(value).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

const loadData = async ({ silent = false } = {}) => {
  if (!silent) loading.value = true
  try {
    const [status, monitorStatus] = await Promise.all([
      authService.getStatus(),
      monitorService.getStatus()
    ])
    authStatus.value = status
    accounts.value = status.accounts || []
    monitorState.value = monitorStatus
  } catch (error) {
    if (!silent) {
      ElMessage.error(normalizeError(error, '加载账号信息失败'))
    }
  } finally {
    if (!silent) loading.value = false
  }
}

const loadLogs = async () => {
  logsLoading.value = true
  try {
    const result = await logService.getLogs(activeLogName.value, 120)
    logLines.value = result.lines || []
  } catch (error) {
    ElMessage.error(normalizeError(error, '加载日志失败'))
  } finally {
    logsLoading.value = false
  }
}

const openAddAccountDialog = () => {
  newAccountForm.value = {
    accountId: null,
    name: `账号 ${accounts.value.length + 1}`,
    activateAfterLogin: accounts.value.length === 0
  }
  addAccountDialogVisible.value = true
}

const openReloginDialog = (row) => {
  newAccountForm.value = {
    accountId: row.id,
    name: row.name,
    activateAfterLogin: true
  }
  addAccountDialogVisible.value = true
}

const startSessionPolling = () => {
  stopSessionPolling()
  sessionPollTimer.value = window.setInterval(async () => {
    if (!loginSession.value?.sessionId) return
    try {
      const result = await authService.getLoginSession(loginSession.value.sessionId)
      if (result.status === 'success') {
        loginSession.value = result.data
        if (isSessionTerminal.value) {
          stopSessionPolling()
          await loadData({ silent: true })
          if (loginSession.value.status === 'success') {
            ElMessage.success('账号登录态已保存')
          }
        }
      }
    } catch (error) {
      stopSessionPolling()
      ElMessage.error(normalizeError(error, '轮询登录状态失败'))
    }
  }, 2000)
}

const stopSessionPolling = () => {
  if (sessionPollTimer.value) {
    window.clearInterval(sessionPollTimer.value)
    sessionPollTimer.value = null
  }
}

const startAddAccountSession = async () => {
  creatingSession.value = true
  try {
    const result = await authService.createLoginSession(newAccountForm.value)
    loginSession.value = result.data
    addAccountDialogVisible.value = false
    sessionDialogVisible.value = true
    ElMessage.success('已创建登录会话，请在新打开的浏览器窗口中完成登录')
    startSessionPolling()
  } catch (error) {
    ElMessage.error(normalizeError(error, '创建登录会话失败'))
  } finally {
    creatingSession.value = false
  }
}

const cancelLoginSession = async () => {
  if (!loginSession.value?.sessionId) return
  try {
    await authService.cancelLoginSession(loginSession.value.sessionId)
    stopSessionPolling()
    loginSession.value = { ...loginSession.value, status: 'cancelled', message: '登录会话已取消' }
    ElMessage.info('登录会话已取消')
  } catch (error) {
    ElMessage.error(normalizeError(error, '取消登录会话失败'))
  }
}

const closeSessionDialog = () => {
  if (isSessionTerminal.value) {
    loginSession.value = null
  }
  sessionDialogVisible.value = false
}

const withRowLoading = async (key, handler) => {
  rowActionLoading.value = key
  try {
    await handler()
  } catch (error) {
    ElMessage.error(normalizeError(error, '操作失败'))
  } finally {
    rowActionLoading.value = ''
  }
}

const activateAccount = async (row) => {
  await withRowLoading(`activate-${row.id}`, async () => {
    const result = await authService.activateAccount(row.id)
    if (result.status === 'error') throw new Error(result.message)
    ElMessage.success(result.message || '账号已启用')
    await loadData({ silent: true })
  })
}

const deactivateAccount = async (row) => {
  await withRowLoading(`deactivate-${row.id}`, async () => {
    const result = await authService.deactivateAccount(row.id)
    if (result.status === 'error') throw new Error(result.message)
    ElMessage.success(result.message || '账号已停用')
    await loadData({ silent: true })
  })
}

const reloginAccount = async (row) => {
  await withRowLoading(`relogin-${row.id}`, async () => {
    try {
      await ElMessageBox.confirm(
        `将为账号“${row.name}”重新打开登录窗口，并在登录成功后覆盖保存该账号的最新登录态。是否继续？`,
        '重新登录账号',
        {
          type: 'warning',
          confirmButtonText: '继续',
          cancelButtonText: '取消'
        }
      )
    } catch {
      return
    }

    openReloginDialog(row)
  })
}

const checkAccount = async (row) => {
  await withRowLoading(`check-${row.id}`, async () => {
    const result = await authService.checkAccount(row.id)
    if (result.status === 'error') throw new Error(result.message)
    ElMessage.success(result.message || '账号深度检测完成')
    await loadData({ silent: true })
    await loadLogs()
  })
}

const deleteAccount = async (row) => {
  try {
    await ElMessageBox.confirm(
      `确认删除账号“${row.name}”吗？删除后将移除其登录态记录。`,
      '删除账号',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }

  await withRowLoading(`delete-${row.id}`, async () => {
    const result = await authService.deleteAccount(row.id)
    if (result.status === 'error') throw new Error(result.message)
    ElMessage.success(result.message || '账号已删除')
    await loadData({ silent: true })
  })
}

const checkAllAccounts = async () => {
  checkingAll.value = true
  try {
    const result = await authService.checkAllAccounts()
    if (result.status === 'error') throw new Error(result.message)
    ElMessage.success(result.message || '账号深度检测完成')
    await loadData({ silent: true })
    await loadLogs()
  } catch (error) {
    ElMessage.error(normalizeError(error, '刷新账号状态失败'))
  } finally {
    checkingAll.value = false
  }
}

const rotateAccounts = async () => {
  rotatingAccounts.value = true
  try {
    const result = await authService.rotateAccounts()
    if (result.status === 'error') throw new Error(result.message)
    ElMessage.success(result.message || '已切换到下一个可用账号')
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeError(error, '轮换账号失败'))
  } finally {
    rotatingAccounts.value = false
  }
}

const requestFeishuBind = async (row) => {
  await withRowLoading(`request-bind-${row.id}`, async () => {
    const result = await authService.requestFeishuBind(row.id)
    if (result.status === 'error') throw new Error(result.message)
    ElMessage.success(result.message || '绑定卡片已发送到飞书')
    await loadData({ silent: true })
  })
}

const unbindFeishu = async (row) => {
  try {
    await ElMessageBox.confirm(
      `确认解绑账号“${row.name}”关联的飞书用户吗？解绑后该用户将失去操作权限。`,
      '解绑飞书',
      {
        type: 'warning',
        confirmButtonText: '解绑',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }

  await withRowLoading(`unbind-${row.id}`, async () => {
    const result = await authService.unbindFeishu(row.id)
    if (result.status === 'error') throw new Error(result.message)
    ElMessage.success(result.message || '已解除飞书绑定')
    await loadData({ silent: true })
  })
}

onMounted(async () => {
  await loadData()
  await loadLogs()
  autoRefreshTimer.value = window.setInterval(() => {
    loadData({ silent: true })
    loadLogs()
  }, 15000)
})

onBeforeUnmount(() => {
  stopSessionPolling()
  if (autoRefreshTimer.value) {
    window.clearInterval(autoRefreshTimer.value)
  }
})
</script>

<style scoped>
.account-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.account-avatar {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
}

.account-meta {
  min-width: 0;
}
</style>
