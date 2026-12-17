<template>
  <div class="min-h-screen print:min-h-0 print:block bg-slate-200/85 print:bg-white flex flex-col">
    <!-- Non-printable Top Control Bar -->
    <div class="no-print sticky top-0 z-30 bg-white/95 backdrop-blur-sm border-b border-slate-200 px-4 py-3 shadow-sm shrink-0">
      <div class="w-full flex flex-wrap items-center gap-2.5">
        <button
          type="button"
          class="ui-btn-secondary px-3 py-1.5 text-sm inline-flex items-center gap-1.5"
          @click="$router.push('/')"
        >
          <span>←</span>
          <span>返回看板</span>
        </button>

        <div class="font-bold text-base text-ink whitespace-nowrap">
          {{ printHeaderTitle }}
        </div>

        <!-- Print Mode Switch: Detailed Slips vs Summary Check-off Table -->
        <div class="flex rounded-xl border border-slate-300 overflow-hidden text-sm bg-white">
          <button
            type="button"
            class="px-3 py-1.5 font-semibold transition-colors whitespace-nowrap"
            :class="printMode === 'detailed' ? 'bg-brand text-white' : 'bg-white text-slate-700 hover:bg-slate-50'"
            @click="switchPrintMode('detailed')"
          >
            分户明细条
          </button>
          <button
            type="button"
            class="px-3 py-1.5 font-semibold border-l border-slate-300 transition-colors whitespace-nowrap"
            :class="printMode === 'summary' ? 'bg-brand text-white' : 'bg-white text-slate-700 hover:bg-slate-50'"
            @click="switchPrintMode('summary')"
          >
            简版核对表（仅房号+总计）
          </button>
        </div>

        <!-- Portrait / Landscape Switch -->
        <div class="flex rounded-xl border border-slate-300 overflow-hidden text-sm bg-white">
          <button
            type="button"
            class="px-3 py-1.5 font-medium transition-colors whitespace-nowrap"
            :class="orientation === 'portrait' ? 'bg-brand text-white' : 'bg-white text-slate-700 hover:bg-slate-50'"
            @click="orientation = 'portrait'"
          >
            {{ printMode === 'summary' ? 'A4纵向打印（4列/页）' : `A4纵向打印（${portraitCapacity}户/页）` }}
          </button>
          <button
            type="button"
            class="px-3 py-1.5 font-medium border-l border-slate-300 transition-colors whitespace-nowrap"
            :class="orientation === 'landscape' ? 'bg-brand text-white' : 'bg-white text-slate-700 hover:bg-slate-50'"
            @click="orientation = 'landscape'"
          >
            {{ printMode === 'summary' ? 'A4横向打印（5列/页）' : `A4横向打印（${landscapeCapacity}户/页）` }}
          </button>
        </div>

        <!-- Numeric Font Size Stepper + Presets (headers stay fixed) -->
        <div class="relative inline-flex items-center gap-1 select-none" title="仅调节表格内数字大小，表头字号保持不变">
          <span class="text-sm font-semibold text-slate-700 mr-0.5 whitespace-nowrap">数字字号</span>
          <button
            type="button"
            class="w-7 h-8 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-base font-bold leading-none text-slate-700 transition-colors"
            title="缩小打印数字字号（表头不变）"
            @click="adjustFontScale(-0.1)"
          >
            −
          </button>
          <button
            type="button"
            class="min-w-[70px] px-2 h-8 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-xs font-mono font-semibold text-ink inline-flex items-center justify-between gap-1 transition-colors"
            title="点击选择打印数字字号比例（表头字号保持不变）"
            @click.stop="fontMenuOpen = !fontMenuOpen"
          >
            <span>{{ Math.round(fontScale * 100) }}%</span>
            <span class="text-[9px] text-slate-600">▼</span>
          </button>
          <button
            type="button"
            class="w-7 h-8 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-base font-bold leading-none text-slate-700 transition-colors"
            title="放大打印数字字号（表头不变）"
            @click="adjustFontScale(0.1)"
          >
            +
          </button>

          <div
            v-if="fontMenuOpen"
            class="absolute top-9 left-8 z-40 w-44 bg-white border border-slate-200 rounded-xl shadow-lg py-1"
            @click.stop
          >
            <button
              v-if="printMode === 'summary'"
              type="button"
              class="w-full px-3 py-1.5 text-left text-xs font-semibold flex items-center justify-between border-b border-slate-100 hover:bg-emerald-50 text-ok"
              @click="applyAutoCompactScale"
            >
              <span>✨ 自动省纸拼页</span>
              <span class="font-mono tabular-nums">{{ Math.round(autoCompactPreview.scale * 100) }}%</span>
            </button>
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

        <!-- 1-Click Page-Fit Compact Button when Summary Mode can fit into fewer A4 pages -->
        <button
          v-if="printMode === 'summary' && autoCompactPreview.savesPages && summaryLayout.pages.length > autoCompactPreview.pages"
          type="button"
          class="px-3 py-1.5 rounded-xl border border-emerald-400 bg-emerald-50 hover:bg-emerald-100 text-ok text-sm font-bold transition-colors whitespace-nowrap"
          :title="`自动将数字字号调整为 ${Math.round(autoCompactPreview.scale * 100)}%，把当前合打紧凑排入 ${autoCompactPreview.pages} 页 A4（表头字号不变）`"
          @click="applyAutoCompactScale"
        >
          ✨ 省纸拼至 {{ autoCompactPreview.pages }} 页
        </button>

        <label class="flex items-center gap-1.5 text-sm text-slate-700 cursor-pointer select-none whitespace-nowrap">
          <input v-model="ignoreVacant" type="checkbox" class="w-4 h-4 accent-brand" @change="applyIgnoreVacantToggle" />
          <span>忽略空置房</span>
        </label>

        <label
          v-if="printMode === 'detailed'"
          class="flex items-center gap-1.5 text-sm text-slate-700 cursor-pointer select-none whitespace-nowrap"
        >
          <input v-model="showCutSpacing" type="checkbox" class="w-4 h-4 accent-brand" />
          <span>户间加裁剪空隙</span>
        </label>

        <label class="flex items-center gap-1.5 text-sm text-slate-700 cursor-pointer select-none whitespace-nowrap">
          <input v-model="roundDisplay" type="checkbox" class="w-4 h-4 accent-brand" />
          <span>小数四舍五入</span>
        </label>

        <button
          type="button"
          class="ml-auto ui-btn-primary px-5 py-2 shadow-sm shadow-brand/20 whitespace-nowrap"
          :disabled="totalPrintRoomsCount === 0"
          @click="triggerPrint"
        >
          立即打印 ({{ totalPrintRoomsCount }} 户 · 共 {{ activePageCount }} 页)
        </button>
      </div>
    </div>

    <!-- Workspace: Left Building & Floor-Grouped Room Picker + Right True A4 Paginated Preview -->
    <div
      class="flex-1 flex min-h-0 print:block"
      :class="isMobile ? 'flex-col' : 'flex-row'"
    >
      <!-- Left Sidebar (hidden when printing) -->
      <aside
        class="no-print shrink-0 bg-white border-slate-200 flex flex-col"
        :class="isMobile ? 'w-full border-b' : 'w-72 lg:w-80 border-r sticky top-[61px] h-[calc(100vh-61px)]'"
      >
        <!-- Multi-Building Selector in Summary Mode -->
        <div v-if="printMode === 'summary'" class="p-3 border-b border-slate-200 bg-brand-soft/30 space-y-2 shrink-0">
          <div class="flex items-center justify-between gap-2">
            <span class="font-bold text-sm text-ink">
              选择合打楼栋
              <span class="text-xs font-semibold text-brand tabular-nums">({{ checkedBuildingIds.size }}/{{ buildings.length }})</span>
            </span>
            <div class="flex items-center gap-1 text-xs">
              <button
                type="button"
                class="px-2 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-medium text-ink transition-colors"
                @click="selectAllSummaryBuildings"
              >
                全选楼栋
              </button>
              <button
                type="button"
                class="px-2 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-medium text-ink transition-colors"
                @click="selectOnlyCurrentBuilding"
              >
                仅当前栋
              </button>
            </div>
          </div>

          <div class="space-y-1.5 max-h-44 overflow-y-auto ledger-scroll pr-0.5">
            <div
              v-for="b in buildings"
              :key="b.id"
              class="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-xl border transition-all cursor-pointer"
              :class="
                activeSidebarBuildingId === b.id
                  ? 'border-brand bg-white ring-1 ring-brand/25'
                  : checkedBuildingIds.has(b.id)
                    ? 'border-brand/40 bg-white/90 hover:border-brand/70'
                    : 'border-slate-200 bg-slate-50/70 hover:bg-white'
              "
              @click="focusSidebarBuilding(b.id)"
            >
              <label class="flex items-center gap-2 min-w-0 flex-1 cursor-pointer select-none" @click.stop>
                <input
                  type="checkbox"
                  class="w-4 h-4 accent-brand shrink-0"
                  :checked="checkedBuildingIds.has(b.id)"
                  @change="toggleSummaryBuilding(b.id)"
                />
                <span class="font-semibold text-sm text-ink truncate">{{ b.name }}</span>
              </label>
              <span
                v-if="loadingBuildingIds[b.id]"
                class="text-xs text-brand font-medium shrink-0"
              >
                加载中...
              </span>
              <span
                v-else-if="checkedBuildingIds.has(b.id) && sheetsMap[b.id]"
                class="text-xs font-semibold text-brand tabular-nums shrink-0"
              >
                {{ getSelectedCountForBuilding(b.id) }} 户
              </span>
              <span v-else class="text-xs text-slate-600 shrink-0">未合打</span>
            </div>
          </div>
        </div>

        <!-- Single Building Switcher in Detailed Mode -->
        <div
          v-else-if="buildings.length > 1"
          class="px-3.5 py-2.5 border-b border-slate-200 bg-slate-50/60 flex items-center gap-2 shrink-0"
        >
          <span class="text-xs font-bold text-slate-700 shrink-0">当前楼栋</span>
          <select
            v-model.number="activeSidebarBuildingId"
            class="ui-input flex-1 px-2.5 py-1 text-sm font-semibold text-ink"
            @change="onDetailedBuildingChange"
          >
            <option v-for="b in buildings" :key="b.id" :value="b.id">{{ b.name }}</option>
          </select>
        </div>

        <!-- Active Building Room Picker Header -->
        <div class="px-3.5 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 shrink-0 bg-slate-50/60">
          <div class="min-w-0">
            <div class="font-bold text-sm text-ink whitespace-nowrap">
              {{ printMode === 'summary' ? `微调房间 · ${activeBuildingName}` : '选择打印房间' }}
              <span class="ml-1 text-xs font-semibold text-brand tabular-nums">({{ activeSelectedSlips.length }}/{{ activeCandidateRows.length }})</span>
            </div>
          </div>
          <div class="flex items-center gap-1.5 text-xs shrink-0">
            <button type="button" class="px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-medium whitespace-nowrap transition-colors" @click="selectAllSlipsForActive">全选</button>
            <button type="button" class="px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-medium whitespace-nowrap transition-colors" @click="clearAllSlipsForActive">全不选</button>
          </div>
        </div>

        <!-- Floor-Grouped Room Pills for Active Sidebar Building -->
        <div class="flex-1 overflow-y-auto p-3 space-y-3 ledger-scroll">
          <div v-if="loadingBuildingIds[activeSidebarBuildingId]" class="py-8 text-center text-sm text-slate-600">
            正在加载该楼栋房间...
          </div>
          <div
            v-for="group in activeRoomsByFloor"
            v-else
            :key="`${activeSidebarBuildingId}_${group.floor}`"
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
                  activeSelectedSet.has(r.room_id)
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
        <div v-if="isInitialLoading" class="py-12 text-center text-slate-700 font-medium">正在加载收费条...</div>

        <!-- MODE 1: Detailed Per-Household Slips -->
        <template v-else-if="printMode === 'detailed'">
          <div v-if="pagedDetailedSlips.length === 0" class="py-12 text-center text-slate-700 font-medium">
            请在左侧勾选至少一个房间进行打印
          </div>

          <div v-else class="w-fit min-w-full flex flex-col gap-6 print:block print:w-auto print:min-w-0 print:gap-0">
            <section
              v-for="(pageRows, pageIdx) in pagedDetailedSlips"
              :key="`det_${pageIdx}`"
              class="a4-sheet-wrapper mx-auto"
              :class="{ 'a4-page-break': pageIdx < pagedDetailedSlips.length - 1 }"
            >
              <div class="no-print flex items-center justify-between text-xs text-slate-700 mb-1.5 px-1">
                <span class="font-semibold">
                  第 {{ pageIdx + 1 }} 页 / 共 {{ pagedDetailedSlips.length }} 页（A4 {{ orientation === 'portrait' ? '纵向' : '横向' }} · 字号 {{ Math.round(fontScale * 100) }}%）
                </span>
                <span>
                  本页 {{ pageRows.length }} 户：{{ pageRows[0]?.room_number }} ~ {{ pageRows[pageRows.length - 1]?.room_number }}
                </span>
              </div>

              <div
                class="a4-paper bg-white border border-gray-300 shadow-lg print:border-0 print:shadow-none"
                :class="orientation === 'landscape' ? 'a4-paper-landscape' : 'a4-paper-portrait'"
                :style="detailedCssVars"
              >
                <div v-if="detailedPageHeaderText" class="detailed-page-header">
                  {{ detailedPageHeaderText }}
                </div>

                <!-- Continuous tight black-grid table -->
                <table
                  v-if="!showCutSpacing"
                  class="slip-sheet-table w-full border-collapse table-fixed"
                  :class="orientation === 'landscape' ? 'slip-landscape' : 'slip-portrait'"
                >
                  <colgroup>
                    <col style="width: 6.4%" />
                    <col style="width: 8.4%" />
                    <col v-for="fn in activeSheet.enabled_fee_names" :key="`col_${fn}`" style="width: 5.9%" />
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
                      <th v-for="fn in activeSheet.enabled_fee_names" :key="fn">{{ fn }}</th>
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
                      <td v-for="fn in activeSheet.enabled_fee_names" :key="fn">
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

                <!-- Optional spaced slips with dashed scissors cut line -->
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
                        <col v-for="fn in activeSheet.enabled_fee_names" :key="`col_b_${fn}`" style="width: 5.9%" />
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
                          <th v-for="fn in activeSheet.enabled_fee_names" :key="fn">{{ fn }}</th>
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
                          <td v-for="fn in activeSheet.enabled_fee_names" :key="fn">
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
        </template>

        <!-- MODE 2: Summary Check-off Table (Room Number + Total Only, Multi-Building, Per-Floor Shared Header) -->
        <template v-else>
          <div v-if="summaryLayout.pages.length === 0" class="py-12 text-center text-slate-700 font-medium">
            请在左侧勾选至少一栋楼及需要打印的房间
          </div>

          <div v-else class="w-fit min-w-full flex flex-col gap-6 print:block print:w-auto print:min-w-0 print:gap-0">
            <section
              v-for="(pageCols, pageIdx) in summaryLayout.pages"
              :key="`sum_${pageIdx}`"
              class="a4-sheet-wrapper mx-auto"
              :class="{ 'a4-page-break': pageIdx < summaryLayout.pages.length - 1 }"
            >
              <div class="no-print flex items-center justify-between text-xs text-slate-700 mb-1.5 px-1">
                <span class="font-semibold">
                  第 {{ pageIdx + 1 }} 页 / 共 {{ summaryLayout.pages.length }} 页（简版核对表 · A4 {{ orientation === 'portrait' ? '纵向 4 列' : '横向 5 列' }} · 数字字号 {{ Math.round(fontScale * 100) }}%）
                </span>
                <span>
                  多栋自动接排省纸 · 每层共用表头 · 右侧预留手写打勾留白
                </span>
              </div>

              <div
                class="a4-paper bg-white border border-gray-300 shadow-lg print:border-0 print:shadow-none"
                :class="orientation === 'landscape' ? 'a4-paper-landscape a4-paper-summary' : 'a4-paper-portrait a4-paper-summary'"
                :style="summaryCssVars"
              >
                <div
                  class="summary-grid"
                  :style="{ gridTemplateColumns: `repeat(${summaryLayout.colsPerPage}, minmax(0, 1fr))` }"
                >
                  <div
                    v-for="(col, colIdx) in pageCols"
                    :key="`p${pageIdx}_c${colIdx}`"
                    class="summary-col-slot"
                  >
                    <div class="summary-col-box">
                      <div
                        v-for="(seg, segIdx) in col.segments"
                        :key="`p${pageIdx}_c${colIdx}_s${segIdx}_${seg.buildingId}`"
                        class="summary-segment"
                        :class="{ 'summary-segment-gap': seg.hasTopGap }"
                      >
                        <div v-if="seg.titleText" class="summary-building-title">{{ seg.titleText }}</div>
                        <table class="summary-col-table">
                          <colgroup>
                            <col style="width: 44%" />
                            <col style="width: 56%" />
                          </colgroup>
                          <tbody>
                            <tr
                              v-for="(item, itemIdx) in seg.items"
                              :key="`p${pageIdx}_c${colIdx}_s${segIdx}_r${itemIdx}`"
                              :class="
                                item.type === 'header'
                                  ? 'summary-header-row'
                                  : item.type === 'total'
                                    ? 'summary-total-row'
                                    : 'summary-data-row'
                              "
                            >
                              <template v-if="item.type === 'header'">
                                <th>房间号</th>
                                <th>房租总计</th>
                              </template>
                              <template v-else-if="item.type === 'total'">
                                <td class="summary-total-label">总计</td>
                                <td class="summary-total-val" :class="isNegativeMoney(item.total_cents, roundDisplay) ? 'slip-neg' : ''">
                                  {{ formatMoneyCents(item.total_cents, roundDisplay) }}
                                </td>
                              </template>
                              <template v-else>
                                <td>{{ item.room_number }}</td>
                                <td :class="isNegativeMoney(item.total_cents, roundDisplay) ? 'slip-neg' : ''">
                                  {{ formatMoneyCents(item.total_cents, roundDisplay) }}
                                </td>
                              </template>
                            </tr>
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </section>
          </div>
        </template>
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
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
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
  buildSummaryPrintPages,
  clampPrintFontScale,
  computeAutoCompactSummaryScale,
  computeDetailedSlipMetrics,
  formatDetailedPageHeader,
  formatPrintDocumentTitle,
} from '@/utils/printLayout'

