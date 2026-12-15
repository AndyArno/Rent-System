<template>
  <div class="min-h-screen bg-slate-200/85 print:bg-white flex flex-col">
    <!-- Non-printable Top Control Bar -->
    <div class="no-print sticky top-0 z-30 bg-white/95 backdrop-blur-sm border-b border-slate-200 px-4 py-3 shadow-sm shrink-0">
      <div class="w-full flex flex-wrap items-center gap-3">
        <button
          type="button"
          class="ui-btn-secondary px-3.5 py-2 text-sm inline-flex items-center gap-1.5"
          @click="$router.push('/')"
        >
          <span>←</span>
          <span>返回看板</span>
        </button>

        <div class="font-bold text-base text-ink">
          {{ sheet?.building_name || '' }} {{ year }}.{{ month }} 分户打印预览
        </div>

        <!-- Portrait / Landscape Switch -->
        <div class="flex rounded-xl border border-slate-300 overflow-hidden text-sm bg-white">
          <button
            type="button"
            class="px-3.5 py-1.5 font-medium transition-colors"
            :class="orientation === 'portrait' ? 'bg-brand text-white' : 'bg-white text-slate-700 hover:bg-slate-50'"
            @click="orientation = 'portrait'"
          >
            A4纵向打印（{{ portraitCapacity }}户/页）
          </button>
          <button
            type="button"
            class="px-3.5 py-1.5 font-medium border-l border-slate-300 transition-colors"
            :class="orientation === 'landscape' ? 'bg-brand text-white' : 'bg-white text-slate-700 hover:bg-slate-50'"
            @click="orientation = 'landscape'"
          >
            A4横向打印（{{ landscapeCapacity }}户/页）
          </button>
        </div>

        <!-- Font Size Stepper + Presets -->
        <div class="relative inline-flex items-center gap-1 select-none">
          <span class="text-sm font-semibold text-slate-700 mr-0.5 whitespace-nowrap">字号</span>
          <button
            type="button"
            class="w-7 h-8 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-base font-bold leading-none text-slate-700 transition-colors"
            title="缩小打印字号"
            @click="adjustFontScale(-0.1)"
          >
            −
          </button>
          <button
            type="button"
            class="min-w-[70px] px-2 h-8 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-xs font-mono font-semibold text-ink inline-flex items-center justify-between gap-1 transition-colors"
            title="点击选择打印字号比例"
            @click.stop="fontMenuOpen = !fontMenuOpen"
          >
            <span>{{ Math.round(fontScale * 100) }}%</span>
            <span class="text-[9px] text-slate-600">▼</span>
          </button>
          <button
            type="button"
            class="w-7 h-8 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-base font-bold leading-none text-slate-700 transition-colors"
            title="放大打印字号"
            @click="adjustFontScale(0.1)"
          >
            +
          </button>

          <div
            v-if="fontMenuOpen"
            class="absolute top-9 left-8 z-40 w-32 bg-white border border-slate-200 rounded-xl shadow-lg py-1"
            @click.stop
          >
            <button
              v-for="preset in fontPresets"
              :key="preset"
              type="button"
              class="w-full px-3 py-1.5 text-left text-sm font-mono flex items-center justify-between hover:bg-brand-soft"
              :class="Math.round(fontScale * 100) === Math.round(preset * 100) ? 'text-brand font-bold bg-brand-soft/60' : 'text-ink'"
              @click="selectFontPreset(preset)"
            >
              <span>{{ Math.round(preset * 100) }}%</span>
              <span v-if="preset === 1" class="text-[11px] text-slate-600 font-sans">标准</span>
            </button>
          </div>
        </div>

        <label class="flex items-center gap-1.5 text-sm text-slate-700 cursor-pointer select-none">
          <input v-model="ignoreVacant" type="checkbox" class="w-4 h-4 accent-brand" @change="applyIgnoreVacantToggle" />
          <span>忽略空置房</span>
        </label>

        <label class="flex items-center gap-1.5 text-sm text-slate-700 cursor-pointer select-none">
          <input v-model="showCutSpacing" type="checkbox" class="w-4 h-4 accent-brand" />
          <span>户间加裁剪空隙</span>
        </label>

        <label class="flex items-center gap-1.5 text-sm text-slate-700 cursor-pointer select-none">
          <input v-model="roundDisplay" type="checkbox" class="w-4 h-4 accent-brand" />
          <span>小数四舍五入</span>
        </label>

        <button
          type="button"
          class="ml-auto ui-btn-primary px-5 py-2 shadow-sm shadow-brand/20 whitespace-nowrap"
          @click="triggerPrint"
        >
          立即打印 ({{ slipsToPrint.length }} 户 · 共 {{ pagedSlips.length }} 页)
        </button>
      </div>
    </div>

    <!-- Workspace: Left Floor-Grouped Room Picker + Right True A4 Paginated Preview -->
    <div
      class="flex-1 flex min-h-0 print:block"
      :class="isMobile ? 'flex-col' : 'flex-row'"
    >
      <!-- Left Sidebar: Floor-grouped Room Selector (hidden when printing) -->
      <aside
        class="no-print shrink-0 bg-white border-slate-200 flex flex-col"
        :class="isMobile ? 'w-full border-b' : 'w-72 lg:w-80 border-r sticky top-[61px] h-[calc(100vh-61px)]'"
      >
        <div class="px-3.5 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 shrink-0 bg-slate-50/60">
          <div class="min-w-0">
            <div class="font-bold text-sm text-ink whitespace-nowrap">
              选择打印房间
              <span class="ml-1 text-xs font-semibold text-brand tabular-nums">({{ slipsToPrint.length }}/{{ candidateRows.length }})</span>
            </div>
          </div>
          <div class="flex items-center gap-1.5 text-xs shrink-0">
            <button type="button" class="px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-medium whitespace-nowrap transition-colors" @click="selectAllSlips">全选</button>
            <button type="button" class="px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-medium whitespace-nowrap transition-colors" @click="clearAllSlips">全不选</button>
          </div>
        </div>

        <div class="flex-1 overflow-y-auto p-3 space-y-3 ledger-scroll">
          <div
            v-for="group in roomsByFloor"
            :key="group.floor"
            class="border border-slate-200 rounded-xl p-2.5 bg-slate-50/70 space-y-2"
          >
            <label class="flex items-center justify-between cursor-pointer select-none">
              <div class="flex items-center gap-2">
                <input
                  type="checkbox"
                  class="w-4 h-4 accent-brand"
                  :checked="isFloorAllSelected(group)"
                  :indeterminate.prop="isFloorPartiallySelected(group)"
                  @change="toggleFloorGroup(group)"
                />
                <span class="font-bold text-sm text-ink">{{ group.floor }} 楼</span>
              </div>
              <span class="text-xs font-medium text-slate-600 tabular-nums">
                {{ countFloorSelected(group) }}/{{ group.rooms.length }} 间
              </span>
            </label>

            <div class="grid grid-cols-4 gap-1.5">
                <button
                v-for="r in group.rooms"
                :key="r.room_id"
                type="button"
                class="py-1 rounded-lg border text-xs font-mono transition-all relative"
                :class="
                  selectedIds.has(r.room_id)
                    ? 'bg-brand text-white border-brand font-bold shadow-sm'
                    : r.bill_type !== 'monthly'
                      ? 'bg-slate-100 text-slate-600 border-dashed border-slate-300 hover:border-brand/50 hover:text-ink'
                      : 'bg-white text-slate-700 border-slate-300 hover:border-brand/50 hover:text-ink'
                "
                :title="r.bill_type !== 'monthly' ? `${r.room_number}（空置房，点击可手动勾选打印）` : r.room_number"
                @click="toggleSlip(r.room_id)"
              >
                <span>{{ r.room_number }}</span>
                <span v-if="r.bill_type !== 'monthly'" class="ml-0.5 text-[10px] opacity-85">空</span>
              </button>
            </div>
          </div>
        </div>
      </aside>

      <!-- Right Main Area: True A4 Sheet-by-Sheet Paginated Preview -->
      <div class="flex-1 overflow-auto py-6 px-4 print:p-0 print:overflow-visible">
        <div v-if="loading" class="py-12 text-center text-slate-600">正在加载收费条...</div>
        <div v-else-if="pagedSlips.length === 0" class="py-12 text-center text-slate-600">
          请在左侧勾选至少一个房间进行打印
        </div>

        <div v-else class="w-fit min-w-full flex flex-col gap-6 print:block print:w-auto print:min-w-0 print:gap-0">
          <section
            v-for="(pageRows, pageIdx) in pagedSlips"
            :key="pageIdx"
            class="a4-sheet-wrapper mx-auto"
            :class="{ 'a4-page-break': pageIdx < pagedSlips.length - 1 }"
          >
            <!-- On-screen A4 Page Label (hidden when printing) -->
            <div class="no-print flex items-center justify-between text-xs text-slate-700 mb-1.5 px-1">
              <span class="font-semibold">
                第 {{ pageIdx + 1 }} 页 / 共 {{ pagedSlips.length }} 页（A4 {{ orientation === 'portrait' ? '纵向' : '横向' }} · 字号 {{ Math.round(fontScale * 100) }}%）
              </span>
              <span>
                本页 {{ pageRows.length }} 户：{{ pageRows[0]?.room_number }} ~ {{ pageRows[pageRows.length - 1]?.room_number }}
              </span>
            </div>

            <!-- Actual A4 Paper Card -->
            <div
              class="a4-paper bg-white border border-gray-300 shadow-lg print:border-0 print:shadow-none"
              :class="orientation === 'landscape' ? 'a4-paper-landscape' : 'a4-paper-portrait'"
              :style="detailedCssVars"
            >
              <!-- Mode A (Default): Continuous tight black-grid table (~13 rooms/page on A4 portrait) -->
              <table
                v-if="!showCutSpacing"
                class="slip-sheet-table w-full border-collapse table-fixed"
                :class="orientation === 'landscape' ? 'slip-landscape' : 'slip-portrait'"
              >
                <colgroup>
                  <col style="width: 6.4%" />
                  <col style="width: 8.4%" />
                  <col v-for="fn in sheet.enabled_fee_names" :key="`col_${fn}`" style="width: 5.9%" />
                  <col style="width: 8.4%" />
                  <col style="width: 8.4%" />
                  <col style="width: 6.1%" />
                  <col style="width: 5.1%" />
                  <col style="width: 8.6%" />
                  <col style="width: 8.6%" />
                  <col style="width: 6.1%" />
                  <col style="width: 5.3%" />
                  <col style="width: 8.9%" />
                </colgroup>
                <tbody
                  v-for="row in pageRows"
                  :key="row.room_id"
                  class="slip-group"
                >
                  <tr class="slip-header-row">
                    <th>房间号</th>
                    <th>{{ monthCn }}月租金</th>
                    <th v-for="fn in sheet.enabled_fee_names" :key="fn">{{ fn }}</th>
                    <th>{{ monthCn }}月初水</th>
                    <th>{{ prevMonthLabel }}水</th>
                    <th>水总计</th>
                    <th>水费</th>
                    <th>{{ monthCn }}月初电</th>
                    <th>{{ prevMonthLabel }}电</th>
                    <th>电总计</th>
                    <th>电费</th>
                    <th>房租总计</th>
                  </tr>
                  <tr class="slip-data-row">
                    <td class="slip-room-cell">{{ row.room_number }}</td>
                    <td>{{ formatMoneyCents(row.rent_cents, roundDisplay) }}</td>
                    <td v-for="fn in sheet.enabled_fee_names" :key="fn">
                      {{ row.fee_items?.[fn] ? formatMoneyCents(row.fee_items[fn], roundDisplay) : '' }}
                    </td>
                    <td>{{ row.water_end_x10 !== null ? formatReadingX10(row.water_end_x10) : '' }}</td>
                    <td>{{ row.water_start_x10 !== null ? formatReadingX10(row.water_start_x10) : '' }}</td>
                    <td>{{ row.water_end_x10 !== null && row.water_start_x10 !== null ? formatReadingX10(row.water_usage_x10) : '' }}</td>
                    <td>{{ row.water_end_x10 !== null && row.water_start_x10 !== null ? formatMoneyCents(row.water_fee_cents, roundDisplay) : '' }}</td>
                    <td>{{ row.elec_end_x10 !== null ? formatReadingX10(row.elec_end_x10) : '' }}</td>
                    <td>{{ row.elec_start_x10 !== null ? formatReadingX10(row.elec_start_x10) : '' }}</td>
                    <td>{{ row.elec_end_x10 !== null && row.elec_start_x10 !== null ? formatReadingX10(row.elec_usage_x10) : '' }}</td>
                    <td>{{ row.elec_end_x10 !== null && row.elec_start_x10 !== null ? formatMoneyCents(row.elec_fee_cents, roundDisplay) : '' }}</td>
                    <td
                      class="slip-total-cell"
                      :class="isNegativeMoney(row.total_cents, roundDisplay) ? 'slip-neg' : ''"
                    >
                      {{ formatMoneyCents(row.total_cents, roundDisplay) }}
                    </td>
                  </tr>
                </tbody>
              </table>

              <!-- Mode B (Optional): Spaced slips with dashed scissors cut line -->
              <div v-else>
                <div
                  v-for="(row, idx) in pageRows"
                  :key="row.room_id"
                  class="slip-group"
                >
                  <table
                    class="slip-sheet-table w-full border-collapse table-fixed"
                    :class="orientation === 'landscape' ? 'slip-landscape' : 'slip-portrait'"
                  >
                    <colgroup>
                      <col style="width: 6.4%" />
                      <col style="width: 8.4%" />
                      <col v-for="fn in sheet.enabled_fee_names" :key="`col_b_${fn}`" style="width: 5.9%" />
                      <col style="width: 8.4%" />
                      <col style="width: 8.4%" />
                      <col style="width: 6.1%" />
                      <col style="width: 5.1%" />
                      <col style="width: 8.6%" />
                      <col style="width: 8.6%" />
                      <col style="width: 6.1%" />
                      <col style="width: 5.3%" />
                      <col style="width: 8.9%" />
                    </colgroup>
                    <tbody>
                      <tr class="slip-header-row">
                        <th>房间号</th>
                        <th>{{ monthCn }}月租金</th>
                        <th v-for="fn in sheet.enabled_fee_names" :key="fn">{{ fn }}</th>
                        <th>{{ monthCn }}月初水</th>
                        <th>{{ prevMonthLabel }}水</th>
                        <th>水总计</th>
                        <th>水费</th>
                        <th>{{ monthCn }}月初电</th>
                        <th>{{ prevMonthLabel }}电</th>
                        <th>电总计</th>
                        <th>电费</th>
                        <th>房租总计</th>
                      </tr>
                      <tr class="slip-data-row">
                        <td class="slip-room-cell">{{ row.room_number }}</td>
                        <td>{{ formatMoneyCents(row.rent_cents, roundDisplay) }}</td>
                        <td v-for="fn in sheet.enabled_fee_names" :key="fn">
                          {{ row.fee_items?.[fn] ? formatMoneyCents(row.fee_items[fn], roundDisplay) : '' }}
                        </td>
                        <td>{{ row.water_end_x10 !== null ? formatReadingX10(row.water_end_x10) : '' }}</td>
                        <td>{{ row.water_start_x10 !== null ? formatReadingX10(row.water_start_x10) : '' }}</td>
                        <td>{{ row.water_end_x10 !== null && row.water_start_x10 !== null ? formatReadingX10(row.water_usage_x10) : '' }}</td>
                        <td>{{ row.water_end_x10 !== null && row.water_start_x10 !== null ? formatMoneyCents(row.water_fee_cents, roundDisplay) : '' }}</td>
                        <td>{{ row.elec_end_x10 !== null ? formatReadingX10(row.elec_end_x10) : '' }}</td>
                        <td>{{ row.elec_start_x10 !== null ? formatReadingX10(row.elec_start_x10) : '' }}</td>
                        <td>{{ row.elec_end_x10 !== null && row.elec_start_x10 !== null ? formatReadingX10(row.elec_usage_x10) : '' }}</td>
                        <td>{{ row.elec_end_x10 !== null && row.elec_start_x10 !== null ? formatMoneyCents(row.elec_fee_cents, roundDisplay) : '' }}</td>
                        <td
                          class="slip-total-cell"
                          :class="isNegativeMoney(row.total_cents, roundDisplay) ? 'slip-neg' : ''"
                        >
                          {{ formatMoneyCents(row.total_cents, roundDisplay) }}
                        </td>
                      </tr>
                    </tbody>
                  </table>

                  <div
                    v-if="idx < pageRows.length - 1"
                    class="flex items-center gap-2 my-1 text-slate-600 text-[10px] select-none"
                  >
                    <span>✂</span>
                    <div class="flex-1 border-b border-dashed border-gray-400"></div>
                  </div>
                </div>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>

    <WeChatNoticeModal
      :visible="wechatVisible"
      action-text="打印收费条"
      @close="wechatVisible = false"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiRequest } from '@/api/client'
