<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold text-ink tracking-tight">家庭操作记录</h1>
        <p class="text-sm text-slate-600 mt-0.5">永久留存每位成员的抄表、收款、入住退租与修改记录，支持安全一键撤销</p>
      </div>
      <button
        type="button"
        class="ui-btn-secondary px-4 py-2 tap-target inline-flex items-center gap-1.5"
        @click="loadLogs"
      >
        <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="23 4 23 10 17 10" />
          <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
        </svg>
        <span>刷新记录</span>
      </button>
    </div>

    <div
      v-if="notice"
      class="fixed top-4 left-1/2 -translate-x-1/2 z-[60] w-[calc(100%-2rem)] max-w-xl px-4 py-3 rounded-2xl border shadow-lg text-sm font-semibold flex items-center justify-between gap-3"
      :class="noticeType === 'error' ? 'bg-red-50 border-red-300 text-danger' : 'bg-emerald-50 border-emerald-300 text-ok'"
    >
      <span>{{ notice }}</span>
      <button type="button" class="text-xs underline shrink-0" @click="notice = ''">关闭</button>
    </div>

    <!-- Filters -->
    <div class="ui-card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
      <select
        v-model="filters.user_id"
        class="ui-input px-3 py-2 tap-target"
        @change="resetAndLoad"
      >
        <option value="">全部操作人</option>
        <option v-for="actor in actors" :key="actor.id" :value="String(actor.id)">
          {{ actor.display_name }} ({{ actor.username }})
        </option>
      </select>

      <select
        v-model="filters.building_id"
        class="ui-input px-3 py-2 tap-target"
        @change="resetAndLoad"
      >
        <option value="">全部楼栋</option>
        <option v-for="b in buildings" :key="b.id" :value="String(b.id)">
          {{ b.name }}
        </option>
      </select>

      <input
        v-model.trim="filters.room_number"
        type="text"
        placeholder="搜索房号（如 201）"
        class="ui-input px-3 py-2 tap-target"
        @keyup.enter="resetAndLoad"
      />

      <select
        v-model="filters.action"
        class="ui-input px-3 py-2 tap-target"
        @change="resetAndLoad"
      >
        <option value="">全部操作类型</option>
        <option value="update_reading">抄表改动</option>
        <option value="batch_update_reading">批量抄表</option>
        <option value="clear_month_readings">清空水电</option>
        <option value="meter_reset">换表/改底数</option>
        <option value="toggle_paid">单户收款</option>
        <option value="batch_toggle_paid">批量收款/未收</option>
        <option value="update_bill">修改账单</option>
        <option value="check_in">办理入住</option>
        <option value="check_out">退租结算</option>
        <option value="update_lease">编辑租约</option>
        <option value="update_building">修改楼栋/单价</option>
        <option value="create_building">新建楼栋</option>
        <option value="archive_building">归档楼栋</option>
        <option value="restore_building">恢复楼栋</option>
        <option value="delete_building">删除楼栋</option>
        <option value="reorder_buildings">楼栋排序</option>
        <option value="batch_create_rooms">批量建房</option>
        <option value="archive_room">归档房间</option>
        <option value="restore_room">恢复房间</option>
        <option value="delete_room">删除房间</option>
        <option value="reveal_id_card">查身份证</option>
        <option value="update_settings">系统配置</option>
        <option value="excel_import">Excel 导入</option>
        <option value="undo">撤销操作</option>
      </select>

      <button
        type="button"
        class="ui-btn-primary px-4 py-2 tap-target"
        @click="resetAndLoad"
      >
        查询
      </button>
    </div>

    <!-- List -->
    <div class="ui-card overflow-hidden">
      <div v-if="loading" class="p-10 text-center text-slate-600">正在加载操作记录...</div>
      <div v-else-if="logs.length === 0" class="p-10 text-center text-slate-600">暂无匹配的操作记录</div>
      <div v-else class="divide-y divide-slate-100">
        <div
          v-for="item in logs"
          :key="item.id"
          class="p-4 flex flex-col sm:flex-row sm:items-start gap-2.5 sm:gap-4 hover:bg-slate-50/70 transition-colors"
          :class="item.is_reverted ? 'opacity-65 bg-slate-50/40' : ''"
        >
          <!-- Actor & Time -->
          <div class="flex items-center gap-2.5 shrink-0 sm:w-56">
            <span class="px-2.5 py-0.5 rounded-full text-xs font-bold bg-brand-soft text-brand shrink-0">
              {{ item.user_display_name }}
            </span>
            <span class="text-xs text-slate-600 tabular-nums">{{ formatTime(item.created_at) }}</span>
          </div>

          <!-- Summary & Human-Readable Diff Pills -->
          <div class="flex-1 min-w-0 space-y-2">
            <div class="flex flex-wrap items-center gap-2">
              <span
                class="px-2 py-0.5 rounded-md text-xs font-semibold shrink-0"
                :class="actionBadgeClass(item.action)"
              >
                {{ actionLabel(item.action) }}
              </span>
              <span
                v-if="item.room_number"
                class="px-2 py-0.5 rounded-md bg-slate-100 text-ink text-xs font-bold tabular-nums shrink-0"
              >
                {{ item.room_number }} 房
              </span>
              <span class="text-[15px] text-ink font-medium" :class="item.is_reverted ? 'line-through text-slate-600' : ''">
                {{ cleanSummary(item) }}
              </span>
            </div>

            <!-- Human-readable change chips -->
            <div v-if="formatChangePills(item).length > 0" class="flex flex-wrap items-center gap-1.5">
              <span
                v-for="(pill, pidx) in formatChangePills(item)"
                :key="pidx"
                class="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg bg-slate-100/90 text-slate-700 border border-slate-200/70 tabular-nums"
              >
                <span class="text-slate-600">{{ pill.label }}</span>
                <span v-if="pill.oldText !== null" class="text-slate-600 line-through">{{ pill.oldText }}</span>
                <span v-if="pill.oldText !== null" class="text-slate-600">→</span>
                <span class="font-semibold text-ink">{{ pill.newText }}</span>
              </span>
            </div>

            <!-- Batch collapsible detail -->
            <div v-if="getBatchItems(item).length > 0" class="space-y-1.5">
              <button
                type="button"
                class="inline-flex items-center gap-1.5 py-1.5 text-xs font-medium text-brand hover:underline"
                @click="toggleBatchExpand(item.id)"
              >
                <span>{{ expandedBatchIds.has(item.id) ? '收起房间明细 ▲' : `查看涉及的 ${getBatchItems(item).length} 间房明细 ▼` }}</span>
              </button>
              <div
                v-if="expandedBatchIds.has(item.id)"
                class="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 flex flex-wrap gap-1.5 max-h-48 overflow-y-auto"
              >
                <span
                  v-for="(bi, bidx) in getBatchItems(item)"
                  :key="bidx"
                  class="px-2 py-0.5 rounded-md bg-white border border-slate-200 text-xs text-slate-700 tabular-nums"
                >
                  {{ formatBatchItemText(bi) }}
                </span>
              </div>
            </div>
          </div>

          <!-- Undo Button -->
          <div class="shrink-0 flex items-center sm:pt-0.5">
            <span
              v-if="item.is_reverted"
              class="px-3 py-1 rounded-lg bg-slate-100 text-slate-600 text-xs font-semibold"
            >
              已撤销
            </span>
            <button
              v-else-if="item.can_undo"
              type="button"
              :disabled="undoingId === item.id"
              class="px-4 py-2 min-h-[38px] rounded-xl border border-amber-300 text-amber-800 bg-amber-50 hover:bg-amber-100 text-xs font-semibold transition-colors disabled:opacity-50"
              @click="askUndo(item)"
            >
              {{ undoingId === item.id ? '撤销中...' : '撤销' }}
            </button>
          </div>
        </div>
      </div>

      <!-- Pagination -->
      <div
        v-if="total > pageSize"
        class="px-4 py-3 border-t border-slate-200 bg-slate-50/50 flex items-center justify-between text-sm text-slate-600"
      >
        <span class="tabular-nums">共 {{ total }} 条 · 第 {{ page }} / {{ totalPages }} 页</span>
        <div class="flex gap-2">
          <button
            type="button"
            :disabled="page <= 1"
            class="ui-btn-secondary px-3 py-1.5 text-sm"
            @click="page--; loadLogs()"
          >
            上一页
          </button>
          <button
            type="button"
            :disabled="page >= totalPages"
            class="ui-btn-secondary px-3 py-1.5 text-sm"
            @click="page++; loadLogs()"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- In-app Undo Confirmation Modal -->
    <div
      v-if="undoConfirmItem"
      class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-[2px] flex items-center justify-center p-4"
      @click.self="undoConfirmItem = null"
    >
      <div class="bg-white rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl border border-slate-200/80">
        <h3 class="text-lg font-bold text-ink">确认撤销操作</h3>
        <p class="text-sm text-slate-600 leading-relaxed">
          确定要撤销以下操作并恢复原值吗？
        </p>
        <div class="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-sm text-ink font-medium">
          {{ undoConfirmItem.summary }}
        </div>
        <div class="flex justify-end gap-2.5 pt-2">
          <button
            type="button"
            class="ui-btn-secondary px-4 py-2"
            @click="undoConfirmItem = null"
          >
            取消
          </button>
          <button
            type="button"
            class="ui-btn-primary px-5 py-2"
            @click="confirmUndo"
          >
            确定撤销
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { apiRequest, authState } from '@/api/client'
import { formatLocalDateTime, formatMoneyCents, formatReadingX10 } from '@/utils/format'