const FONT_SCALE_STORAGE_KEY = 'rent_print_font_scale_v1'

const route = useRoute()
const { isMobile } = useDeviceLayout()
const now = new Date()

const initialBuildingId = Number(route.query.building_id || 0)
const year = ref(Number(route.query.year || now.getFullYear()))
const month = ref(Number(route.query.month || now.getMonth() + 1))

const printMode = ref('detailed') // 'detailed' | 'summary'
const orientation = ref('portrait')
const ignoreVacant = ref(true)
const showCutSpacing = ref(false)
const roundDisplay = ref(true)

const fontPresets = PRINT_FONT_PRESETS
const fontScale = ref(loadSavedFontScale())
const fontMenuOpen = ref(false)

const buildings = ref([])
const activeSidebarBuildingId = ref(initialBuildingId)
const checkedBuildingIds = ref(new Set(initialBuildingId ? [initialBuildingId] : []))
const sheetsMap = reactive({})
const selectedMap = reactive({})
const loadingBuildingIds = reactive({})
const isInitialLoading = ref(false)
const wechatVisible = ref(false)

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

const monthCn = computed(() => String(month.value))
const prevMonthLabel = computed(() => {
  if (month.value === 1) return '12月初'
  return `${month.value - 1}月初`
})

const activeSheet = computed(() => sheetsMap[activeSidebarBuildingId.value] || null)
const activeBuildingName = computed(
  () =>
    activeSheet.value?.building_name ||
    buildings.value.find((b) => b.id === activeSidebarBuildingId.value)?.name ||
    ''
)

