<template>
  <div>
    <el-row :gutter="16">
      <el-col :xs="24" :md="8">
        <el-card class="glass-card" shadow="hover" v-loading="loading">
          <div class="stat-card">
            <div class="stat-card__label">总卖家数</div>
            <div class="stat-card__value">{{ stats.total }}</div>
            <div class="stat-card__hint">已聚合去重后的卖家昵称数量</div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="8">
        <el-card class="glass-card" shadow="hover" v-loading="loading">
          <div class="stat-card">
            <div class="stat-card__label">同行数</div>
            <div class="stat-card__value stat-card__value--danger">{{ stats.colleague }}</div>
            <div class="stat-card__hint">手动标记和自动识别都会计入这里</div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="8">
        <el-card class="glass-card" shadow="hover" v-loading="loading">
          <div class="stat-card">
            <div class="stat-card__label">个人卖家数</div>
            <div class="stat-card__value stat-card__value--info">{{ stats.personal }}</div>
            <div class="stat-card__hint">未进入同行名单的卖家统一归为个人卖家</div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px;">
      <el-col :xs="24" :xl="24">
        <el-card class="glass-card" shadow="hover" v-loading="loading">
          <template #header>
            <div class="seller-header">
              <div>
                <div class="section-title" style="font-size: 18px;">卖家列表</div>
                <div class="section-subtitle">按卖家昵称聚合展示状态、关联商品数、最近活跃时间，并支持直接维护同行标记。</div>
              </div>
              <el-space wrap>
                <el-tag type="info" effect="plain">共 {{ totalItems }} 位卖家</el-tag>
                <el-button @click="loadData({ silent: true })" :loading="loading">刷新数据</el-button>
                <el-button @click="resetFilters">重置筛选</el-button>
              </el-space>
            </div>
          </template>

          <el-alert
            v-if="loadFailed"
            title="卖家列表加载失败，已保留上一次成功加载的结果。"
            type="warning"
            :closable="false"
            show-icon
            style="margin-bottom: 16px;"
          />

          <div v-enter-search="handleSearch" class="seller-filters">
            <el-input v-model="filters.keyword" clearable placeholder="搜索卖家昵称，如 上海表哥" />
            <el-select v-model="filters.status">
              <el-option label="全部状态" value="all" />
              <el-option label="只看同行" value="colleague" />
              <el-option label="只看个人卖家" value="personal" />
            </el-select>
            <el-input-number
              v-model="filters.itemCountMin"
              :min="0"
              :precision="0"
              controls-position="right"
              placeholder="最少商品数"
              style="width: 100%;"
            />
            <el-input-number
              v-model="filters.itemCountMax"
              :min="0"
              :precision="0"
              controls-position="right"
              placeholder="最多商品数"
              style="width: 100%;"
            />
            <el-select v-model="filters.activeRange">
              <el-option label="全部活跃时间" value="all" />
              <el-option label="近 1 小时" value="1h" />
              <el-option label="近 24 小时" value="24h" />
              <el-option label="近 3 天" value="3d" />
              <el-option label="近 7 天" value="7d" />
            </el-select>
            <div class="seller-filter-actions">
              <el-button type="primary" @click="handleSearch">查询</el-button>
              <el-button @click="resetFilters">重置筛选</el-button>
            </div>
          </div>

          <el-table v-if="sellerRows.length" :data="sellerRows" stripe table-layout="auto">
            <el-table-column label="卖家昵称" min-width="180">
              <template #default="{ row }">
                <div class="seller-name-cell">
                  <el-avatar :size="36">{{ row.sellerName.slice(0, 1) }}</el-avatar>
                  <div>
                    <div class="seller-name-cell__name" @click="openSellerDrawer(row)">{{ row.sellerName }}</div>
                    <div class="seller-name-cell__sub">最近关键词：{{ normalizeText(row.latestKeyword) }}</div>
                  </div>
                </div>
              </template>
            </el-table-column>

            <el-table-column label="身份" width="120" align="center">
              <template #default="{ row }">
                <el-tag :type="row.isColleague ? 'danger' : 'info'" effect="plain">
                  {{ row.isColleague ? '同行' : '个人卖家' }}
                </el-tag>
              </template>
            </el-table-column>

            <el-table-column label="关联商品数" width="120" align="center">
              <template #default="{ row }">
                <el-button text class="seller-count-button" @click="openSellerDrawer(row)">{{ row.itemCount }}</el-button>
              </template>
            </el-table-column>

            <el-table-column label="最近上架" width="150">
              <template #default="{ row }">{{ formatActivityLabel(row) }}</template>
            </el-table-column>

            <el-table-column label="最后更新时间" width="170">
              <template #default="{ row }">{{ formatDateTime(row.updatedAt) }}</template>
            </el-table-column>

            <el-table-column label="操作" min-width="240" fixed="right">
              <template #default="{ row }">
                <el-space wrap>
                  <el-button
                    v-if="!row.isColleague"
                    size="small"
                    type="primary"
                    plain
                    :loading="actionLoadingSellerName === row.sellerName"
                    @click="handleMarkColleague(row)"
                  >
                    标记为同行
                  </el-button>
                  <el-button
                    v-else
                    size="small"
                    type="warning"
                    plain
                    :loading="actionLoadingSellerName === row.sellerName"
                    @click="handleUnmarkColleague(row)"
                  >
                    取消标记
                  </el-button>
                  <el-button size="small" text @click="openSellerDrawer(row)">
                    查看详情
                  </el-button>
                </el-space>
              </template>
            </el-table-column>
          </el-table>

          <el-empty v-else description="暂无符合筛选条件的卖家" />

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
      </el-col>
    </el-row>

    <el-drawer
      v-model="drawerVisible"
      :title="selectedSeller?.sellerName ? `${selectedSeller.sellerName} · 卖家详情` : '卖家详情'"
      size="min(92vw, 520px)"
    >
      <template v-if="selectedSeller">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="卖家昵称">{{ selectedSeller.sellerName }}</el-descriptions-item>
          <el-descriptions-item label="当前身份">
            <el-tag :type="selectedSeller.isColleague ? 'danger' : 'info'" effect="plain">
              {{ selectedSeller.isColleague ? '同行' : '个人卖家' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="关联商品数">{{ selectedSeller.itemCount }}</el-descriptions-item>
          <el-descriptions-item label="最近关键词">{{ normalizeText(selectedSeller.latestKeyword) }}</el-descriptions-item>
          <el-descriptions-item label="最近活跃">{{ formatActivityLabel(selectedSeller) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatDateTime(selectedSeller.updatedAt) }}</el-descriptions-item>
        </el-descriptions>

        <div class="drawer-section">
          <div class="section-title" style="font-size: 16px;">最近商品</div>
          <div class="section-subtitle">展示该卖家最近出现的 3 条商品，便于判断是否需要维护同行标记。</div>
          <el-empty v-if="!selectedSeller.recentItems?.length" description="暂无最近商品" />
          <div v-else class="recent-item-list">
            <div v-for="item in selectedSeller.recentItems" :key="item.id" class="recent-item-card">
              <div class="recent-item-card__media">
                <el-image
                  v-if="item.displayMediaUrl"
                  :src="item.displayMediaUrl"
                  fit="cover"
                  :preview-src-list="[item.displayMediaUrl]"
                  preview-teleported
                  class="recent-item-card__image"
                />
                <div v-else class="recent-item-card__image recent-item-card__image--placeholder">
                  暂无图片
                </div>
              </div>
              <div class="recent-item-card__content">
                <div class="recent-item-card__title">{{ item.title || item.id }}</div>
                <div class="recent-item-card__meta">价格：{{ item.price ?? '-' }} / 关键词：{{ normalizeText(item.keyword) }}</div>
                <div class="recent-item-card__meta">发布时间：{{ item.publishTime || '暂无' }}</div>
              </div>
            </div>
          </div>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { vEnterSearch } from '../utils/enter-search'
import { sellerService } from '../utils/api'

const filters = reactive({
  keyword: '',
  status: 'all',
  itemCountMin: null,
  itemCountMax: null,
  activeRange: 'all'
})

const sellerRows = ref([])
const stats = ref({
  total: 0,
  colleague: 0,
  personal: 0
})
const totalItems = ref(0)
const currentPage = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const loadFailed = ref(false)
const actionLoadingSellerName = ref('')
const drawerVisible = ref(false)
const selectedSeller = ref(null)

const normalizeErrorMessage = (error, fallback) => error?.response?.data?.detail || error?.message || fallback

const normalizeText = (value) => {
  const text = String(value || '').trim()
  return text || '无'
}

const formatDateTime = (value) => {
  if (!value) return '暂无'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '暂无'
  return date.toLocaleString('zh-CN', {
    hour12: false
  })
}

const formatRelativeTime = (value) => {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const diff = Date.now() - date.getTime()
  const hour = 60 * 60 * 1000
  const day = 24 * hour
  if (diff < hour) return '近 1 小时'
  if (diff < day) return `近 ${Math.max(1, Math.floor(diff / hour))} 小时`
  return `近 ${Math.max(1, Math.floor(diff / day))} 天`
}

const formatActivityLabel = (seller) => {
  if (seller?.latestPublishTime) {
    return seller.latestPublishTime
  }
  const relative = formatRelativeTime(seller?.latestActivityAt)
  return relative ? `${relative}活跃` : '暂无'
}

const buildQueryParams = () => ({
  keyword: filters.keyword.trim() || undefined,
  status: filters.status,
  item_count_min: typeof filters.itemCountMin === 'number' ? filters.itemCountMin : undefined,
  item_count_max: typeof filters.itemCountMax === 'number' ? filters.itemCountMax : undefined,
  active_range: filters.activeRange,
  page: currentPage.value,
  page_size: pageSize.value
})

const loadData = async ({ silent = false } = {}) => {
  if (!silent) loading.value = true
  try {
    const result = await sellerService.getSellers(buildQueryParams())
    sellerRows.value = result?.items || []
    stats.value = result?.stats || { total: 0, colleague: 0, personal: 0 }
    totalItems.value = Number(result?.total || 0)

    if (selectedSeller.value?.sellerName) {
      selectedSeller.value = sellerRows.value.find(row => row.sellerName === selectedSeller.value.sellerName) || selectedSeller.value
    }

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
    console.error('获取卖家列表失败:', error)
    loadFailed.value = true
    if (!silent) {
      ElMessage.error(normalizeErrorMessage(error, '卖家列表加载失败，请检查后端服务'))
    }
  } finally {
    if (!silent) loading.value = false
  }
}

const handleSearch = async () => {
  if (currentPage.value !== 1) {
    currentPage.value = 1
    return
  }
  await loadData({ silent: true })
}

const resetFilters = async () => {
  filters.keyword = ''
  filters.status = 'all'
  filters.itemCountMin = null
  filters.itemCountMax = null
  filters.activeRange = 'all'
  currentPage.value = 1
  pageSize.value = 20
  await loadData({ silent: true })
}

const openSellerDrawer = (seller) => {
  selectedSeller.value = seller
  drawerVisible.value = true
}

const handleMarkColleague = async (seller) => {
  actionLoadingSellerName.value = seller.sellerName
  try {
    const res = await sellerService.markColleague(seller.sellerName, seller.itemCount)
    ElMessage.success(res?.message || '已标记为同行')
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '标记同行失败'))
  } finally {
    actionLoadingSellerName.value = ''
  }
}

