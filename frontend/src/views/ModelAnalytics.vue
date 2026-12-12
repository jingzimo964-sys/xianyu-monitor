<template>
  <div>
    <el-card class="glass-card" shadow="hover" v-loading="loading">
      <template #header>
        <div class="analytics-header">
          <div>
            <div class="section-title" style="font-size: 18px;">型号分析管理</div>
            <div class="section-subtitle">按标准型号聚合展示近 30 天均价与商品数量；带点和不带点的同型号会自动合并。</div>
          </div>
          <el-space wrap>
            <el-tag type="info" effect="plain">型号数 {{ stats.totalModels || 0 }}</el-tag>
            <el-tag type="primary" effect="plain">近 30 天商品 {{ stats.totalItems30d || 0 }}</el-tag>
            <el-button @click="loadData({ silent: true })">刷新数据</el-button>
          </el-space>
        </div>
      </template>

      <el-alert
        title="当前为实时聚合视图，均价和数量基于数据库现有商品与近 30 天首次发现时间统计。"
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <el-alert
        v-if="loadFailed"
        title="型号分析列表加载失败，已保留上一次成功加载的结果。"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 16px;"
      />

      <div v-enter-search="handleSearch" class="analytics-filters">
        <el-select v-model="brandFilter" clearable filterable placeholder="请选择品牌">
          <el-option
            v-for="brand in brandOptions"
            :key="brand"
            :label="brand"
            :value="brand"
          />
        </el-select>
        <el-select v-model="seriesFilter" clearable filterable placeholder="请选择系列">
          <el-option
            v-for="series in availableSeriesOptions"
            :key="series"
            :label="series"
            :value="series"
          />
        </el-select>
        <el-input
          v-model="modelNoFilter"
          clearable
          placeholder="请输入型号，支持数字或带标点"
        />
        <el-select v-model="publishRangeFilter">
          <el-option label="全部最近出现时间" value="all" />
          <el-option label="近 7 天出现" value="7d" />
          <el-option label="近 30 天出现" value="30d" />
          <el-option label="近 90 天出现" value="90d" />
        </el-select>
        <el-input-number
          v-model="itemCountMin"
          :min="0"
          :precision="0"
          controls-position="right"
          placeholder="最少商品数"
          style="width: 100%;"
        />
        <el-input-number
          v-model="itemCountMax"
          :min="0"
          :precision="0"
          controls-position="right"
          placeholder="最多商品数"
          style="width: 100%;"
        />
        <div class="analytics-filter-actions">
          <el-button type="primary" @click="handleSearch">查询</el-button>
          <el-button @click="resetFilters">重置筛选</el-button>
        </div>
      </div>

      <el-table
        v-if="rows.length"
        :data="rows"
        stripe
        table-layout="auto"
      >
        <el-table-column label="封面图" width="108" align="center">
          <template #default="{ row }">
            <div class="cover-cell">
              <el-image
                v-if="row.coverImageUrl"
                :src="row.coverImageUrl"
                fit="cover"
                :preview-src-list="[row.coverImageUrl]"
                preview-teleported
                class="cover-cell__image"
              >
                <template #error>
                  <div class="cover-cell__fallback">加载失败</div>
                </template>
              </el-image>
              <div v-else class="cover-cell__fallback">无图片</div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="品牌" min-width="80">
          <template #default="{ row }">
            <div class="cell-text-nowrap">{{ row.brand || '无' }}</div>
          </template>
        </el-table-column>

        <el-table-column label="系列" min-width="100">
          <template #default="{ row }">
            <div class="cell-text-nowrap">{{ row.series || '无' }}</div>
          </template>
        </el-table-column>

        <el-table-column label="型号" width="180">
          <template #default="{ row }">
            <div class="model-cell">
              <div class="model-cell__primary">{{ row.modelNo || '无' }}</div>
              <div class="model-cell__secondary">标准键 {{ row.canonicalModelKey }}</div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="近 30 天平均价" width="130" align="center" header-align="right">
          <template #default="{ row }">
            <div class="price-cell">¥{{ formatPrice(row.avgPrice30d) }}</div>
          </template>
        </el-table-column>

        <el-table-column label="近 30 天商品数量" width="160" align="center" header-align="center">
          <template #default="{ row }">
            <el-tag type="primary" effect="plain">{{ row.itemCount30d || 0 }}</el-tag>
          </template>
        </el-table-column>

        <el-table-column label="最近出现时间" width="160">
          <template #default="{ row }">
            <div>{{ formatDateTime(row.latestSeenAt) }}</div>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="154" fixed="right">
          <template #default="{ row }">
            <div class="action-stack">
              <el-button type="primary" text @click="handleViewDetails(row)">查看明细</el-button>
              <el-button type="primary" text @click="handleReplaceCover(row)">更换封面</el-button>
              <el-button
                v-if="row.coverSourceType === 'manual'"
                type="danger"
                text
                :loading="coverClearingKey === row.canonicalModelKey"
                @click="handleClearCover(row)"
              >
                恢复自动
              </el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-else description="暂无符合筛选条件的型号数据" />

      <div v-if="totalItems" class="analytics-pagination">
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
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { vEnterSearch } from '../utils/enter-search'
import { modelAnalyticsService } from '../utils/api'

