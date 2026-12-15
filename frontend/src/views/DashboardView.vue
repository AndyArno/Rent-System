<template>
  <div class="flex flex-col gap-3" :class="{ 'desktop-viewport-lock': !isMobile }">
    <!-- Top 4 KPI Cards -->
    <div class="shrink-0 grid grid-cols-2 lg:grid-cols-4 gap-3">
      <div class="ui-card px-3.5 sm:px-4 py-3">
        <div class="text-sm font-semibold text-slate-700 whitespace-nowrap">本月应收总额</div>
        <div
          class="mt-1 text-2xl sm:text-[28px] font-bold leading-tight tabular-nums"
          :class="isNegativeMoney(summary.total_receivable_cents, roundDisplay) ? 'money-negative' : 'text-ink'"
        >
          ¥{{ formatMoneyCents(summary.total_receivable_cents, roundDisplay) }}
        </div>
        <div class="mt-1 text-xs text-slate-600 font-medium">{{ year }}.{{ month }} 月度统计</div>
      </div>

      <div class="ui-card px-3.5 sm:px-4 py-3">
        <div class="text-sm font-semibold text-slate-700 whitespace-nowrap">本月已收金额</div>
        <div
          class="mt-1 text-2xl sm:text-[28px] font-bold leading-tight tabular-nums"
          :class="isNegativeMoney(summary.total_paid_cents, roundDisplay) ? 'money-negative' : 'text-ok'"
        >
          ¥{{ formatMoneyCents(summary.total_paid_cents, roundDisplay) }}
        </div>
        <div class="mt-1 text-xs text-slate-600 font-medium">已结清 {{ summary.paid_count }} 户</div>
      </div>

      <button
        type="button"
        class="text-left ui-card px-3.5 sm:px-4 py-3 transition-all hover:border-danger/60 hover:shadow-card-hover"
        :class="payFilter === 'unpaid' ? '!border-danger ring-2 ring-danger/15 bg-red-50/20' : ''"
        @click="toggleUnpaidQuickFilter"
      >
        <div class="flex flex-wrap items-center justify-between gap-1.5">
          <span class="text-sm font-semibold text-slate-700 whitespace-nowrap">待收金额</span>
          <span
            class="text-xs px-2 py-0.5 rounded-full font-semibold shrink-0 whitespace-nowrap transition-colors"
            :class="payFilter === 'unpaid' ? 'bg-danger text-white' : 'bg-red-50 text-danger'"
          >
            {{ payFilter === 'unpaid' ? '已筛选' : '点此直筛' }}
          </span>
        </div>
        <div class="mt-1 text-2xl sm:text-[28px] font-bold text-danger leading-tight tabular-nums">
          ¥{{ formatMoneyCents(summary.total_unpaid_cents, roundDisplay) }}
        </div>
        <div class="mt-1 text-xs text-danger font-semibold">未交 {{ summary.unpaid_count }} 户</div>
      </button>

      <button
        type="button"
        class="text-left ui-card px-3.5 sm:px-4 py-3 transition-all hover:border-brand/60 hover:shadow-card-hover"
        :class="occupancyFilter === 'vacant' ? '!border-brand ring-2 ring-brand/15 bg-blue-50/30' : ''"
        @click="toggleVacantQuickFilter"
      >
        <div class="flex flex-wrap items-center justify-between gap-1.5">
          <span class="text-sm font-semibold text-slate-700 whitespace-nowrap">当前出租率</span>
          <span
            class="text-xs px-2 py-0.5 rounded-full font-semibold shrink-0 whitespace-nowrap transition-colors"
            :class="occupancyFilter === 'vacant' ? 'bg-brand text-white' : 'bg-brand-soft text-brand'"
          >
            {{ occupancyFilter === 'vacant' ? '已筛空房' : '只看空房' }}
          </span>
        </div>
        <div class="mt-1 flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
          <div class="text-2xl sm:text-[28px] font-bold text-brand leading-tight tabular-nums">
            {{ summary.occupancy_rate.toFixed(1) }}%
          </div>
          <div class="text-xs text-slate-700 font-semibold whitespace-nowrap">
            在租 {{ summary.occupied_rooms }} / 空 {{ summary.vacant_rooms }}
          </div>
        </div>
        <div class="mt-2 h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
          <div
            class="h-full rounded-full bg-gradient-to-r from-brand to-sky-400 transition-all duration-300"
            :style="{ width: `${Math.min(100, Math.max(0, summary.occupancy_rate))}%` }"
          ></div>
        </div>
      </button>
    </div>

    <!-- Future Readonly Tip -->
    <div
      v-if="sheet?.month_mode === 'future_readonly'"
      class="shrink-0 px-3.5 py-2.5 rounded-xl bg-blue-50 border border-blue-200 text-brand text-sm font-medium"
    >
      远期未来月份（{{ year }}.{{ month }}）只读预览：禁止写入落库，且不计入上方待收与欠费统计。
    </div>

    <!-- Floating Viewport Toast (visible above z-50 modals) -->
    <div
      v-if="notice"
      class="fixed top-4 left-1/2 -translate-x-1/2 z-[60] w-[calc(100%-2rem)] max-w-xl px-4 py-3 rounded-2xl border shadow-lg text-sm font-semibold flex items-center justify-between gap-3"
      :class="noticeType === 'error' ? 'bg-red-50 border-red-300 text-danger' : 'bg-emerald-50 border-emerald-300 text-ok'"
    >
      <span>{{ notice }}</span>
      <button type="button" class="text-xs underline shrink-0" @click="notice = ''">关闭</button>
    </div>

    <!-- Mobile Quick Bar (always shows building, year.month, live search input, and collapsible filter toggle) -->
    <div v-if="isMobile" class="shrink-0 ui-card px-2 py-2 flex items-center gap-1.5 overflow-hidden">
      <select
        v-model="selectedBuildingId"
        class="ui-input px-1.5 py-1.5 font-semibold text-[13px] min-w-0 max-w-[84px] shrink-0 truncate"
        @change="onBuildingChange"
      >
        <option v-for="b in buildings" :key="b.id" :value="b.id">{{ b.name }}</option>
      </select>
      <span class="text-[13px] font-bold text-ink whitespace-nowrap tabular-nums shrink-0">{{ year }}.{{ month }}</span>
      <div class="relative flex-1 min-w-0">
        <input
          v-model.trim="searchText"
          type="text"
          placeholder="搜房号/租户"
          class="ui-input w-full pl-2 pr-5 py-1.5 text-[13px]"
        />
        <button
          v-if="searchText"
          type="button"
          class="absolute right-1 top-1/2 -translate-y-1/2 w-4 h-4 rounded-full bg-slate-200 hover:bg-slate-300 text-slate-700 text-xs font-bold leading-none flex items-center justify-center"
          aria-label="清空搜索"
          @click="searchText = ''"
        >
          ×
        </button>
      </div>
      <button
        type="button"
        class="ui-btn-secondary px-2 py-1.5 text-[13px] whitespace-nowrap shrink-0"
        @click="mobileFiltersOpen = !mobileFiltersOpen"
      >
        <template v-if="mobileFiltersOpen">收起 ▲</template>
        <template v-else>筛选<span class="hidden min-[430px]:inline">与导出</span> ▼</template>
      </button>
    </div>

    <!-- Toolbar: Row 1 = Filters & Right-pinned Action Buttons; Row 2 = Dedicated Large Floor Pills -->
    <div
      class="shrink-0 ui-card px-3.5 py-2.5 space-y-2.5"
      :class="!isMobile || mobileFiltersOpen ? 'block' : 'hidden'"
    >
      <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-2.5">
        <!-- Left Filters -->
        <div class="flex-1 min-w-0 flex flex-wrap items-center gap-1.5">
          <select
            v-if="!isMobile"
            v-model="selectedBuildingId"
            class="ui-input px-2.5 py-1.5 font-semibold tap-target"
            @change="onBuildingChange"
          >
            <option v-for="b in buildings" :key="b.id" :value="b.id">{{ b.name }}</option>
          </select>

          <!-- Year & Month Dropdowns + Adjacent Prev/Next Month Buttons -->
          <div class="inline-flex items-center gap-1">
            <select v-model.number="year" class="ui-input px-2 py-1.5 tap-target" @change="loadAll">
              <option v-for="y in yearOptions" :key="y" :value="y">{{ y }}年</option>
            </select>
            <select v-model.number="month" class="ui-input px-2 py-1.5 tap-target" @change="loadAll">
              <option v-for="m in 12" :key="m" :value="m">{{ m }}月</option>
            </select>
            <div class="inline-flex rounded-xl border border-slate-300 overflow-hidden bg-white">
              <button
                type="button"
                class="px-2.5 py-1.5 hover:bg-slate-100 text-sm font-medium text-slate-700 transition-colors tap-target"
                @click="shiftMonth(-1)"
              >
                上月
              </button>
              <button
                type="button"
                class="px-2.5 py-1.5 border-l border-slate-300 hover:bg-slate-100 text-sm font-medium text-slate-700 transition-colors tap-target"
                @click="shiftMonth(1)"
              >
                下月
              </button>
            </div>
          </div>

          <select v-model="payFilter" class="ui-input px-2 py-1.5 tap-target">
            <option value="all">全部状态</option>
            <option value="unpaid">仅看未收</option>
            <option value="paid">仅看已收</option>
          </select>

          <input
            v-if="!isMobile"
            v-model.trim="searchText"
            type="text"
            placeholder="搜房号/租户"
            class="ui-input px-2.5 py-1.5 w-28 xl:w-32 tap-target"
          />

          <select
            v-model="occupancyFilter"
            class="ui-input px-2 py-1.5 font-medium tap-target"
            @change="handleOccupancyFilterChange"
          >
            <option value="occupied">仅已入住</option>
            <option value="all">全部房间</option>
            <option value="vacant">仅看空房</option>
          </select>

          <label class="flex items-center gap-1 text-sm text-slate-700 cursor-pointer select-none whitespace-nowrap px-0.5">
            <input v-model="roundDisplay" type="checkbox" class="w-4 h-4 accent-brand rounded" @change="handleToggleRoundDisplay" />
            <span>小数四舍五入</span>
          </label>
        </div>

        <!-- Right-pinned Action Buttons -->
        <div class="shrink-0 flex flex-wrap lg:flex-nowrap items-center gap-2">
          <template v-if="selectedRoomIds.size > 0 && sheet?.month_mode !== 'future_readonly'">
            <button
              type="button"
              :disabled="batchPaying"
              class="px-3 py-1.5 rounded-xl bg-ok hover:bg-emerald-600 text-white text-sm font-semibold shadow-sm whitespace-nowrap transition-colors tap-target disabled:opacity-50"
              @click="batchMarkPaid(true)"
            >
              {{ batchPaying ? '处理中...' : `批量已收 (${selectedRoomIds.size})` }}
            </button>
            <button
              type="button"
              :disabled="batchPaying"
              class="px-3 py-1.5 rounded-xl border border-danger/60 text-danger bg-white hover:bg-red-50 text-sm font-semibold whitespace-nowrap transition-colors tap-target disabled:opacity-50"
              @click="batchMarkPaid(false)"
            >
              {{ batchPaying ? '处理中...' : `批量未收 (${selectedRoomIds.size})` }}
            </button>
          </template>

          <button
            type="button"
            :disabled="!selectedBuildingId"
            class="ui-btn-primary px-3.5 py-1.5 whitespace-nowrap tap-target"
            @click="openPrintSlips"
          >
            打印分户收费条
          </button>

          <button
            type="button"
            :disabled="!selectedBuildingId"
            class="ui-btn-secondary px-3 py-1.5 text-sm whitespace-nowrap tap-target"
            @click="exportExcel('monthly_slips')"
          >
            导出打印版表格
          </button>

          <button
            type="button"
            :disabled="!selectedBuildingId"
            class="ui-btn-secondary px-3 py-1.5 text-sm whitespace-nowrap tap-target"
            @click="exportExcel('monthly_summary')"
          >
            导出汇总表格
          </button>
        </div>
      </div>

      <!-- Fixed Row 2: Crisp, Large Floor Filter Pills -->
      <div v-if="floors.length > 0" class="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100">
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

    <div v-if="loading" class="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-700 font-medium">
      正在加载账单明细...
    </div>

    <template v-else-if="sheet">
      <!-- Desktop Excel-like Wide Table + Excel-style Fixed Bottom Status Bar -->
      <div v-if="!isMobile" class="flex flex-col flex-1 min-h-[380px] bg-white rounded-2xl border-2 border-slate-400/90 shadow-card overflow-hidden">
        <div ref="tableScrollEl" class="flex-1 min-h-0 overflow-auto ledger-scroll">
          <table
            ref="ledgerTableEl"
            class="w-full text-base text-center whitespace-nowrap ledger-table"
            :style="{ zoom: effectiveZoom }"
          >
            <thead>
              <tr class="text-ink font-bold">
                <th class="sticky top-0 left-0 z-30 w-10 min-w-[40px] max-w-[40px] px-2 py-3 text-center bg-[#EFF3F8]">
                  <input type="checkbox" class="w-4 h-4" :checked="allSelectableChecked" @change="toggleSelectAll" />
                </th>
                <th class="sticky top-0 left-[40px] z-30 px-3 py-3 text-center bg-[#EFF3F8] sticky-col-shadow">房号</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">租户</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">租金</th>
                <th v-for="fname in sheet.enabled_fee_names" :key="fname" class="sticky top-0 z-20 px-3 py-3 text-center">{{ fname }}</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">本月水</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">上月水</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">水总计</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">水费</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">本月电</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">上月电</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">电总计</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">电费</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">房租总计</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">收款状态</th>
                <th class="sticky top-0 z-20 px-3 py-3 text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="r in displayRows"
                :key="`m_${r.room_id}`"
                class="group"
                :class="r.bill_type === 'vacant_record' ? 'bg-vacant/80 text-gray-600' : 'bg-white hover:bg-blue-50/35'"
              >
                <td
                  class="sticky left-0 z-10 w-10 min-w-[40px] max-w-[40px] px-2 py-2.5 text-center"
                  :class="r.bill_type === 'vacant_record' ? 'bg-[#E5E7EB]' : 'bg-white group-hover:bg-[#EFF6FF]'"
                >
                  <input
                    v-if="r.bill_type === 'monthly' && sheet.month_mode !== 'future_readonly'"
                    type="checkbox"
                    class="w-4 h-4"
                    :checked="selectedRoomIds.has(r.room_id)"
                    @change="toggleRoomSelect(r.room_id)"
                  />
                </td>

                <td
                  class="sticky left-[40px] z-10 px-3 py-2.5 text-center text-xl font-bold text-ink tabular-nums sticky-col-shadow"
                  :class="r.bill_type === 'vacant_record' ? 'bg-[#E5E7EB]' : 'bg-white group-hover:bg-[#EFF6FF]'"
                >
                  {{ r.room_number }}
                  <span v-if="r.is_first_month_lease && r.lease_start_date" class="ml-1 text-xs px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-normal">
                    首月({{ r.lease_start_date.slice(5) }}入住)
                  </span>
                </td>

                <td class="px-3 py-2.5 text-center text-base">{{ r.tenant_name || '--' }}</td>

                <!-- Editable: Rent -->
                <td
                  class="px-2 py-2 text-center font-mono text-[19px] font-medium tabular-nums"
                  :class="cellEditableClass(r)"
                  @click="startCellEdit(r, 'rent')"
                >
                  <input
                    v-if="isEditingCell(r.room_id, 'rent')"
                    ref="inlineInputEl"
                    v-model="inlineEdit.value"
                    type="text"
                    inputmode="decimal"
                    class="w-24 px-1.5 py-0.5 text-center text-[19px] font-mono border-2 border-brand rounded bg-white outline-none"
                    @blur="commitCellEdit(r)"
                    @keydown.enter.prevent="commitCellEdit(r)"
                    @keydown.esc.prevent="cancelCellEdit"
                  />
                  <span v-else>{{ r.rent_cents ? formatMoneyCents(r.rent_cents, roundDisplay) : '' }}</span>
                </td>

                <!-- Editable: Dynamic Fees -->
                <td
                  v-for="fname in sheet.enabled_fee_names"
                  :key="fname"
                  class="px-2 py-2 text-center font-mono text-[19px] font-medium tabular-nums"
                  :class="cellEditableClass(r)"
                  @click="startCellEdit(r, `fee:${fname}`)"
                >
                  <input
                    v-if="isEditingCell(r.room_id, `fee:${fname}`)"
                    ref="inlineInputEl"
                    v-model="inlineEdit.value"
                    type="text"
                    inputmode="decimal"
                    class="w-20 px-1.5 py-0.5 text-center text-[19px] font-mono border-2 border-brand rounded bg-white outline-none"
                    @blur="commitCellEdit(r)"
                    @keydown.enter.prevent="commitCellEdit(r)"
                    @keydown.esc.prevent="cancelCellEdit"
                  />
                  <span v-else>{{ r.fee_items?.[fname] ? formatMoneyCents(r.fee_items[fname], roundDisplay) : '' }}</span>
                </td>

                <!-- Editable: Water End -->
                <td
                  class="px-2 py-2 text-center font-mono text-[19px] font-medium tabular-nums"
                  :class="cellEditableClass(r)"
                  @click="startCellEdit(r, 'water_end')"
                >
                  <input
                    v-if="isEditingCell(r.room_id, 'water_end')"
                    ref="inlineInputEl"
                    v-model="inlineEdit.value"
                    type="text"
                    inputmode="decimal"
                    class="w-24 px-1.5 py-0.5 text-center text-[19px] font-mono border-2 border-brand rounded bg-white outline-none"
                    @blur="commitCellEdit(r)"
                    @keydown.enter.prevent="commitCellEdit(r)"
                    @keydown.esc.prevent="cancelCellEdit"
                  />
                  <span v-else>{{ formatReadingX10(r.water_end_x10) }}</span>
                </td>

                <!-- Protected Unlockable: Water Start -->
                <td
                  class="px-2 py-2 text-center font-mono text-[19px] font-medium tabular-nums"
                  :class="protectedCellClass(r)"
                  :title="r.is_paid ? '已收锁定' : '点击解锁修改上月水表数'"
                  @click="startCellEdit(r, 'water_start')"
                >
                  <input
                    v-if="isEditingCell(r.room_id, 'water_start')"
                    ref="inlineInputEl"
                    v-model="inlineEdit.value"
                    type="text"
                    inputmode="decimal"
                    class="w-24 px-1.5 py-0.5 text-center text-[19px] font-mono border-2 border-warn rounded bg-amber-50 outline-none"
                    @blur="commitCellEdit(r)"
                    @keydown.enter.prevent="commitCellEdit(r)"
                    @keydown.esc.prevent="cancelCellEdit"
                  />
                  <span v-else class="inline-flex items-center gap-0.5">
                    <span>{{ formatReadingX10(r.water_start_x10) }}</span>
                    <span v-if="!r.is_paid && sheet.month_mode !== 'future_readonly'" class="text-xs opacity-75">🔒</span>
                  </span>
                </td>

                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">
                  {{ r.water_end_x10 !== null && r.water_start_x10 !== null ? formatReadingX10(r.water_usage_x10) : '--' }}
                </td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">
                  {{ r.water_end_x10 !== null && r.water_start_x10 !== null ? formatMoneyCents(r.water_fee_cents, roundDisplay) : '--' }}
                </td>

                <!-- Editable: Elec End -->
                <td
                  class="px-2 py-2 text-center font-mono text-[19px] font-medium tabular-nums"
                  :class="cellEditableClass(r)"
                  @click="startCellEdit(r, 'elec_end')"
                >
                  <input
                    v-if="isEditingCell(r.room_id, 'elec_end')"
                    ref="inlineInputEl"
                    v-model="inlineEdit.value"
                    type="text"
                    inputmode="decimal"
                    class="w-28 px-1.5 py-0.5 text-center text-[19px] font-mono border-2 border-brand rounded bg-white outline-none"
                    @blur="commitCellEdit(r)"
                    @keydown.enter.prevent="commitCellEdit(r)"
                    @keydown.esc.prevent="cancelCellEdit"
                  />
                  <span v-else>{{ formatReadingX10(r.elec_end_x10) }}</span>
                </td>

                <!-- Protected Unlockable: Elec Start -->
                <td
                  class="px-2 py-2 text-center font-mono text-[19px] font-medium tabular-nums"
                  :class="protectedCellClass(r)"
                  :title="r.is_paid ? '已收锁定' : '点击解锁修改上月电表数'"
                  @click="startCellEdit(r, 'elec_start')"
                >
                  <input
                    v-if="isEditingCell(r.room_id, 'elec_start')"
                    ref="inlineInputEl"
                    v-model="inlineEdit.value"
                    type="text"
                    inputmode="decimal"
                    class="w-28 px-1.5 py-0.5 text-center text-[19px] font-mono border-2 border-warn rounded bg-amber-50 outline-none"
                    @blur="commitCellEdit(r)"
                    @keydown.enter.prevent="commitCellEdit(r)"
                    @keydown.esc.prevent="cancelCellEdit"
                  />
                  <span v-else class="inline-flex items-center gap-0.5">
                    <span>{{ formatReadingX10(r.elec_start_x10) }}</span>
                    <span v-if="!r.is_paid && sheet.month_mode !== 'future_readonly'" class="text-xs opacity-75">🔒</span>
                  </span>
                </td>

                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">
                  {{ r.elec_end_x10 !== null && r.elec_start_x10 !== null ? formatReadingX10(r.elec_usage_x10) : '--' }}
                </td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">
                  {{ r.elec_end_x10 !== null && r.elec_start_x10 !== null ? formatMoneyCents(r.elec_fee_cents, roundDisplay) : '--' }}
                </td>

                <!-- Protected Unlockable: Total Amount -->
                <td
                  class="px-2 py-2 text-center font-mono font-bold text-xl tabular-nums bg-slate-50/60"
                  :class="[protectedCellClass(r), isNegativeMoney(r.total_cents, roundDisplay) ? 'money-negative' : 'text-ink']"
                  :title="r.is_paid ? '已收锁定' : '点击解锁直接修改房租总计'"
                  @click="startCellEdit(r, 'total')"
                >
                  <input
                    v-if="isEditingCell(r.room_id, 'total')"
                    ref="inlineInputEl"
                    v-model="inlineEdit.value"
                    type="text"
                    inputmode="decimal"
                    class="w-28 px-1.5 py-0.5 text-center text-xl font-mono font-bold border-2 border-warn rounded bg-amber-50 outline-none"
                    @blur="commitCellEdit(r)"
                    @keydown.enter.prevent="commitCellEdit(r)"
                    @keydown.esc.prevent="cancelCellEdit"
                  />
                  <span v-else class="inline-flex items-center gap-0.5">
                    <span>{{ formatMoneyCents(r.total_cents, roundDisplay) }}</span>
                    <span v-if="!r.is_paid && sheet.month_mode !== 'future_readonly'" class="text-xs font-normal opacity-75">🔒</span>
                  </span>
                </td>

                <td class="px-3 py-2.5 text-center">
                  <button
                    v-if="r.bill_type === 'monthly'"
                    type="button"
                    :disabled="sheet.month_mode === 'future_readonly' || payingRoomIds.has(r.room_id)"
                    class="px-3 py-1 rounded-full text-sm font-semibold border transition-colors disabled:opacity-50"
                    :class="r.is_paid ? 'bg-green-100 text-ok border-green-300 hover:bg-green-200' : 'bg-red-50 text-danger border-red-200 hover:bg-red-100'"
                    @click="toggleSinglePaid(r)"
                  >
                    {{ r.is_paid ? '🔒 已收' : '未收' }}
                  </button>
                  <span v-else class="text-sm font-semibold text-slate-700">空置</span>
                </td>

                <td class="px-3 py-2.5 text-center space-x-2">
                  <button
                    v-if="r.bill_type === 'monthly'"
                    type="button"
                    class="text-sm text-brand font-medium hover:underline"
                    @click="copyWeChatBill(r)"
                  >
                    复制账单
                  </button>
                  <button
                    v-if="r.bill_type === 'monthly'"
                    type="button"
                    class="text-sm text-brand font-medium hover:underline"
                    @click="copyBillImage(r)"
                  >
                    复制图片
                  </button>
                  <button
                    v-if="sheet.month_mode !== 'future_readonly'"
                    type="button"
                    class="text-sm text-brand font-medium hover:underline"
                    @click="openAdjustModal(r)"
                  >
                    修改
                  </button>
                </td>
              </tr>

              <!-- Checkout rows section -->
              <tr
                v-for="c in filteredCheckoutRows"
                :key="`co_${c.bill_id}`"
                class="bg-amber-50/70"
              >
                <td class="sticky left-0 z-10 w-10 min-w-[40px] max-w-[40px] px-2 py-2.5 text-center bg-[#FFFBEB]"></td>
                <td class="sticky left-[40px] z-10 px-3 py-2.5 text-center text-xl font-bold tabular-nums bg-[#FFFBEB] sticky-col-shadow">
                  {{ c.room_number }}
                  <span class="ml-1 text-xs px-1.5 py-0.5 rounded bg-danger/10 text-danger font-semibold">[退租结算]</span>
                </td>
                <td class="px-3 py-2.5 text-center text-base">{{ c.tenant_name || '--' }}</td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatMoneyCents(c.rent_cents, roundDisplay) }}</td>
                <td v-for="fname in sheet.enabled_fee_names" :key="fname" class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">
                  {{ c.fee_items?.[fname] ? formatMoneyCents(c.fee_items[fname], roundDisplay) : '' }}
                </td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatReadingX10(c.water_end_x10) }}</td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatReadingX10(c.water_start_x10) }}</td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatReadingX10(c.water_usage_x10) }}</td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatMoneyCents(c.water_fee_cents, roundDisplay) }}</td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatReadingX10(c.elec_end_x10) }}</td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatReadingX10(c.elec_start_x10) }}</td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatReadingX10(c.elec_usage_x10) }}</td>
                <td class="px-3 py-2.5 text-center font-mono text-[19px] font-medium tabular-nums">{{ formatMoneyCents(c.elec_fee_cents, roundDisplay) }}</td>
                <td class="px-3 py-2.5 text-center font-mono font-bold text-xl tabular-nums" :class="isNegativeMoney(c.total_cents, roundDisplay) ? 'money-negative' : 'text-ink'">
                  {{ formatMoneyCents(c.total_cents, roundDisplay) }}
                </td>
                <td class="px-3 py-2.5 text-center">
                  <button
                    type="button"
                    :disabled="payingRoomIds.has(c.bill_id || c.room_id)"
                    class="px-3 py-1 rounded-full text-sm font-semibold border disabled:opacity-50"
                    :class="c.is_paid ? 'bg-green-100 text-ok border-green-300' : 'bg-red-50 text-danger border-red-200'"
                    @click="toggleSinglePaid(c)"
                  >
                    {{ c.is_paid ? '🔒 已结' : '未结' }}
                  </button>
                </td>
                <td class="px-3 py-2.5 text-center space-x-2">
                  <button type="button" class="text-sm text-brand font-medium hover:underline" @click="copyWeChatBill(c)">复制账单</button>
                  <button type="button" class="text-sm text-brand font-medium hover:underline" @click="copyBillImage(c)">复制图片</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Fixed Bottom Excel-like Status Bar (Never distorted by table zoom; preset zoom menu opens upward) -->
        <div class="shrink-0 bg-[#EFF3F8] border-t-2 border-slate-400 px-3.5 py-2 flex flex-wrap items-center justify-between gap-3 select-none">
          <!-- Left: Zoom Control with Presets (70% - 200%) -->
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

            <!-- Upward Zoom Preset Popover -->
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

          <!-- Right: Exact Summary Totals -->
          <div class="flex flex-wrap items-center gap-3">
            <span class="text-sm font-bold text-ink">
              {{ selectedFloor === '' ? '本页精确汇总总计' : `${selectedFloor}楼精确汇总总计` }}
              <span class="font-normal text-xs text-slate-600 ml-1.5">
                （未收房点击数值格直接修改，带 🔒 格点确认后解锁）
              </span>
            </span>
            <span
              class="font-mono text-2xl font-bold text-brand tabular-nums"
              :class="isNegativeMoney(filteredExactTotalCents, roundDisplay) ? 'money-negative' : ''"
            >
              {{ formatMoneyCents(filteredExactTotalCents, roundDisplay) }}
            </span>
            <span class="text-sm text-slate-600 font-medium tabular-nums">
              精确：{{ formatMoneyCents(filteredExactTotalCents, false) }}
            </span>
          </div>
        </div>
      </div>

      <!-- Mobile Card Stream -->
      <div v-else class="space-y-3">
        <div
          v-for="r in displayRows"
          :key="`mob_${r.room_id}`"
          class="rounded-xl border p-4 space-y-2.5"
          :class="r.bill_type === 'vacant_record' ? 'bg-vacant border-gray-200' : 'bg-white border-gray-200'"
        >
          <div class="flex items-center justify-between gap-2">
            <div>
              <span class="text-xl font-bold">{{ r.room_number }}</span>
              <span class="ml-2 text-sm text-gray-600">{{ r.tenant_name || (r.bill_type === 'vacant_record' ? '空置' : '') }}</span>
              <span v-if="r.is_first_month_lease && r.lease_start_date" class="ml-1 text-xs px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                首月({{ r.lease_start_date.slice(5) }})
              </span>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-xl font-bold font-mono" :class="isNegativeMoney(r.total_cents, roundDisplay) ? 'money-negative' : 'text-ink'">
                ¥{{ formatMoneyCents(r.total_cents, roundDisplay) }}
              </span>
              <button
                v-if="r.bill_type === 'monthly'"
                type="button"
                :disabled="sheet.month_mode === 'future_readonly'"
                class="px-3 py-1.5 rounded-lg text-sm font-semibold tap-target"
                :class="r.is_paid ? 'bg-green-100 text-ok' : 'bg-danger text-white'"
                @click="toggleSinglePaid(r)"
              >
                {{ r.is_paid ? '🔒 已收' : '未收' }}
              </button>
            </div>
          </div>

          <div v-if="r.bill_type === 'monthly'" class="text-sm text-slate-700 flex flex-wrap gap-1.5">
            <span class="px-2 py-0.5 rounded-md bg-slate-100 tabular-nums">房租 {{ formatMoneyCents(r.rent_cents, roundDisplay) }}</span>
            <span class="px-2 py-0.5 rounded-md bg-slate-100 tabular-nums">水费 {{ r.water_end_x10 !== null ? formatMoneyCents(r.water_fee_cents, roundDisplay) : '--' }}</span>
            <span class="px-2 py-0.5 rounded-md bg-slate-100 tabular-nums">电费 {{ r.elec_end_x10 !== null ? formatMoneyCents(r.elec_fee_cents, roundDisplay) : '--' }}</span>
            <template v-for="fname in sheet.enabled_fee_names" :key="fname">
              <span v-if="r.fee_items?.[fname]" class="px-2 py-0.5 rounded-md bg-blue-50 text-brand tabular-nums">
                {{ fname }} {{ formatMoneyCents(r.fee_items[fname], roundDisplay) }}
              </span>
            </template>
          </div>

          <div class="pt-2 border-t border-gray-100 flex flex-wrap gap-2">
            <a
              v-if="r.tenant_phone"
              :href="`tel:${r.tenant_phone}`"
              class="px-3 py-1.5 rounded-lg border border-brand text-brand text-sm font-medium"
            >
              拨打租户
            </a>
            <button
              v-if="r.bill_type === 'monthly'"
              type="button"
              class="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-sm font-medium"
              @click="copyWeChatBill(r)"
            >
              复制微信账单
            </button>
            <button
              v-if="r.bill_type === 'monthly'"
              type="button"
              class="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-sm font-medium"
              @click="copyBillImage(r)"
            >
              复制账单图
            </button>
            <button
              v-if="sheet.month_mode !== 'future_readonly'"
              type="button"
              class="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-sm font-medium"
              @click="openAdjustModal(r)"
            >
              修改金额
            </button>
          </div>
        </div>
      </div>
    </template>

    <!-- In-app Unlock Confirmation Modal (avoids browser native confirm() focus-loss bug) -->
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
          <button
            type="button"
            class="ui-btn-secondary px-4 py-2"
            @click="cancelUnlockModal"
          >
            取消
          </button>
          <button
            type="button"
            class="ui-btn-primary px-5 py-2"
            @click="confirmUnlockModal"
          >
            确定
          </button>
        </div>
      </div>
    </div>

    <!-- Edit Bill Modal -->
    <div v-if="adjustModal.open" class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-[2px] flex items-center justify-center p-4" @click.self="adjustModal.open = false">
      <div class="bg-white rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl border border-slate-200/80 max-h-[90vh] overflow-y-auto ledger-scroll">
        <div class="pb-3 border-b border-slate-100">
          <h3 class="text-lg font-bold text-ink">修改账单 - {{ adjustModal.row?.room_number }} 房 ({{ year }}.{{ month }})</h3>
        </div>
        <form class="space-y-3.5" @submit.prevent="submitAdjust">
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">本期房租（元）</label>
            <input v-model="adjustModal.rent" type="text" inputmode="decimal" class="ui-input w-full px-3 py-2.5 tap-target" />
          </div>
          <div v-if="sheet?.enabled_fee_names?.length" class="grid grid-cols-3 gap-2">
            <div v-for="fname in sheet.enabled_fee_names" :key="fname">
              <label class="block text-xs font-medium text-slate-600 mb-1">{{ fname }}</label>
              <input v-model="adjustModal.fees[fname]" type="text" inputmode="decimal" class="ui-input w-full px-2.5 py-2" />
            </div>
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">总房租（留空则自动计算）</label>
            <input v-model="adjustModal.overrideTotal" type="text" inputmode="decimal" placeholder="留空则自动计算" class="ui-input w-full px-3 py-2.5 tap-target" />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">备注</label>
            <input v-model.trim="adjustModal.notes" class="ui-input w-full px-3 py-2.5" />
          </div>
          <div class="flex justify-end gap-2.5 pt-2">
            <button type="button" class="ui-btn-secondary px-4 py-2" :disabled="adjustModal.submitting" @click="adjustModal.open = false">取消</button>
            <button type="submit" class="ui-btn-primary px-5 py-2" :disabled="adjustModal.submitting">
              {{ adjustModal.submitting ? '保存中...' : '保存修改' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- Single-Bill Image Fallback Preview & Download Modal -->
    <div
      v-if="billImageModal.open"
      class="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-[2px] flex items-center justify-center p-4"
      @click.self="billImageModal.open = false"
    >
      <div class="bg-white rounded-2xl max-w-4xl w-full p-5 space-y-4 shadow-2xl border border-slate-200/80 max-h-[90vh] flex flex-col">
        <div class="flex items-center justify-between gap-2 pb-2.5 border-b border-slate-200 shrink-0">
          <h3 class="text-lg font-bold text-ink">
            {{ billImageModal.title }}
          </h3>
          <button
            type="button"
            class="ui-btn-secondary px-3 py-1 text-sm"
            @click="billImageModal.open = false"
          >
            关闭
          </button>
        </div>
        <p class="text-sm text-slate-700 font-medium shrink-0">
          当前浏览器不支持直接写入图片剪贴板，请长按下方图片保存或转发给租户，也可点击下方按钮下载图片：
        </p>
        <div class="overflow-auto rounded-xl border border-slate-200 bg-slate-50 p-3 ledger-scroll">
          <img
            :src="billImageModal.dataUrl"
            :alt="billImageModal.title"
            class="max-w-none h-auto block mx-auto shadow-sm bg-white"
            style="max-height: 220px;"
          />
        </div>
        <div class="flex justify-end gap-2.5 pt-1 shrink-0">
          <button
            type="button"
            class="ui-btn-secondary px-4 py-2 text-sm"
            @click="billImageModal.open = false"
          >
            关闭
          </button>
          <a
            :href="billImageModal.dataUrl"
            :download="billImageModal.filename"
            class="ui-btn-primary px-5 py-2 text-sm inline-flex items-center"
          >
            下载图片
          </a>
        </div>
      </div>
    </div>

    <WeChatNoticeModal
      :visible="wechatModalVisible"
      :action-text="wechatActionText"
      @close="wechatModalVisible = false"
    />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiDownload, apiRequest, authState } from '@/api/client'
import WeChatNoticeModal from '@/components/WeChatNoticeModal.vue'
import { useAdaptiveTableZoom } from '@/utils/adaptiveTableZoom'
import { buildSingleBillTableSpec, copyOrPreviewBillImage } from '@/utils/billSlipImage'
import { useDeviceLayout } from '@/utils/device'
import { pickInitialBuilding, saveSelectedBuildingId } from '@/utils/userPrefs'
import {
  formatMoneyCents,
  formatReadingX10,
  isNegativeMoney,
  isValidNumberInput,
  isWeChatBrowser,
  parseReadingToX10,
  parseYuanToCents,
} from '@/utils/format'

const router = useRouter()
const now = new Date()
const { isMobile } = useDeviceLayout()

const tableScrollEl = ref(null)
const ledgerTableEl = ref(null)

// Inline Excel-like direct cell editing state (referenced by adaptive zoom pause guard)
const inlineEdit = reactive({
  roomId: null,
  field: null,
  value: '',
  initialValue: '',
  saving: false,
})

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
  storageKey: 'rent_dashboard_table_zoom_v3',
  scrollContainerRef: tableScrollEl,
  tableRef: ledgerTableEl,
  shouldPause: () => inlineEdit.roomId !== null,
})

