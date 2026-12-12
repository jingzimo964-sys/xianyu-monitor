<template>
  <div>
    <el-card class="glass-card" shadow="hover" v-loading="loading">
      <template #header>
        <div style="display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap;">
          <div>
            <div class="section-title" style="font-size: 18px;">商品详情列表</div>
            <div class="section-subtitle">集中查看商品结构化字段，支持按品牌、系列、型号、发布时间、同行和价格筛选，并执行删除清理。</div>
          </div>
          <el-space wrap>
            <el-tag type="info" effect="plain">今日新增 {{ stats.totalToday || 0 }}</el-tag>
            <el-tag type="primary" effect="plain">当前筛后 {{ totalItems }}</el-tag>
            <el-button @click="loadData({ silent: true })">刷新数据</el-button>
          </el-space>
        </div>
      </template>

      <el-alert
        title="新抓到的商品会异步解析到本列表；未识别到的结构化字段统一展示为“无”。"
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <el-alert
        v-if="loadFailed"
        title="商品详情列表加载失败，已保留上一次成功加载的结果。"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <el-alert
        v-if="pickCoverMode"
        title="当前为型号封面选择模式，请在目标商品行点击“更换封面”直接完成替换。"
        type="success"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <div v-enter-search="handleSearch" class="profile-filters">
        <el-input v-model="brandFilter" clearable placeholder="品牌，如 欧米茄" />
        <el-input v-model="seriesFilter" clearable placeholder="系列，如 海马" />
        <el-input v-model="modelNoFilter" clearable placeholder="型号，如 LXXX-123" />
        <el-select v-model="publishRangeFilter">
          <el-option label="全部发布时间" value="all" />
          <el-option label="近 1 小时" value="1h" />
          <el-option label="近 6 小时" value="6h" />
          <el-option label="近 24 小时" value="24h" />
          <el-option label="近 3 天" value="3d" />
          <el-option label="近 7 天" value="7d" />
        </el-select>
        <el-select v-model="colleagueFilter">
          <el-option label="全部卖家" value="all" />
          <el-option label="只看同行" value="only" />
          <el-option label="不看同行" value="exclude" />
        </el-select>
        <el-input-number v-model="priceMin" :min="0" :precision="0" controls-position="right" placeholder="最低价" style="width: 100%;" />
        <el-input-number v-model="priceMax" :min="0" :precision="0" controls-position="right" placeholder="最高价" style="width: 100%;" />
        <div class="profile-filter-actions">
          <el-button type="primary" @click="handleSearch">查询</el-button>
          <el-button @click="resetFilters">重置筛选</el-button>
        </div>
      </div>

      <div v-if="profiles.length && !pickCoverMode" class="item-batch-actions">
        <el-space wrap>
          <el-tag type="primary" effect="plain">已选 {{ selectedCount }} 条</el-tag>
          <el-button :disabled="selectedCount === 0" @click="clearSelection">清空选择</el-button>
          <el-button @click="handleToggleSelectAll">当前页全选</el-button>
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
        v-if="profiles.length"
        ref="itemTableRef"
        :data="profiles"
        row-key="id"
        stripe
        table-layout="auto"
        @selection-change="handleSelectionChange"
      >
        <el-table-column v-if="!pickCoverMode" type="selection" width="52" reserve-selection />

        <el-table-column label="商品图片" width="92">
          <template #default="{ row }">
            <div style="display: flex; align-items: center; justify-content: center;">
              <el-image
                v-if="getDisplayMediaUrl(row)"
                :src="getDisplayMediaUrl(row)"
                fit="cover"
                :preview-src-list="[getDisplayMediaUrl(row)]"
                preview-teleported
                style="width: 60px; height: 60px; flex-shrink: 0; background: #f5f7fa; border-radius: 12px;"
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
                <span>无图片</span>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="商家/发布时间" width="150">
          <template #default="{ row }">
            <div class="seller-publish-cell">
              <div class="seller-publish-primary seller-publish-primary-with-tag">
                <span class="seller-name-text">{{ normalizeText(row.sellerName) }}</span>
                <el-tag v-if="row.isColleague" size="small" type="danger" effect="plain">同行</el-tag>
              </div>
              <div class="seller-publish-secondary">{{ formatItemPublishLabel(row) }}</div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="售价" width="92">
          <template #default="{ row }">
            <div style="font-weight: 700; color: #f56c6c;">¥{{ row.price ?? '-' }}</div>
          </template>
        </el-table-column>

        <el-table-column label="品牌" width="78">
          <template #default="{ row }">
            <el-tooltip :content="normalizeText(row.brand)" placement="top">
              <div class="cell-text-nowrap">{{ normalizeText(row.brand) }}</div>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="系列" width="84">
          <template #default="{ row }">
            <el-tooltip :content="normalizeText(row.series)" placement="top">
              <div class="cell-text-three-wrap">{{ normalizeText(row.series) }}</div>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="型号" width="108">
          <template #default="{ row }">
            <el-tooltip :content="normalizeText(row.modelNo)" placement="top">
              <div class="cell-text-nowrap">{{ normalizeText(row.modelNo) }}</div>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="机芯/类型" width="96">
          <template #default="{ row }">
            <div class="stacked-cell">
              <el-tooltip :content="normalizeText(row.movement)" placement="top">
                <div class="cell-text-nowrap stacked-cell-primary">{{ normalizeText(row.movement) }}</div>
              </el-tooltip>
              <el-tooltip :content="normalizeText(row.watchType)" placement="top">
                <div class="cell-text-nowrap stacked-cell-secondary">{{ normalizeText(row.watchType) }}</div>
              </el-tooltip>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="表径" width="72">
          <template #default="{ row }">
            <el-tooltip :content="normalizeText(row.caseSize)" placement="top">
              <div class="cell-text-nowrap">{{ normalizeText(row.caseSize) }}</div>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="配件" width="96">
          <template #default="{ row }">
            <el-tooltip :content="normalizeText(row.accessories)" placement="top">
              <div class="cell-text-three-wrap cell-text-clamp-3">{{ normalizeText(row.accessories) }}</div>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="单表/全套" width="110" header-align="center" label-class-name="nowrap-header-cell">
          <template #default="{ row }">
            <el-tooltip :content="normalizeText(row.packageScope)" placement="top">
              <div class="cell-text-three-wrap cell-text-clamp-3">{{ normalizeText(row.packageScope) }}</div>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column :label="pickCoverMode ? '操作/封面' : '操作'" :width="pickCoverMode ? 110 : 96" fixed="right">
          <template #default="{ row }">
            <div class="action-stack">
              <el-button
                v-if="pickCoverMode"
                size="small"
                type="primary"
                text
                :loading="setModelCoverLoading && settingCoverItemId === row.id"
                @click="handleSetModelCover(row)"
              >
                更换封面
              </el-button>
              <el-button
                size="small"
                text
                @click="handleViewTitle(row)"
              >
                查看标题
              </el-button>
              <el-button
                size="small"
                type="primary"
                text
                :loading="itemReparseLoadingId === row.id"
                @click="handleReparseItem(row)"
              >
                再次解析
              </el-button>
              <el-button
                size="small"
                type="danger"
                text
                :loading="itemDeleteLoadingId === row.id"
                @click="handleDeleteItem(row)"
              >
                删除
              </el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-else description="暂无符合筛选条件的商品详情" />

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
      v-model="titleDialogVisible"
      title="商品标题"
      width="min(92vw, 720px)"
      destroy-on-close
    >
      <div class="title-dialog-content">
        {{ selectedTitleItem?.title || '暂无标题' }}
      </div>
      <template #footer>
        <el-button @click="titleDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Picture } from '@element-plus/icons-vue'
