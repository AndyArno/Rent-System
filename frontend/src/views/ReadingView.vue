<template>
  <div class="flex flex-col gap-3" :class="{ 'desktop-viewport-lock': !isMobile }">
    <!-- Top Bar -->
    <div class="shrink-0 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <h1 class="text-2xl font-bold text-ink tracking-tight">抄表收费</h1>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <RouterLink
          to="/ai-vision"
          class="px-3.5 py-2 rounded-xl border border-brand/70 text-brand bg-white font-semibold hover:bg-brand-soft transition-colors tap-target flex items-center gap-1.5"
        >
          <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z" />
            <circle cx="12" cy="13" r="4" />
          </svg>
          <span>AI 拍照识表</span>
        </RouterLink>
        <label class="ui-btn-secondary px-3.5 py-2 cursor-pointer tap-target flex items-center gap-1.5">
          <span v-if="importReview.loading" class="w-3.5 h-3.5 rounded-full border-2 border-brand border-t-transparent animate-spin"></span>
          <span>{{ importReview.loading ? '解析文件中...' : '文件导入读数' }}</span>
          <input type="file" accept=".csv,.xlsx" class="hidden" :disabled="importReview.loading" @change="handleCsvImport" />
        </label>
        <button
          type="button"
          :disabled="clearBtnDisabled"
          class="px-3.5 py-2 rounded-xl border border-danger/70 text-danger bg-white font-semibold hover:bg-red-50 transition-colors tap-target flex items-center gap-1.5 disabled:opacity-45 disabled:cursor-not-allowed disabled:hover:bg-white"
          @click="openClearMonthModal"
        >
          <svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="3 6 5 6 21 6" />
            <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
            <path d="M10 11v6" />
            <path d="M14 11v6" />
            <path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" />
          </svg>
          <span>清除当月水电</span>
        </button>
      </div>
    </div>

    <!-- Filters & Progress -->
    <div class="shrink-0 ui-card p-3.5 space-y-2.5">
      <div class="flex flex-wrap items-center gap-2.5">
        <select
          v-model="selectedBuildingId"
          class="ui-input px-3 py-2 font-semibold tap-target"
          @change="onBuildingChange"
        >
          <option v-for="b in buildings" :key="b.id" :value="b.id">{{ b.name }}</option>
        </select>

        <div class="inline-flex items-center gap-1.5">
          <select v-model.number="year" class="ui-input px-2.5 py-2 tap-target" @change="loadSheet">
            <option v-for="y in yearOptions" :key="y" :value="y">{{ y }}年</option>
          </select>
          <select v-model.number="month" class="ui-input px-2.5 py-2 tap-target" @change="loadSheet">
            <option v-for="m in 12" :key="m" :value="m">{{ m }}月</option>
          </select>
          <div class="inline-flex rounded-xl border border-slate-300 overflow-hidden bg-white">
            <button type="button" class="px-3 py-2 hover:bg-slate-100 text-sm font-medium text-slate-700 transition-colors tap-target" @click="shiftMonth(-1)">上月</button>
            <button type="button" class="px-3 py-2 border-l border-slate-300 hover:bg-slate-100 text-sm font-medium text-slate-700 transition-colors tap-target" @click="shiftMonth(1)">下月</button>
          </div>
        </div>

        <label class="flex items-center gap-1.5 text-sm text-slate-700 cursor-pointer select-none px-1">
          <input v-model="includeVacant" type="checkbox" class="w-4 h-4 accent-brand rounded" @change="loadSheet" />
          <span>显示空置房</span>
        </label>

        <div class="ml-auto flex items-center gap-3 text-sm">
          <div class="flex items-center gap-2 bg-brand-soft/70 border border-brand/15 px-3 py-1.5 rounded-xl">
            <span class="font-semibold text-brand tabular-nums">
              已录 {{ recordedCount }} / {{ occupiedRowCount }} 户
            </span>
            <div class="hidden sm:block w-16 h-1.5 rounded-full bg-white/90 overflow-hidden">
              <div
                class="h-full rounded-full bg-brand transition-all duration-300"
                :style="{ width: `${occupiedRowCount > 0 ? Math.min(100, (recordedCount / occupiedRowCount) * 100) : 0}%` }"
              ></div>
            </div>
          </div>
          <span v-if="saveStatusText" class="px-2.5 py-1 rounded-full text-xs font-semibold" :class="saveStatusClass">
            {{ saveStatusText }}
          </span>
        </div>
      </div>

      <!-- Floor Pills -->
      <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100">
        <button
          type="button"
          class="px-4 py-1.5 rounded-full text-[15px] font-medium border transition-all"
          :class="selectedFloor === '' ? 'bg-brand text-white border-brand shadow-sm shadow-brand/25' : 'bg-white text-ink border-slate-300 hover:border-brand/50 hover:bg-brand-soft/40'"
          @click="selectedFloor = ''"
        >
          全部楼层
        </button>
        <button
          v-for="fl in floors"
          :key="fl"
          type="button"
          class="px-4 py-1.5 rounded-full text-[15px] font-medium border transition-all"
          :class="selectedFloor === fl ? 'bg-brand text-white border-brand shadow-sm shadow-brand/25' : 'bg-white text-ink border-slate-300 hover:border-brand/50 hover:bg-brand-soft/40'"
          @click="selectedFloor = fl"
        >
          {{ fl }}楼
        </button>
      </div>
    </div>

    <!-- Banners: Future Readonly / Offline Queue / Cascade Notices / Conflict -->
    <div v-if="sheet?.month_mode === 'future_readonly'" class="p-3.5 rounded-xl bg-blue-50 border border-blue-200 text-brand text-sm font-medium">
      {{ year }}.{{ month }} 属于远期未来月份，当前仅提供在租底数只读预览（禁止写入落库）。
    </div>

    <div v-if="offlineCount > 0" class="p-3.5 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 text-sm flex flex-wrap items-center justify-between gap-2">
      <span class="font-semibold">网络中断或弱网暂存：当前有 {{ offlineCount }} 项抄表改动待自动重试同步</span>
      <button type="button" class="px-3 py-1.5 rounded-lg bg-warn text-white text-xs font-semibold" @click="retryOfflineQueue">
        立即重试同步
      </button>
    </div>

    <div v-if="bannerMsg" class="p-3.5 rounded-xl border text-sm font-medium flex items-center justify-between gap-2" :class="bannerType === 'error' ? 'bg-red-50 border-red-200 text-danger' : 'bg-green-50 border-green-200 text-ok'">
      <span>{{ bannerMsg }}</span>
      <button type="button" class="text-xs underline shrink-0" @click="bannerMsg = ''">关闭</button>
    </div>

    <div v-if="loading" class="bg-white rounded-xl border border-gray-200 p-8 text-center text-slate-600">
      正在加载 {{ year }}.{{ month }} 抄表数据...
    </div>

    <template v-else-if="sheet">
      <!-- Desktop Table + Fixed Bottom Zoom Status Bar -->
      <div v-if="!isMobile" class="flex flex-col flex-1 min-h-[380px] bg-white rounded-2xl border-2 border-slate-400/90 shadow-card overflow-hidden">
        <div ref="tableScrollEl" class="flex-1 min-h-0 overflow-auto ledger-scroll">
          <table
            ref="ledgerTableEl"
            class="w-full text-base text-center whitespace-nowrap ledger-table"
            :style="{ zoom: effectiveZoom }"
          >
          <thead>
            <tr class="text-ink font-bold">
              <th class="sticky top-0 left-0 z-30 px-2.5 py-3 text-center bg-[#EFF3F8] sticky-col-shadow">房号</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">租户</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">上月水表</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">本月水表</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">用水 / 水费</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">上月电表</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">本月电表</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">用电 / 电费</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">当月总计</th>
              <th class="sticky top-0 z-20 px-2.5 py-3 text-center">状态</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, idx) in filteredRows"
              :key="row.room_id"
              class="group"
              :class="[
                row.bill_type === 'vacant_record' ? 'bg-vacant/80' : 'bg-white hover:bg-blue-50/40',
                row.is_paid ? 'opacity-85' : '',
              ]"
            >
              <td
                class="sticky left-0 z-10 px-2.5 py-2 text-center font-bold text-xl tabular-nums sticky-col-shadow"
                :class="row.bill_type === 'vacant_record' ? 'bg-[#E5E7EB]' : 'bg-white group-hover:bg-[#EFF6FF]'"
              >
                {{ row.room_number }}
                <span v-if="row.bill_type === 'vacant_record'" class="ml-1 text-xs font-normal text-slate-600">空</span>
              </td>
              <td class="px-2.5 py-2 text-center text-base text-gray-700">{{ row.tenant_name || '--' }}</td>

              <!-- Water Start + Lock/Unlock -->
              <td class="px-2.5 py-2 text-center">
                <div class="inline-flex items-center justify-center gap-1">
                  <input
                    v-if="unlockedStart[`w_${row.room_id}`]"
                    v-model="drafts[row.room_id].water_start"
                    type="text"
                    inputmode="decimal"
                    class="w-24 px-1.5 py-1 rounded border border-warn bg-amber-50 font-mono text-lg text-center"
                    @blur="saveRow(row)"
                    @keydown.enter.prevent="saveRow(row)"
                  />
                  <span v-else class="font-mono text-[19px] font-medium text-gray-800 tabular-nums">{{ formatReadingX10(row.water_start_x10) }}</span>
                  <button
                    v-if="!isRowLocked(row)"
                    type="button"
                    class="text-xs px-1 py-0.5 rounded border border-slate-300 bg-white hover:bg-slate-100 transition-colors"
                    :title="unlockedStart[`w_${row.room_id}`] ? '已解锁换表' : '点击解锁修改起算底数/换表归零'"
                    @click="toggleUnlockStart('w', row)"
                  >
                    {{ unlockedStart[`w_${row.room_id}`] ? '🔓' : '🔒' }}
                  </button>
                </div>
              </td>

              <!-- Water End Input -->
              <td class="px-2 py-2 text-center">
                <input
                  :ref="(el) => setInputRef('water', idx, el)"
                  v-model="drafts[row.room_id].water_end"
                  type="text"
                  inputmode="decimal"
                  :disabled="isRowLocked(row)"
                  placeholder="--"
                  class="w-28 px-2 py-1.5 rounded-lg border-2 font-mono text-xl font-medium text-center outline-none focus:border-brand focus:ring-2 focus:ring-brand/25 transition-colors"
                  :class="inputWarnClass(row, 'water')"
                  @blur="saveRow(row)"
                  @keydown="handleGridKey($event, 'water', idx)"
                />
              </td>

              <td class="px-2.5 py-2 text-center font-mono text-[17px] tabular-nums">
                <template v-if="row.water_end_x10 !== null && row.water_start_x10 !== null">
                  <span :class="row.water_usage_x10 < 0 ? 'text-danger font-bold' : ''">
                    {{ formatReadingX10(row.water_usage_x10) }}吨
                  </span>
                  <span class="text-slate-600 mx-1">/</span>
                  <span>¥{{ formatMoneyCents(row.water_fee_cents, sheet.display_round_to_yuan) }}</span>
                </template>
                <span v-else class="text-slate-600">--</span>
              </td>

              <!-- Elec Start + Lock/Unlock -->
              <td class="px-2.5 py-2 text-center">
                <div class="inline-flex items-center justify-center gap-1">
                  <input
                    v-if="unlockedStart[`e_${row.room_id}`]"
                    v-model="drafts[row.room_id].elec_start"
                    type="text"
                    inputmode="decimal"
                    class="w-24 px-1.5 py-1 rounded border border-warn bg-amber-50 font-mono text-lg text-center"
                    @blur="saveRow(row)"
                    @keydown.enter.prevent="saveRow(row)"
                  />
                  <span v-else class="font-mono text-[19px] font-medium text-gray-800 tabular-nums">{{ formatReadingX10(row.elec_start_x10) }}</span>
                  <button
                    v-if="!isRowLocked(row)"
                    type="button"
                    class="text-xs px-1 py-0.5 rounded border border-slate-300 bg-white hover:bg-slate-100 transition-colors"
                    :title="unlockedStart[`e_${row.room_id}`] ? '已解锁换表' : '点击解锁修改起算底数/换表归零'"
                    @click="toggleUnlockStart('e', row)"
                  >
                    {{ unlockedStart[`e_${row.room_id}`] ? '🔓' : '🔒' }}
                  </button>
                </div>
              </td>

              <!-- Elec End Input -->
              <td class="px-2 py-2 text-center">
                <input
                  :ref="(el) => setInputRef('elec', idx, el)"
                  v-model="drafts[row.room_id].elec_end"
                  type="text"
                  inputmode="decimal"
                  :disabled="isRowLocked(row)"
                  placeholder="--"
                  class="w-32 px-2 py-1.5 rounded-lg border-2 font-mono text-xl font-medium text-center outline-none focus:border-brand focus:ring-2 focus:ring-brand/25 transition-colors"
                  :class="inputWarnClass(row, 'elec')"
                  @blur="saveRow(row)"
                  @keydown="handleGridKey($event, 'elec', idx)"
                />
              </td>

              <td class="px-2.5 py-2 text-center font-mono text-[17px] tabular-nums">
                <template v-if="row.elec_end_x10 !== null && row.elec_start_x10 !== null">
                  <span :class="row.elec_usage_x10 < 0 ? 'text-danger font-bold' : ''">
                    {{ formatReadingX10(row.elec_usage_x10) }}度
                  </span>
                  <span class="text-slate-600 mx-1">/</span>
                  <span>¥{{ formatMoneyCents(row.elec_fee_cents, sheet.display_round_to_yuan) }}</span>
                </template>
                <span v-else class="text-slate-600">--</span>
              </td>

              <td class="px-2.5 py-2 text-center font-mono font-bold text-xl tabular-nums bg-slate-50/60" :class="isNegativeMoney(row.total_cents, sheet.display_round_to_yuan) ? 'money-negative' : 'text-ink'">
                {{ formatMoneyCents(row.total_cents, sheet.display_round_to_yuan) }}
              </td>

              <td class="px-2.5 py-2 text-center">
                <span v-if="row.is_paid" class="text-xs px-2.5 py-1 rounded-full bg-green-100 text-ok font-semibold">
                  🔒 已收
                </span>
                <span v-else-if="row.warnings?.length" class="text-xs px-2 py-0.5 rounded-full bg-red-50 text-danger font-semibold">
                  {{ row.warnings[0] }}
                </span>
                <span v-else class="text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-medium">待收</span>
              </td>
            </tr>
          </tbody>
        </table>
        </div>

        <!-- Fixed Bottom Excel-like Zoom & Progress Status Bar -->
        <div class="shrink-0 bg-[#EFF3F8] border-t-2 border-slate-400 px-3.5 py-2 flex flex-wrap items-center justify-between gap-3 select-none">
          <div class="relative inline-flex items-center gap-1.5">
            <span class="text-xs font-semibold text-slate-600 mr-0.5">表格缩放</span>
            <button
              type="button"
              class="w-7 h-7 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-base font-bold leading-none text-slate-700 transition-colors"
              title="缩小表格"
              @click="adjustZoom(-0.1)"
            >
              −
            </button>
            <button
              type="button"
              class="min-w-[72px] px-2.5 h-7 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-xs font-mono font-semibold text-ink inline-flex items-center justify-between gap-1.5 transition-colors"
              title="点击选择缩放比例（100% 为自适应完整显示所有列）"
              @click.stop="zoomMenuOpen = !zoomMenuOpen"
            >
              <span>{{ Math.round(tableZoom * 100) }}%</span>
              <span class="text-[9px] text-slate-600">▲</span>
            </button>
            <button
              type="button"
              class="w-7 h-7 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-base font-bold leading-none text-slate-700 transition-colors"
              title="放大表格"
              @click="adjustZoom(0.1)"
            >
              +
            </button>

            <div
              v-if="zoomMenuOpen"
              class="absolute bottom-9 left-16 z-40 w-36 bg-white border border-slate-200 rounded-xl shadow-lg py-1"
              @click.stop
            >
              <button
                v-for="preset in zoomPresets"
                :key="preset"
                type="button"
                class="w-full px-3 py-1.5 text-left text-sm font-mono flex items-center justify-between hover:bg-brand-soft"
                :class="Math.round(tableZoom * 100) === Math.round(preset * 100) ? 'text-brand font-bold bg-brand-soft/60' : 'text-ink'"
                @click="selectZoomPreset(preset)"
              >
                <span>{{ Math.round(preset * 100) }}%</span>
                <span v-if="preset === 1" class="text-[11px] text-slate-600 font-sans">自适应</span>
              </button>
            </div>
          </div>

          <div class="text-xs text-slate-600">
            按 <kbd class="px-1.5 py-0.5 rounded bg-white border border-slate-300 font-mono text-[11px] text-ink">Enter</kbd> / <kbd class="px-1.5 py-0.5 rounded bg-white border border-slate-300 font-mono text-[11px] text-ink">↓</kbd> 纵向连输下一户 · <kbd class="px-1.5 py-0.5 rounded bg-white border border-slate-300 font-mono text-[11px] text-ink">Tab</kbd> 横向切换
          </div>
        </div>
      </div>

      <!-- Mobile Cards -->
      <div v-else class="space-y-3">
        <div
          v-for="row in filteredRows"
          :key="row.room_id"
          class="ui-card p-4 space-y-3"
          :class="row.bill_type === 'vacant_record' ? '!bg-vacant' : ''"
        >
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2">
              <span class="text-xl font-bold">{{ row.room_number }}</span>
              <span class="text-sm text-gray-600">{{ row.tenant_name || (row.bill_type === 'vacant_record' ? '空置' : '') }}</span>
            </div>
            <div class="text-right">
              <span v-if="row.is_paid" class="text-xs px-2 py-0.5 rounded-full bg-green-100 text-ok font-semibold">🔒 已收</span>
              <span v-else class="text-lg font-bold" :class="isNegativeMoney(row.total_cents, sheet.display_round_to_yuan) ? 'money-negative' : 'text-brand'">
                ¥{{ formatMoneyCents(row.total_cents, sheet.display_round_to_yuan) }}
              </span>
            </div>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div>
              <div class="flex items-center justify-between text-xs text-gray-600 mb-1">
                <span>水表 (上月 {{ formatReadingX10(row.water_start_x10) }})</span>
                <button v-if="!isRowLocked(row)" type="button" @click="toggleUnlockStart('w', row)">
                  {{ unlockedStart[`w_${row.room_id}`] ? '🔓' : '🔒' }}
                </button>
              </div>
              <input
                v-if="unlockedStart[`w_${row.room_id}`]"
                v-model="drafts[row.room_id].water_start"
                type="text"
                inputmode="decimal"
                placeholder="新起算水底"
                class="w-full mb-1.5 px-3 py-2 rounded-lg border border-warn bg-amber-50 font-mono tap-target"
                @blur="saveRow(row)"
              />
              <input
                v-model="drafts[row.room_id].water_end"
                type="text"
                inputmode="decimal"
                :disabled="isRowLocked(row)"
                placeholder="输本月水表"
                class="w-full px-3 py-2.5 rounded-lg border font-mono text-lg tap-target"
                :class="inputWarnClass(row, 'water')"
                @blur="saveRow(row)"
              />
            </div>

            <div>
              <div class="flex items-center justify-between text-xs text-gray-600 mb-1">
                <span>电表 (上月 {{ formatReadingX10(row.elec_start_x10) }})</span>
                <button v-if="!isRowLocked(row)" type="button" @click="toggleUnlockStart('e', row)">
                  {{ unlockedStart[`e_${row.room_id}`] ? '🔓' : '🔒' }}
                </button>
              </div>
              <input
                v-if="unlockedStart[`e_${row.room_id}`]"
                v-model="drafts[row.room_id].elec_start"
                type="text"
                inputmode="decimal"
                placeholder="新起算电底"
                class="w-full mb-1.5 px-3 py-2 rounded-lg border border-warn bg-amber-50 font-mono tap-target"
                @blur="saveRow(row)"
              />
              <input
                v-model="drafts[row.room_id].elec_end"
                type="text"
                inputmode="decimal"
                :disabled="isRowLocked(row)"
                placeholder="输本月电表"
                class="w-full px-3 py-2.5 rounded-lg border font-mono text-lg tap-target"
                :class="inputWarnClass(row, 'elec')"
                @blur="saveRow(row)"
              />
            </div>
          </div>

          <div v-if="row.warnings?.length" class="text-xs text-danger font-medium bg-red-50 px-2.5 py-1.5 rounded-lg">
            {{ row.warnings.join('；') }}
          </div>
        </div>
      </div>
    </template>

    <!-- In-app Unlock Confirmation Modal -->
    <div
      v-if="unlockModal.open"
      class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-[2px] flex items-center justify-center p-4"
      @click.self="cancelUnlockModal"
    >
      <div class="bg-white rounded-2xl max-w-sm w-full p-6 space-y-4 shadow-2xl border border-slate-200/80">
        <div class="flex items-center gap-2.5">
          <span class="w-9 h-9 rounded-xl bg-amber-50 text-warn flex items-center justify-center text-lg shrink-0">🔒</span>
          <h3 class="text-lg font-bold text-ink">解锁确认</h3>
        </div>
        <p class="text-base text-slate-700 leading-relaxed">{{ unlockModal.message }}</p>
        <div class="flex justify-end gap-2.5 pt-2">
          <button type="button" class="ui-btn-secondary px-4 py-2" @click="cancelUnlockModal">取消</button>
          <button type="button" class="ui-btn-primary px-5 py-2" @click="confirmUnlockModal">确定</button>
        </div>
      </div>
    </div>

    <!-- Clear Current Month Water & Electricity Secondary Confirmation Modal (Prominent Red Exclamation Warning) -->
    <div
      v-if="clearModal.open"
      class="fixed inset-0 z-50 bg-slate-900/55 backdrop-blur-[2px] flex items-center justify-center p-4"
      @click.self="!clearModal.submitting && closeClearMonthModal()"
    >
      <div class="bg-white rounded-2xl max-w-md w-full overflow-hidden shadow-2xl border-2 border-danger/80">
        <div class="bg-red-50 border-b-2 border-red-200 px-6 py-5 flex items-center gap-4">
          <div
            class="w-14 h-14 rounded-2xl bg-danger text-white shadow-md shadow-danger/30 ring-4 ring-red-200/90 flex items-center justify-center shrink-0"
            aria-hidden="true"
          >
            <svg class="w-9 h-9" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
              <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
              <line x1="12" y1="8.5" x2="12" y2="13.5" />
              <circle cx="12" cy="17.2" r="0.8" fill="currentColor" />
            </svg>
          </div>
          <div class="min-w-0">
            <div class="text-xs font-bold text-danger tracking-wide">高危操作警告</div>
            <h3 class="text-xl font-bold text-ink mt-0.5">确认清除当月水电读数？</h3>
          </div>
        </div>

        <div class="p-6 space-y-4">
          <div class="rounded-xl bg-red-50/80 border-2 border-red-300 p-4 space-y-2.5 text-base text-ink leading-relaxed">
            <div>
              <span class="font-semibold text-slate-800">目标账期：</span>
              <strong class="text-danger text-lg">【{{ currentBuildingName }}】{{ year }}年{{ month }}月</strong>
              <span class="text-sm font-semibold text-slate-700 ml-1">（全楼范围）</span>
            </div>

            <template v-if="totalClearableCount > 0">
              <div>
                将清空
                <strong class="text-danger text-lg tabular-nums mx-0.5">{{ totalClearableCount }} 户</strong>
                未收款房间的<strong>「本月水表」</strong>与<strong>「本月电表」</strong>读数（上月底数保留不变，当月水电费将归零重算）。
              </div>
              <div
                v-if="totalPaidReadingCount > 0"
                class="pt-2 border-t border-red-200 text-sm font-bold text-amber-900"
              >
                🔒 另有 {{ totalPaidReadingCount }} 户已标记「已收」处于锁定保护状态，本次将自动跳过不予清除。
              </div>
            </template>

            <div v-else class="font-semibold text-amber-900">
              当月已录入水电的
              <strong class="text-danger text-lg tabular-nums mx-0.5">{{ totalPaidReadingCount }} 户</strong>
              均已标记「🔒 已收」锁定，暂无可清除的未收房间。如需清除，请先到「首页看板」将其切回「未收」。
            </div>
          </div>

          <p class="text-sm font-semibold text-slate-800">
            提示：清除后如发现误操作，可前往「操作记录」一键撤销恢复全部原读数。
          </p>

          <div
            v-if="clearModal.errorMsg"
            class="rounded-xl bg-red-50 border border-red-300 px-3.5 py-2.5 text-sm font-bold text-danger"
          >
            {{ clearModal.errorMsg }}
          </div>
        </div>

        <div class="px-6 py-4 bg-slate-50 border-t border-slate-200 flex justify-end gap-3">
          <button
            type="button"
            class="ui-btn-secondary px-5 py-2.5 text-base font-semibold tap-target"
            :disabled="clearModal.submitting"
            @click="closeClearMonthModal"
          >
            {{ totalClearableCount > 0 ? '取消' : '我知道了' }}
          </button>
          <button
            v-if="totalClearableCount > 0"
            type="button"
            class="px-5 py-2.5 rounded-xl bg-danger hover:bg-rose-700 text-white text-base font-bold shadow-sm transition-colors tap-target disabled:opacity-50"
            :disabled="clearModal.submitting"
            @click="confirmClearMonthReadings"
          >
            {{ clearModal.submitting ? '正在清除...' : `确认清除（${totalClearableCount} 户）` }}
          </button>
        </div>
      </div>
    </div>

    <!-- Import Readings Editable Preview & Review Modal -->
    <div
      v-if="importReview.open"
      class="fixed inset-0 z-50 bg-slate-900/55 backdrop-blur-[2px] flex items-center justify-center p-3 sm:p-5"
      @click.self="closeImportReview"
    >
      <div class="bg-white rounded-2xl w-full max-w-6xl max-h-[92vh] flex flex-col shadow-2xl border-2 border-slate-300 overflow-hidden">
        <!-- Modal Header -->
        <div class="px-5 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 bg-slate-100/80 shrink-0">
          <div class="flex flex-wrap items-center gap-3">
            <h3 class="text-xl font-bold text-ink">
              文件导入读数审核 — {{ importReview.buildingName }} {{ year }}.{{ month }}
            </h3>
            <span class="px-3 py-1 rounded-lg bg-white border border-slate-300 text-sm font-mono font-semibold text-ink">
              {{ importReview.filename }}
            </span>
          </div>
          <button type="button" class="ui-btn-secondary px-4 py-1.5 text-base font-semibold text-ink" @click="closeImportReview">关闭</button>
        </div>

        <!-- Summary & Filter Bar -->
        <div class="px-5 py-3.5 border-b border-slate-200 space-y-2.5 shrink-0 bg-white">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="flex flex-wrap items-center gap-2 text-sm font-bold">
              <span class="px-3 py-1 rounded-lg bg-slate-100 border border-slate-300 text-ink tabular-nums">
                匹配 {{ importReview.items.length }} 户
              </span>
              <span class="px-3 py-1 rounded-lg bg-brand-soft border border-brand/30 text-brand tabular-nums">
                有变动 {{ importReviewChangedCount }} 户
              </span>
              <span class="px-3 py-1 rounded-lg bg-slate-100 border border-slate-300 text-slate-700 tabular-nums">
                无变动 {{ importReview.items.length - importReviewChangedCount }} 户
              </span>
              <span
                v-if="importReview.skippedPaidRooms.length > 0"
                class="px-3 py-1 rounded-lg bg-amber-100 border border-amber-300 text-amber-900 tabular-nums"
              >
                已收锁定 {{ importReview.skippedPaidRooms.length }} 户（不可覆盖）
              </span>
            </div>

            <div class="flex flex-wrap items-center gap-2.5 text-sm">
              <label class="flex items-center gap-2 text-ink font-semibold cursor-pointer select-none">
                <input v-model="importReview.onlyChanged" type="checkbox" class="w-4 h-4 accent-brand" />
                <span>仅看有变动 / 预警</span>
              </label>
              <button
                type="button"
                class="px-3.5 py-1.5 rounded-lg border border-slate-400 bg-white hover:bg-slate-100 text-ink font-semibold"
                @click="selectImportChanged"
              >
                全选变动项
              </button>
              <button
                type="button"
                class="px-3.5 py-1.5 rounded-lg border border-slate-400 bg-white hover:bg-slate-100 text-ink font-semibold"
                @click="clearImportSelection"
              >
                全不选
              </button>
            </div>
          </div>

          <div
            v-if="importReview.skippedUnknownRooms.length > 0"
            class="text-sm text-amber-900 bg-amber-50 border border-amber-300 rounded-lg px-3.5 py-2 font-medium"
          >
            以下房号不在当前楼栋中，已自动忽略：{{ importReview.skippedUnknownRooms.join('、') }}
          </div>

          <div
            v-if="importReview.errorMsg"
            class="text-sm text-danger bg-red-50 border border-red-300 rounded-lg px-3.5 py-2 font-bold"
          >
            {{ importReview.errorMsg }}
          </div>
        </div>

        <!-- Editable Review Table -->
        <div class="flex-1 min-h-0 overflow-auto ledger-scroll">
          <div v-if="importReviewVisibleItems.length === 0" class="py-12 text-center text-slate-700 text-base font-medium">
            {{ importReview.onlyChanged ? '文件中所有匹配房间的读数均与当前表一致，无变动项（可取消勾选上方“仅看有变动”查看全部）' : '未匹配到任何有效房号' }}
          </div>
          <table v-else class="w-full text-base text-left border-collapse">
            <thead class="sticky top-0 z-10 bg-slate-100 border-b-2 border-slate-400 text-ink font-bold">
              <tr>
                <th class="py-3 px-3.5 text-center w-16">导入</th>
                <th class="py-3 px-3.5">房号 / 租户</th>
                <th class="py-3 px-3.5">水表（当前 → 拟导入，可直接修改）</th>
                <th class="py-3 px-3.5">电表（当前 → 拟导入，可直接修改）</th>
                <th class="py-3 px-3.5">变动与核对</th>
              </tr>
            </thead>
            <tbody class="divide-y-2 divide-slate-200">
              <tr
                v-for="item in importReviewVisibleItems"
                :key="item.room_id"
                :class="
                  item.is_paid_locked
                    ? 'bg-slate-100'
                    : getImportItemWarnings(item).length > 0
                      ? 'bg-amber-50/80'
                      : isImportItemChanged(item)
                        ? 'bg-blue-50/35'
                        : 'bg-white'
                "
              >
                <td class="py-3 px-3.5 text-center">
                  <input
                    v-model="item.selected"
                    type="checkbox"
                    :disabled="item.is_paid_locked || importReview.monthMode === 'future_readonly'"
                    class="w-5 h-5 accent-brand"
                  />
                </td>

                <td class="py-3 px-3.5 whitespace-nowrap">
                  <div class="font-bold text-xl text-ink tabular-nums">{{ item.room_number }}</div>
                  <div class="text-sm font-medium text-slate-700">{{ item.tenant_name || (item.bill_type === 'vacant_record' ? '空置' : '--') }}</div>
                </td>

                <!-- Water diff + editable input -->
                <td class="py-3 px-3.5">
                  <div class="flex items-center gap-2.5">
                    <span class="text-lg text-ink font-mono font-semibold tabular-nums min-w-[54px] text-right">
                      {{ item.current_water_end_x10 !== null ? formatReadingX10(item.current_water_end_x10) : '--' }}
                    </span>
                    <span class="text-slate-700 text-base font-bold">→</span>
                    <input
                      v-model="item.water_input"
                      type="text"
                      inputmode="decimal"
                      :disabled="item.is_paid_locked || importReview.monthMode === 'future_readonly'"
                      placeholder="不修改"
                      class="w-28 px-2.5 py-1.5 rounded-lg border-2 font-mono text-lg font-bold text-center outline-none focus:ring-2 focus:ring-brand/25 transition-colors tabular-nums"
                      :class="importInputClass(item, 'water')"
                      @input="onImportInputChanged(item)"
                    />
                  </div>
                  <div class="text-sm font-medium text-slate-700 mt-1 font-mono tabular-nums">
                    上月底数：{{ formatReadingX10(item.water_start_x10) }}
                  </div>
                </td>

                <!-- Elec diff + editable input -->
                <td class="py-3 px-3.5">
                  <div class="flex items-center gap-2.5">
                    <span class="text-lg text-ink font-mono font-semibold tabular-nums min-w-[68px] text-right">
                      {{ item.current_elec_end_x10 !== null ? formatReadingX10(item.current_elec_end_x10) : '--' }}
                    </span>
                    <span class="text-slate-700 text-base font-bold">→</span>
                    <input
                      v-model="item.elec_input"
                      type="text"
                      inputmode="decimal"
                      :disabled="item.is_paid_locked || importReview.monthMode === 'future_readonly'"
                      placeholder="不修改"
                      class="w-32 px-2.5 py-1.5 rounded-lg border-2 font-mono text-lg font-bold text-center outline-none focus:ring-2 focus:ring-brand/25 transition-colors tabular-nums"
                      :class="importInputClass(item, 'elec')"
                      @input="onImportInputChanged(item)"
                    />
                  </div>
                  <div class="text-sm font-medium text-slate-700 mt-1 font-mono tabular-nums">
                    上月底数：{{ formatReadingX10(item.elec_start_x10) }}
                  </div>
                </td>

                <!-- Live Status / Warnings -->
                <td class="py-3 px-3.5 text-sm space-y-1.5">
                  <div v-if="item.is_paid_locked" class="inline-flex px-2.5 py-1 rounded-full bg-green-100 border border-green-300 text-ok font-bold">
                    🔒 已收锁定（跳过）
                  </div>
                  <template v-else>
                    <div class="flex flex-wrap gap-1.5">
                      <span
                        v-if="isImportFieldChanged(item, 'water')"
                        class="px-2.5 py-0.5 rounded-md bg-brand-soft border border-brand/30 text-brand font-bold"
                      >
                        水表变动
                      </span>
                      <span
                        v-if="isImportFieldChanged(item, 'elec')"
                        class="px-2.5 py-0.5 rounded-md bg-brand-soft border border-brand/30 text-brand font-bold"
                      >
                        电表变动
                      </span>
                      <span
                        v-if="!isImportItemChanged(item)"
                        class="px-2.5 py-0.5 rounded-md bg-slate-200 text-ink font-semibold"
                      >
                        无变动
                      </span>
                    </div>
                    <div
                      v-for="(w, widx) in getImportItemWarnings(item)"
                      :key="widx"
                      class="text-danger font-bold"
                    >
                      ⚠ {{ w }}
                    </div>
                  </template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Modal Footer -->
        <div class="px-5 py-4 border-t-2 border-slate-200 bg-slate-100/80 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div class="text-base text-ink font-medium">
            已选 <strong class="text-brand text-lg tabular-nums">{{ importReviewSelectedCount }}</strong> 户，确认后将批量写入并合并记录一条可撤销操作日志
          </div>
          <div class="flex items-center gap-3">
            <button type="button" class="ui-btn-secondary px-5 py-2.5 text-base font-semibold text-ink" @click="closeImportReview">取消</button>
            <button
              type="button"
              :disabled="importReview.committing || importReviewSelectedCount === 0 || importReview.monthMode === 'future_readonly'"
              class="ui-btn-primary px-6 py-2.5 text-base"
              @click="commitImportReview"
            >
              {{ importReview.committing ? '正在应用...' : `确认应用所选读数 (${importReviewSelectedCount} 户)` }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUpdate, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { apiRequest, authState } from '@/api/client'
import { useAdaptiveTableZoom } from '@/utils/adaptiveTableZoom'
import { useDeviceLayout } from '@/utils/device'
import { pickInitialBuilding, saveSelectedBuildingId } from '@/utils/userPrefs'
import {
  formatMoneyCents,
  formatReadingX10,
  isNegativeMoney,
  isValidNumberInput,
  parseReadingToX10,
} from '@/utils/format'
import {
  clearOfflineMonthQueue,
  enqueueReadingUpdate,
  flushOfflineQueue,
  getOfflineQueueCount,
} from '@/utils/offlineQueue'

const now = new Date()
const { isMobile } = useDeviceLayout()

const tableScrollEl = ref(null)
const ledgerTableEl = ref(null)
const unlockedStart = reactive({})

const {
  tableZoom,
  effectiveZoom,
  zoomPresets,
  zoomMenuOpen,
  adjustZoom,
  selectZoomPreset,
  closeZoomMenu,
  scheduleMeasure,
} = useAdaptiveTableZoom({
  storageKey: 'rent_reading_table_zoom_v3',
  scrollContainerRef: tableScrollEl,
  tableRef: ledgerTableEl,
  shouldPause: () =>
    Object.values(unlockedStart).some(Boolean) ||
    Boolean(
      ledgerTableEl.value &&
        typeof document !== 'undefined' &&
        ledgerTableEl.value.contains(document.activeElement)
    ),
})

const buildings = ref([])
const selectedBuildingId = ref(null)
const year = ref(now.getFullYear())
const month = ref(now.getMonth() + 1)
const includeVacant = ref(false)
const selectedFloor = ref('')

const yearOptions = computed(() => {
  const minY = Math.min(2020, year.value)
  const maxY = Math.max(now.getFullYear() + 2, year.value)
  const arr = []
  for (let y = maxY; y >= minY; y--) arr.push(y)
  return arr
})

const loading = ref(false)
const sheet = ref(null)
const drafts = reactive({})

const saveStatusText = ref('')
const saveStatusType = ref('ok')
const bannerMsg = ref('')
const bannerType = ref('ok')
const offlineCount = ref(getOfflineQueueCount())

const inputRefs = { water: {}, elec: {} }
onBeforeUpdate(() => {
  inputRefs.water = {}
  inputRefs.elec = {}
})
function setInputRef(col, idx, el) {
  if (el) inputRefs[col][idx] = el
}

const saveStatusClass = computed(() => {
  if (saveStatusType.value === 'saving') return 'bg-blue-50 text-brand'
  if (saveStatusType.value === 'error') return 'bg-red-50 text-danger'
  return 'bg-green-50 text-ok'
})

const floors = computed(() => {
  const rows = sheet.value?.rows || []
  return Array.from(new Set(rows.map((r) => r.floor))).sort((a, b) => a - b)
})

const filteredRows = computed(() => {
  const rows = sheet.value?.rows || []
  if (selectedFloor.value === '') return rows
  return rows.filter((r) => r.floor === selectedFloor.value)
})

const occupiedRowCount = computed(() =>
  (sheet.value?.rows || []).filter((r) => r.bill_type === 'monthly').length
)
const recordedCount = computed(() =>
  (sheet.value?.rows || []).filter(
    (r) => r.bill_type === 'monthly' && (r.water_end_x10 !== null || r.elec_end_x10 !== null)
  ).length
)

const currentBuildingName = computed(
  () =>
    buildings.value.find((b) => b.id === selectedBuildingId.value)?.name ||
    sheet.value?.building_name ||
    ''
)

const totalClearableCount = computed(() => {
  const rows = sheet.value?.rows || []
  const visibleClearable = rows.filter(
    (r) => !r.is_paid && (r.water_end_x10 !== null || r.elec_end_x10 !== null)
  ).length
  const hiddenVacantClearable = includeVacant.value
    ? 0
    : Number(sheet.value?.vacant_clearable_reading_count || 0)
  return visibleClearable + hiddenVacantClearable
})

const totalPaidReadingCount = computed(() =>
  (sheet.value?.rows || []).filter(
    (r) => r.is_paid && (r.water_end_x10 !== null || r.elec_end_x10 !== null)
  ).length
)

const clearBtnDisabled = computed(
  () =>
    loading.value ||
    !sheet.value ||
    sheet.value.month_mode === 'future_readonly' ||
    (totalClearableCount.value === 0 && totalPaidReadingCount.value === 0)
)

const clearModal = reactive({
  open: false,
  submitting: false,
  errorMsg: '',
})

function openClearMonthModal() {
  if (clearBtnDisabled.value) return
  clearModal.errorMsg = ''
  clearModal.open = true
}

function closeClearMonthModal() {
  if (clearModal.submitting) return
  clearModal.open = false
  clearModal.errorMsg = ''
}

async function confirmClearMonthReadings() {
  if (!selectedBuildingId.value || clearModal.submitting || totalClearableCount.value === 0) return
  clearModal.submitting = true
  clearModal.errorMsg = ''
  try {
    const res = await apiRequest('/api/v1/bills/clear-readings', {
      method: 'POST',
      body: {
        building_id: selectedBuildingId.value,
        year: year.value,
        month: month.value,
      },
    })
    for (const k of Object.keys(unlockedStart)) {
      unlockedStart[k] = false
    }
    offlineCount.value = clearOfflineMonthQueue(
      selectedBuildingId.value,
      year.value,
      month.value
    )
    clearModal.open = false
    saveStatusText.value = ''

    let msg = `已清除 ${currentBuildingName.value} ${year.value}.${month.value} 共 ${res.cleared_count} 户当月水电读数（可在「操作记录」一键撤销）`
    if (res.skipped_paid_count > 0) {
      msg += `；已自动保护跳过已收锁定 ${res.skipped_paid_count} 户`
    }
    if (res.cascade_notices?.length) {
      msg += `；${res.cascade_notices.map((n) => n.message).join('；')}`
    }
    bannerMsg.value = msg
    bannerType.value = res.cascade_notices?.some((n) => n.type === 'next_month_paid_locked')
      ? 'error'
      : 'ok'
    await loadSheet()
  } catch (err) {
    clearModal.errorMsg = err.detail || '清除当月水电读数失败，请重试'
  } finally {
    clearModal.submitting = false
  }
}

function isRowLocked(row) {
  return Boolean(row.is_paid || sheet.value?.month_mode === 'future_readonly')
}

function inputWarnClass(row, kind) {
  if (isRowLocked(row)) return 'bg-gray-100 border-gray-200 text-slate-600 cursor-not-allowed'
  const d = drafts[row.room_id]
  if (!d) return 'border-gray-300 bg-white'
  const start = kind === 'water' ? parseReadingToX10(d.water_start) : parseReadingToX10(d.elec_start)
  const end = kind === 'water' ? parseReadingToX10(d.water_end) : parseReadingToX10(d.elec_end)
  const warnLimit = kind === 'water' ? (sheet.value?.water_warn_threshold_x10 || 300) : (sheet.value?.elec_warn_threshold_x10 || 5000)
  if (start !== null && end !== null) {
    if (end < start) return 'border-danger bg-red-50 text-danger font-bold'
    if (end - start > warnLimit) return 'border-warn bg-amber-50'
  }
  return 'border-gray-300 bg-white'
}

function syncDraftsFromSheet({ preserveDirty = false } = {}) {
  for (const r of sheet.value?.rows || []) {
    const serverDraft = {
      water_start: r.water_start_x10 !== null ? formatReadingX10(r.water_start_x10) : '',
      water_end: r.water_end_x10 !== null ? formatReadingX10(r.water_end_x10) : '',
      elec_start: r.elec_start_x10 !== null ? formatReadingX10(r.elec_start_x10) : '',
      elec_end: r.elec_end_x10 !== null ? formatReadingX10(r.elec_end_x10) : '',
    }
    if (preserveDirty && drafts[r.room_id]) {
      const cur = drafts[r.room_id]
      drafts[r.room_id] = {
        water_start: unlockedStart[`w_${r.room_id}`] ? cur.water_start : serverDraft.water_start,
        water_end: cur.water_end !== '' && cur.water_end !== serverDraft.water_end ? cur.water_end : serverDraft.water_end,
        elec_start: unlockedStart[`e_${r.room_id}`] ? cur.elec_start : serverDraft.elec_start,
        elec_end: cur.elec_end !== '' && cur.elec_end !== serverDraft.elec_end ? cur.elec_end : serverDraft.elec_end,
      }
    } else {
      drafts[r.room_id] = serverDraft
    }
  }
}

async function loadBuildings() {
  buildings.value = await apiRequest('/api/v1/buildings')
  if (buildings.value.length > 0) {
    const picked = pickInitialBuilding(buildings.value, authState.user?.id, selectedBuildingId.value)
    selectedBuildingId.value = picked ? picked.id : buildings.value[0].id
  }
}

function onBuildingChange() {
  selectedFloor.value = ''
  saveSelectedBuildingId(authState.user?.id, selectedBuildingId.value)
  loadSheet()
}

let sheetSeq = 0
let sheetAbort = null

async function loadSheet({ preserveDirty = false } = {}) {
  if (!selectedBuildingId.value) return
  const seq = ++sheetSeq
  if (sheetAbort) sheetAbort.abort()
  sheetAbort = new AbortController()
  if (!preserveDirty) loading.value = true
  try {
    const data = await apiRequest(
      `/api/v1/bills?building_id=${selectedBuildingId.value}&year=${year.value}&month=${month.value}&include_vacant=${includeVacant.value}`,
      { signal: sheetAbort.signal }
    )
    if (seq === sheetSeq) {
      sheet.value = data
      syncDraftsFromSheet({ preserveDirty })
    }
  } catch (err) {
    if (err?.name === 'AbortError') return
    if (seq === sheetSeq) {
      bannerMsg.value = err.detail || '加载抄表数据失败'
      bannerType.value = 'error'
    }
  } finally {
    if (seq === sheetSeq) {
      loading.value = false
    }
  }
}

function shiftMonth(delta) {
  const total = year.value * 12 + (month.value - 1) + delta
  year.value = Math.floor(total / 12)
  month.value = (total % 12) + 1
  loadSheet()
}

const unlockModal = reactive({
  open: false,
  key: '',
  message: '',
})

function toggleUnlockStart(kind, row) {
  const key = `${kind}_${row.room_id}`
  if (unlockedStart[key]) {
    unlockedStart[key] = false
    return
  }
  unlockModal.open = true
  unlockModal.key = key
  unlockModal.message = `确定要解锁修改 ${row.room_number} 房的上月${kind === 'w' ? '水表' : '电表'}数吗？`
}

function cancelUnlockModal() {
  unlockModal.open = false
  unlockModal.key = ''
}

function confirmUnlockModal() {
  if (unlockModal.key) {
    unlockedStart[unlockModal.key] = true
  }
  unlockModal.open = false
  unlockModal.key = ''
}

function handleGridKey(ev, col, idx) {
  if (ev.key === 'Enter' || ev.key === 'ArrowDown') {
    ev.preventDefault()
    const nextEl = inputRefs[col][idx + 1]
    if (nextEl) nextEl.focus()
    else ev.target.blur()
  } else if (ev.key === 'ArrowUp') {
    ev.preventDefault()
    const prevEl = inputRefs[col][idx - 1]
    if (prevEl) prevEl.focus()
  }
}

const rowSaveQueues = new Map()

function saveRow(row) {
  const rid = row.room_id
  const prev = rowSaveQueues.get(rid) || Promise.resolve()
  const next = prev
    .catch(() => {})
    .then(() => {
      const latestRow = sheet.value?.rows?.find((x) => x.room_id === rid) || row
      return _saveRowNow(latestRow)
    })
  rowSaveQueues.set(rid, next)
  return next
}

async function _saveRowNow(row) {
  if (isRowLocked(row)) return
  const d = drafts[row.room_id]
  if (!d) return

  // Guard against non-numeric typos clearing existing readings
  if (!isValidNumberInput(d.water_end, { allowNegative: false, allowEmpty: true })) {
    bannerMsg.value = `${row.room_number} 房本月水表输入「${d.water_end}」不是有效数字，已自动恢复原值`
    bannerType.value = 'error'
    d.water_end = row.water_end_x10 !== null ? formatReadingX10(row.water_end_x10) : ''
    return
  }
  if (!isValidNumberInput(d.elec_end, { allowNegative: false, allowEmpty: true })) {
    bannerMsg.value = `${row.room_number} 房本月电表输入「${d.elec_end}」不是有效数字，已自动恢复原值`
    bannerType.value = 'error'
    d.elec_end = row.elec_end_x10 !== null ? formatReadingX10(row.elec_end_x10) : ''
    return
  }
  if (unlockedStart[`w_${row.room_id}`] && !isValidNumberInput(d.water_start, { allowNegative: false, allowEmpty: false })) {
    bannerMsg.value = `${row.room_number} 房上月水表输入「${d.water_start}」不是有效数字，已自动恢复原值`
    bannerType.value = 'error'
    d.water_start = row.water_start_x10 !== null ? formatReadingX10(row.water_start_x10) : ''
    return
  }
  if (unlockedStart[`e_${row.room_id}`] && !isValidNumberInput(d.elec_start, { allowNegative: false, allowEmpty: false })) {
    bannerMsg.value = `${row.room_number} 房上月电表输入「${d.elec_start}」不是有效数字，已自动恢复原值`
    bannerType.value = 'error'
    d.elec_start = row.elec_start_x10 !== null ? formatReadingX10(row.elec_start_x10) : ''
    return
  }

  const newWEnd = parseReadingToX10(d.water_end)
  const newEEnd = parseReadingToX10(d.elec_end)
  const newWStart = unlockedStart[`w_${row.room_id}`] ? parseReadingToX10(d.water_start) : row.water_start_x10
  const newEStart = unlockedStart[`e_${row.room_id}`] ? parseReadingToX10(d.elec_start) : row.elec_start_x10

  const changed =
    newWEnd !== row.water_end_x10 ||
    newEEnd !== row.elec_end_x10 ||
    (unlockedStart[`w_${row.room_id}`] && newWStart !== row.water_start_x10) ||
    (unlockedStart[`e_${row.room_id}`] && newEStart !== row.elec_start_x10)

  if (!changed) return

  const item = {
    room_id: row.room_id,
    water_end_x10: newWEnd,
    elec_end_x10: newEEnd,
    version: row.version,
  }
  if (unlockedStart[`w_${row.room_id}`] && newWStart !== null && newWStart !== row.water_start_x10) {
    item.override_water_start_x10 = newWStart
    item.water_meter_reset = true
  }
  if (unlockedStart[`e_${row.room_id}`] && newEStart !== null && newEStart !== row.elec_start_x10) {
    item.override_elec_start_x10 = newEStart
    item.elec_meter_reset = true
  }

  saveStatusText.value = '保存中...'
  saveStatusType.value = 'saving'
  try {
    const res = await apiRequest('/api/v1/bills/batch-readings', {
      method: 'POST',
      body: {
        building_id: selectedBuildingId.value,
        year: year.value,
        month: month.value,
        items: [item],
      },
    })
    const updated = res.rows?.[0]
    if (updated && sheet.value) {
      const idx = sheet.value.rows.findIndex((x) => x.room_id === updated.room_id)
      if (idx >= 0) {
        sheet.value.rows[idx] = updated
        // Also refresh full sheet if first write snapshotted whole building (preserve active drafts)
        if (!row.is_persisted) {
          await loadSheet({ preserveDirty: true })
        }
      }
    }
    unlockedStart[`w_${row.room_id}`] = false
    unlockedStart[`e_${row.room_id}`] = false
    saveStatusText.value = '已自动保存 ✓'
    saveStatusType.value = 'ok'

    if (res.cascade_notices?.length) {
      bannerMsg.value = res.cascade_notices.map((n) => n.message).join('；')
      bannerType.value = res.cascade_notices.some((n) => n.type === 'next_month_paid_locked') ? 'error' : 'ok'
    }
  } catch (err) {
    if (err.status === 409) {
      saveStatusText.value = '存在冲突'
      saveStatusType.value = 'error'
      bannerMsg.value = err.detail || '该房账单刚被其他成员更新或已锁定，请刷新加载最新数据'
      bannerType.value = 'error'
      await loadSheet()
    } else if (err.status === 400) {
      saveStatusText.value = '无法写入'
      saveStatusType.value = 'error'
      bannerMsg.value = err.detail || '无法写入'
      bannerType.value = 'error'
    } else {
      // Network error / corridor weak signal -> store in offline queue
      offlineCount.value = enqueueReadingUpdate({
        building_id: selectedBuildingId.value,
        year: year.value,
        month: month.value,
        room_number: row.room_number,
        item,
      })
      saveStatusText.value = '已暂存本地队列'
      saveStatusType.value = 'error'
    }
  }
}

async function retryOfflineQueue() {
  const res = await flushOfflineQueue(apiRequest)
  offlineCount.value = res.remaining
  if (res.synced > 0) {
    bannerMsg.value = `已自动补传 ${res.synced} 项离线抄表数据`
    bannerType.value = 'ok'
    await loadSheet()
  }
  if (res.conflicts.length > 0) {
    bannerMsg.value = res.conflicts.map((c) => `${c.room_number}房: ${c.detail}`).join('；')
    bannerType.value = 'error'
    await loadSheet()
  }
}

// File Import Preview & Editable Review Modal
const importReview = reactive({
  open: false,
  loading: false,
  committing: false,
  filename: '',
  buildingName: '',
  monthMode: 'active',
  onlyChanged: true,
  items: [],
  skippedPaidRooms: [],
  skippedUnknownRooms: [],
  errorMsg: '',
})

function isImportFieldChanged(item, kind) {
  const raw = kind === 'water' ? item.water_input : item.elec_input
  const cur = kind === 'water' ? item.current_water_end_x10 : item.current_elec_end_x10
  if (String(raw ?? '').trim() === '') return false
  if (!isValidNumberInput(raw, { allowNegative: false, allowEmpty: true })) return true
  const parsed = parseReadingToX10(raw)
  return parsed !== null && parsed !== cur
}

function isImportItemChanged(item) {
  return isImportFieldChanged(item, 'water') || isImportFieldChanged(item, 'elec')
}

function getImportItemWarnings(item) {
  if (item.is_paid_locked) return []
  const warns = []
  const wRaw = String(item.water_input ?? '').trim()
  const eRaw = String(item.elec_input ?? '').trim()
  const wLimit = sheet.value?.water_warn_threshold_x10 || 300
  const eLimit = sheet.value?.elec_warn_threshold_x10 || 5000

  if (wRaw !== '') {
    if (!isValidNumberInput(wRaw, { allowNegative: false, allowEmpty: true })) {
      warns.push('水表数值格式无效')
    } else {
      const wVal = parseReadingToX10(wRaw)
      if (wVal !== null && item.water_start_x10 !== null) {
        if (wVal < item.water_start_x10) warns.push('水表小于上月（倒挂）')
        else if (wVal - item.water_start_x10 > wLimit) warns.push(`用水 ${(wVal - item.water_start_x10) / 10} 吨偏高`)
      }
    }
  }
  if (eRaw !== '') {
    if (!isValidNumberInput(eRaw, { allowNegative: false, allowEmpty: true })) {
      warns.push('电表数值格式无效')
    } else {
      const eVal = parseReadingToX10(eRaw)
      if (eVal !== null && item.elec_start_x10 !== null) {
        if (eVal < item.elec_start_x10) warns.push('电表小于上月（倒挂）')
        else if (eVal - item.elec_start_x10 > eLimit) warns.push(`用电 ${(eVal - item.elec_start_x10) / 10} 度偏高`)
      }
    }
  }
  return warns
}

function importInputClass(item, kind) {
  if (item.is_paid_locked || importReview.monthMode === 'future_readonly') {
    return 'bg-slate-200 border-slate-300 text-slate-600 cursor-not-allowed'
  }
  const raw = String(kind === 'water' ? item.water_input : item.elec_input).trim()
  if (raw === '') return 'border-slate-300 bg-white text-slate-700'
  if (!isValidNumberInput(raw, { allowNegative: false, allowEmpty: true })) {
    return 'border-danger bg-red-50 text-danger font-bold'
  }
  const val = parseReadingToX10(raw)
  const start = kind === 'water' ? item.water_start_x10 : item.elec_start_x10
  if (val !== null && start !== null && val < start) {
    return 'border-danger bg-red-50 text-danger font-bold'
  }
  if (isImportFieldChanged(item, kind)) {
    return 'border-brand bg-brand-soft/45 text-ink font-bold'
  }
  return 'border-slate-400 bg-white text-ink font-semibold'
}

function onImportInputChanged(item) {
  if (item.is_paid_locked || importReview.monthMode === 'future_readonly') return
  if (isImportItemChanged(item)) {
    item.selected = true
  }
  importReview.errorMsg = ''
}

const importReviewChangedCount = computed(
  () => importReview.items.filter((it) => isImportItemChanged(it)).length
)

const importReviewVisibleItems = computed(() => {
  if (!importReview.onlyChanged) return importReview.items
  return importReview.items.filter(
    (it) => isImportItemChanged(it) || getImportItemWarnings(it).length > 0 || it.is_paid_locked
  )
})

const importReviewSelectedCount = computed(
  () =>
    importReview.items.filter(
      (it) =>
        it.selected &&
        !it.is_paid_locked &&
        (String(it.water_input ?? '').trim() !== '' || String(it.elec_input ?? '').trim() !== '')
    ).length
)

function selectImportChanged() {
  for (const it of importReview.items) {
    if (!it.is_paid_locked && importReview.monthMode !== 'future_readonly') {
      it.selected = isImportItemChanged(it)
    }
  }
}

function clearImportSelection() {
  for (const it of importReview.items) {
    it.selected = false
  }
}

function closeImportReview() {
  importReview.open = false
  importReview.errorMsg = ''
}

async function handleCsvImport(ev) {
  const file = ev.target.files?.[0]
  ev.target.value = ''
  if (!file || !selectedBuildingId.value) return

  importReview.loading = true
  importReview.errorMsg = ''
  bannerMsg.value = ''
  try {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('building_id', String(selectedBuildingId.value))
    fd.append('year', String(year.value))
    fd.append('month', String(month.value))
    const res = await apiRequest('/api/v1/excel/import-readings-preview', { method: 'POST', body: fd })

    importReview.filename = res.filename || file.name
    importReview.buildingName = res.building_name || ''
    importReview.monthMode = res.month_mode || 'active'
    importReview.skippedPaidRooms = res.skipped_paid_rooms || []
    importReview.skippedUnknownRooms = res.skipped_unknown_rooms || []
    importReview.items = (res.items || []).map((it) => ({
      ...it,
      water_input: it.imported_water_end_x10 !== null ? formatReadingX10(it.imported_water_end_x10) : '',
      elec_input: it.imported_elec_end_x10 !== null ? formatReadingX10(it.imported_elec_end_x10) : '',
    }))
    importReview.onlyChanged = (res.changed_count || 0) > 0
    importReview.open = true
  } catch (err) {
    bannerMsg.value = err.detail || '解析导入文件失败'
    bannerType.value = 'error'
  } finally {
    importReview.loading = false
  }
}

async function commitImportReview() {
  importReview.errorMsg = ''
  const selectedRows = importReview.items.filter((it) => it.selected && !it.is_paid_locked)
  const payloadItems = []

  for (const it of selectedRows) {
    const wRaw = String(it.water_input ?? '').trim()
    const eRaw = String(it.elec_input ?? '').trim()
    if (wRaw !== '' && !isValidNumberInput(wRaw, { allowNegative: false, allowEmpty: true })) {
      importReview.errorMsg = `${it.room_number} 房水表输入「${wRaw}」不是有效数字，请修正后再应用`
      return
    }
    if (eRaw !== '' && !isValidNumberInput(eRaw, { allowNegative: false, allowEmpty: true })) {
      importReview.errorMsg = `${it.room_number} 房电表输入「${eRaw}」不是有效数字，请修正后再应用`
      return
    }
    const wVal = wRaw !== '' ? parseReadingToX10(wRaw) : undefined
    const eVal = eRaw !== '' ? parseReadingToX10(eRaw) : undefined
    if (wVal === undefined && eVal === undefined) continue

    const entry = { room_id: it.room_id, version: it.version }
    if (wVal !== undefined) entry.water_end_x10 = wVal
    if (eVal !== undefined) entry.elec_end_x10 = eVal
    payloadItems.push(entry)
  }

  if (payloadItems.length === 0) {
    importReview.errorMsg = '请至少勾选一户有效读数'
    return
  }

  importReview.committing = true
  try {
    const res = await apiRequest('/api/v1/bills/batch-readings', {
      method: 'POST',
      body: {
        building_id: selectedBuildingId.value,
        year: year.value,
        month: month.value,
        items: payloadItems,
      },
    })
    importReview.open = false
    let msg = `审核通过并成功应用 ${res.updated_count} 户读数`
    if (res.cascade_notices?.length) {
      msg += `；${res.cascade_notices.map((n) => n.message).join('；')}`
    }
    bannerMsg.value = msg
    bannerType.value = res.cascade_notices?.some((n) => n.type === 'next_month_paid_locked') ? 'error' : 'ok'
    await loadSheet()
  } catch (err) {
    importReview.errorMsg = err.detail || '应用导入读数失败'
  } finally {
    importReview.committing = false
  }
}

function handleOnline() {
  if (getOfflineQueueCount() > 0) {
    retryOfflineQueue()
  }
}

watch(
  [sheet, selectedFloor, includeVacant],
  () => {
    scheduleMeasure()
  },
  { flush: 'post' }
)

onMounted(async () => {
  window.addEventListener('online', handleOnline)
  window.addEventListener('click', closeZoomMenu)
  await loadBuildings()
  await loadSheet()
  if (getOfflineQueueCount() > 0 && navigator.onLine) {
    await retryOfflineQueue()
  }
})

onUnmounted(() => {
  window.removeEventListener('online', handleOnline)
  window.removeEventListener('click', closeZoomMenu)
})
</script>