import WeChatNoticeModal from '@/components/WeChatNoticeModal.vue'
import { useDeviceLayout } from '@/utils/device'
import {
  formatMoneyCents,
  formatReadingX10,
  isNegativeMoney,
  isWeChatBrowser,
} from '@/utils/format'
import {
  PRINT_FONT_PRESETS,
  clampPrintFontScale,
  computeDetailedSlipMetrics,
} from '@/utils/printLayout'

const FONT_SCALE_STORAGE_KEY = 'rent_print_font_scale_v1'

const route = useRoute()
const { isMobile } = useDeviceLayout()
const now = new Date()

const buildingId = ref(Number(route.query.building_id || 0))
const year = ref(Number(route.query.year || now.getFullYear()))
const month = ref(Number(route.query.month || now.getMonth() + 1))

const orientation = ref('portrait')
const ignoreVacant = ref(true)
const showCutSpacing = ref(false)
const roundDisplay = ref(true)

const fontPresets = PRINT_FONT_PRESETS
const fontScale = ref(loadSavedFontScale())
const fontMenuOpen = ref(false)

function loadSavedFontScale() {
  try {
    const raw = localStorage.getItem(FONT_SCALE_STORAGE_KEY)
    if (raw !== null) return clampPrintFontScale(Number(raw))
  } catch {
    // Ignore storage restriction
  }
  return 1.0
}