const router = useRouter()

const rows = ref([])
const stats = ref({})
const loading = ref(false)
const loadFailed = ref(false)
const totalItems = ref(0)
const currentPage = ref(1)
const pageSize = ref(20)
const pollTimer = ref(null)
const coverClearingKey = ref('')

const brandFilter = ref('')
const seriesFilter = ref('')
const modelNoFilter = ref('')
const brandOptions = ref([])
const allSeriesOptions = ref([])
const seriesByBrand = ref({})
const publishRangeFilter = ref('all')
const itemCountMin = ref(undefined)
const itemCountMax = ref(undefined)

const normalizeErrorMessage = (error, fallback) => error?.response?.data?.detail || error?.message || fallback

const availableSeriesOptions = computed(() => {
  const selectedBrand = brandFilter.value.trim()
  if (selectedBrand) {
    return seriesByBrand.value[selectedBrand] || []
  }
  return allSeriesOptions.value
})

const buildQueryParams = () => ({
  brand: brandFilter.value.trim() || undefined,
  series: seriesFilter.value.trim() || undefined,
  model_no: modelNoFilter.value.trim() || undefined,
  publish_range_filter: publishRangeFilter.value,
  item_count_min: typeof itemCountMin.value === 'number' ? itemCountMin.value : undefined,
  item_count_max: typeof itemCountMax.value === 'number' ? itemCountMax.value : undefined,
  page: currentPage.value,
  page_size: pageSize.value
})

const loadData = async ({ silent = false } = {}) => {
  if (!silent) loading.value = true
  try {
    const result = await modelAnalyticsService.getModelAnalytics(buildQueryParams())
    rows.value = result?.items || []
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
    console.error('获取型号分析列表失败:', error)
    loadFailed.value = true
    if (!silent) {
      ElMessage.error(normalizeErrorMessage(error, '型号分析列表加载失败，请检查后端服务'))
    }
  } finally {
    if (!silent) loading.value = false
  }
}

