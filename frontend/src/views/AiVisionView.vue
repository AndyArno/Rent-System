<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-2xl font-bold text-ink tracking-tight">AI 手写抄表本识别助手</h1>
    </div>

    <div
      v-if="notice"
      class="p-3.5 rounded-xl border text-sm font-medium flex items-center justify-between gap-2"
      :class="noticeType === 'error' ? 'bg-red-50 border-red-200 text-danger' : 'bg-green-50 border-green-200 text-ok'"
    >
      <span>{{ notice }}</span>
      <button type="button" class="text-xs underline shrink-0" @click="notice = ''">关闭</button>
    </div>

    <!-- Step 1: Select Building, Month & Upload Photos -->
    <div class="ui-card p-4 sm:p-5 space-y-4">
      <div class="flex flex-wrap items-center gap-2.5">
        <select
          v-model.number="selectedBuildingId"
          class="ui-input px-3 py-2 font-semibold tap-target"
          @change="onBuildingOrMonthChanged"
        >
          <option v-if="buildings.length > 1" :value="0">✨ 自动匹配楼栋</option>
          <option v-for="b in buildings" :key="b.id" :value="b.id">{{ b.name }}</option>
        </select>

        <select v-model.number="year" class="ui-input px-2.5 py-2 tap-target" @change="onBuildingOrMonthChanged">
          <option v-for="y in yearOptions" :key="y" :value="y">{{ y }}年</option>
        </select>

        <select v-model.number="month" class="ui-input px-2.5 py-2 tap-target" @change="onBuildingOrMonthChanged">
          <option v-for="m in 12" :key="m" :value="m">{{ m }}月</option>
        </select>

        <label class="ui-btn-primary px-4 py-2 cursor-pointer tap-target inline-flex items-center gap-2">
          <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z" />
            <circle cx="12" cy="13" r="4" />
          </svg>
          <span>拍照 / 选择手写本照片</span>
          <input type="file" accept="image/*" multiple class="hidden" @change="handleSelectFiles" />
        </label>

        <button
          v-if="photos.length > 0"
          type="button"
          :disabled="parsing"
          class="px-5 py-2 rounded-xl bg-ok hover:bg-emerald-600 text-white font-semibold shadow-sm disabled:opacity-50 transition-colors tap-target"
          @click="startParse"
        >
          {{ parsing ? '正在识别中...' : `开始 AI 识别 (${photos.length} 张)` }}
        </button>
      </div>

      <!-- Empty Interactive Drag & Drop Upload Zone -->
      <label
        v-if="photos.length === 0"
        class="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed py-14 px-6 cursor-pointer transition-all select-none"
        :class="
          isDragging
            ? 'border-brand bg-brand-soft/60'
            : 'border-slate-300 bg-slate-50/70 hover:border-brand/60 hover:bg-brand-soft/25'
        "
        @dragover.prevent="isDragging = true"
        @dragleave.prevent="isDragging = false"
        @drop.prevent="handleDropFiles"
      >
        <div class="w-14 h-14 rounded-2xl bg-white border border-slate-200 shadow-sm text-brand flex items-center justify-center">
          <svg class="w-7 h-7" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
            <polyline points="17 8 12 3 7 8" />
            <line x1="12" y1="3" x2="12" y2="15" />
          </svg>
        </div>
        <div class="mt-4 text-base font-semibold text-ink">
          点击上传或直接拖拽手写抄表本照片到此处
        </div>
        <div class="mt-1 text-xs text-slate-600">
          支持多张同时上传，手机端可直接拍照
        </div>
        <input type="file" accept="image/*" multiple class="hidden" @change="handleSelectFiles" />
      </label>

      <!-- Selected Thumbnails -->
      <div v-else class="flex flex-wrap gap-3 pt-1">
        <div
          v-for="(p, idx) in photos"
          :key="p.previewUrl"
          class="relative border-2 rounded-xl p-1.5 bg-slate-50 cursor-pointer transition-all"
          :class="activePhotoIdx === idx ? 'border-brand ring-2 ring-brand/20 bg-brand-soft/30' : 'border-slate-200 hover:border-slate-300'"
          @click="activePhotoIdx = idx"
        >
          <img :src="p.previewUrl" class="h-24 w-24 object-cover rounded-lg" alt="手写本照片" />
          <div class="text-[11px] text-center text-slate-600 font-medium mt-1 tabular-nums">
            {{ Math.round(p.sizeBytes / 1024) }} KB
          </div>
          <button
            type="button"
            class="absolute -top-2 -right-2 w-6 h-6 rounded-full bg-danger hover:bg-rose-700 text-white text-xs font-bold shadow-sm flex items-center justify-center"
            @click.stop="removePhoto(idx)"
          >
            ×
          </button>
        </div>

        <label class="h-[126px] w-[108px] rounded-xl border-2 border-dashed border-slate-300 hover:border-brand/60 hover:bg-brand-soft/20 flex flex-col items-center justify-center gap-1 cursor-pointer text-slate-600 hover:text-brand transition-colors">
          <span class="text-2xl leading-none font-light">+</span>
          <span class="text-xs font-medium">继续添加</span>
          <input type="file" accept="image/*" multiple class="hidden" @change="handleAppendFiles" />
        </label>
      </div>

      <div v-if="parsing" class="p-4 rounded-xl bg-brand-soft border border-brand/20 text-brand font-medium text-sm flex items-center gap-3">
        <span class="w-4 h-4 rounded-full border-2 border-brand border-t-transparent animate-spin shrink-0"></span>
        <span>{{ selectedBuildingId === 0 ? `正在识别手写照片并自动匹配楼栋（第 ${parseProgress} / ${photos.length} 张），约需 5~15 秒…` : `正在对照【${selectedBuildingName}】房号与上月底数逐张识别手写照片（第 ${parseProgress} / ${photos.length} 张），约需 5~15 秒…` }}</span>
      </div>
    </div>

    <!-- Building Mismatch Warning Banner -->
    <div
      v-if="buildingWarnings.length > 0"
      class="p-4 rounded-xl border-2 border-rose-400 bg-rose-50 text-rose-950 space-y-2.5 shadow-sm"
    >
      <div v-for="(bw, idx) in buildingWarnings" :key="idx" class="flex flex-wrap items-center justify-between gap-3">
        <div class="text-base font-bold leading-snug">
          🏢 {{ photos.length > 1 ? `第 ${bw.photoIndex} 张：` : '' }}{{ bw.building_warning }}
        </div>
        <button
          v-if="bw.suggested_building_id"
          type="button"
          :disabled="parsing || rematching"
          class="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-sm font-bold shadow-sm disabled:opacity-50 transition-colors shrink-0"
          @click="switchToSuggestedBuilding(bw)"
        >
          {{ rematching ? '正在切换重配...' : `一键切换为「${bw.suggested_building_name}」并立即重配` }}
        </button>
      </div>
    </div>

    <!-- Detected Notebook Date Check Banner -->
    <div
      v-if="dateWarnings.length > 0"
      class="p-4 rounded-xl border-2 border-amber-400 bg-amber-50 text-amber-950 space-y-2.5 shadow-sm"
    >
      <div v-for="(dw, idx) in dateWarnings" :key="idx" class="flex flex-wrap items-center justify-between gap-3">
        <div class="text-base font-bold leading-snug">
          ⚠️ {{ photos.length > 1 ? `第 ${dw.photoIndex} 张：` : '' }}{{ dw.date_warning }}
        </div>
        <button
          v-if="dw.detected_month"
          type="button"
          :disabled="parsing || rematching"
          class="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-sm font-bold shadow-sm disabled:opacity-50 transition-colors shrink-0"
          @click="switchToDetectedMonth(dw)"
        >
          {{ rematching ? '正在切换重配...' : `切换为 ${dw.detected_year || year}年${dw.detected_month}月 并立即重配` }}
        </button>
      </div>
    </div>

    <!-- Step 3: Side-by-side Zoomable Photo & Editable Verification Table -->
    <div v-if="reviewItems.length > 0" class="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <!-- Original Photo Viewer -->
      <div class="lg:col-span-5 ui-card p-4 space-y-3">
        <div class="flex items-center justify-between text-sm">
          <span class="font-bold text-ink">原始照片核对 ({{ activePhotoIdx + 1 }}/{{ photos.length }})</span>
          <div class="inline-flex items-center gap-1.5">
            <button type="button" class="px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium" @click="zoom = Math.max(1, Number((zoom - 0.3).toFixed(1)))">缩小</button>
            <span class="text-xs font-mono font-semibold w-10 text-center tabular-nums">{{ Math.round(zoom * 100) }}%</span>
            <button type="button" class="px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium" @click="zoom = Math.min(3, Number((zoom + 0.3).toFixed(1)))">放大</button>
          </div>
        </div>
        <div class="overflow-auto max-h-[65vh] border border-slate-200 rounded-xl bg-slate-900/5 ledger-scroll">
          <img
            v-if="photos[activePhotoIdx]"
            :src="photos[activePhotoIdx].previewUrl"
            :style="{ width: `${zoom * 100}%`, maxWidth: 'none' }"
            alt="原图放大核对"
          />
        </div>
      </div>

      <!-- Review Table -->
      <div class="lg:col-span-7 ui-card p-4 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="font-bold text-base text-ink flex flex-wrap items-center gap-2">
            <span>识别结果核对</span>
            <span class="text-sm font-normal text-slate-600">
              共 {{ reviewItems.length }} 行
              <span v-if="warningCount > 0" class="text-warn font-semibold">· 需核对 {{ warningCount }} 行已置顶</span>
            </span>
            <span
              v-if="matchedDates.length > 0 && dateWarnings.length === 0"
              class="px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-ok text-xs font-semibold"
            >
              照片归属月份：{{ matchedDates.join(' / ') }}（与当前表一致）
            </span>
          </div>
          <div class="flex flex-wrap items-center gap-2.5">
            <label
              v-if="warningCount > 0"
              class="inline-flex items-center gap-1.5 text-sm font-semibold text-orange-800 bg-orange-50 border border-orange-300 px-3 py-1.5 rounded-lg cursor-pointer select-none"
            >
              <input v-model="onlyShowWarnings" type="checkbox" class="w-4 h-4 accent-orange-600" />
              <span>仅看需核对 ({{ warningCount }})</span>
            </label>
            <button
              type="button"
              :disabled="committing || rematching || selectedValidCount === 0"
              class="ui-btn-primary px-5 py-2 tap-target"
              @click="commitReview"
            >
              {{ committing ? '正在写入...' : `确认无误，填入本月抄表（共 ${selectedValidCount} 户）` }}
            </button>
          </div>
        </div>

        <!-- Target Building & Month Selector inside Review Panel -->
        <div class="bg-brand-soft/45 border border-brand/25 rounded-xl px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2.5">
          <div class="flex flex-wrap items-center gap-2">
            <label for="review-target-building" class="text-sm font-bold text-ink whitespace-nowrap">
              导入目标楼栋：
            </label>
            <select
              id="review-target-building"
              v-model.number="selectedBuildingId"
              :disabled="parsing || rematching || committing"
              class="ui-input px-3 py-1.5 font-bold text-base text-ink border-2 border-brand/50 bg-white"
              @change="onReviewTargetChanged"
            >
              <option v-for="b in buildings" :key="b.id" :value="b.id">{{ b.name }}</option>
            </select>

            <select
              v-model.number="year"
              :disabled="parsing || rematching || committing"
              aria-label="导入目标年份"
              class="ui-input px-2 py-1.5 text-sm font-semibold text-ink bg-white"
              @change="onReviewTargetChanged"
            >
              <option v-for="y in yearOptions" :key="y" :value="y">{{ y }}年</option>
            </select>

            <select
              v-model.number="month"
              :disabled="parsing || rematching || committing"
              aria-label="导入目标月份"
              class="ui-input px-2 py-1.5 text-sm font-semibold text-ink bg-white"
              @change="onReviewTargetChanged"
            >
              <option v-for="m in 12" :key="m" :value="m">{{ m }}月</option>
            </select>
          </div>

          <div class="flex flex-wrap items-center gap-2 text-xs font-bold">
            <span v-if="rematching" class="inline-flex items-center gap-1.5 text-brand">
              <span class="w-3.5 h-3.5 rounded-full border-2 border-brand border-t-transparent animate-spin shrink-0"></span>
              <span>正在切换楼栋并重新匹配房号与上月底数...</span>
            </span>
            <span
              v-else
              class="px-2.5 py-1 rounded-full border"
              :class="
                totalMatchedRoomCount === reviewItems.length && reviewItems.length > 0
                  ? 'bg-emerald-50 border-emerald-300 text-ok'
                  : 'bg-white border-brand/30 text-brand'
              "
            >
              {{ isAutoDetectedCurrent ? '✨ 自动匹配' : '当前匹配' }}：命中 {{ totalMatchedRoomCount }}/{{ reviewItems.length }} 间
            </span>
          </div>
        </div>

        <!-- Color Legend -->
        <div class="flex flex-wrap items-center gap-3 text-sm font-medium text-slate-700 bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2">
          <span class="font-bold text-ink">色块说明：</span>
          <span class="inline-flex items-center gap-1.5">
            <span class="w-4 h-4 rounded bg-amber-100 border-2 border-orange-500 inline-block"></span>
            <span class="text-orange-900 font-semibold">橙框 = 字迹模糊/连笔/涂改（重点核对）</span>
          </span>
          <span class="inline-flex items-center gap-1.5">
            <span class="w-4 h-4 rounded bg-rose-100 border-2 border-rose-500 inline-block"></span>
            <span class="text-rose-900 font-semibold">红框 = 读数倒挂或用量偏高</span>
          </span>
          <span class="inline-flex items-center gap-1.5">
            <span class="w-4 h-4 rounded bg-emerald-50 border-2 border-emerald-500 inline-block"></span>
            <span class="text-emerald-800 font-semibold">绿框 = 已人工修改核对</span>
          </span>
        </div>

        <div class="overflow-x-auto rounded-xl border border-slate-300">
          <table class="w-full text-base text-left border-collapse">
            <thead>
              <tr class="border-b-2 border-slate-300 bg-slate-100 text-ink font-bold">
                <th class="p-3">导入</th>
                <th class="p-3">房号</th>
                <th class="p-3">上月水 / 电</th>
                <th class="p-3">识别本月水</th>
                <th class="p-3">识别本月电</th>
                <th class="p-3">核对状态</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-200">
              <tr
                v-for="(item, idx) in displayedReviewItems"
                :key="item._uid ?? idx"
                :class="item.is_paid_locked ? 'bg-red-50/70' : item.has_warning ? 'bg-amber-50/70' : 'hover:bg-slate-50/60'"
              >
                <td class="p-3">
                  <input
                    v-model="item.selected"
                    type="checkbox"
                    :disabled="item.is_paid_locked || !item.room_id"
                    class="w-5 h-5 accent-brand"
                  />
                </td>
                <td class="p-3">
                  <select
                    v-model="item.room_id"
                    class="px-2.5 py-1.5 rounded-lg border-2 border-slate-300 bg-white text-base font-bold text-ink"
                    @change="onRoomChanged(item)"
                  >
                    <option :value="null">{{ item.room_number || '未匹配' }} (?)</option>
                    <option v-for="r in buildingRooms" :key="r.id" :value="r.id">{{ r.room_number }}</option>
                  </select>
                </td>
                <td class="p-3 font-mono text-base font-semibold text-ink tabular-nums">
                  {{ formatReadingX10(item.water_start_x10) }} / {{ formatReadingX10(item.elec_start_x10) }}
                </td>
                <td class="p-3 align-top">
                  <input
                    v-model="item.water_input"
                    type="text"
                    inputmode="decimal"
                    class="ui-input w-28 px-2.5 py-1.5 font-mono text-lg font-bold text-center transition-colors"
                    :class="cellInputClass(item, 'water')"
                    @input="markFieldReviewed(item, 'water')"
                  />
                  <div
                    v-if="cellBadgeText(item, 'water')"
                    class="mt-1 text-xs font-bold text-center px-1.5 py-0.5 rounded"
                    :class="cellBadgeClass(item, 'water')"
                  >
                    {{ cellBadgeText(item, 'water') }}
                  </div>
                </td>
                <td class="p-3 align-top">
                  <input
                    v-model="item.elec_input"
                    type="text"
                    inputmode="decimal"
                    class="ui-input w-28 px-2.5 py-1.5 font-mono text-lg font-bold text-center transition-colors"
                    :class="cellInputClass(item, 'elec')"
                    @input="markFieldReviewed(item, 'elec')"
                  />
                  <div
                    v-if="cellBadgeText(item, 'elec')"
                    class="mt-1 text-xs font-bold text-center px-1.5 py-0.5 rounded"
                    :class="cellBadgeClass(item, 'elec')"
                  >
                    {{ cellBadgeText(item, 'elec') }}
                  </div>
                </td>
                <td class="p-3 text-sm align-top">
                  <div v-if="item.flags?.length" class="text-danger font-bold">
                    {{ item.flags.join('；') }}
                  </div>
                  <div v-else class="inline-flex items-center px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-ok font-bold">✓ 正常</div>
                  <div v-if="item.note" class="text-orange-950 bg-orange-100/80 border border-orange-200 rounded-md px-2 py-1 font-semibold mt-1">
                    AI 备注：{{ item.note }}
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { apiRequest } from '@/api/client'
import { formatReadingX10, parseReadingToX10 } from '@/utils/format'
import { compressNotebookImage } from '@/utils/imageCompressor'

