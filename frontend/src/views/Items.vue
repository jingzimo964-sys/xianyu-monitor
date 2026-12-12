<template>
  <div>
    <el-card class="glass-card" shadow="hover" v-loading="loading">
      <template #header>
        <div style="display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap;">
          <div>
            <div class="section-title" style="font-size: 18px;">商品管理</div>
            <div class="section-subtitle">集中查看抓取到的商品，支持筛选、查看原贴、锁单、聊天和快捷问管理。</div>
          </div>
          <el-space wrap>
            <el-tag type="info" effect="plain">总数 {{ totalItems }}</el-tag>
            <el-tag type="success" effect="plain">当前筛后 {{ totalItems }}</el-tag>
            <el-tag type="warning" effect="plain">当前页 {{ pagedItems.length }} 条</el-tag>
            <el-button @click="loadData({ refresh: true })">刷新数据</el-button>
            <el-button type="primary" @click="resetItemFilters">重置筛选</el-button>
          </el-space>
        </div>
      </template>

      <el-alert
        title="部分商品可能是视频卡片或懒加载媒体，系统现在会优先抓取视频封面；若抓不到真实媒体地址，仍会标记为“源站缺图”。"
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <el-alert
        v-if="loadFailed"
        title="商品数据刷新失败，已保留上一次成功加载的列表。"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <el-alert
        v-if="accountStatusAlert"
        :title="accountStatusAlert"
        type="error"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <el-alert
        v-if="monitorHaltAlert"
        :title="monitorHaltAlert"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <div v-enter-search="handleItemFilterSearch" class="item-filters">
        <el-select v-model="filterKeyword" clearable placeholder="全部关键词">
          <el-option label="全部关键词" value="" />
          <el-option v-for="keyword in keywords" :key="keyword" :label="keyword" :value="keyword" />
        </el-select>
        <el-select v-model="publishRangeFilter">
          <el-option label="全部发布时间" value="all" />
          <el-option label="近 1 小时" value="1h" />
          <el-option label="近 6 小时" value="6h" />
          <el-option label="近 24 小时" value="24h" />
          <el-option label="近 3 天" value="3d" />
          <el-option label="近 7 天" value="7d" />
        </el-select>
        <el-select v-model="imageFilter">
          <el-option label="全部图片状态" value="all" />
          <el-option label="仅看有图" value="has-image" />
          <el-option label="仅看缺图" value="missing-image" />
        </el-select>
        <el-select v-model="statusFilter">
          <el-option label="全部处理状态" value="all" />
          <el-option label="待处理" value="pending" />
          <el-option label="已砍价" value="bargained" />
          <el-option label="已锁单" value="locked" />
          <el-option label="已忽略" value="ignored" />
        </el-select>
        <el-select v-model="sortBy">
          <el-option label="按最近发现" value="latest" />
          <el-option label="按价格最低" value="price-asc" />
          <el-option label="按价格最高" value="price-desc" />
        </el-select>
      </div>

      <div v-if="pagedItems.length" class="item-batch-actions">
        <el-space wrap>
          <el-tag type="primary" effect="plain">已选 {{ selectedCount }} 条</el-tag>
          <el-button @click="handleToggleSelectAll">当前页全选</el-button>
          <el-button :disabled="selectedCount === 0" @click="clearSelection">清空选择</el-button>
          <el-button
            type="primary"
            plain
            :disabled="selectedCount === 0 || batchPushLoading"
            :loading="batchPushLoading"
            @click="handleBatchPushToFeishu"
          >
            推送到飞书
          </el-button>
          <el-button
            type="danger"
            plain
            :disabled="selectedCount === 0 || batchDeleteLoading"
            :loading="batchDeleteLoading"
            @click="handleBatchDeleteItems"
          >
            批量删除
          </el-button>
        </el-space>
      </div>

      <el-table
        v-if="pagedItems.length"
        ref="itemTableRef"
        :data="pagedItems"
        row-key="id"
        stripe
        table-layout="auto"
        class="dashboard-table__image"
        @selection-change="handleSelectionChange"
      >
        <el-table-column type="selection" width="52" reserve-selection />
        <el-table-column label="商品信息" min-width="360">
          <template #default="{ row }">
            <div style="display: flex; gap: 12px; align-items: flex-start;">
              <div class="media-thumb-wrap">
                <el-image
                v-if="getDisplayMediaUrl(row)"
                :src="getDisplayMediaUrl(row)"
                fit="cover"
                :preview-src-list="[getDisplayMediaUrl(row)]"
                preview-teleported
                style="width: 80px; height: 80px; flex-shrink: 0; background: #f5f7fa; border-radius: 12px;"
              >
                <template #error>
                  <div class="item-image-fallback">
                    <el-icon><Picture /></el-icon>
                    <span>加载失败</span>
                  </div>
                </template>
                </el-image>
                <div v-else class="item-image-fallback">
                <el-icon><Picture /></el-icon>
                <span>源站缺图</span>
                </div>
                <div v-if="isVideoItem(row)" class="media-badge">
                  <el-icon><VideoPlay /></el-icon>
                  <span>{{ row.videoUrl ? '视频' : '视频封面' }}</span>
                </div>
              </div>
              <div style="min-width: 0; flex: 1;">
                <el-link class="item-title item-title--link" type="primary" @click="openItemDetail(row)">
                  {{ row.title }}
                </el-link>
                <div style="margin-top: 8px; display: flex; gap: 8px; flex-wrap: wrap;">
                  <el-tag size="small" effect="plain">{{ formatItemPublishLabel(row) }}</el-tag>
                  <el-tag size="small" effect="plain" :type="getDisplayMediaUrl(row) ? 'success' : 'warning'">
                    {{ mediaLabel(row) }}
                  </el-tag>
                  <el-tag size="small" effect="plain">{{ statusLabel(row.status) }}</el-tag>
                </div>
                <div v-if="row.sellerName" style="margin-top: 8px; font-size: 13px; color: #475569;">
                  卖家：{{ row.sellerName }}
                </div>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="价格" width="130">
          <template #default="{ row }">
            <div style="font-weight: 700; color: #f56c6c;">¥{{ row.price }}</div>
            <div v-if="row.originalPrice" style="font-size: 12px; color: #94a3b8; text-decoration: line-through;">¥{{ row.originalPrice }}</div>
          </template>
        </el-table-column>

        <el-table-column label="操作" min-width="420" fixed="right">
          <template #default="{ row }">
            <el-space wrap>
              <el-button size="small" @click="handleOpenOriginalPost(row)">查看原贴</el-button>
              <el-button size="small" :type="isLockedItem(row) ? 'primary' : 'danger'" :disabled="!isLockedItem(row) && Boolean(lockUnavailableReason)" :loading="isItemActionLoading(row, 'lock')" @click="handleLockOrViewOrder(row)">{{ lockButtonLabel(row) }}</el-button>
              <el-button size="small" type="primary" :loading="isItemActionLoading(row, 'open_chat')" @click="handleOpenChat(row)">去聊一聊</el-button>
              <el-dropdown @command="(command) => handleQuickAsk(row, command)">
                <el-button size="small" :loading="isItemActionLoading(row, 'quick_ask')">
                  快捷问
                </el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item v-for="question in QUICK_ASK_OPTIONS" :key="question" :command="question">
                      {{ question }}
                    </el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
              <el-button size="small" type="danger" plain :loading="itemDeleteLoadingId === row.id" @click="handleDeleteItem(row)">删除</el-button>
            </el-space>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-else description="暂无符合筛选条件的商品" />

      <div v-if="totalItems" class="item-pagination">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          background
          layout="total, sizes, prev, pager, next, jumper"
          :total="totalItems"
          :page-sizes="[10, 20, 30, 50, 100]"
        />
      </div>
    </el-card>

    <el-dialog
      v-model="detailDialogVisible"
      width="min(92vw, 860px)"
      destroy-on-close
      title="商品详情"
    >
      <template v-if="selectedItem">
        <el-row :gutter="20">
          <el-col :xs="24" :md="10">
            <video
              v-if="selectedItem.videoUrl"
              :src="selectedItem.videoUrl"
              :poster="getDisplayMediaUrl(selectedItem)"
              controls
              preload="metadata"
              style="width: 100%; height: 260px; border-radius: 18px; background: #0f172a;"
            />
            <el-image
              v-else-if="getDisplayMediaUrl(selectedItem)"
              :src="getDisplayMediaUrl(selectedItem)"
              fit="cover"
              style="width: 100%; height: 260px; border-radius: 18px; background: #f5f7fa;"
            >
              <template #error>
                <div style="width: 100%; height: 260px; display: inline-flex; align-items: center; justify-content: center; color: #c0c4cc; background: #f5f7fa;">
                  <el-icon size="28"><Picture /></el-icon>
                </div>
              </template>
            </el-image>
          </el-col>
          <el-col :xs="24" :md="14">
            <el-descriptions :column="1" border>
              <el-descriptions-item label="标题">{{ selectedItem.title }}</el-descriptions-item>
              <el-descriptions-item label="价格">
                <span style="font-weight: 700; color: #f56c6c;">¥{{ selectedItem.price }}</span>
              </el-descriptions-item>
              <el-descriptions-item label="卖家">{{ selectedItem.sellerName || '暂无' }}</el-descriptions-item>
              <el-descriptions-item label="发布时间">{{ formatItemPublishLabel(selectedItem) }}</el-descriptions-item>
              <el-descriptions-item label="媒体类型">{{ mediaLabel(selectedItem) }}</el-descriptions-item>
              <el-descriptions-item label="原帖链接">
                <el-button v-if="selectedItem.url || selectedItem.mobileItemUrl" link type="primary" @click="handleOpenOriginalPost(selectedItem)">打开原帖</el-button>
                <span v-else>原帖链接缺失</span>
              </el-descriptions-item>
            </el-descriptions>
          </el-col>
        </el-row>
      </template>

      <template #footer>
        <el-space>
          <el-button @click="detailDialogVisible = false">关闭</el-button>
          <el-button :disabled="!selectedItem" @click="selectedItem && handleOpenOriginalPost(selectedItem)">查看原贴</el-button>
          <el-button :type="selectedItem && isLockedItem(selectedItem) ? 'primary' : 'danger'" :disabled="!selectedItem || (!isLockedItem(selectedItem) && Boolean(lockUnavailableReason))" :loading="selectedItem ? isItemActionLoading(selectedItem, 'lock') : false" @click="selectedItem && handleLockOrViewOrder(selectedItem)">{{ selectedItem ? lockButtonLabel(selectedItem) : '锁单' }}</el-button>
          <el-button type="primary" :disabled="!selectedItem" :loading="selectedItem ? isItemActionLoading(selectedItem, 'open_chat') : false" @click="selectedItem && handleOpenChat(selectedItem)">去聊一聊</el-button>
          <el-dropdown :disabled="!selectedItem" @command="(command) => selectedItem && handleQuickAsk(selectedItem, command)">
            <el-button :loading="selectedItem ? isItemActionLoading(selectedItem, 'quick_ask') : false">
              快捷问
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item v-for="question in QUICK_ASK_OPTIONS" :key="question" :command="question">
                  {{ question }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-button type="danger" plain :disabled="!selectedItem" :loading="itemDeleteLoadingId === selectedItem?.id" @click="selectedItem && handleDeleteItem(selectedItem)">删除</el-button>
        </el-space>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Picture, VideoPlay } from '@element-plus/icons-vue'