const printHeaderTitle = computed(() => {
  if (printMode.value === 'summary') {
    return `${year.value}.${month.value} 简版核对表打印预览（已选 ${checkedBuildingIds.value.size} 栋）`
  }
  return `${activeBuildingName.value} ${year.value}.${month.value} 分户打印预览`.trim()
})

const detailedPageHeaderText = computed(() =>
  formatDetailedPageHeader({
    buildingName: activeBuildingName.value,
    year: year.value,
    month: month.value,
  })
)

let pageStyleEl = null
function applyPageOrientationStyle() {
  if (!pageStyleEl) {
    pageStyleEl = document.createElement('style')
    pageStyleEl.id = 'rent-print-page-orientation'
    document.head.appendChild(pageStyleEl)
  }
  // margin: 0 suppresses browser's built-in URL footer & date/title header automatically;
  // physical safe paper margins are provided by .a4-paper padding in both preview and print.
  pageStyleEl.textContent = `@page { size: A4 ${orientation.value}; margin: 0; }`
}

watch([orientation, printMode], applyPageOrientationStyle)

// Metrics & dynamic capacities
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

// Active sidebar building rooms & floor grouping
const activeCandidateRows = computed(() => activeSheet.value?.rows || [])
const activeSelectedSet = computed(() => selectedMap[activeSidebarBuildingId.value] || new Set())