const router = useRouter()
const now = new Date()

const buildings = ref([])
const buildingRooms = ref([])
const selectedBuildingId = ref(null)
const year = ref(now.getFullYear())
const month = ref(now.getMonth() + 1)

const yearOptions = computed(() => {
  const minY = Math.min(2020, year.value)
  const maxY = Math.max(now.getFullYear() + 2, year.value)
  const arr = []
  for (let y = maxY; y >= minY; y--) arr.push(y)
  return arr
})

const photos = ref([])
const activePhotoIdx = ref(0)
const zoom = ref(1)
const isDragging = ref(false)

const parsing = ref(false)
const rematching = ref(false)
const parseProgress = ref(0)
const committing = ref(false)
const reviewItems = ref([])
const detectedDates = ref([])
const buildingWarnings = ref([])
const isAutoDetectedCurrent = ref(false)
const rawParsedBatches = ref([])
const onlyShowWarnings = ref(false)

const notice = ref('')
const noticeType = ref('ok')

const selectedBuildingName = computed(
  () => buildings.value.find((b) => b.id === selectedBuildingId.value)?.name || ''
)
const totalMatchedRoomCount = computed(
  () => reviewItems.value.filter((x) => Boolean(x.room_id)).length
)
const warningCount = computed(() => reviewItems.value.filter((x) => x.has_warning).length)
const displayedReviewItems = computed(() =>
  onlyShowWarnings.value ? reviewItems.value.filter((x) => x.has_warning) : reviewItems.value
)
const selectedValidCount = computed(
  () => reviewItems.value.filter((x) => x.selected && x.room_id && !x.is_paid_locked).length
)
const dateWarnings = computed(() => detectedDates.value.filter((d) => d.date_mismatch && d.date_warning))
const matchedDates = computed(() => {
  const seen = new Set()
  const out = []
  for (const d of detectedDates.value) {
    if (d.notebook_date && !d.date_mismatch && !seen.has(d.notebook_date)) {
      seen.add(d.notebook_date)
      out.push(d.notebook_date)
    }
  }
  return out
})