function saveFontScale(val) {
  try {
    localStorage.setItem(FONT_SCALE_STORAGE_KEY, String(val))
  } catch {
    // Ignore storage restriction
  }
}

function adjustFontScale(delta) {
  const next = clampPrintFontScale(Math.round((fontScale.value + delta) * 100) / 100)
  fontScale.value = next
  saveFontScale(next)
}

function selectFontPreset(preset) {
  const next = clampPrintFontScale(preset)
  fontScale.value = next
  saveFontScale(next)
  fontMenuOpen.value = false
}

function closeFontMenu() {
  fontMenuOpen.value = false
}

const loading = ref(false)
const sheet = ref(null)
const selectedIds = ref(new Set())
const wechatVisible = ref(false)

const monthCn = computed(() => String(month.value))
const prevMonthLabel = computed(() => {
  if (month.value === 1) return '12月初'
  return `${month.value - 1}月初`
})

let pageStyleEl = null
function applyPageOrientationStyle() {
  if (!pageStyleEl) {
    pageStyleEl = document.createElement('style')
    pageStyleEl.id = 'rent-print-page-orientation'
    document.head.appendChild(pageStyleEl)
  }
  const margin = orientation.value === 'portrait' ? '10mm 8mm' : '8mm 8mm'
  pageStyleEl.textContent = `@media print { @page { size: A4 ${orientation.value}; margin: ${margin}; } }`
}