import { vEnterSearch } from '../utils/enter-search'
import { actionService, authService, configService, itemService, monitorService } from '../utils/api'

const filterKeyword = ref('')
const keywords = ref([])
const items = ref([])
const loading = ref(false)
const loadFailed = ref(false)
const totalItems = ref(0)
const authStatus = ref(null)
const monitorState = ref(null)
const sellerBackfillAttempted = ref(false)
const selectedItem = ref(null)
const detailDialogVisible = ref(false)
const itemActionLoadingId = ref(null)
const itemActionLoadingType = ref('')
const itemDeleteLoadingId = ref(null)
const batchDeleteLoading = ref(false)
const batchPushLoading = ref(false)
const pollTimer = ref(null)
const itemTableRef = ref(null)
const isMobileClient = ref(false)
const publishRangeFilter = ref('all')
const imageFilter = ref('all')
const statusFilter = ref('all')
const sortBy = ref('latest')
const currentPage = ref(1)
const pageSize = ref(20)
const selectedRows = ref([])
const QUICK_ASK_OPTIONS = ['还在吗？', '价格还能少吗？', '最低价多少？']

const normalizeErrorMessage = (error, fallback) => error?.response?.data?.detail || error?.message || fallback

const getItemPublishTimestamp = (item) => {
  const source = item?.firstSeenAt || item?.createdAt || item?.updatedAt || null
  if (!source) return 0
  const parsed = new Date(source).getTime()
  return Number.isFinite(parsed) ? parsed : 0
}