function showMsg(msg, type = 'ok') {
  notice.value = msg
  noticeType.value = type
}

async function loadBuildings() {
  buildings.value = await apiRequest('/api/v1/buildings')
  if (buildings.value.length > 1 && selectedBuildingId.value === null) {
    selectedBuildingId.value = 0
  } else if (buildings.value.length === 1 && selectedBuildingId.value === null) {
    selectedBuildingId.value = buildings.value[0].id
    await loadRoomsForBuilding()
  }
}

async function loadRoomsForBuilding() {
  if (!selectedBuildingId.value || selectedBuildingId.value <= 0) {
    buildingRooms.value = []
    return
  }
  buildingRooms.value = await apiRequest(`/api/v1/buildings/${selectedBuildingId.value}/rooms`)
}

async function onBuildingOrMonthChanged() {
  await loadRoomsForBuilding()
  if (rawParsedBatches.value.length > 0 && selectedBuildingId.value > 0) {
    isAutoDetectedCurrent.value = false
    await rematchAllBatches()
  }
}

async function onReviewTargetChanged() {
  if (!selectedBuildingId.value || selectedBuildingId.value <= 0) return
  isAutoDetectedCurrent.value = false
  await loadRoomsForBuilding()
  if (rawParsedBatches.value.length > 0) {
    const ok = await rematchAllBatches()
    if (ok) {
      showMsg(
        `已切换目标为【${selectedBuildingName.value}】${year.value}年${month.value}月，已重新匹配房号与上月底数`
      )
    }
  }
}

