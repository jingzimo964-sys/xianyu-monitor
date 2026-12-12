<template>
  <div class="app-shell">
    <div class="app-shell__content">
      <el-container class="app-page" style="min-height: 100vh; padding: 20px 16px 28px;">
        <el-aside width="260px" class="glass-card" style="padding: 20px; border-radius: 24px; margin-right: 20px;" v-if="!isMobile">
          <div style="display: flex; align-items: center; gap: 14px;">
            <div style="width: 48px; height: 48px; border-radius: 16px; display: inline-flex; align-items: center; justify-content: center; background: linear-gradient(135deg, #409eff, #79bbff); color: white;">
              <el-icon size="24"><Monitor /></el-icon>
            </div>
            <div>
              <div style="font-size: 18px; font-weight: 700; color: #1f2937;">闲鱼 AI 监控</div>
              <div style="margin-top: 4px; font-size: 12px; color: #64748b;">Element Plus 商务控制台</div>
            </div>
          </div>

          <el-menu
            :default-active="String(route.name)"
            :default-openeds="defaultOpenedMenus"
            style="margin-top: 24px; background: transparent;"
            @select="handleSelect"
          >
            <template v-for="item in navItems" :key="item.name">
              <el-sub-menu v-if="item.children?.length" :index="item.name">
                <template #title>
                  <el-icon><component :is="item.icon" /></el-icon>
                  <span>{{ item.label }}</span>
                </template>
                <el-menu-item v-for="child in item.children" :key="child.name" :index="child.name">
                  {{ child.label }}
                </el-menu-item>
              </el-sub-menu>
              <el-menu-item v-else :index="item.name">
                <el-icon><component :is="item.icon" /></el-icon>
                <span>{{ item.label }}</span>
              </el-menu-item>
            </template>
          </el-menu>
        </el-aside>

        <el-container style="min-width: 0;">
          <el-header class="glass-card" style="height: auto; padding: 18px 20px; border-radius: 24px;">
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;">
              <div style="display: flex; align-items: flex-start; gap: 12px;">
                <el-button v-if="isMobile" circle @click="drawerVisible = true">
                  <el-icon><Menu /></el-icon>
                </el-button>
                <div>
                  <div style="font-size: 13px; color: #64748b;">业务控制台</div>
                  <div style="margin-top: 4px; font-size: 24px; font-weight: 700; color: #1f2937;">{{ pageTitle }}</div>
                  <div style="margin-top: 6px; font-size: 13px; line-height: 1.7; color: #64748b;">{{ pageDescription }}</div>
                </div>
              </div>

              <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;">
                <el-tag effect="light" round type="info">{{ todayLabel }}</el-tag>
                <el-badge is-dot type="success">
                  <el-tag effect="dark" round type="success">监控服务在线</el-tag>
                </el-badge>
              </div>
            </div>
          </el-header>

          <el-main style="padding: 20px 0 0;">
            <router-view v-slot="{ Component }">
              <transition name="fade" mode="out-in">
                <component :is="Component" />
              </transition>
            </router-view>
          </el-main>
        </el-container>
      </el-container>

      <el-drawer
        v-model="drawerVisible"
        size="260px"
        direction="ltr"
        :with-header="false"
      >
        <div style="padding: 8px 4px 4px;">
          <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 20px;">
            <div style="width: 42px; height: 42px; border-radius: 14px; display: inline-flex; align-items: center; justify-content: center; background: linear-gradient(135deg, #409eff, #79bbff); color: white;">
              <el-icon size="22"><Monitor /></el-icon>
            </div>
            <div>
              <div style="font-size: 16px; font-weight: 700; color: #1f2937;">闲鱼 AI 监控</div>
              <div style="margin-top: 4px; font-size: 12px; color: #64748b;">移动端导航</div>
            </div>
          </div>

          <el-menu
            :default-active="String(route.name)"
            :default-openeds="defaultOpenedMenus"
            @select="handleSelect"
          >
            <template v-for="item in navItems" :key="item.name">
              <el-sub-menu v-if="item.children?.length" :index="item.name">
                <template #title>
                  <el-icon><component :is="item.icon" /></el-icon>
                  <span>{{ item.label }}</span>
                </template>
                <el-menu-item v-for="child in item.children" :key="child.name" :index="child.name">
                  {{ child.label }}
                </el-menu-item>
              </el-sub-menu>
              <el-menu-item v-else :index="item.name">
                <el-icon><component :is="item.icon" /></el-icon>
                <span>{{ item.label }}</span>
              </el-menu-item>
            </template>
          </el-menu>
        </div>
      </el-drawer>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  CreditCard,
  DataBoard,
  Goods,
  Menu,
  Monitor,
  User,
  Setting
} from '@element-plus/icons-vue'