const formatItemPublishLabel = (item) => {
  if (item.publishTime && item.publishTime !== '刚刚') {
    return `发布：${item.publishTime}`
  }
  const timestamp = getItemPublishTimestamp(item)
  if (!timestamp) return '发布时间暂无'
  const diff = Date.now() - timestamp
  const hour = 60 * 60 * 1000
  const day = 24 * hour
  if (diff < hour) {
    return '近 1 小时发现'
  }
  if (diff < day) {
    return `近 ${Math.max(1, Math.floor(diff / hour))} 小时发现`
  }
  return `近 ${Math.max(1, Math.floor(diff / day))} 天发现`
}

const statusLabel = (status) => ({
  pending: '待处理',
  bargained: '已砍价',
  locked: '已锁单',
  manual_followup_required: '待手机确认',
  ignored: '已忽略'
}[status] || '待处理')

const normalizeDisplayMediaUrl = (url) => {
  const value = String(url || '').trim()
  if (!value) return ''
  if (value.startsWith('http://')) {
    return `https://${value.slice('http://'.length)}`
  }
  return value
}

const getDisplayMediaUrl = (item) => normalizeDisplayMediaUrl(item?.videoCoverUrl || item?.imageUrl || '')

const isVideoItem = (item) => item?.mediaType === 'video' || Boolean(item?.videoUrl) || Boolean(item?.videoCoverUrl)