const buildings = ref([])
const selectedBuildingId = ref(null)
const year = ref(now.getFullYear())
const month = ref(now.getMonth() + 1)
const occupancyFilter = ref('occupied') // 'occupied' | 'all' | 'vacant'
const includeVacant = computed(() => occupancyFilter.value !== 'occupied')
const payFilter = ref('all')
const selectedFloor = ref('')
const searchText = ref('')
const roundDisplay = ref(true)

const yearOptions = computed(() => {
  const minY = Math.min(2020, year.value)
  const maxY = Math.max(now.getFullYear() + 2, year.value)
  const arr = []
  for (let y = maxY; y >= minY; y--) arr.push(y)
  return arr
})

const loading = ref(false)
const sheet = ref(null)
const summary = ref({
  total_receivable_cents: 0,
  total_paid_cents: 0,
  total_unpaid_cents: 0,
  paid_count: 0,
  unpaid_count: 0,
  total_rooms: 0,
  occupied_rooms: 0,
  vacant_rooms: 0,
  occupancy_rate: 0,
})
const selectedRoomIds = ref(new Set())
const mobileFiltersOpen = ref(false)
const payingRoomIds = ref(new Set())
const batchPaying = ref(false)

const notice = ref('')
const noticeType = ref('ok')
const wechatModalVisible = ref(false)
const wechatActionText = ref('打印或导出文件')

