import { createRouter, createWebHistory } from 'vue-router'

const MainLayout = () => import('../layout/MainLayout.vue')
const Dashboard = () => import('../views/Dashboard.vue')
const Items = () => import('../views/Items.vue')
const ItemProfiles = () => import('../views/ItemProfiles.vue')
const ModelAnalytics = () => import('../views/ModelAnalytics.vue')
const SellerCenter = () => import('../views/SellerCenter.vue')
const Settings = () => import('../views/Settings.vue')
const Accounts = () => import('../views/Accounts.vue')

const routes = [
  {
    path: '/',
    component: MainLayout,
    children: [
      {
        path: '',
        name: 'Dashboard',
        component: Dashboard,
        meta: { title: '商品监控' }
      },
      {
        path: 'items',
        name: 'Items',
        component: Items,
        meta: { title: '商品管理' }
      },
      {
        path: 'item-profiles',
        name: 'ItemProfiles',
        component: ItemProfiles,
        meta: { title: '商品详情列表' }
      },
      {
        path: 'model-analytics',
        name: 'ModelAnalytics',
        component: ModelAnalytics,
        meta: { title: '型号分析管理' }
      },
      {
        path: 'seller-center',
        name: 'SellerCenter',
        component: SellerCenter,
        meta: { title: '卖家管理中心' }
      },
      {
        path: 'settings',
        name: 'Settings',
        component: Settings,
        meta: { title: '系统设置' }
      },
      {
        path: 'accounts',
        name: 'Accounts',
        component: Accounts,
        meta: { title: '账号中心' }
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})

router.afterEach((to) => {
  const pageTitle = to.meta?.title ? `${to.meta.title} - 闲鱼 AI 监控系统` : '闲鱼 AI 监控系统'
  document.title = pageTitle
})

export default router