import { vEnterSearch } from '../utils/enter-search'
import { itemProfileService, modelAnalyticsService } from '../utils/api'

const route = useRoute()
const router = useRouter()

const profiles = ref([])
const stats = ref({})
const loading = ref(false)
const loadFailed = ref(false)
const totalItems = ref(0)
const currentPage = ref(1)
const pageSize = ref(20)
const pollTimer = ref(null)
const itemTableRef = ref(null)
const selectedRows = ref([])
const itemDeleteLoadingId = ref(null)
const itemReparseLoadingId = ref(null)
const batchDeleteLoading = ref(false)
const titleDialogVisible = ref(false)
const selectedTitleItem = ref(null)
const setModelCoverLoading = ref(false)
const settingCoverItemId = ref('')

const brandFilter = ref('')
const seriesFilter = ref('')
const modelNoFilter = ref('')
const publishRangeFilter = ref('all')
const colleagueFilter = ref('all')
const priceMin = ref(undefined)
const priceMax = ref(undefined)

const selectedCount = computed(() => selectedRows.value.length)
const canonicalModelKey = computed(() => typeof route.query.canonicalModelKey === 'string' ? route.query.canonicalModelKey.trim() : '')
const pickCoverMode = computed(() => route.query.pickCover === '1' && Boolean(canonicalModelKey.value))