function showMsg(msg, type = 'ok') {
  notice.value = msg
  noticeType.value = type
}

const floors = computed(() => {
  const rows = sheet.value?.rows || []
  return Array.from(new Set(rows.map((r) => r.floor))).sort((a, b) => a - b)
})

const displayRows = computed(() => {
  const rows = sheet.value?.rows || []
  const q = searchText.value.toLowerCase()
  return rows.filter((r) => {
    if (occupancyFilter.value === 'vacant' && r.bill_type !== 'vacant_record') return false
    if (occupancyFilter.value === 'occupied' && r.bill_type === 'vacant_record') return false
    if (selectedFloor.value !== '' && r.floor !== selectedFloor.value) return false
    if (payFilter.value === 'unpaid' && (r.bill_type !== 'monthly' || r.is_paid)) return false
    if (payFilter.value === 'paid' && (r.bill_type !== 'monthly' || !r.is_paid)) return false
    if (q) {
      const rn = r.room_number.toLowerCase().includes(q)
      const tn = (r.tenant_name || '').toLowerCase().includes(q)
      if (!rn && !tn) return false
    }
    return true
  })
})

const filteredCheckoutRows = computed(() => {
  if (occupancyFilter.value === 'vacant') return []
  const rows = sheet.value?.checkout_rows || []
  const q = searchText.value.toLowerCase()
  return rows.filter((r) => {
    if (selectedFloor.value !== '' && r.floor !== selectedFloor.value) return false
    if (payFilter.value === 'unpaid' && r.is_paid) return false
    if (payFilter.value === 'paid' && !r.is_paid) return false
    if (q) {
      const rn = r.room_number.toLowerCase().includes(q)
      const tn = (r.tenant_name || '').toLowerCase().includes(q)
      if (!rn && !tn) return false
    }
    return true
  })
})