const loading = ref(false)
const logs = ref([])
const actors = ref([])
const buildings = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 30

const notice = ref('')
const noticeType = ref('ok')
const undoingId = ref(null)
const undoConfirmItem = ref(null)
const expandedBatchIds = ref(new Set())

const filters = reactive({
  user_id: '',
  building_id: '',
  room_number: '',
  action: '',
})

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

const ACTION_META = {
  update_reading: { label: '抄表', cls: 'bg-sky-50 text-sky-700' },
  batch_update_reading: { label: '批量抄表', cls: 'bg-sky-50 text-sky-700' },
  clear_month_readings: { label: '清空水电', cls: 'bg-rose-50 text-danger' },
  meter_reset: { label: '改底数', cls: 'bg-amber-50 text-amber-800' },
  toggle_paid: { label: '收款', cls: 'bg-emerald-50 text-ok' },
  batch_toggle_paid: { label: '批量收款', cls: 'bg-emerald-50 text-ok' },
  update_bill: { label: '改账单', cls: 'bg-indigo-50 text-indigo-700' },
  check_in: { label: '入住', cls: 'bg-emerald-50 text-ok' },
  check_out: { label: '退租', cls: 'bg-rose-50 text-danger' },
  update_lease: { label: '租约', cls: 'bg-violet-50 text-violet-700' },
  update_building: { label: '楼栋', cls: 'bg-slate-100 text-slate-700' },
  create_building: { label: '新建楼栋', cls: 'bg-slate-100 text-slate-700' },
  archive_building: { label: '归档楼栋', cls: 'bg-slate-100 text-slate-700' },
  restore_building: { label: '恢复楼栋', cls: 'bg-emerald-50 text-ok' },
  delete_building: { label: '删除楼栋', cls: 'bg-rose-50 text-danger' },
  reorder_buildings: { label: '楼栋排序', cls: 'bg-slate-100 text-slate-700' },
  archive_room: { label: '归档房间', cls: 'bg-slate-100 text-slate-700' },
  restore_room: { label: '恢复房间', cls: 'bg-emerald-50 text-ok' },
  delete_room: { label: '删除房间', cls: 'bg-rose-50 text-danger' },
  batch_create_rooms: { label: '批量建房', cls: 'bg-slate-100 text-slate-700' },
  excel_import: { label: 'Excel 导入', cls: 'bg-blue-50 text-brand' },
  undo: { label: '已撤销', cls: 'bg-amber-100 text-amber-800' },
  view_id_card: { label: '查身份证', cls: 'bg-amber-50 text-amber-800' },
  reveal_id_card: { label: '查身份证', cls: 'bg-amber-50 text-amber-800' },
  update_settings: { label: '系统配置', cls: 'bg-slate-100 text-slate-700' },
}

