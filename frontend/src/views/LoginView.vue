<template>
  <div class="min-h-screen flex items-center justify-center bg-gradient-to-br from-blue-50/90 via-[#F4F6FA] to-slate-100 px-4 py-8">
    <div class="w-full max-w-md bg-white rounded-2xl shadow-[0_12px_36px_-8px_rgba(15,23,42,0.12)] border border-slate-200/80 overflow-hidden">
      <div class="h-1.5 bg-gradient-to-r from-brand via-blue-500 to-sky-400"></div>

      <div class="p-7 sm:p-8">
        <div class="text-center">
          <div class="mx-auto w-14 h-14 rounded-2xl bg-gradient-to-br from-brand to-blue-600 text-white flex items-center justify-center shadow-md shadow-brand/20">
            <svg class="w-7 h-7" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M3 10.5L12 3l9 7.5" />
              <path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5" />
              <path d="M9 21v-6h6v6" />
            </svg>
          </div>
          <h1 class="mt-4 text-2xl font-bold text-ink tracking-tight">房租管理系统</h1>
          <p class="mt-1.5 text-slate-600 text-sm">家庭内部专用 · 请使用成员账号登录</p>
        </div>

        <form class="mt-7 space-y-5" @submit.prevent="handleSubmit">
          <div>
            <label class="block text-sm font-semibold text-slate-700 mb-1.5" for="username">登录用户名</label>
            <input
              id="username"
              v-model.trim="username"
              type="text"
              autocomplete="username"
              required
              placeholder="请输入登录用户名"
              class="w-full px-4 py-3 rounded-xl border border-slate-300 bg-slate-50/40 focus:bg-white focus:border-brand focus:ring-2 focus:ring-brand/20 outline-none transition-all tap-target"
            />
          </div>

          <div>
            <label class="block text-sm font-semibold text-slate-700 mb-1.5" for="password">登录密码</label>
            <div class="relative">
              <input
                id="password"
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                autocomplete="current-password"
                required
                placeholder="请输入密码"
                class="w-full pl-4 pr-14 py-3 rounded-xl border border-slate-300 bg-slate-50/40 focus:bg-white focus:border-brand focus:ring-2 focus:ring-brand/20 outline-none transition-all tap-target"
              />
              <button
                type="button"
                class="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-medium text-slate-600 hover:text-brand px-1.5 py-1 rounded"
                @click="showPassword = !showPassword"
              >
                {{ showPassword ? '隐藏' : '显示' }}
              </button>
            </div>
          </div>

          <div
            v-if="errorMsg"
            class="p-3 rounded-xl bg-red-50 border border-red-200 text-danger text-sm font-medium"
          >
            {{ errorMsg }}
          </div>

          <button
            type="submit"
            :disabled="submitting"
            class="w-full py-3 rounded-xl bg-brand hover:bg-brand-hover text-white text-base font-semibold shadow-sm shadow-brand/25 transition-all active:scale-[0.99] disabled:opacity-60 tap-target"
          >
            {{ submitting ? '正在登录...' : '登 录' }}
          </button>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiRequest, setAuthSession } from '@/api/client'

const router = useRouter()
const route = useRoute()

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const submitting = ref(false)
const errorMsg = ref('')

async function handleSubmit() {
  errorMsg.value = ''
  submitting.value = true
  try {
    const data = await apiRequest(
      '/api/v1/auth/login',
      {
        method: 'POST',
        body: { username: username.value, password: password.value },
      },
      { retryOn401: false }
    )
    setAuthSession(data.access_token, data.user)
    const rawRedirect = route.query.redirect
    const redirect =
      typeof rawRedirect === 'string' &&
      rawRedirect.startsWith('/') &&
      !rawRedirect.startsWith('//') &&
      !rawRedirect.startsWith('/\\')
        ? rawRedirect
        : '/'
    await router.replace(redirect)
  } catch (err) {
    errorMsg.value = err.detail || '登录失败，请检查用户名与密码'
  } finally {
    submitting.value = false
  }
}
</script>