const filteredExactTotalCents = computed(() => {
  const monthlySum = displayRows.value
    .filter((r) => r.bill_type === 'monthly')
    .reduce((acc, r) => acc + r.total_cents, 0)
  const coSum = filteredCheckoutRows.value.reduce((acc, r) => acc + r.total_cents, 0)
  return monthlySum + coSum
})

const selectableRoomIds = computed(() =>
  displayRows.value
    .filter((r) => r.bill_type === 'monthly')
    .map((r) => r.room_id)
)

const allSelectableChecked = computed(
  () =>
    selectableRoomIds.value.length > 0 &&
    selectableRoomIds.value.every((id) => selectedRoomIds.value.has(id))
)

function toggleSelectAll(ev) {
  if (ev.target.checked) {
    selectedRoomIds.value = new Set(selectableRoomIds.value)
  } else {
    selectedRoomIds.value = new Set()
  }
}

function toggleRoomSelect(roomId) {
  const next = new Set(selectedRoomIds.value)
  if (next.has(roomId)) next.delete(roomId)
  else next.add(roomId)
  selectedRoomIds.value = next
}

function toggleUnpaidQuickFilter() {
  if (payFilter.value === 'unpaid') {
    payFilter.value = 'all'
  } else {
    payFilter.value = 'unpaid'
    if (occupancyFilter.value === 'vacant') {
      occupancyFilter.value = 'occupied'
      loadSheet()
    }
  }
}