const activeRoomsByFloor = computed(() => {
  const map = new Map()
  for (const r of activeCandidateRows.value) {
    if (!map.has(r.floor)) map.set(r.floor, [])
    map.get(r.floor).push(r)
  }
  return Array.from(map.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([floor, rooms]) => ({ floor, rooms }))
})

const activeSelectedSlips = computed(() =>
  activeCandidateRows.value.filter((r) => activeSelectedSet.value.has(r.room_id))
)

// Detailed mode pagination
const pagedDetailedSlips = computed(() => {
  const all = activeSelectedSlips.value
  const size = detailedMetrics.value.slipsPerPage
  const pages = []
  for (let i = 0; i < all.length; i += size) {
    pages.push(all.slice(i, i + size))
  }
  return pages
})

// Summary mode sections & multi-column A4 pagination
const summaryBuildingSections = computed(() => {
  const sections = []
  for (const b of buildings.value) {
    if (!checkedBuildingIds.value.has(b.id)) continue
    const st = sheetsMap[b.id]
    if (!st) continue
    const sel = selectedMap[b.id] || new Set()
    const rows = (st.rows || []).filter((r) => sel.has(r.room_id))
    if (rows.length > 0) {
      sections.push({
        buildingId: b.id,
        buildingName: st.building_name || b.name,
        year: year.value,
        month: month.value,
        rows,
      })
    }
  }
  return sections
})

