<template>
  <div class="min-h-screen print:min-h-0 bg-page text-ink">
    <template v-if="hideChrome">
      <RouterView />
    </template>
    <div v-else class="flex min-h-screen">
      <!-- Desktop Sidebar -->
      <aside
        v-if="!isMobile"
        class="no-print flex flex-col w-52 lg:w-56 bg-white border-r border-slate-200/90 fixed inset-y-0 left-0 z-20 shadow-[1px_0_8px_rgba(15,23,42,0.03)] overflow-y-auto"
      >
        <!-- Brand Header -->
        <div class="px-4 py-4 border-b border-slate-100">
          <div class="flex items-center gap-2.5">
            <div class="w-9 h-9 rounded-xl bg-gradient-to-br from-brand to-blue-600 text-white flex items-center justify-center shadow-sm shrink-0">
              <svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M3 10.5L12 3l9 7.5" />
                <path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5" />
                <path d="M9 21v-6h6v6" />
              </svg>
            </div>
            <div class="min-w-0">
              <div class="text-[17px] font-bold text-ink tracking-tight leading-tight truncate">房租管理系统</div>
              <div class="text-[11px] text-slate-600 font-medium mt-0.5">账本与抄表工作台</div>
            </div>
          </div>

          <!-- Current User Pill -->
          <div class="mt-3.5 flex items-center justify-between gap-2 bg-slate-50 border border-slate-200/80 px-2.5 py-2 rounded-xl">
            <div class="flex items-center gap-2 min-w-0">
              <div class="relative w-7 h-7 rounded-full bg-brand-soft text-brand font-bold text-xs flex items-center justify-center shrink-0">
                {{ currentUserInitial }}
                <span class="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-ok ring-2 ring-white"></span>
              </div>
              <span class="text-sm font-semibold text-ink truncate">{{ currentUserLabel }}</span>
            </div>
            <span
              v-if="authState.user"
              class="text-[11px] font-semibold px-2 py-0.5 rounded-md shrink-0"
              :class="authState.user.role === 'admin' ? 'bg-brand-soft text-brand' : 'bg-emerald-50 text-ok'"
            >
              {{ authState.user.role === 'admin' ? '管理员' : '家庭' }}
            </span>
          </div>
        </div>

        <!-- Nav Links -->
        <nav class="flex-1 p-3 space-y-1 overflow-y-auto">
          <RouterLink
            v-for="item in navItems"
            :key="item.to"
            :to="item.to"
            class="group relative flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-[15px] font-medium transition-all"
            :class="
              isActive(item.to)
                ? 'bg-brand-soft text-brand font-semibold shadow-[inset_0_0_0_1px_rgba(22,119,255,0.14)]'
                : 'text-slate-600 hover:bg-slate-100/80 hover:text-ink'
            "
          >
            <span
              v-if="isActive(item.to)"
              class="absolute left-0 top-2 bottom-2 w-1 rounded-r-full bg-brand"
            ></span>

            <!-- Icons -->
            <svg v-if="item.icon === 'dashboard'" class="w-[18px] h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <rect x="3" y="3" width="7" height="9" rx="1.5" />
              <rect x="14" y="3" width="7" height="5" rx="1.5" />
              <rect x="14" y="12" width="7" height="9" rx="1.5" />
              <rect x="3" y="16" width="7" height="5" rx="1.5" />
            </svg>
            <svg v-else-if="item.icon === 'reading'" class="w-[18px] h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2" />
              <rect x="9" y="3" width="6" height="4" rx="1" />
              <path d="M9 12h6" />
              <path d="M9 16h4" />
            </svg>
            <svg v-else-if="item.icon === 'property'" class="w-[18px] h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18" />
              <path d="M2 22h20" />
              <path d="M10 6h4" />
              <path d="M10 10h4" />
              <path d="M10 14h4" />
              <path d="M10 18h4" />
            </svg>
            <svg v-else-if="item.icon === 'ai'" class="w-[18px] h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z" />
              <circle cx="12" cy="13" r="4" />
            </svg>
            <svg v-else-if="item.icon === 'audit'" class="w-[18px] h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9" />
              <polyline points="12 7 12 12 15.5 14" />
            </svg>
            <svg v-else class="w-[18px] h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
            </svg>

            <span>{{ item.label }}</span>
          </RouterLink>
        </nav>
      </aside>

      <!-- Main Workspace -->
      <main
        class="flex-1 min-w-0"
        :class="isMobile ? 'pb-20' : 'ml-52 lg:ml-56 pb-3 min-h-screen'"
      >
        <!-- Mobile Top User Bar -->
        <header
          v-if="isMobile"
          class="no-print sticky top-0 z-20 bg-white/95 backdrop-blur-sm border-b border-slate-200 px-4 py-2.5 flex items-center justify-between shadow-[0_1px_2px_rgba(15,23,42,0.03)]"
        >
          <div class="flex items-center gap-2">
            <div class="w-7 h-7 rounded-lg bg-gradient-to-br from-brand to-blue-600 text-white flex items-center justify-center">
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M3 10.5L12 3l9 7.5" />
                <path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5" />
              </svg>
            </div>
            <span class="font-bold text-ink text-base">房租管理系统</span>
          </div>
          <span class="inline-flex items-center gap-1.5 text-sm font-medium bg-slate-100 px-2.5 py-1 rounded-full text-slate-700">
            <span class="w-2 h-2 rounded-full bg-ok"></span>
            {{ currentUserLabel }}
          </span>
        </header>

        <div class="w-full px-3 sm:px-4 pt-3">
          <RouterView />
        </div>
      </main>

      <!-- Mobile Bottom Navigation -->
      <nav
        v-if="isMobile"
        class="no-print fixed bottom-0 inset-x-0 bg-white/95 backdrop-blur-sm border-t border-slate-200 z-30 grid grid-cols-5 h-16 shadow-[0_-2px_10px_rgba(15,23,42,0.05)]"
      >
        <RouterLink
          v-for="item in mobileNavItems"
          :key="item.to"
          :to="item.to"
          class="relative flex flex-col items-center justify-center gap-0.5 text-xs font-medium tap-target transition-colors"
          :class="isMobileActive(item.to) ? 'text-brand font-bold' : 'text-slate-600'"
        >
          <span
            v-if="isMobileActive(item.to)"
            class="absolute top-0 inset-x-4 h-0.5 rounded-b-full bg-brand"
          ></span>
          <svg v-if="item.icon === 'dashboard'" class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="3" width="7" height="9" rx="1.5" />
            <rect x="14" y="3" width="7" height="5" rx="1.5" />
            <rect x="14" y="12" width="7" height="9" rx="1.5" />
            <rect x="3" y="16" width="7" height="5" rx="1.5" />
          </svg>
          <svg v-else-if="item.icon === 'reading'" class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2" />
            <rect x="9" y="3" width="6" height="4" rx="1" />
            <path d="M9 12h6" />
          </svg>
          <svg v-else-if="item.icon === 'property'" class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18" />
            <path d="M2 22h20" />
          </svg>
          <svg v-else-if="item.icon === 'ai'" class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z" />
            <circle cx="12" cy="13" r="4" />
          </svg>
          <svg v-else class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
          </svg>
          <span>{{ item.shortLabel }}</span>
        </RouterLink>
      </nav>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { authState } from '@/api/client'