watch(orientation, applyPageOrientationStyle)

const candidateRows = computed(() => sheet.value?.rows || [])

const roomsByFloor = computed(() => {
  const map = new Map()
  for (const r of candidateRows.value) {
    if (!map.has(r.floor)) map.set(r.floor, [])
    map.get(r.floor).push(r)
  }
  return Array.from(map.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([floor, rooms]) => ({ floor, rooms }))
})

const slipsToPrint = computed(() =>
  candidateRows.value.filter((r) => selectedIds.value.has(r.room_id))
)

const portraitCapacity = computed(
  () =>
    computeDetailedSlipMetrics({
      orientation: 'portrait',
      showCutSpacing: showCutSpacing.value,
      fontScale: fontScale.value,
    }).slipsPerPage
)

const landscapeCapacity = computed(
  () =>
    computeDetailedSlipMetrics({
      orientation: 'landscape',
      showCutSpacing: showCutSpacing.value,
      fontScale: fontScale.value,
    }).slipsPerPage
)

const detailedMetrics = computed(() =>
  computeDetailedSlipMetrics({
    orientation: orientation.value,
    showCutSpacing: showCutSpacing.value,
    fontScale: fontScale.value,
  })
)

const detailedCssVars = computed(() => ({
  '--slip-hdr-pt': `${detailedMetrics.value.headerPt}pt`,
  '--slip-data-pt': `${detailedMetrics.value.dataPt}pt`,
  '--slip-hdr-h': `${detailedMetrics.value.headerMm}mm`,
  '--slip-data-h': `${detailedMetrics.value.dataMm}mm`,
}))