const FIELD_LABELS = {
  rent_cents: '租金',
  deposit_cents: '押金',
  adjustment_cents: '调整',
  water_rate_cents: '水价',
  electricity_rate_cents: '电价',
  default_water_rate_cents: '默认水价',
  default_electricity_rate_cents: '默认电价',
  water_end_x10: '本月水',
  water_start_x10: '上月水',
  elec_end_x10: '本月电',
  elec_start_x10: '上月电',
  is_paid: '收款状态',
  bill_type: '状态',
  fee_items: '杂费',
  monthly_fees: '月固定杂费',
  tenant_name: '租户姓名',
  tenant_phone: '联系电话',
  tenants: '入住人',
  notes: '备注',
  name: '楼栋名称',
  enabled_fee_names: '杂费列',
  display_round_to_yuan: '小数四舍五入',
  is_archived: '归档状态',
  is_deleted: '界面状态',
  room_number: '房号',
}

function actionLabel(action) {
  return ACTION_META[action]?.label || action
}

function actionBadgeClass(action) {
  return ACTION_META[action]?.cls || 'bg-slate-100 text-slate-600'
}

function cleanSummary(item) {
  const s = item.summary || ''
  const name = item.user_display_name || ''
  if (name && s.startsWith(`${name} `)) {
    return s.slice(name.length + 1)
  }
  return s
}