async function processFiles(files, { append = false } = {}) {
  const imageFiles = files.filter((f) => f && f.type.startsWith('image/'))
  if (imageFiles.length === 0) return

  notice.value = ''
  const nextPhotos = []
  try {
    for (const f of imageFiles) {
      const compressed = await compressNotebookImage(f)
      nextPhotos.push(compressed)
    }
    if (append) {
      photos.value = [...photos.value, ...nextPhotos]
    } else {
      for (const old of photos.value) URL.revokeObjectURL(old.previewUrl)
      photos.value = nextPhotos
      activePhotoIdx.value = 0
      reviewItems.value = []
      detectedDates.value = []
      buildingWarnings.value = []
      isAutoDetectedCurrent.value = false
      rawParsedBatches.value = []
    }
  } catch (err) {
    showMsg(`图片压缩失败：${err.message || err}`, 'error')
  }
}

async function handleSelectFiles(ev) {
  const files = Array.from(ev.target.files || [])
  ev.target.value = ''
  await processFiles(files, { append: false })
}

async function handleAppendFiles(ev) {
  const files = Array.from(ev.target.files || [])
  ev.target.value = ''
  await processFiles(files, { append: true })
}

async function handleDropFiles(ev) {
  isDragging.value = false
  const files = Array.from(ev.dataTransfer?.files || [])
  await processFiles(files, { append: false })
}