const slipsPerPage = computed(() => detailedMetrics.value.slipsPerPage)

const pagedSlips = computed(() => {
  const all = slipsToPrint.value
  const size = slipsPerPage.value
  const pages = []
  for (let i = 0; i < all.length; i += size) {
    pages.push(all.slice(i, i + size))
  }
  return pages
})

function selectAllSlips() {
  const target = ignoreVacant.value
    ? candidateRows.value.filter((r) => r.bill_type === 'monthly')
    : candidateRows.value
  selectedIds.value = new Set(target.map((r) => r.room_id))
}
function clearAllSlips() {
  selectedIds.value = new Set()
}
function applyIgnoreVacantToggle() {
  const next = new Set(selectedIds.value)
  for (const r of candidateRows.value) {
    if (r.bill_type !== 'monthly') {
      if (ignoreVacant.value) next.delete(r.room_id)
      else next.add(r.room_id)
    }
  }
  selectedIds.value = next
}
function toggleSlip(roomId) {
  const next = new Set(selectedIds.value)
  if (next.has(roomId)) next.delete(roomId)
  else next.add(roomId)
  selectedIds.value = next
}

function countFloorSelected(group) {
  return group.rooms.filter((r) => selectedIds.value.has(r.room_id)).length
}
function isFloorAllSelected(group) {
  const target = ignoreVacant.value
    ? group.rooms.filter((r) => r.bill_type === 'monthly')
    : group.rooms
  return target.length > 0 && target.every((r) => selectedIds.value.has(r.room_id))
}
function isFloorPartiallySelected(group) {
  const c = countFloorSelected(group)
  return c > 0 && !isFloorAllSelected(group)
}
function toggleFloorGroup(group) {
  const next = new Set(selectedIds.value)
  const target = ignoreVacant.value
    ? group.rooms.filter((r) => r.bill_type === 'monthly')
    : group.rooms
  if (isFloorAllSelected(group)) {
    for (const r of group.rooms) next.delete(r.room_id)
  } else {
    for (const r of target) next.add(r.room_id)
  }
  selectedIds.value = next
}