const mediaLabel = (item) => {
  if (item?.videoUrl) return '视频可播'
  if (item?.videoCoverUrl) return '视频封面'
  if (item?.imageUrl) return '有图片'
  return '缺图片'
}

const syncSelectedItem = () => {
  if (!selectedItem.value) return
  const latestItem = items.value.find(item => item.id === selectedItem.value.id)
  if (latestItem) {
    selectedItem.value = latestItem
  }
}

const syncMobileClientState = () => {
  const userAgent = navigator.userAgent || ''
  isMobileClient.value = /Android|iPhone|iPad|iPod|Mobile|HarmonyOS/i.test(userAgent)
}

const resolveOriginalPostTarget = (item) => (isMobileClient.value ? (item?.mobileItemUrl || item?.url || '') : (item?.url || ''))

const resolveChatTarget = (item, actionData = {}) => {
  if (isMobileClient.value) {
    return actionData.mobileTargetUrl || item?.mobileChatUrl || actionData.targetUrl || item?.chatUrl || ''
  }
  return actionData.targetUrl || item?.chatUrl || ''
}

const resolveOrderTarget = (item, actionData = {}) => {
  if (isMobileClient.value) {
    return actionData.mobileTargetUrl || item?.mobileOrderUrl || actionData.targetUrl || item?.orderUrl || ''
  }
  return actionData.targetUrl || item?.orderUrl || ''
}