import { useDeviceLayout } from '@/utils/device'

const route = useRoute()
const { isMobile } = useDeviceLayout()

const hideChrome = computed(() => Boolean(route.meta?.hideChrome || route.meta?.public))

const currentUserLabel = computed(() =>
  authState.user ? authState.user.display_name : '未登录'
)

const currentUserInitial = computed(() => {
  const name = currentUserLabel.value || '?'
  return name.slice(0, 1).toUpperCase()
})

const navItems = [
  { to: '/', label: '首页看板', icon: 'dashboard' },
  { to: '/reading', label: '抄表收费', icon: 'reading' },
  { to: '/property', label: '房源与租户', icon: 'property' },
  { to: '/ai-vision', label: 'AI 拍照识表', icon: 'ai' },
  { to: '/audit-logs', label: '操作记录', icon: 'audit' },
  { to: '/settings', label: '系统设置', icon: 'settings' },
]

const mobileNavItems = [
  { to: '/', shortLabel: '看板', icon: 'dashboard' },
  { to: '/reading', shortLabel: '抄表', icon: 'reading' },
  { to: '/property', shortLabel: '房源', icon: 'property' },
  { to: '/ai-vision', shortLabel: '识表', icon: 'ai' },
  { to: '/settings', shortLabel: '更多', icon: 'settings' },
]

function isActive(path) {
  if (path === '/') return route.path === '/'
  return route.path.startsWith(path)
}

function isMobileActive(path) {
  if (path === '/settings' && route.path.startsWith('/audit-logs')) {
    return true
  }
  return isActive(path)
}
</script>