async function loadSheet() {
  if (!buildingId.value) {
    const bList = await apiRequest('/api/v1/buildings')
    if (bList.length > 0) buildingId.value = bList[0].id
  }
  if (!buildingId.value) return
  loading.value = true
  try {
    sheet.value = await apiRequest(
      `/api/v1/bills?building_id=${buildingId.value}&year=${year.value}&month=${month.value}&include_vacant=true`
    )
    roundDisplay.value = sheet.value.display_round_to_yuan
    selectAllSlips()
  } finally {
    loading.value = false
  }
}

function triggerPrint() {
  if (isWeChatBrowser()) {
    wechatVisible.value = true
    return
  }
  applyPageOrientationStyle()
  window.print()
}

onMounted(async () => {
  window.addEventListener('click', closeFontMenu)
  applyPageOrientationStyle()
  await loadSheet()
})

onUnmounted(() => {
  window.removeEventListener('click', closeFontMenu)
  if (pageStyleEl) {
    pageStyleEl.remove()
    pageStyleEl = null
  }
})
</script>

<style scoped>
/* True A4 physical paper cards for on-screen preview */
.a4-paper-portrait {
  width: 210mm;
  min-height: 297mm;
  padding: 10mm 8mm;
  box-sizing: border-box;
}

.a4-paper-landscape {
  width: 297mm;
  min-height: 210mm;
  padding: 8mm 8mm;
  box-sizing: border-box;
}

.slip-group {
  break-inside: avoid;
  page-break-inside: avoid;
}

.slip-sheet-table {
  font-family: "SimSun", "Songti SC", "STSong", "Microsoft YaHei", serif;
  color: #000000;
  border: 1px solid #000000;
}

.slip-sheet-table th,
.slip-sheet-table td {
  border: 1px solid #000000;
  overflow: hidden;
}

.slip-header-row th {
  background-color: #E2E4E8;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
  font-weight: 600;
  text-align: center;
  vertical-align: middle;
  white-space: nowrap;
  padding: 0 0.4mm;
  font-size: var(--slip-hdr-pt, 9.6pt);
  height: var(--slip-hdr-h, 9.2mm);
  line-height: 1.1;
}

.slip-data-row td {
  background-color: #FFFFFF;
  text-align: center;
  vertical-align: middle;
  white-space: nowrap;
  padding: 0 0.8mm;
  font-variant-numeric: tabular-nums;
  font-size: var(--slip-data-pt, 14.5pt);
  height: var(--slip-data-h, 11.6mm);
  line-height: 1.1;
}

.slip-landscape .slip-header-row th {
  line-height: 1.15;
  padding: 0 0.8mm;
}

.slip-landscape .slip-data-row td {
  line-height: 1.15;
  padding: 0 1.2mm;
}

.slip-total-cell {
  font-weight: 600;
}

.slip-neg {
  color: #D03050 !important;
  font-weight: 700;
}

@media print {
  .a4-paper-portrait,
  .a4-paper-landscape {
    width: 100% !important;
    min-height: 0 !important;
    padding: 0 !important;
  }

  .a4-page-break {
    break-after: page;
    page-break-after: always;
  }
}
</style>