function removePhoto(idx) {
  const [removed] = photos.value.splice(idx, 1)
  if (removed) URL.revokeObjectURL(removed.previewUrl)
  if (activePhotoIdx.value >= photos.value.length) {
    activePhotoIdx.value = Math.max(0, photos.value.length - 1)
  }
}

function matchRawIndexForItem(rawItems, usedSet, item) {
  if (!Array.isArray(rawItems) || rawItems.length === 0) return -1
  const targetRn = String(item.room_number || '').trim()
  const targetNote = String(item.note || '').trim()

  // Pass 1: exact room_number + water/elec reading + note match
  for (let j = 0; j < rawItems.length; j++) {
    if (usedSet.has(j)) continue
    const raw = rawItems[j] || {}
    const rRn = String(raw.room_number || '').trim()
    const rW = parseReadingToX10(raw.water_end)
    const rE = parseReadingToX10(raw.elec_end)
    const rNote = String(raw.note || '').trim()
    if (rRn === targetRn && rW === item.water_end_x10 && rE === item.elec_end_x10 && rNote === targetNote) {
      usedSet.add(j)
      return j
    }
  }
  // Pass 2: room_number + readings match
  for (let j = 0; j < rawItems.length; j++) {
    if (usedSet.has(j)) continue
    const raw = rawItems[j] || {}
    const rRn = String(raw.room_number || '').trim()
    const rW = parseReadingToX10(raw.water_end)
    const rE = parseReadingToX10(raw.elec_end)
    if (rRn === targetRn && rW === item.water_end_x10 && rE === item.elec_end_x10) {
      usedSet.add(j)
      return j
    }
  }
  // Pass 3: room_number fallback
  for (let j = 0; j < rawItems.length; j++) {
    if (usedSet.has(j)) continue
    const raw = rawItems[j] || {}
    if (String(raw.room_number || '').trim() === targetRn) {
      usedSet.add(j)
      return j
    }
  }
  return -1
}