const previousDocumentTitle = typeof document !== 'undefined' ? document.title : '房租管理系统'
const printDocumentTitle = computed(() =>
  formatPrintDocumentTitle({
    printMode: printMode.value,
    buildingName: activeBuildingName.value,
    summarySections: summaryBuildingSections.value,
    year: year.value,
    month: month.value,
  })
)

watch(
  printDocumentTitle,
  (nextTitle) => {
    if (typeof document !== 'undefined' && nextTitle) {
      document.title = nextTitle
    }
  },
  { immediate: true }
)

const summaryLayout = computed(() =>
  buildSummaryPrintPages({
    buildingSections: summaryBuildingSections.value,
    orientation: orientation.value,
    fontScale: fontScale.value,
  })
)

const autoCompactPreview = computed(() =>
  computeAutoCompactSummaryScale({
    buildingSections: summaryBuildingSections.value,
    orientation: orientation.value,
  })
)

function applyAutoCompactScale() {
  const next = clampPrintFontScale(autoCompactPreview.value.scale)
  fontScale.value = next
  saveFontScale(next)
  fontMenuOpen.value = false
}

const summaryCssVars = computed(() => {
  const m = summaryLayout.value.metrics
  return {
    '--sum-title-h': `${m.titleMm}mm`,
    '--sum-title-pt': `${m.titlePt}pt`,
    '--sum-hdr-h': `${m.headerMm}mm`,
    '--sum-hdr-pt': `${m.headerPt}pt`,
    '--sum-room-h': `${m.roomMm}mm`,
    '--sum-room-pt': `${m.roomPt}pt`,
    '--sum-total-h': `${m.totalMm}mm`,
    '--sum-total-pt': `${m.totalPt}pt`,
    '--sum-total-label-pt': `${m.totalLabelPt}pt`,
    '--sum-gap-h': `${m.gapMm}mm`,
  }
})

