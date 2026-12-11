import { createRouter, createWebHistory } from 'vue-router'
import { authState, silentRefresh } from '@/api/client'
import LoginView from '@/views/LoginView.vue'
import DashboardView from '@/views/DashboardView.vue'
import ReadingView from '@/views/ReadingView.vue'
import PropertyView from '@/views/PropertyView.vue'
import PrintSlipsView from '@/views/PrintSlipsView.vue'
import AiVisionView from '@/views/AiVisionView.vue'
import AuditLogView from '@/views/AuditLogView.vue'
import SettingsView from '@/views/SettingsView.vue'

const routes = [
  { path: '/login', name: 'login', component: LoginView, meta: { title: '登录', public: true } },
  { path: '/', name: 'dashboard', component: DashboardView, meta: { title: '首页看板' } },
  { path: '/reading', name: 'reading', component: ReadingView, meta: { title: '抄表收费' } },
  { path: '/property', name: 'property', component: PropertyView, meta: { title: '房源与租户' } },
  { path: '/ai-vision', name: 'ai-vision', component: AiVisionView, meta: { title: 'AI 拍照识表' } },
  { path: '/audit-logs', name: 'audit-logs', component: AuditLogView, meta: { title: '操作记录' } },
  { path: '/settings', name: 'settings', component: SettingsView, meta: { title: '系统设置' } },
  { path: '/print', name: 'print', component: PrintSlipsView, meta: { title: '打印收费条', hideChrome: true } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  if (!authState.initialized) {
    await silentRefresh()
  }
  const loggedIn = Boolean(authState.accessToken && authState.user)
  if (to.meta?.public) {
    if (loggedIn && to.path === '/login') {
      return { path: '/' }
    }
    return true
  }
  if (!loggedIn) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  return true
})

export default router