function applyParseResponses(responses, { reviewedMap = null, preserveAutoFlag = false } = {}) {
  const merged = []
  const dates = []
  const bWarns = []
  let sawAutoDetected = false

  for (let i = 0; i < responses.length; i++) {
    const res = responses[i]
    if (res.auto_detected_building && res.building_name) {
      sawAutoDetected = true
    }
    if (res.building_mismatch && res.building_warning) {
      bWarns.push({
        photoIndex: i + 1,
        building_warning: res.building_warning,
        suggested_building_id: res.suggested_building_id,
        suggested_building_name: res.suggested_building_name,
      })
    }
    if (res.notebook_date || res.date_warning) {
      dates.push({
        photoIndex: i + 1,
        notebook_date: res.notebook_date || null,
        detected_year: res.detected_year ?? null,
        detected_month: res.detected_month ?? null,
        detected_day: res.detected_day ?? null,
        date_mismatch: Boolean(res.date_mismatch),
        date_warning: res.date_warning || '',
      })
    }

    const batchRawItems = rawParsedBatches.value[i]?.raw_items || res.raw_parsed_items || []
    const usedRawIdx = new Set()

    for (const item of res.items || []) {
      const rIdx = matchRawIndexForItem(batchRawItems, usedRawIdx, item)
      const rawKey = rIdx >= 0 ? `${i}-${rIdx}` : null
      const prevReviewed = rawKey && reviewedMap ? reviewedMap.get(rawKey) : null
      merged.push({
        ...item,
        _uid: `${i}-${item.room_number}-${merged.length}`,
        _rawKey: rawKey,
        water_input: item.water_end_x10 !== null ? formatReadingX10(item.water_end_x10) : '',
        elec_input: item.elec_end_x10 !== null ? formatReadingX10(item.elec_end_x10) : '',
        water_reviewed: Boolean(prevReviewed?.water_reviewed),
        elec_reviewed: Boolean(prevReviewed?.elec_reviewed),
      })
    }
  }

  merged.sort((a, b) => (a.has_warning === b.has_warning ? 0 : a.has_warning ? -1 : 1))
  detectedDates.value = dates
  buildingWarnings.value = bWarns
  if (!preserveAutoFlag) {
    isAutoDetectedCurrent.value = sawAutoDetected
  }
  onlyShowWarnings.value = false
  reviewItems.value = merged
}