const normalizeErrorMessage = (error, fallback) => error?.response?.data?.detail || error?.message || fallback

const normalizeText = (value) => {
  const text = String(value || '').trim()
  return text || '无'
}

const getDisplayMediaUrl = (item) => item?.imageUrl || item?.videoCoverUrl || ''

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

const buildQueryParams = () => ({
  brand: brandFilter.value.trim() || undefined,
  series: seriesFilter.value.trim() || undefined,
  model_no: modelNoFilter.value.trim() || undefined,
  canonical_model_key: canonicalModelKey.value || undefined,
  publish_range_filter: publishRangeFilter.value,
  colleague_filter: colleagueFilter.value,
  price_min: typeof priceMin.value === 'number' ? priceMin.value : undefined,
  price_max: typeof priceMax.value === 'number' ? priceMax.value : undefined,
  page: currentPage.value,
  page_size: pageSize.value
})

const applyRouteFilters = () => {
  brandFilter.value = typeof route.query.brand === 'string' ? route.query.brand : ''
  seriesFilter.value = typeof route.query.series === 'string' ? route.query.series : ''
  modelNoFilter.value = typeof route.query.modelNo === 'string' ? route.query.modelNo : ''
}

const loadData = async ({ silent = false } = {}) => {
  if (!silent) loading.value = true
  try {
    const result = await itemProfileService.getItemProfiles(buildQueryParams())
    profiles.value = result?.items || []
    stats.value = result?.stats || {}
    totalItems.value = Number(result?.total || 0)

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

    loadFailed.value = false
  } catch (error) {
    console.error('获取商品详情列表失败:', error)
    loadFailed.value = true
    if (!silent) {
      ElMessage.error(normalizeErrorMessage(error, '商品详情列表加载失败，请检查后端服务'))
    }
  } finally {
    if (!silent) loading.value = false
  }
}

const handleSearch = async () => {
  clearSelection()
  if (currentPage.value !== 1) {
    currentPage.value = 1
    return
  }
  await loadData({ silent: true })
}

const resetFilters = async () => {
  brandFilter.value = ''
  seriesFilter.value = ''
  modelNoFilter.value = ''
  publishRangeFilter.value = 'all'
  colleagueFilter.value = 'all'
  priceMin.value = undefined
  priceMax.value = undefined
  currentPage.value = 1
  pageSize.value = 20
  clearSelection()
  await loadData({ silent: true })
}

const handleViewTitle = (item) => {
  selectedTitleItem.value = item
  titleDialogVisible.value = true
}

const handleSelectionChange = (rows) => {
  selectedRows.value = rows
}

const handleReparseItem = async (item) => {
  itemReparseLoadingId.value = item.id
  try {
    const res = await itemProfileService.reparseItemProfile(item.id)
    ElMessage.success(res?.message || '商品详情已重新解析')
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '商品详情再次解析失败'))
  } finally {
    itemReparseLoadingId.value = null
  }
}

const handleToggleSelectAll = () => {
  itemTableRef.value?.toggleAllSelection()
}

const clearSelection = () => {
  itemTableRef.value?.clearSelection()
  selectedRows.value = []
}

const handleDeleteItem = async (item) => {
  try {
    await ElMessageBox.confirm(`确认删除商品“${item.title || item.id}”吗？删除后会同步移除该商品及其详情记录。`, '删除商品详情', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }

  itemDeleteLoadingId.value = item.id
  try {
    const res = await itemProfileService.deleteItemProfile(item.id)
    clearSelection()
    ElMessage.success(res?.message || '商品详情已删除')
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '删除商品详情失败'))
  } finally {
    itemDeleteLoadingId.value = null
  }
}