const totalPrintRoomsCount = computed(() => {
  if (printMode.value === 'summary') {
    return summaryBuildingSections.value.reduce((acc, s) => acc + s.rows.length, 0)
  }
  return activeSelectedSlips.value.length
})

const activePageCount = computed(() => {
  if (printMode.value === 'summary') {
    return summaryLayout.value.pages.length
  }
  return pagedDetailedSlips.value.length
})

function getSelectedCountForBuilding(bId) {
  const st = sheetsMap[bId]
  const sel = selectedMap[bId]
  if (!st || !sel) return 0
  return (st.rows || []).filter((r) => sel.has(r.room_id)).length
}

function initSelectionForBuilding(bId) {
  const st = sheetsMap[bId]
  if (!st) return
  const target = ignoreVacant.value
    ? (st.rows || []).filter((r) => r.bill_type === 'monthly')
    : (st.rows || [])
  selectedMap[bId] = new Set(target.map((r) => r.room_id))
}

async function ensureBuildingLoaded(bId, { syncRounding = false } = {}) {
  if (!bId) return null
  if (sheetsMap[bId]) {
    if (syncRounding) roundDisplay.value = sheetsMap[bId].display_round_to_yuan
    return sheetsMap[bId]
  }
  loadingBuildingIds[bId] = true
  try {
    const data = await apiRequest(
      `/api/v1/bills?building_id=${bId}&year=${year.value}&month=${month.value}&include_vacant=true`
    )
    sheetsMap[bId] = data
    if (!selectedMap[bId]) {
      initSelectionForBuilding(bId)
    }
    if (syncRounding) {
      roundDisplay.value = data.display_round_to_yuan
    }
    return data
  } finally {
    loadingBuildingIds[bId] = false
  }
}