async function startParse() {
  if (selectedBuildingId.value === null || photos.value.length === 0) return
  parsing.value = true
  parseProgress.value = 0
  reviewItems.value = []
  detectedDates.value = []
  buildingWarnings.value = []
  isAutoDetectedCurrent.value = false
  rawParsedBatches.value = []
  notice.value = ''

  const responses = []
  const rawBatches = []
  let activeBuildingId = selectedBuildingId.value
  try {
    // Parse one image at a time to stay well within Cloudflare's 100s timeout
    for (let i = 0; i < photos.value.length; i++) {
      parseProgress.value = i + 1
      const fd = new FormData()
      if (activeBuildingId && activeBuildingId > 0) {
        fd.append('building_id', String(activeBuildingId))
      }
      fd.append('year', String(year.value))
      fd.append('month', String(month.value))
      fd.append('files', photos.value[i].file)
      const res = await apiRequest('/api/v1/ai-vision/parse', { method: 'POST', body: fd })
      if (activeBuildingId === 0 && res.building_id) {
        activeBuildingId = res.building_id
        selectedBuildingId.value = res.building_id
        await loadRoomsForBuilding()
      }
      responses.push(res)
      rawBatches.push({
        notebook_date: res.notebook_date || null,
        raw_items: (res.raw_parsed_items || []).map((x) => ({ ...x })),
      })
    }
    rawParsedBatches.value = rawBatches
    applyParseResponses(responses)
    if (reviewItems.value.length === 0) {
      showMsg('未在照片中识别到有效读数，请确认照片清晰度或模型配置', 'error')
    }
  } catch (err) {
    showMsg(err.detail || 'AI 识表失败', 'error')
  } finally {
    parsing.value = false
  }
}

function syncManualEditsIntoRawBatches() {
  const reviewedMap = new Map()
  for (const item of reviewItems.value) {
    if (!item._rawKey) continue
    if (!item.water_reviewed && !item.elec_reviewed) continue
    const [bStr, rStr] = item._rawKey.split('-')
    const bIdx = Number(bStr)
    const rIdx = Number(rStr)
    const rawItem = rawParsedBatches.value[bIdx]?.raw_items?.[rIdx]
    if (!rawItem) continue

    if (item.water_reviewed) {
      const wTrim = String(item.water_input ?? '').trim()
      rawItem.water_end = wTrim === '' ? null : wTrim
    }
    if (item.elec_reviewed) {
      const eTrim = String(item.elec_input ?? '').trim()
      rawItem.elec_end = eTrim === '' ? null : eTrim
    }
    reviewedMap.set(item._rawKey, {
      water_reviewed: item.water_reviewed,
      elec_reviewed: item.elec_reviewed,
    })
  }
  return reviewedMap
}

async function rematchAllBatches({ preserveAutoFlag = false } = {}) {
  if (!selectedBuildingId.value || selectedBuildingId.value <= 0 || rawParsedBatches.value.length === 0) {
    return false
  }
  const reviewedMap = syncManualEditsIntoRawBatches()
  rematching.value = true
  notice.value = ''
  try {
    const responses = []
    for (const batch of rawParsedBatches.value) {
      const res = await apiRequest('/api/v1/ai-vision/rematch', {
        method: 'POST',
        body: {
          building_id: selectedBuildingId.value,
          year: year.value,
          month: month.value,
          notebook_date: batch.notebook_date,
          raw_items: batch.raw_items,
        },
      })
      responses.push(res)
    }
    applyParseResponses(responses, { reviewedMap, preserveAutoFlag })
    return true
  } catch (err) {
    showMsg(err.detail || '切换重新匹配失败', 'error')
    return false
  } finally {
    rematching.value = false
  }
}

async function switchToSuggestedBuilding(bw) {
  if (!bw.suggested_building_id) return
  selectedBuildingId.value = bw.suggested_building_id
  isAutoDetectedCurrent.value = false
  await loadRoomsForBuilding()
  const ok = await rematchAllBatches()
  if (ok) {
    showMsg(`已切换为【${bw.suggested_building_name}】并重新匹配房号与上月底数`)
  }
}

async function switchToDetectedMonth(dw) {
  if (dw.detected_year) year.value = dw.detected_year
  if (dw.detected_month) month.value = dw.detected_month
  if (rawParsedBatches.value.length > 0 && selectedBuildingId.value > 0) {
    const ok = await rematchAllBatches({ preserveAutoFlag: true })
    if (ok) {
      showMsg(`已切换为 ${year.value} 年 ${month.value} 月并重新匹配上月底数`)
    }
  } else {
    await startParse()
  }
}