const loadFilterOptions = async () => {
  try {
    const result = await modelAnalyticsService.getFilterOptions()
    brandOptions.value = result?.brands || []
    allSeriesOptions.value = result?.allSeries || []
    seriesByBrand.value = result?.seriesByBrand || {}
  } catch (error) {
    console.error('获取型号分析筛选项失败:', error)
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
  brandFilter.value = ''
  seriesFilter.value = ''
  modelNoFilter.value = ''
  publishRangeFilter.value = 'all'
  itemCountMin.value = undefined
  itemCountMax.value = undefined
  currentPage.value = 1
  pageSize.value = 20
  await loadData({ silent: true })
}

const formatPrice = (value) => {
  if (typeof value !== 'number' || Number.isNaN(value)) return '-'
  return value.toFixed(2)
}

const formatDateTime = (value) => {
  if (!value) return '暂无'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return '暂无'
  return parsed.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

const buildDetailsQuery = (row, options = {}) => ({
  brand: row.brand && row.brand !== '无' ? row.brand : undefined,
  series: row.series && row.series !== '无' ? row.series : undefined,
  modelNo: row.modelNo && row.modelNo !== '无' ? row.modelNo : undefined,
  canonicalModelKey: row.canonicalModelKey || undefined,
  pickCover: options.pickCover ? '1' : undefined
})

const handleViewDetails = (row) => {
  router.push({
    name: 'ItemProfiles',
    query: buildDetailsQuery(row)
  })
}

const handleReplaceCover = (row) => {
  router.push({
    name: 'ItemProfiles',
    query: buildDetailsQuery(row, { pickCover: true })
  })
}

const handleClearCover = async (row) => {
  const canonicalModelKey = String(row.canonicalModelKey || '').trim()
  if (!canonicalModelKey) {
    ElMessage.warning('当前型号缺少标准键，暂时无法恢复自动封面')
    return
  }

  try {
    await ElMessageBox.confirm(
      `确认将型号 ${row.modelNo || canonicalModelKey} 恢复为自动封面吗？`,
      '恢复自动封面',
      {
        type: 'warning',
        confirmButtonText: '确认恢复',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }

  coverClearingKey.value = canonicalModelKey
  try {
    const result = await modelAnalyticsService.clearModelCover(canonicalModelKey)
    ElMessage.success(result?.message || '已恢复自动封面')
    await loadData({ silent: true })
  } catch (error) {
    ElMessage.error(normalizeErrorMessage(error, '恢复自动封面失败'))
  } finally {
    coverClearingKey.value = ''
  }
}

watch(pageSize, async () => {
  if (currentPage.value !== 1) {
    currentPage.value = 1
    return
  }
  await loadData({ silent: true })
})

watch(brandFilter, (value) => {
  const selectedBrand = String(value || '').trim()
  if (!selectedBrand) {
    return
  }
  if (seriesFilter.value && !availableSeriesOptions.value.includes(seriesFilter.value)) {
    seriesFilter.value = ''
  }
})

watch(currentPage, async () => {
  await loadData({ silent: true })
})

onMounted(async () => {
  await loadFilterOptions()
  await loadData()
  pollTimer.value = window.setInterval(() => {
    loadData({ silent: true })
  }, 15000)
})

onUnmounted(() => {
  if (pollTimer.value) {
    window.clearInterval(pollTimer.value)
  }
})
</script>

<style scoped>
.analytics-header {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
}

.analytics-filters {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.analytics-filter-actions {
  display: flex;
  gap: 12px;
  align-items: center;
}

.analytics-pagination {
  margin-top: 18px;
  display: flex;
  justify-content: flex-end;
}

.cover-cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.cover-cell__image {
  width: 60px;
  height: 60px;
  border-radius: 12px;
  background: #f5f7fa;
  flex-shrink: 0;
}

.cover-cell__fallback {
  width: 60px;
  height: 60px;
  border-radius: 12px;
  background: #f5f7fa;
  color: #909399;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  text-align: center;
  padding: 6px;
  box-sizing: border-box;
}

.cell-text-nowrap {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-cell {
  line-height: 1.45;
}

.model-cell__primary {
  color: #1f2937;
  font-weight: 600;
  word-break: break-all;
}

.model-cell__secondary {
  color: #64748b;
  font-size: 12px;
  margin-top: 2px;
  word-break: break-all;
}

.price-cell {
  font-weight: 700;
  color: #f56c6c;
}

.action-stack {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1.2;
}

@media (max-width: 768px) {
  .analytics-filter-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }
}
</style>