async function switchPrintMode(mode) {
  printMode.value = mode
  if (mode === 'summary') {
    if (checkedBuildingIds.value.size === 0 && activeSidebarBuildingId.value) {
      checkedBuildingIds.value = new Set([activeSidebarBuildingId.value])
    }
    await Promise.all(Array.from(checkedBuildingIds.value).map((id) => ensureBuildingLoaded(id)))
  } else if (activeSidebarBuildingId.value) {
    await ensureBuildingLoaded(activeSidebarBuildingId.value)
  }
}

async function onDetailedBuildingChange() {
  if (!activeSidebarBuildingId.value) return
  await ensureBuildingLoaded(activeSidebarBuildingId.value, { syncRounding: true })
}

async function focusSidebarBuilding(bId) {
  activeSidebarBuildingId.value = bId
  await ensureBuildingLoaded(bId)
}

async function toggleSummaryBuilding(bId) {
  const next = new Set(checkedBuildingIds.value)
  if (next.has(bId)) {
    next.delete(bId)
    checkedBuildingIds.value = next
    if (activeSidebarBuildingId.value === bId && next.size > 0) {
      activeSidebarBuildingId.value = Array.from(next)[0]
    }
  } else {
    next.add(bId)
    checkedBuildingIds.value = next
    activeSidebarBuildingId.value = bId
    await ensureBuildingLoaded(bId)
  }
}

async function selectAllSummaryBuildings() {
  const ids = buildings.value.map((b) => b.id)
  checkedBuildingIds.value = new Set(ids)
  if (!activeSidebarBuildingId.value && ids.length > 0) {
    activeSidebarBuildingId.value = ids[0]
  }
  await Promise.all(ids.map((id) => ensureBuildingLoaded(id)))
}

function selectOnlyCurrentBuilding() {
  if (!activeSidebarBuildingId.value && buildings.value.length > 0) {
    activeSidebarBuildingId.value = buildings.value[0].id
  }
  if (activeSidebarBuildingId.value) {
    checkedBuildingIds.value = new Set([activeSidebarBuildingId.value])
  }
}

function selectAllSlipsForActive() {
  const bId = activeSidebarBuildingId.value
  if (!bId) return
  initSelectionForBuilding(bId)
}

function clearAllSlipsForActive() {
  const bId = activeSidebarBuildingId.value
  if (!bId) return
  selectedMap[bId] = new Set()
}

function applyIgnoreVacantToggle() {
  for (const [bIdStr, st] of Object.entries(sheetsMap)) {
    const bId = Number(bIdStr)
    const next = new Set(selectedMap[bId] || [])
    for (const r of st.rows || []) {
      if (r.bill_type !== 'monthly') {
        if (ignoreVacant.value) next.delete(r.room_id)
        else next.add(r.room_id)
      }
    }
    selectedMap[bId] = next
  }
}

function toggleSlip(roomId) {
  const bId = activeSidebarBuildingId.value
  if (!bId) return
  const next = new Set(selectedMap[bId] || [])
  if (next.has(roomId)) next.delete(roomId)
  else next.add(roomId)
  selectedMap[bId] = next
}

function countFloorSelected(group) {
  const sel = activeSelectedSet.value
  return group.rooms.filter((r) => sel.has(r.room_id)).length
}

function isFloorAllSelected(group) {
  const sel = activeSelectedSet.value
  const target = ignoreVacant.value
    ? group.rooms.filter((r) => r.bill_type === 'monthly')
    : group.rooms
  return target.length > 0 && target.every((r) => sel.has(r.room_id))
}

function isFloorPartiallySelected(group) {
  const c = countFloorSelected(group)
  return c > 0 && !isFloorAllSelected(group)
}

function toggleFloorGroup(group) {
  const bId = activeSidebarBuildingId.value
  if (!bId) return
  const next = new Set(selectedMap[bId] || [])
  const target = ignoreVacant.value
    ? group.rooms.filter((r) => r.bill_type === 'monthly')
    : group.rooms
  if (isFloorAllSelected(group)) {
    for (const r of group.rooms) next.delete(r.room_id)
  } else {
    for (const r of target) next.add(r.room_id)
  }
  selectedMap[bId] = next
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
  isInitialLoading.value = true
  try {
    buildings.value = await apiRequest('/api/v1/buildings')
    if (!activeSidebarBuildingId.value && buildings.value.length > 0) {
      activeSidebarBuildingId.value = buildings.value[0].id
    }
    if (activeSidebarBuildingId.value) {
      checkedBuildingIds.value = new Set([activeSidebarBuildingId.value])
      await ensureBuildingLoaded(activeSidebarBuildingId.value, { syncRounding: true })
    }
  } finally {
    isInitialLoading.value = false
  }
})