async function handleOccupancyFilterChange() {
  if (occupancyFilter.value === 'vacant') {
    payFilter.value = 'all'
  }
  await loadSheet()
}

async function toggleVacantQuickFilter() {
  if (occupancyFilter.value === 'vacant') {
    occupancyFilter.value = 'occupied'
  } else {
    occupancyFilter.value = 'vacant'
    payFilter.value = 'all'
  }
  await loadSheet()
}

async function handleToggleRoundDisplay() {
  if (!selectedBuildingId.value) return
  const nextVal = Boolean(roundDisplay.value)
  try {
    await apiRequest(`/api/v1/buildings/${selectedBuildingId.value}`, {
      method: 'PUT',
      body: {
        display_round_to_yuan: nextVal,
        sync_current_month_unpaid: false,
      },
    })
    if (sheet.value) sheet.value.display_round_to_yuan = nextVal
    const b = buildings.value.find((x) => x.id === selectedBuildingId.value)
    if (b) b.display_round_to_yuan = nextVal
  } catch (err) {
    roundDisplay.value = !nextVal
    showMsg(err.detail || '保存小数四舍五入设置失败', 'error')
  }
}

// Inline Excel-like direct cell editing + In-app unlock confirmation modal
const inlineInputEl = ref(null)

const unlockModal = reactive({
  open: false,
  message: '',
  row: null,
  field: null,
})