const handleBatchDeleteItems = async () => {
  const targetIds = selectedRows.value.map(item => item.id).filter(Boolean)
  if (!targetIds.length) {
    ElMessage.warning('请先选择要删除的商品')
    return
  }

  try {
    await ElMessageBox.confirm(`确认删除选中的 ${targetIds.length} 条商品吗？删除后会同步移除对应详情记录。`, '批量删除商品详情', {
      type: 'warning',
      confirmButtonText: '批量删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }

  batchDeleteLoading.value = true
  try {
    const res = await itemProfileService.batchDeleteItemProfiles(targetIds)
    clearSelection()
    ElMessage.success(res?.message || `已删除 ${targetIds.length} 条商品详情`)
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '批量删除商品详情失败'))
  } finally {
    batchDeleteLoading.value = false
  }
}

const handleSetModelCover = async (item) => {
  if (!pickCoverMode.value) {
    ElMessage.warning('当前不在封面选择模式')
    return
  }

  if (!item?.id) {
    ElMessage.warning('未找到目标商品，无法设置封面')
    return
  }

  if (!getDisplayMediaUrl(item)) {
    ElMessage.warning('所选商品没有可用图片，无法设为封面')
    return
  }

  setModelCoverLoading.value = true
  settingCoverItemId.value = item.id
  try {
    const res = await modelAnalyticsService.setModelCover({
      canonicalModelKey: canonicalModelKey.value,
      coverItemId: item.id,
      brand: brandFilter.value.trim() || item.brand || undefined,
      series: seriesFilter.value.trim() || item.series || undefined,
      modelNo: item.modelNo || modelNoFilter.value.trim() || undefined
    })
    ElMessage.success(res?.message || '型号封面已更新')
    router.push({ name: 'ModelAnalytics' })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '设置型号封面失败'))
  } finally {
    setModelCoverLoading.value = false
    settingCoverItemId.value = ''
  }
}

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
  applyRouteFilters()
  await loadData()
  pollTimer.value = window.setInterval(() => {
    if (itemDeleteLoadingId.value || itemReparseLoadingId.value || batchDeleteLoading.value || setModelCoverLoading.value) {
      return
    }
    loadData({ silent: true })
  }, 10000)
})

onUnmounted(() => {
  if (pollTimer.value) {
    window.clearInterval(pollTimer.value)
  }
})
</script>

<style scoped>
.profile-filters {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.profile-filter-actions {
  display: flex;
  gap: 12px;
  align-items: center;
}

.item-batch-actions {
  margin: 8px 0 16px;
}

.item-image-fallback {
  width: 60px;
  height: 60px;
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

.cell-text-nowrap {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell-text-clamp-2 {
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  line-height: 1.35;
  max-height: calc(1.35em * 2);
  word-break: break-all;
}

.cell-text-clamp-3 {
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  line-height: 1.35;
  max-height: calc(1.35em * 3);
}

.cell-text-three-wrap {
  display: inline-block;
  width: 3em;
  min-width: 3em;
  white-space: normal;
  word-break: break-all;
  line-height: 1.35;
  vertical-align: top;
}

:deep(.nowrap-header-cell .cell) {
  white-space: nowrap !important;
  word-break: keep-all !important;
  overflow-wrap: normal !important;
}

.seller-publish-cell {
  line-height: 1.6;
}

.seller-publish-primary {
  color: #1f2937;
  font-weight: 600;
}

.seller-publish-primary-with-tag {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.seller-name-text {
  min-width: 0;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.seller-publish-secondary {
  color: #64748b;
  font-size: 12px;
  margin-top: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-pagination {
  margin-top: 18px;
  display: flex;
  justify-content: flex-end;
}

.stacked-cell {
  line-height: 1.45;
}

.stacked-cell-primary {
  color: #1f2937;
}

.stacked-cell-secondary {
  color: #64748b;
  font-size: 12px;
  margin-top: 2px;
}

.action-stack {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 2px;
}

.action-stack :deep(.el-button) {
  margin-left: 0;
  padding: 0;
  min-height: auto;
}

.title-dialog-content {
  color: #1f2937;
  line-height: 1.9;
  word-break: break-word;
  white-space: pre-wrap;
}

@media (max-width: 768px) {
  .profile-filter-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }
}
</style>