onUnmounted(() => {
  window.removeEventListener('click', closeFontMenu)
  if (typeof document !== 'undefined') {
    document.title = previousDocumentTitle || '房租管理系统'
  }
  if (pageStyleEl) {
    pageStyleEl.remove()
    pageStyleEl = null
  }
})
</script>

<style scoped>
/* True A4 physical paper cards for on-screen preview and @page margin: 0 print output */
.a4-paper-portrait {
  width: 210mm;
  min-height: 297mm;
  padding: 6mm 8mm 6mm 8mm;
  box-sizing: border-box;
}

.a4-paper-portrait.a4-paper-summary {
  padding: 7mm 7mm 6mm 7mm;
}

.a4-paper-landscape {
  width: 297mm;
  min-height: 210mm;
  padding: 5mm 8mm 4.5mm 8mm;
  box-sizing: border-box;
}

.a4-paper-landscape.a4-paper-summary {
  padding: 7mm 8mm 6mm 8mm;
}

.detailed-page-header {
  height: 5mm;
  line-height: 5mm;
  margin-bottom: 1.4mm;
  font-size: 10.5pt;
  font-family: "Microsoft YaHei", "SimSun", sans-serif;
  font-weight: 700;
  color: #000000;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.a4-paper-landscape .detailed-page-header {
  height: 4.8mm;
  line-height: 4.8mm;
  margin-bottom: 1mm;
  font-size: 11pt;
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

/* Summary Check-off Multi-Column Layout (Image 3 style with right checkmark whitespace) */
.summary-grid {
  display: grid;
  column-gap: 0;
  align-items: start;
  width: 100%;
}

.summary-col-slot {
  min-width: 0;
  break-inside: avoid;
  page-break-inside: avoid;
}

/* 82% table width reserves ~18% (~9mm) blank space on the right of EVERY column for pen checkmarks & notes */
.summary-col-box {
  width: 82%;
}

.summary-segment-gap {
  margin-top: var(--sum-gap-h, 3.2mm);
}

.summary-building-title {
  height: var(--sum-title-h, 6.6mm);
  line-height: var(--sum-title-h, 6.6mm);
  font-size: var(--sum-title-pt, 10.5pt);
  font-family: "Microsoft YaHei", "SimSun", sans-serif;
  font-weight: 700;
  color: #000000;
  text-align: center;
  white-space: nowrap;
  overflow: visible;
}

.summary-col-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  font-family: "SimSun", "Songti SC", "STSong", "Microsoft YaHei", serif;
  color: #000000;
  border: 1px solid #000000;
}

.summary-col-table th,
.summary-col-table td {
  border: 1px solid #000000;
  text-align: center;
  vertical-align: middle;
  white-space: nowrap;
  overflow: hidden;
  padding: 0 0.6mm;
  font-variant-numeric: tabular-nums;
}

.summary-header-row th {
  background-color: #E2E4E8;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
  font-weight: 600;
  font-size: var(--sum-hdr-pt, 9.5pt);
  height: var(--sum-hdr-h, 6.4mm);
  line-height: 1.1;
}

.summary-data-row td {
  background-color: #FFFFFF;
  font-size: var(--sum-room-pt, 13.5pt);
  height: var(--sum-room-h, 8.0mm);
  line-height: 1.1;
}

.summary-total-row td {
  background-color: #FFFFFF;
  font-weight: 700;
  height: var(--sum-total-h, 8.6mm);
  line-height: 1.1;
}

.summary-total-label {
  font-size: var(--sum-total-label-pt, 10.5pt);
}

.summary-total-val {
  font-size: var(--sum-total-pt, 13.5pt);
}

@media print {
  .a4-paper-portrait,
  .a4-paper-landscape {
    width: 100% !important;
    min-height: 0 !important;
    box-sizing: border-box !important;
  }

  .a4-paper-portrait {
    padding: 6mm 8mm 6mm 8mm !important;
  }

  .a4-paper-portrait.a4-paper-summary {
    padding: 7mm 7mm 6mm 7mm !important;
  }

  .a4-paper-landscape {
    padding: 5mm 8mm 4.5mm 8mm !important;
  }

  .a4-paper-landscape.a4-paper-summary {
    padding: 7mm 8mm 6mm 8mm !important;
  }

  .a4-page-break {
    break-after: page;
    page-break-after: always;
  }
}
</style>