function isEditingCell(roomId, field) {
  return inlineEdit.roomId === roomId && inlineEdit.field === field
}

function cellEditableClass(r) {
  if (sheet.value?.month_mode === 'future_readonly') return 'cursor-not-allowed'
  if (r.is_paid) return 'cursor-not-allowed'
  return 'cursor-text hover:bg-brand-soft/60 transition-colors'
}

function protectedCellClass(r) {
  if (sheet.value?.month_mode === 'future_readonly') return 'cursor-not-allowed'
  if (r.is_paid) return 'cursor-not-allowed'
  return 'cursor-pointer bg-gray-50/70 hover:bg-amber-50 transition-colors'
}

function openCellEditor(r, field) {
  let initStr = ''
  if (field === 'rent') {
    initStr = r.rent_cents ? String(r.rent_cents / 100) : ''
  } else if (field.startsWith('fee:')) {
    const fn = field.slice(4)
    const c = r.fee_items?.[fn] || 0
    initStr = c ? String(c / 100) : ''
  } else if (field === 'water_end') {
    initStr = r.water_end_x10 !== null ? formatReadingX10(r.water_end_x10) : ''
  } else if (field === 'water_start') {
    initStr = r.water_start_x10 !== null ? formatReadingX10(r.water_start_x10) : ''
  } else if (field === 'elec_end') {
    initStr = r.elec_end_x10 !== null ? formatReadingX10(r.elec_end_x10) : ''
  } else if (field === 'elec_start') {
    initStr = r.elec_start_x10 !== null ? formatReadingX10(r.elec_start_x10) : ''
  } else if (field === 'total') {
    initStr = formatMoneyCents(r.total_cents, roundDisplay.value)
  }

  inlineEdit.roomId = r.room_id
  inlineEdit.field = field
  inlineEdit.value = initStr
  inlineEdit.initialValue = initStr

  nextTick(() => {
    const el = Array.isArray(inlineInputEl.value) ? inlineInputEl.value[0] : inlineInputEl.value
    if (el && typeof el.focus === 'function') {
      el.focus()
      el.select()
    }
  })
}