const openExternalPage = (targetUrl, fallbackMessage) => {
  if (!targetUrl) {
    ElMessage.warning(fallbackMessage)
    return
  }
  const newWindow = window.open(targetUrl, '_blank', 'noopener,noreferrer')
  if (!newWindow) {
    ElMessage.warning('浏览器拦截了新页面，请允许弹出窗口后重试')
  }
}

const hasChatLink = (item) => Boolean(item?.chatUrl || item?.mobileChatUrl)
const isLockedItem = (item) => item?.status === 'locked'
const lockButtonLabel = (item) => {
  if (isLockedItem(item)) return '查看订单'
  return '锁单'
}

const openChatPage = (item, actionData = {}) => {
  openExternalPage(resolveChatTarget(item, actionData), '暂时没有可跳转的聊天页面，请重新执行 AI 聊天')
}

const openOrderPage = (item, actionData = {}) => {
  openExternalPage(resolveOrderTarget(item, actionData), '暂时没有可跳转的订单页面，请重新执行锁单')
}

const isItemActionLoading = (item, actionType) => itemActionLoadingId.value === item?.id && itemActionLoadingType.value === actionType

const handleOpenOriginalPost = (item) => {
  openExternalPage(resolveOriginalPostTarget(item), '原帖链接缺失')
}

const pagedItems = computed(() => items.value)
const selectedCount = computed(() => selectedRows.value.length)
const activeAccount = computed(() => authStatus.value?.activeAccount || null)
const lockUnavailableReason = computed(() => {
  const account = activeAccount.value
  if (!account) return '当前没有激活账号，请先到账号中心登录并激活账号'
  if (account.loginStatus === 'expired') {
    return account.statusMessage || '当前激活账号已失效，请重新登录后再锁单'
  }
  if (account.loginStatus === 'risk_control') {
    return account.statusMessage || '当前激活账号处于风控状态，请稍后再试'
  }
  return ''
})
const accountStatusAlert = computed(() => lockUnavailableReason.value)
const monitorHaltAlert = computed(() => {
  if (!monitorState.value?.lastError || monitorState.value?.running) return ''
  return `自动监控当前未运行，最近一次停止原因：${monitorState.value.lastError}`
})
const loadData = async ({ silent = false, refresh = false } = {}) => {
  if (!silent) loading.value = true
  try {
    const [config, itemResult, authResult, monitorResult] = await Promise.all([
      configService.getConfig(),
      itemService.getItems({
        keyword: filterKeyword.value,
        refresh,
        page: currentPage.value,
        page_size: pageSize.value,
        publish_range_filter: publishRangeFilter.value,
        image_filter: imageFilter.value,
        status_filter: statusFilter.value,
        sort_by: sortBy.value
      }),
      authService.getStatus(),
      monitorService.getStatus()
    ])
    keywords.value = [...new Set((config.rules || []).map(rule => rule.keyword).filter(Boolean))]
    items.value = itemResult?.items || []
    totalItems.value = Number(itemResult?.total || 0)
    if (totalItems.value === 0 && currentPage.value !== 1) {
      currentPage.value = 1
      return
    }
    if (totalItems.value > 0) {
      const pageCount = Math.max(1, Math.ceil(totalItems.value / pageSize.value))
      if (currentPage.value > pageCount) {
        currentPage.value = pageCount
        return
      }
    }
    syncSelectedItem()
    authStatus.value = authResult
    monitorState.value = monitorResult
    if (
      !refresh &&
      !sellerBackfillAttempted.value &&
      items.value.length &&
      items.value.some(item => !String(item.sellerName || '').trim())
    ) {
      sellerBackfillAttempted.value = true
      await loadData({ silent: true, refresh: true })
      return
    }
    loadFailed.value = false
  } catch (error) {
    console.error('获取商品数据失败:', error)
    loadFailed.value = true
    if (!silent) {
      ElMessage.error(normalizeErrorMessage(error, '商品数据加载失败，请检查后端服务'))
    }
  } finally {
    if (!silent) loading.value = false
  }
}