const handleUnmarkColleague = async (seller) => {
  actionLoadingSellerName.value = seller.sellerName
  try {
    const res = await sellerService.unmarkColleague(seller.sellerName)
    ElMessage.success(res?.message || '已取消同行标记')
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '取消同行标记失败'))
  } finally {
    actionLoadingSellerName.value = ''
  }
}

watch(pageSize, async () => {
  if (currentPage.value !== 1) {
    currentPage.value = 1
    return
  }
  await loadData({ silent: true })
})

watch(currentPage, async () => {
  await loadData({ silent: true })
})

onMounted(async () => {
  await loadData()
})
</script>

<style scoped>
.seller-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.seller-hero__content {
  max-width: 760px;
}

.seller-hero__tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.stat-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.stat-card__label {
  font-size: 13px;
  color: #64748b;
}

.stat-card__value {
  font-size: 34px;
  line-height: 1;
  font-weight: 700;
  color: #1f2937;
}

.stat-card__value--danger {
  color: #f56c6c;
}

.stat-card__value--info {
  color: #409eff;
}

.stat-card__hint {
  font-size: 13px;
  color: #94a3b8;
}

.seller-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.seller-filters {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.seller-filter-actions {
  display: flex;
  gap: 12px;
  align-items: center;
}

.seller-name-cell {
  display: flex;
  align-items: center;
  gap: 10px;
}

.seller-name-cell__name {
  font-weight: 600;
  color: #1f2937;
  cursor: pointer;
}

.seller-name-cell__sub {
  margin-top: 4px;
  font-size: 12px;
  color: #94a3b8;
}

.seller-count-button {
  font-weight: 700;
}

.drawer-section {
  margin-top: 20px;
}

.recent-item-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 12px;
}

.recent-item-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 14px;
  background: rgba(248, 250, 252, 0.9);
}

.recent-item-card__media {
  flex-shrink: 0;
}

.recent-item-card__image {
  width: 72px;
  height: 72px;
  border-radius: 12px;
  background: #f1f5f9;
}

.recent-item-card__image--placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  color: #94a3b8;
}

.recent-item-card__content {
  min-width: 0;
  flex: 1;
}

.recent-item-card__title {
  font-weight: 600;
  color: #1f2937;
  line-height: 1.5;
}

.recent-item-card__meta {
  margin-top: 6px;
  font-size: 12px;
  color: #64748b;
}

.item-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}

@media (max-width: 1200px) {
  .seller-filters {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .seller-filters {
    grid-template-columns: 1fr;
  }

  .seller-filter-actions {
    flex-wrap: wrap;
  }
}
</style>