const route = useRoute()
const router = useRouter()
const drawerVisible = ref(false)
const isMobile = ref(false)

const navItems = [
  {
    name: 'Dashboard',
    to: '/',
    label: '监控大盘',
    description: '查看抓取、命中与执行状态',
    icon: DataBoard
  },
  {
    name: 'GoodsGroup',
    label: '商品管理',
    description: '查看商品列表与筛选管理',
    icon: Goods,
    children: [
      {
        name: 'Items',
        to: '/items',
        label: '商品列表',
        description: '查看商品列表与筛选管理',
      },
      {
        name: 'ItemProfiles',
        to: '/item-profiles',
        label: '商品详情列表',
        description: '查看结构化字段并执行删除清理',
      },
      {
        name: 'ModelAnalytics',
        to: '/model-analytics',
        label: '型号分析管理',
        description: '按型号聚合查看近 30 天均价与商品数量',
      }
    ]
  },
  {
    name: 'SellerCenter',
    to: '/seller-center',
    label: '卖家管理中心',
    description: '按卖家聚合查看并维护同行标记',
    icon: User
  },
  {
    name: 'Settings',
    to: '/settings',
    label: '系统设置',
    description: '配置规则、频率和通知渠道',
    icon: Setting
  },
  {
    name: 'Accounts',
    to: '/accounts',
    label: '账号中心',
    description: '管理登录态、账号检测与轮换',
    icon: CreditCard
  }
]

const defaultOpenedMenus = ['GoodsGroup']
const flatNavItems = navItems.flatMap(item => item.children?.length ? item.children : item)

const pageTitle = computed(() => route.meta?.title || '控制台')
const pageDescription = computed(() => ({
  Dashboard: '使用统一卡片、表格和趋势图组件展示抓取表现、AI 命中效果和执行状态。',
  Items: '集中查看抓取商品、筛选条件、图片状态和手动执行动作，便于日常运营管理。',
  ItemProfiles: '集中查看品牌、系列、型号等结构化字段，并支持按条件筛选和删除清理。',
  ModelAnalytics: '按标准型号聚合展示近 30 天均价、商品数量与最近出现时间，便于分析热门型号。',
  SellerCenter: '按卖家维度集中查看昵称、状态、关联商品与最近活跃情况，并支持维护同行标记。',
  Settings: '使用标准化表单、分组卡片和固定操作区维护监控规则与系统参数。',
  Accounts: '管理闲鱼登录态、多账号切换、Cookie 有效性检测与后续轮换抓取能力。'
}[route.name] || '统一查看监控系统的运行状态和关键操作。'))

const todayLabel = computed(() => new Date().toLocaleDateString('zh-CN', {
  year: 'numeric',
  month: 'long',
  day: 'numeric',
  weekday: 'long'
}))

const syncMobileState = () => {
  isMobile.value = window.innerWidth < 1200
}

const handleSelect = (name) => {
  const target = flatNavItems.find(item => item.name === name)
  if (target) {
    router.push(target.to)
  }
  drawerVisible.value = false
}

onMounted(() => {
  syncMobileState()
  window.addEventListener('resize', syncMobileState)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', syncMobileState)
})
</script>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