const openItemDetail = (item) => {
  selectedItem.value = item
  detailDialogVisible.value = true
}

const handleItemFilterSearch = async () => {
  clearSelection()
  if (currentPage.value !== 1) {
    currentPage.value = 1
    return
  }
  await loadData({ silent: true })
}

const resetItemFilters = () => {
  filterKeyword.value = ''
  publishRangeFilter.value = 'all'
  imageFilter.value = 'all'
  statusFilter.value = 'all'
  sortBy.value = 'latest'
  currentPage.value = 1
  pageSize.value = 20
  clearSelection()
}

const handleItemAction = async (item, actionType, options = {}) => {
  itemActionLoadingId.value = item.id
  itemActionLoadingType.value = actionType
  try {
    const res = await actionService.performAction(item.id, actionType, options.customMessage || '')
    if (res?.status !== 'success') {
      throw new Error(res?.message || `${actionType}失败`)
    }
    ElMessage.success(res?.message || `${actionType}操作已提交`)
    await loadData({ silent: true })
    const latestItem = items.value.find(entry => entry.id === item.id) || item
    if (typeof options.onSuccess === 'function') {
      await options.onSuccess(res?.data || {}, latestItem)
    }
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, `${actionType}失败`))
  } finally {
    itemActionLoadingId.value = null
    itemActionLoadingType.value = ''
  }
}

const handleOpenChat = async (item) => {
  if (hasChatLink(item)) {
    openChatPage(item)
    return
  }
  await handleItemAction(item, 'open_chat', {
    onSuccess: async (actionData, latestItem) => {
      openChatPage(latestItem, actionData)
    }
  })
}

const handleQuickAsk = async (item, question) => {
  await handleItemAction(item, 'quick_ask', {
    customMessage: question
  })
}

const handleLockOrViewOrder = async (item) => {
  if (isLockedItem(item)) {
    openOrderPage(item)
    return
  }
  if (lockUnavailableReason.value) {
    ElMessage.warning(lockUnavailableReason.value)
    return
  }
  itemActionLoadingId.value = item.id
  itemActionLoadingType.value = 'lock'
  try {
    const res = await actionService.performAction(item.id, 'lock')
    if (res?.status === 'success') {
      ElMessage.success(res?.message || '锁单成功')
      await loadData({ silent: true })
      return
    }

    if (res?.code === 'manual_followup_required') {
      ElMessage.warning(res?.message || '本次未自动锁单成功，可继续手动锁单')
      await loadData({ silent: true })
      return
    }

    ElMessage.error(res?.message || '锁单失败')
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '锁单失败'))
  } finally {
    itemActionLoadingId.value = null
    itemActionLoadingType.value = ''
  }
}

const handleDeleteItem = async (item) => {
  try {
    await ElMessageBox.confirm(`确认删除商品“${item.title}”吗？删除后将同时移除相关命中与操作记录。`, '删除商品', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }

  itemDeleteLoadingId.value = item.id
  try {
    const res = await itemService.deleteItem(item.id)
    ElMessage.success(res?.message || '商品已删除')
    if (selectedItem.value?.id === item.id) {
      detailDialogVisible.value = false
      selectedItem.value = null
    }
    clearSelection()
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '删除商品失败'))
  } finally {
    itemDeleteLoadingId.value = null
  }
}

const handleSelectionChange = (rows) => {
  selectedRows.value = rows
}

const handleToggleSelectAll = () => {
  itemTableRef.value?.toggleAllSelection()
}

const clearSelection = () => {
  itemTableRef.value?.clearSelection()
  selectedRows.value = []
}