function getFieldState(item, kind) {
  const isWater = kind === 'water'
  const inputVal = isWater ? item.water_input : item.elec_input
  const startX10 = isWater ? item.water_start_x10 : item.elec_start_x10
  const uncertain = isWater ? item.water_uncertain : item.elec_uncertain
  const reviewed = isWater ? item.water_reviewed : item.elec_reviewed
  const serverWarn = isWater ? item.water_warning : item.elec_warning

  const parsedX10 = parseReadingToX10(inputVal)
  if (parsedX10 !== null && startX10 !== null && startX10 !== undefined && parsedX10 < startX10) {
    return 'danger_inverted'
  }
  if (!reviewed && serverWarn === '用量偏高') {
    return 'danger_high'
  }
  if (uncertain && !reviewed) {
    return 'uncertain'
  }
  if (reviewed) {
    return 'reviewed'
  }
  return 'normal'
}

function cellInputClass(item, kind) {
  const st = getFieldState(item, kind)
  if (st === 'danger_inverted' || st === 'danger_high') {
    return '!bg-rose-100 !border-2 !border-rose-500 !text-rose-950 ring-2 ring-rose-300/60'
  }
  if (st === 'uncertain') {
    return '!bg-amber-100 !border-2 !border-orange-500 !text-orange-950 ring-2 ring-orange-300/60'
  }
  if (st === 'reviewed') {
    return '!bg-emerald-50 !border-2 !border-emerald-500 !text-emerald-950'
  }
  return 'text-ink'
}

function cellBadgeText(item, kind) {
  const st = getFieldState(item, kind)
  if (st === 'danger_inverted') return '⚠ 读数倒挂'
  if (st === 'danger_high') return '⚠ 用量偏高'
  if (st === 'uncertain') return '⚠ 字迹存疑'
  if (st === 'reviewed') return '✓ 已修改核对'
  return ''
}

function cellBadgeClass(item, kind) {
  const st = getFieldState(item, kind)
  if (st === 'danger_inverted' || st === 'danger_high') {
    return 'bg-rose-100 text-rose-800 border border-rose-300'
  }
  if (st === 'uncertain') {
    return 'bg-orange-100 text-orange-900 border border-orange-300'
  }
  if (st === 'reviewed') {
    return 'bg-emerald-100 text-emerald-800 border border-emerald-300'
  }
  return ''
}

function markFieldReviewed(item, kind) {
  if (kind === 'water') item.water_reviewed = true
  else item.elec_reviewed = true
}

function onRoomChanged(item) {
  const rm = buildingRooms.value.find((r) => r.id === item.room_id)
  if (rm) {
    item.room_number = rm.room_number
    item.water_start_x10 = rm.last_water_reading_x10
    item.elec_start_x10 = rm.last_electricity_reading_x10
    item.flags = item.flags.filter((f) => f !== '未匹配到该楼栋房号')
    item.has_warning = item.flags.length > 0
    item.selected = !item.is_paid_locked
  }
}

async function commitReview() {
  const itemsToSend = reviewItems.value
    .filter((x) => x.selected && x.room_id && !x.is_paid_locked)
    .map((x) => {
      const payload = { room_id: x.room_id, version: x.version }
      const w = parseReadingToX10(x.water_input)
      const e = parseReadingToX10(x.elec_input)
      if (w !== null) payload.water_end_x10 = w
      if (e !== null) payload.elec_end_x10 = e
      return payload
    })
    .filter((x) => x.water_end_x10 !== undefined || x.elec_end_x10 !== undefined)

  if (itemsToSend.length === 0) return
  committing.value = true
  try {
    const res = await apiRequest('/api/v1/bills/batch-readings', {
      method: 'POST',
      body: {
        building_id: selectedBuildingId.value,
        year: year.value,
        month: month.value,
        items: itemsToSend,
      },
    })
    showMsg(`已成功填入 ${res.updated_count} 户水电读数并记录操作日志`)
    reviewItems.value = []
    detectedDates.value = []
    buildingWarnings.value = []
    isAutoDetectedCurrent.value = false
    rawParsedBatches.value = []
    setTimeout(() => router.push('/reading'), 800)
  } catch (err) {
    showMsg(err.detail || '写入抄表数据失败', 'error')
  } finally {
    committing.value = false
  }
}

onMounted(loadBuildings)
onUnmounted(() => {
  for (const p of photos.value) URL.revokeObjectURL(p.previewUrl)
})
</script>