function startCellEdit(r, field) {
  if (sheet.value?.month_mode === 'future_readonly') {
    showMsg('远期未来月份仅支持只读预览，无法修改', 'error')
    return
  }
  if (r.is_paid) {
    showMsg(`${r.room_number} 房已收款锁定，请先点击「🔒 已收」取消收款后再修改`, 'error')
    return
  }
  if (isEditingCell(r.room_id, field)) return

  if (field === 'water_start' || field === 'elec_start' || field === 'total') {
    const labelMap = {
      water_start: '上月水表数',
      elec_start: '上月电表数',
      total: '房租总计',
    }
    unlockModal.open = true
    unlockModal.message = `确定要解锁修改 ${r.room_number} 房的${labelMap[field]}吗？`
    unlockModal.row = r
    unlockModal.field = field
    return
  }

  openCellEditor(r, field)
}

function cancelUnlockModal() {
  unlockModal.open = false
  unlockModal.row = null
  unlockModal.field = null
}

function confirmUnlockModal() {
  const r = unlockModal.row
  const field = unlockModal.field
  cancelUnlockModal()
  if (r && field) {
    // Open editor cleanly after modal unmounts so focus never gets stolen
    nextTick(() => openCellEditor(r, field))
  }
}

function cancelCellEdit() {
  inlineEdit.roomId = null
  inlineEdit.field = null
  inlineEdit.value = ''
}

async function commitCellEdit(r) {
  if (!isEditingCell(r.room_id, inlineEdit.field) || inlineEdit.saving) return
  const field = inlineEdit.field
  const raw = String(inlineEdit.value ?? '').trim()
  const changed = raw !== String(inlineEdit.initialValue ?? '').trim()
  cancelCellEdit()
  if (!changed) return

  // Strictly validate numeric input so non-numeric typos NEVER clear or zero out existing values
  const allowNegative = field === 'total'
  const allowEmpty = field !== 'water_start' && field !== 'elec_start'
  if (!isValidNumberInput(raw, { allowNegative, allowEmpty })) {
    showMsg(`输入「${raw || '空'}」不是有效数字，已自动恢复原值`, 'error')
    return
  }

  inlineEdit.saving = true
  try {
    if (field === 'rent' || field === 'total' || field.startsWith('fee:')) {
      const body = {
        room_id: r.room_id,
        year: year.value,
        month: month.value,
        bill_id: r.bill_id,
        version: r.version,
      }
      if (field === 'rent') {
        body.rent_cents = parseYuanToCents(raw)
      } else if (field === 'total') {
        if (!raw) {
          body.adjustment_cents = 0
        } else {
          const desiredTotal = parseYuanToCents(raw)
          const baseTotal =
            (r.rent_cents || 0) +
            (r.other_fees_total_cents || 0) +
            (r.water_fee_cents || 0) +
            (r.elec_fee_cents || 0)
          body.adjustment_cents = desiredTotal - baseTotal
        }
      } else {
        const fn = field.slice(4)
        const nextFees = { ...(r.fee_items || {}) }
        const valCents = parseYuanToCents(raw)
        if (valCents !== 0) nextFees[fn] = valCents
        else delete nextFees[fn]
        body.fee_items = nextFees
      }
      await apiRequest('/api/v1/bills/adjust', { method: 'POST', body })
      showMsg(`已保存 ${r.room_number} 房修改`)
      await loadAll()
    } else {
      const item = { room_id: r.room_id, version: r.version }
      if (field === 'water_end') {
        item.water_end_x10 = parseReadingToX10(raw)
      } else if (field === 'elec_end') {
        item.elec_end_x10 = parseReadingToX10(raw)
      } else if (field === 'water_start') {
        const v = parseReadingToX10(raw)
        if (v === null) return
        item.override_water_start_x10 = v
        item.water_meter_reset = true
      } else if (field === 'elec_start') {
        const v = parseReadingToX10(raw)
        if (v === null) return
        item.override_elec_start_x10 = v
        item.elec_meter_reset = true
      }
      const res = await apiRequest('/api/v1/bills/batch-readings', {
        method: 'POST',
        body: {
          building_id: selectedBuildingId.value,
          year: year.value,
          month: month.value,
          items: [item],
        },
      })
      if (res.cascade_notices?.length) {
        showMsg(
          res.cascade_notices.map((n) => n.message).join('；'),
          res.cascade_notices.some((n) => n.type === 'next_month_paid_locked') ? 'error' : 'ok'
        )
      } else {
        showMsg(`已保存 ${r.room_number} 房读数`)
      }
      await loadAll()
    }
  } catch (err) {
    showMsg(err.detail || '保存失败', 'error')
    if (err.status === 409) await loadAll()
  } finally {
    inlineEdit.saving = false
  }
}

async function loadBuildings() {
  buildings.value = await apiRequest('/api/v1/buildings')
  if (buildings.value.length > 0 && !selectedBuildingId.value) {
    const initial = pickInitialBuilding(authState.user, buildings.value)
    if (initial) {
      selectedBuildingId.value = initial.id
      roundDisplay.value = initial.display_round_to_yuan
    }
  }
}

function onBuildingChange() {
  saveSelectedBuildingId(authState.user, selectedBuildingId.value)
  selectedFloor.value = ''
  loadAll()
}

let summarySeq = 0
let summaryAbort = null
let sheetSeq = 0
let sheetAbort = null

async function loadSummary() {
  const seq = ++summarySeq
  if (summaryAbort) summaryAbort.abort()
  summaryAbort = new AbortController()
  const params = new URLSearchParams({ year: String(year.value), month: String(month.value) })
  if (selectedBuildingId.value) params.set('building_id', String(selectedBuildingId.value))
  try {
    const data = await apiRequest(`/api/v1/dashboard/summary?${params.toString()}`, {
      signal: summaryAbort.signal,
    })
    if (seq === summarySeq) {
      summary.value = data
    }
  } catch (err) {
    if (err?.name === 'AbortError') return
    if (seq === summarySeq) {
      showMsg(err.detail || '加载汇总指标失败', 'error')
    }
  }
}

async function loadSheet() {
  if (!selectedBuildingId.value) return
  const seq = ++sheetSeq
  if (sheetAbort) sheetAbort.abort()
  sheetAbort = new AbortController()
  loading.value = true
  selectedRoomIds.value = new Set()
  cancelCellEdit()
  try {
    const data = await apiRequest(
      `/api/v1/bills?building_id=${selectedBuildingId.value}&year=${year.value}&month=${month.value}&include_vacant=${includeVacant.value}`,
      { signal: sheetAbort.signal }
    )
    if (seq === sheetSeq) {
      sheet.value = data
      roundDisplay.value = data.display_round_to_yuan
    }
  } catch (err) {
    if (err?.name === 'AbortError') return
    if (seq === sheetSeq) {
      showMsg(err.detail || '加载账单失败', 'error')
    }
  } finally {
    if (seq === sheetSeq) {
      loading.value = false
    }
  }
}

async function loadAll() {
  await Promise.all([loadSummary(), loadSheet()])
}

function shiftMonth(delta) {
  const total = year.value * 12 + (month.value - 1) + delta
  year.value = Math.floor(total / 12)
  month.value = (total % 12) + 1
  loadAll()
}

async function toggleSinglePaid(row) {
  const lockKey = row.bill_type === 'checkout' ? (row.bill_id || row.room_id) : row.room_id
  if (payingRoomIds.value.has(lockKey)) return
  const next = new Set(payingRoomIds.value)
  next.add(lockKey)
  payingRoomIds.value = next
  try {
    await apiRequest('/api/v1/bills/pay-status', {
      method: 'POST',
      body: {
        room_id: row.room_id,
        year: year.value,
        month: month.value,
        bill_id: row.bill_id,
        is_paid: !row.is_paid,
        version: row.version,
      },
    })
    await loadAll()
  } catch (err) {
    showMsg(err.detail || '切换收款状态失败', 'error')
    if (err.status === 409) await loadAll()
  } finally {
    const done = new Set(payingRoomIds.value)
    done.delete(lockKey)
    payingRoomIds.value = done
  }
}