function formatFieldVal(key, val) {
  if (val === null || val === undefined || val === '') return '空'
  if (key.endsWith('_cents')) {
    return `¥${formatMoneyCents(Number(val), false).replace(/\.00$/, '')}`
  }
  if (key.endsWith('_x10')) {
    return formatReadingX10(Number(val))
  }
  if (key === 'is_paid') return val ? '已收' : '未收'
  if (key === 'is_archived') return val ? '已归档' : '正常'
  if (key === 'is_deleted') return val ? '已从界面删除' : '正常'
  if (key === 'display_round_to_yuan') return val ? '开启' : '关闭'
  if (key === 'bill_type') {
    if (val === 'monthly') return '在租账单'
    if (val === 'vacant_record') return '空置'
    if (val === 'checkout') return '退租结算'
    return String(val)
  }
  if (key === 'fee_items' || key === 'monthly_fees') {
    if (typeof val === 'object' && !Array.isArray(val)) {
      const entries = Object.entries(val).filter(([, v]) => Number(v))
      if (entries.length === 0) return '无'
      return entries.map(([k, v]) => `${k}¥${formatMoneyCents(Number(v), false).replace(/\.00$/, '')}`).join('、')
    }
  }
  if (key === 'tenants' && Array.isArray(val)) {
    if (val.length === 0) return '未登记'
    return val.map((t) => t.name || t.phone || '入住人').join('、')
  }
  if (Array.isArray(val)) return val.join('、') || '无'
  if (typeof val === 'object') return JSON.stringify(val)
  return String(val)
}

function formatChangePills(item) {
  const changes = item.changes || {}
  const pills = []
  const HIDDEN_KEYS = new Set([
    'items',
    'reverted_log_id',
    'reverted_action',
    'room_ids',
    'building_ids',
    'lease_id',
    'year',
    'month',
  ])
  for (const [key, val] of Object.entries(changes)) {
    if (HIDDEN_KEYS.has(key)) continue
    const label = FIELD_LABELS[key] || key
    if (val && typeof val === 'object' && !Array.isArray(val) && ('old' in val || 'new' in val)) {
      pills.push({
        label,
        oldText: formatFieldVal(key, val.old),
        newText: formatFieldVal(key, val.new),
      })
    } else if (val !== null && val !== undefined && typeof val !== 'object') {
      pills.push({
        label,
        oldText: null,
        newText: formatFieldVal(key, val),
      })
    }
  }
  return pills
}

function getBatchItems(item) {
  const arr = item.changes?.items
  return Array.isArray(arr) ? arr : []
}

function toggleBatchExpand(id) {
  const next = new Set(expandedBatchIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expandedBatchIds.value = next
}

function formatBatchItemText(bi) {
  const rn = bi.room_number ? `${bi.room_number}房` : `房#${bi.room_id || ''}`
  const parts = []
  if ('is_paid' in bi && bi.is_paid && typeof bi.is_paid === 'object') {
    parts.push(bi.is_paid.new ? '→已收' : '→未收')
  } else if ('new_is_paid' in bi) {
    parts.push(bi.new_is_paid ? '→已收' : '→未收')
  }
  if (bi.changes && typeof bi.changes === 'object') {
    for (const [k, v] of Object.entries(bi.changes)) {
      if (v && typeof v === 'object' && 'new' in v) {
        if ('old' in v && v.old !== null && v.old !== undefined && v.new === null) {
          parts.push(`${FIELD_LABELS[k] || k}:${formatFieldVal(k, v.old)}→空`)
        } else {
          parts.push(`${FIELD_LABELS[k] || k}:${formatFieldVal(k, v.new)}`)
        }
      }
    }
  }
  return parts.length > 0 ? `${rn} (${parts.join(' ')})` : rn
}

function formatTime(isoStr) {
  return formatLocalDateTime(isoStr)
}

async function loadMeta() {
  try {
    actors.value = await apiRequest('/api/v1/audit-logs/actors')
  } catch {
    actors.value = []
  }
  try {
    const url =
      authState.user?.role === 'admin'
        ? '/api/v1/buildings?include_archived=true'
        : '/api/v1/buildings'
    buildings.value = await apiRequest(url)
  } catch {
    buildings.value = []
  }
}

async function loadLogs() {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize),
    })
    if (filters.user_id) params.set('user_id', filters.user_id)
    if (filters.building_id) params.set('building_id', filters.building_id)
    if (filters.room_number) params.set('room_number', filters.room_number)
    if (filters.action) params.set('action', filters.action)

    const data = await apiRequest(`/api/v1/audit-logs?${params.toString()}`)
    logs.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }
}

function resetAndLoad() {
  page.value = 1
  loadLogs()
}

function askUndo(item) {
  undoConfirmItem.value = item
}

async function confirmUndo() {
  const item = undoConfirmItem.value
  if (!item) return
  undoConfirmItem.value = null
  undoingId.value = item.id
  notice.value = ''
  try {
    const res = await apiRequest(`/api/v1/audit-logs/${item.id}/undo`, { method: 'POST' })
    notice.value = res.message || '已成功撤销该操作'
    noticeType.value = 'ok'
    await loadLogs()
  } catch (err) {
    notice.value = err.detail || '撤销失败'
    noticeType.value = 'error'
  } finally {
    undoingId.value = null
  }
}

onMounted(async () => {
  await loadMeta()
  await loadLogs()
})
</script>