const handleBatchDeleteItems = async () => {
  const targetIds = selectedRows.value.map(item => item.id).filter(Boolean)
  if (!targetIds.length) {
    ElMessage.warning('请先选择要删除的商品')
    return
  }
  try {
    await ElMessageBox.confirm(`确认删除选中的 ${targetIds.length} 条商品吗？删除后将同时移除相关命中与操作记录。`, '批量删除商品', {
      type: 'warning',
      confirmButtonText: '批量删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }

  batchDeleteLoading.value = true
  try {
    const res = await itemService.batchDeleteItems(targetIds)
    if (selectedItem.value && targetIds.includes(selectedItem.value.id)) {
      detailDialogVisible.value = false
      selectedItem.value = null
    }
    clearSelection()
    ElMessage.success(res?.message || `已删除 ${targetIds.length} 条商品`)
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '批量删除商品失败'))
  } finally {
    batchDeleteLoading.value = false
  }
}

const handleBatchPushToFeishu = async () => {
  const targetIds = selectedRows.value.map(item => item.id).filter(Boolean)
  if (!targetIds.length) {
    ElMessage.warning('请先选择要推送的商品')
    return
  }

  batchPushLoading.value = true
  try {
    const res = await itemService.pushItemsToFeishu(targetIds)
    const failedItems = res?.data?.failedItems || []
    if (failedItems.length) {
      ElMessage.warning(res?.message || `已推送 ${targetIds.length - failedItems.length} 条商品，另有 ${failedItems.length} 条失败`)
    } else {
      ElMessage.success(res?.message || `已推送 ${targetIds.length} 条商品到飞书`)
    }
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '推送到飞书失败'))
  } finally {
    batchPushLoading.value = false
  }
}

watch(filterKeyword, async () => {
  clearSelection()
  if (currentPage.value !== 1) {
    currentPage.value = 1
    return
  }
  await loadData({ silent: true })
})

watch([publishRangeFilter, imageFilter, statusFilter, sortBy], async () => {
  clearSelection()
  if (currentPage.value !== 1) {
    currentPage.value = 1
    return
  }
  await loadData({ silent: true })
})

watch(pageSize, async () => {
  clearSelection()
  if (currentPage.value !== 1) {
    currentPage.value = 1
    return
  }
  await loadData({ silent: true })
})

watch(currentPage, async () => {
  clearSelection()
  await loadData({ silent: true })
})

onMounted(async () => {
  syncMobileClientState()
  window.addEventListener('resize', syncMobileClientState)
  await loadData()
  pollTimer.value = window.setInterval(() => {
    if (
      itemActionLoadingId.value ||
      itemActionLoadingType.value ||
      itemDeleteLoadingId.value ||
      batchDeleteLoading.value ||
      batchPushLoading.value
    ) {
      return
    }
    loadData({ silent: true })
  }, 8000)
})

onUnmounted(() => {
  window.removeEventListener('resize', syncMobileClientState)
  if (pollTimer.value) {
    window.clearInterval(pollTimer.value)
  }
})
</script>

<style scoped>
.item-filters {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
}

.item-batch-actions {
  margin: 8px 0 16px;
}

.item-image-fallback {
  width: 80px;
  height: 80px;
  flex-shrink: 0;
  border-radius: 12px;
  background: #f8fafc;
  color: #94a3b8;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
  text-align: center;
}

.media-thumb-wrap {
  position: relative;
  width: 80px;
  height: 80px;
  flex-shrink: 0;
}

.media-badge {
  position: absolute;
  right: 6px;
  bottom: 6px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 6px;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.78);
  color: #fff;
  font-size: 11px;
  line-height: 1;
}

.item-title {
  display: block;
  font-size: 14px;
  line-height: 1.7;
  font-weight: 600;
  color: #1f2937;
  white-space: normal;
  word-break: break-word;
}

.item-title--link {
  align-items: flex-start;
  justify-content: flex-start;
  text-align: left;
}

:deep(.item-title--link .el-link__inner) {
  white-space: normal;
  word-break: break-word;
  text-align: left;
}

.item-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}

@media (max-width: 768px) {
  .item-image-fallback {
    width: 64px;
    height: 64px;
  }

  .media-thumb-wrap {
    width: 64px;
    height: 64px;
  }

  .item-pagination {
    justify-content: center;
  }
}
</style>