async function batchMarkPaid(isPaid) {
  if (batchPaying.value) return
  const items = displayRows.value
    .filter((r) => selectedRoomIds.value.has(r.room_id))
    .map((r) => ({ room_id: r.room_id, bill_id: r.bill_id, version: r.version }))
  if (items.length === 0) return
  batchPaying.value = true
  try {
    await apiRequest('/api/v1/bills/batch-pay-status', {
      method: 'POST',
      body: { year: year.value, month: month.value, items, is_paid: isPaid },
    })
    showMsg(`已批量标记 ${items.length} 户为「${isPaid ? '已收' : '未收'}」`)
    await loadAll()
  } catch (err) {
    showMsg(err.detail || '批量操作失败', 'error')
    await loadAll()
  } finally {
    batchPaying.value = false
  }
}

// Edit Bill Modal
const adjustModal = reactive({
  open: false,
  submitting: false,
  row: null,
  rent: '',
  fees: {},
  overrideTotal: '',
  notes: '',
})

function openAdjustModal(r) {
  if (r.is_paid) {
    showMsg(`${r.room_number} 房已标记收款锁定，请先点击「🔒 已收」切回未收后再修改`, 'error')
    return
  }
  adjustModal.open = true
  adjustModal.submitting = false
  adjustModal.row = r
  adjustModal.rent = r.rent_cents ? String(r.rent_cents / 100) : ''
  adjustModal.fees = {}
  for (const fn of sheet.value?.enabled_fee_names || []) {
    const val = r.fee_items?.[fn] || 0
    adjustModal.fees[fn] = val ? String(val / 100) : ''
  }
  adjustModal.overrideTotal = r.adjustment_cents ? String(r.total_cents / 100) : ''
  adjustModal.notes = r.notes || ''
}

async function submitAdjust() {
  const r = adjustModal.row
  if (!r || adjustModal.submitting) return
  if (!isValidNumberInput(adjustModal.rent, { allowNegative: false, allowEmpty: true })) {
    showMsg('本期房租必须是有效非负数字', 'error')
    return
  }
  const rentCents = parseYuanToCents(adjustModal.rent)
  const feeItems = {}
  let otherTotal = 0
  for (const [k, v] of Object.entries(adjustModal.fees)) {
    if (!isValidNumberInput(v, { allowNegative: false, allowEmpty: true })) {
      showMsg(`${k} 必须是有效非负数字`, 'error')
      return
    }
    const c = parseYuanToCents(v)
    if (c !== 0) {
      feeItems[k] = c
      otherTotal += c
    }
  }
  let adjustmentCents = 0
  if (String(adjustModal.overrideTotal || '').trim() !== '') {
    if (!isValidNumberInput(adjustModal.overrideTotal, { allowNegative: true, allowEmpty: false })) {
      showMsg('总房租必须是有效数字', 'error')
      return
    }
    const desiredTotal = parseYuanToCents(adjustModal.overrideTotal)
    const baseTotal = rentCents + otherTotal + (r.water_fee_cents || 0) + (r.elec_fee_cents || 0)
    adjustmentCents = desiredTotal - baseTotal
  }
  adjustModal.submitting = true
  try {
    await apiRequest('/api/v1/bills/adjust', {
      method: 'POST',
      body: {
        room_id: r.room_id,
        year: year.value,
        month: month.value,
        bill_id: r.bill_id,
        rent_cents: rentCents,
        fee_items: feeItems,
        adjustment_cents: adjustmentCents,
        notes: adjustModal.notes,
        version: r.version,
      },
    })
    adjustModal.open = false
    showMsg(`已保存 ${r.room_number} 房账单修改`)
    await loadAll()
  } catch (err) {
    showMsg(err.detail || '保存修改失败', 'error')
  } finally {
    adjustModal.submitting = false
  }
}

function openPrintSlips() {
  if (isWeChatBrowser()) {
    wechatActionText.value = '打印收费条'
    wechatModalVisible.value = true
    return
  }
  router.push({
    path: '/print',
    query: {
      building_id: String(selectedBuildingId.value),
      year: String(year.value),
      month: String(month.value),
    },
  })
}

async function exportExcel(mode) {
  if (isWeChatBrowser()) {
    wechatActionText.value = '下载 Excel 文件'
    wechatModalVisible.value = true
    return
  }
  try {
    const bName = sheet.value?.building_name || 'rent'
    await apiDownload(
      `/api/v1/excel/export?mode=${mode}&building_id=${selectedBuildingId.value}&year=${year.value}&month=${month.value}&include_vacant=false`,
      `${bName}-${year.value}.${month.value}-${mode}.xlsx`
    )
  } catch (err) {
    showMsg(err.detail || '导出 Excel 失败', 'error')
  }
}

async function copyWeChatBill(r) {
  const rd = roundDisplay.value
  const lines = [
    `【${r.building_name} ${r.room_number}房 ${year.value}.${month.value} 房租水电单】`,
    `房租：${formatMoneyCents(r.rent_cents, rd)} 元`,
  ]
  for (const fn of sheet.value?.enabled_fee_names || []) {
    if (r.fee_items?.[fn]) {
      lines.push(`${fn}：${formatMoneyCents(r.fee_items[fn], rd)} 元`)
    }
  }
  if (r.water_end_x10 !== null && r.water_start_x10 !== null) {
    lines.push(
      `水费：(${formatReadingX10(r.water_end_x10)} - ${formatReadingX10(r.water_start_x10)}) = ${formatReadingX10(r.water_usage_x10)}吨 × ${(r.water_rate_cents / 100).toFixed(2)} = ${formatMoneyCents(r.water_fee_cents, rd)} 元`
    )
  }
  if (r.elec_end_x10 !== null && r.elec_start_x10 !== null) {
    lines.push(
      `电费：(${formatReadingX10(r.elec_end_x10)} - ${formatReadingX10(r.elec_start_x10)}) = ${formatReadingX10(r.elec_usage_x10)}度 × ${(r.elec_rate_cents / 100).toFixed(2)} = ${formatMoneyCents(r.elec_fee_cents, rd)} 元`
    )
  }
  lines.push(`合计应付：${formatMoneyCents(r.total_cents, rd)} 元`)

  const text = lines.join('\n')
  try {
    await navigator.clipboard.writeText(text)
    showMsg(`已复制 ${r.room_number} 房微信账单文字，可直接粘贴发给租户`)
  } catch {
    window.prompt('请长按复制以下微信账单：', text)
  }
}

const billImageModal = reactive({
  open: false,
  title: '',
  dataUrl: '',
  filename: '',
})

async function copyBillImage(r) {
  try {
    const spec = buildSingleBillTableSpec({
      row: r,
      year: year.value,
      month: month.value,
      enabledFeeNames: sheet.value?.enabled_fee_names || [],
      roundDisplay: roundDisplay.value,
    })
    const res = await copyOrPreviewBillImage(spec)
    if (res.copied) {
      showMsg(`已复制 ${r.room_number} 房账单表格图片，可直接粘贴发给租户`)
    } else {
      billImageModal.title = `${r.room_number} 房 ${year.value}.${month.value} 账单表格图片`
      billImageModal.dataUrl = res.dataUrl
      billImageModal.filename = res.filename
      billImageModal.open = true
    }
  } catch (err) {
    showMsg(err?.message || '生成账单图片失败', 'error')
  }
}

watch(
  [sheet, selectedFloor, occupancyFilter, payFilter, searchText, roundDisplay],
  () => {
    scheduleMeasure()
  },
  { flush: 'post' }
)

onMounted(async () => {
  window.addEventListener('click', closeZoomMenu)
  await loadBuildings()
  await loadAll()
})

onUnmounted(() => {
  window.removeEventListener('click', closeZoomMenu)
})
</script>
