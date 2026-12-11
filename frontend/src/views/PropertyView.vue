<template>
  <div class="space-y-4">
    <!-- Top Header -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold text-ink tracking-tight">房源与租户</h1>
        <p class="text-sm text-slate-600 mt-0.5">管理多栋楼宇、房间、入住退租与租户速查</p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <label v-if="isAdmin" class="flex items-center gap-1.5 text-sm text-slate-700 bg-white px-3.5 py-2 rounded-xl border border-slate-200 shadow-card cursor-pointer select-none">
          <input v-model="showArchived" type="checkbox" class="w-4 h-4 accent-brand" @change="loadBuildings" />
          <span>显示已归档</span>
        </label>
        <button
          type="button"
          class="ui-btn-primary px-4 py-2 tap-target"
          @click="openBuildingModal(null)"
        >
          + 新建楼栋
        </button>
      </div>
    </div>

    <!-- Floating Viewport Toast (visible above z-50 modals & drawer) -->
    <div
      v-if="notice"
      class="fixed top-4 left-1/2 -translate-x-1/2 z-[60] w-[calc(100%-2rem)] max-w-xl px-4 py-3 rounded-2xl border shadow-lg text-sm font-semibold flex items-center justify-between gap-3"
      :class="noticeType === 'error' ? 'bg-red-50 border-red-300 text-danger' : 'bg-emerald-50 border-emerald-300 text-ok'"
    >
      <span>{{ notice }}</span>
      <button type="button" class="text-xs underline shrink-0" @click="notice = ''">关闭</button>
    </div>

    <!-- Layout: Desktop Left Buildings / Right Rooms; Mobile Stacked -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <!-- Buildings Panel -->
      <div class="lg:col-span-3 space-y-2">
        <div class="ui-card p-3.5 space-y-2.5 lg:sticky lg:top-3">
          <div class="flex items-center justify-between px-1">
            <span class="text-sm font-bold text-slate-700">楼栋列表</span>
            <span class="text-xs font-medium text-slate-600">可拖动排序 · {{ buildings.length }} 栋</span>
          </div>
          <div v-if="buildings.length === 0" class="p-4 text-center text-sm text-slate-600">
            暂无楼栋，请先新建或从设置页导入 Excel
          </div>
          <div
            v-for="b in buildings"
            :key="b.id"
            draggable="true"
            class="p-3.5 rounded-xl border cursor-pointer transition-all select-none"
            :class="[
              selectedBuildingId === b.id
                ? 'border-brand bg-brand-soft/60 shadow-sm ring-1 ring-brand/15'
                : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/70',
              draggingBuildingId === b.id ? 'opacity-45 scale-[0.98]' : '',
              dragOverBuildingId === b.id && draggingBuildingId !== b.id ? 'ring-2 ring-brand border-dashed border-brand bg-brand-soft/40' : '',
            ]"
            @dragstart="onBuildingDragStart($event, b)"
            @dragover.prevent="onBuildingDragOver(b)"
            @dragleave="onBuildingDragLeave(b)"
            @drop.prevent="onBuildingDrop(b)"
            @dragend="onBuildingDragEnd"
            @click="selectBuilding(b)"
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-1.5 min-w-0">
                <span
                  class="text-slate-600 hover:text-ink cursor-grab active:cursor-grabbing shrink-0 text-sm leading-none"
                  title="按住拖动调整楼栋顺序"
                >
                  ⋮⋮
                </span>
                <span class="font-bold text-base text-ink truncate">
                  {{ b.name }}
                  <span v-if="b.is_archived" class="text-xs px-1.5 py-0.5 rounded bg-slate-200 text-slate-600 ml-1">已归档</span>
                </span>
              </div>
              <span class="text-xs font-bold text-brand tabular-nums shrink-0">
                {{ b.occupied_count }}/{{ b.room_count }} 间
              </span>
            </div>
            <!-- Mini occupancy bar -->
            <div class="mt-2 h-1.5 w-full rounded-full bg-slate-200/80 overflow-hidden">
              <div
                class="h-full rounded-full bg-brand transition-all duration-300"
                :style="{ width: `${b.room_count > 0 ? Math.min(100, (b.occupied_count / b.room_count) * 100) : 0}%` }"
              ></div>
            </div>
            <div class="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
              <span class="px-2 py-0.5 rounded-md bg-white/90 border border-slate-200 text-slate-600 tabular-nums">
                水 ¥{{ (b.default_water_rate_cents / 100).toFixed(2) }}
              </span>
              <span class="px-2 py-0.5 rounded-md bg-white/90 border border-slate-200 text-slate-600 tabular-nums">
                电 ¥{{ (b.default_electricity_rate_cents / 100).toFixed(2) }}
              </span>
            </div>
            <div class="mt-2.5 flex flex-wrap gap-1.5" @click.stop>
              <button
                type="button"
                class="px-3 py-1.5 min-h-[36px] text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap"
                @click="openBuildingModal(b)"
              >
                编辑 / 调价
              </button>
              <button
                v-if="isAdmin"
                type="button"
                class="px-3 py-1.5 min-h-[36px] text-xs font-medium rounded-lg border transition-colors whitespace-nowrap"
                :class="b.is_archived ? 'border-green-300 text-ok bg-white hover:bg-green-50' : 'border-slate-300 text-slate-600 bg-white hover:bg-slate-50'"
                @click="toggleArchiveBuilding(b)"
              >
                {{ b.is_archived ? '恢复楼栋' : '归档隐藏' }}
              </button>
              <button
                v-if="isAdmin"
                type="button"
                class="px-3 py-1.5 min-h-[36px] text-xs font-medium rounded-lg border border-red-200 text-danger bg-white hover:bg-red-50 transition-colors whitespace-nowrap"
                @click="askSoftDelete('building', b)"
              >
                删除
              </button>
              <button
                v-else-if="!b.is_archived"
                type="button"
                class="px-3 py-1.5 min-h-[36px] text-xs font-medium rounded-lg border border-red-200 text-danger bg-white hover:bg-red-50 transition-colors whitespace-nowrap"
                @click="askArchiveAsDelete('building', b)"
              >
                删除
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Rooms Panel -->
      <div class="lg:col-span-9 space-y-3">
        <div v-if="selectedBuilding" class="ui-card p-4 space-y-3.5">
          <div class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-xl font-bold text-ink">{{ selectedBuilding.name }}</span>
              <span class="text-xs px-2.5 py-1 rounded-full bg-slate-100 text-slate-600 font-medium">
                杂费列：{{ (selectedBuilding.enabled_fee_names || []).join('、') || '无' }}
              </span>
            </div>
            <div class="flex flex-wrap gap-2">
              <button
                type="button"
                class="px-3.5 py-2 rounded-xl border border-brand/70 text-brand font-semibold hover:bg-brand-soft transition-colors tap-target"
                @click="openBatchModal"
              >
                按层批量建房
              </button>
              <button
                type="button"
                class="ui-btn-secondary px-3.5 py-2 tap-target"
                @click="viewMode = viewMode === 'cards' ? 'table' : 'cards'"
              >
                {{ viewMode === 'cards' ? '切换表格视图' : '切换卡片视图' }}
              </button>
            </div>
          </div>

          <!-- Filter Bar -->
          <div class="flex flex-wrap items-center gap-2">
            <button
              type="button"
              class="px-3.5 py-1.5 rounded-full text-[15px] font-medium border transition-all"
              :class="selectedFloor === '' ? 'bg-brand text-white border-brand shadow-sm shadow-brand/25' : 'bg-white text-ink border-slate-300 hover:border-brand/50 hover:bg-brand-soft/40'"
              @click="selectedFloor = ''"
            >
              全部楼层
            </button>
            <button
              v-for="fl in floors"
              :key="fl"
              type="button"
              class="px-3.5 py-1.5 rounded-full text-[15px] font-medium border transition-all"
              :class="selectedFloor === fl ? 'bg-brand text-white border-brand shadow-sm shadow-brand/25' : 'bg-white text-ink border-slate-300 hover:border-brand/50 hover:bg-brand-soft/40'"
              @click="selectedFloor = fl"
            >
              {{ fl }}楼
            </button>
            <div class="ml-auto flex flex-wrap items-center gap-2">
              <select v-model="statusFilter" class="ui-input px-3 py-1.5 text-sm">
                <option value="">全部状态</option>
                <option value="occupied">出租中</option>
                <option value="vacant">空置</option>
              </select>
              <input
                v-model.trim="searchQuery"
                type="text"
                placeholder="搜房号/租户/电话"
                class="ui-input px-3 py-1.5 text-sm w-44"
              />
            </div>
          </div>

          <!-- Rooms Cards View -->
          <div v-if="loadingRooms" class="py-10 text-center text-slate-600">正在加载房间...</div>
          <div v-else-if="filteredRooms.length === 0" class="py-10 text-center text-slate-600">暂无匹配房间</div>
          <div v-else-if="viewMode === 'cards'" class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-3.5">
            <div
              v-for="r in filteredRooms"
              :key="r.id"
              class="rounded-2xl border p-4 flex flex-col justify-between gap-3 transition-all hover:shadow-card-hover"
              :class="
                r.is_archived
                  ? 'bg-slate-100 border-slate-300 border-l-4 border-l-slate-400 opacity-75'
                  : r.status === 'occupied'
                    ? 'bg-white border-slate-200 border-l-4 border-l-ok hover:border-slate-300'
                    : 'bg-slate-50/90 border-slate-200 border-l-4 border-l-slate-300 hover:bg-white'
              "
            >
              <div>
                <div class="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    class="text-xl font-bold text-ink hover:text-brand text-left tabular-nums transition-colors"
                    @click="openRoomDrawer(r)"
                  >
                    {{ r.room_number }}
                  </button>
                  <span
                    class="px-2.5 py-0.5 rounded-full text-xs font-semibold"
                    :class="
                      r.is_archived
                        ? 'bg-slate-200 text-slate-600'
                        : r.status === 'occupied'
                          ? 'bg-emerald-50 text-ok ring-1 ring-inset ring-emerald-200'
                          : 'bg-slate-200/80 text-slate-600'
                    "
                  >
                    {{ r.is_archived ? '已归档' : r.status === 'occupied' ? '出租中' : '空置' }}
                  </span>
                </div>

                <div v-if="r.active_lease" class="mt-2.5 space-y-1.5 text-sm text-slate-700">
                  <div class="flex items-center justify-between gap-2">
                    <span class="font-semibold text-ink truncate">
                      {{ r.active_lease.tenant_name || '未填姓名' }}
                      <span
                        v-if="(r.active_lease.tenants?.length || 0) > 1"
                        class="ml-1 px-1.5 py-0.5 text-[11px] rounded-md bg-brand-soft text-brand font-semibold"
                      >
                        {{ r.active_lease.tenants.length }}人
                      </span>
                    </span>
                    <span class="font-bold text-brand shrink-0 tabular-nums">
                      ¥{{ formatMoneyCents(r.active_lease.rent_cents, selectedBuilding.display_round_to_yuan) }}<span class="text-xs font-normal text-slate-600">/月</span>
                    </span>
                  </div>
                  <div
                    v-if="(r.active_lease.tenants || []).some((t) => t.phone)"
                    class="text-xs text-slate-600 flex flex-wrap items-center gap-x-2 gap-y-0.5"
                  >
                    <span>电话：</span>
                    <template v-for="t in r.active_lease.tenants" :key="t.uid">
                      <a v-if="t.phone" :href="`tel:${t.phone}`" class="text-brand hover:underline font-medium">
                        {{ (r.active_lease.tenants.length > 1 && t.name) ? `${t.name} ${t.phone}` : t.phone }}
                      </a>
                    </template>
                  </div>
                  <div v-else-if="r.active_lease.tenant_phone" class="text-xs text-slate-600">
                    电话：<a :href="`tel:${r.active_lease.tenant_phone}`" class="text-brand hover:underline font-medium">{{ r.active_lease.tenant_phone }}</a>
                  </div>
                  <div class="text-xs text-slate-600 pt-0.5 tabular-nums">
                    入住 {{ r.active_lease.start_date }} · 水底 {{ formatReadingX10(r.last_water_reading_x10) }} / 电底 {{ formatReadingX10(r.last_electricity_reading_x10) }}
                  </div>
                </div>
                <div v-else class="mt-2.5 space-y-1.5">
                  <div class="text-sm text-slate-700 font-semibold">待招租 · 点击下方办理入住</div>
                  <div class="text-xs text-slate-600 tabular-nums">
                    最新表底：水 {{ formatReadingX10(r.last_water_reading_x10) }} / 电 {{ formatReadingX10(r.last_electricity_reading_x10) }}
                  </div>
                </div>
              </div>

              <div class="flex flex-wrap gap-2 pt-2.5 border-t border-slate-100">
                <template v-if="r.is_archived">
                  <button
                    v-if="isAdmin"
                    type="button"
                    class="flex-1 py-1.5 rounded-xl border border-green-300 text-ok text-sm font-medium bg-white hover:bg-green-50 transition-colors"
                    @click="toggleArchiveRoom(r)"
                  >
                    恢复显示
                  </button>
                  <button
                    v-if="isAdmin"
                    type="button"
                    class="px-3 py-1.5 rounded-xl border border-red-200 text-danger text-sm font-medium bg-white hover:bg-red-50 transition-colors"
                    @click="askSoftDelete('room', r)"
                  >
                    删除
                  </button>
                </template>
                <template v-else-if="r.status === 'vacant'">
                  <button
                    type="button"
                    class="flex-1 py-2 px-3 rounded-xl bg-brand hover:bg-brand-hover text-white text-sm font-semibold shadow-sm transition-colors whitespace-nowrap"
                    @click="openCheckInModal(r)"
                  >
                    办理入住
                  </button>
                  <button
                    type="button"
                    class="px-3 py-2 rounded-xl border border-slate-300 text-slate-700 text-sm bg-white hover:bg-slate-50 transition-colors whitespace-nowrap"
                    @click="openRoomDrawer(r)"
                  >
                    详情
                  </button>
                  <button
                    v-if="isAdmin"
                    type="button"
                    class="px-3 py-2 rounded-xl border border-slate-300 text-slate-600 text-sm bg-white hover:bg-slate-50 transition-colors whitespace-nowrap"
                    @click="toggleArchiveRoom(r)"
                  >
                    归档
                  </button>
                  <button
                    v-if="isAdmin"
                    type="button"
                    class="px-2.5 py-2 rounded-xl border border-red-200 text-danger text-sm bg-white hover:bg-red-50 transition-colors whitespace-nowrap"
                    @click="askSoftDelete('room', r)"
                  >
                    删除
                  </button>
                  <button
                    v-else
                    type="button"
                    class="px-3 py-2 rounded-xl border border-red-200 text-danger text-sm bg-white hover:bg-red-50 transition-colors whitespace-nowrap"
                    @click="askArchiveAsDelete('room', r)"
                  >
                    删除
                  </button>
                </template>
                <template v-else>
                  <button
                    type="button"
                    class="flex-1 py-2 px-3 rounded-xl border border-brand/60 text-brand text-sm font-semibold bg-white hover:bg-brand-soft transition-colors whitespace-nowrap"
                    @click="openRoomDrawer(r)"
                  >
                    查看 / 编辑
                  </button>
                  <button
                    type="button"
                    class="px-3 py-2 rounded-xl border border-red-200 text-danger text-sm font-medium bg-white hover:bg-red-50 transition-colors whitespace-nowrap"
                    @click="openCheckOutModal(r)"
                  >
                    退租结算
                  </button>
                </template>
              </div>
            </div>
          </div>

          <!-- Rooms Compact Table View -->
          <div v-else class="overflow-x-auto">
            <table class="w-full text-sm text-left border-collapse">
              <thead>
                <tr class="border-b border-gray-200 bg-gray-50">
                  <th class="p-2.5">房号</th>
                  <th class="p-2.5">状态</th>
                  <th class="p-2.5">租户 / 电话</th>
                  <th class="p-2.5">月租金</th>
                  <th class="p-2.5">最新水/电表底</th>
                  <th class="p-2.5">操作</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-gray-100">
                <tr v-for="r in filteredRooms" :key="r.id" :class="r.status === 'vacant' ? 'bg-vacant/60' : ''">
                  <td class="p-2.5 font-bold">{{ r.room_number }}</td>
                  <td class="p-2.5">{{ r.is_archived ? '已归档' : r.status === 'occupied' ? '出租中' : '空置' }}</td>
                  <td class="p-2.5">
                    <div v-if="r.active_lease" class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                      <span>{{ r.active_lease.tenant_name || '未填' }}</span>
                      <span
                        v-if="(r.active_lease.tenants?.length || 0) > 1"
                        class="px-1.5 py-0.5 text-[11px] rounded bg-blue-50 text-brand font-semibold"
                      >
                        {{ r.active_lease.tenants.length }}人
                      </span>
                      <template v-for="t in r.active_lease.tenants || []" :key="t.uid">
                        <a v-if="t.phone" :href="`tel:${t.phone}`" class="text-brand underline text-xs">
                          {{ t.phone }}
                        </a>
                      </template>
                    </div>
                    <span v-else class="text-slate-600">--</span>
                  </td>
                  <td class="p-2.5 font-semibold">
                    {{ r.active_lease ? formatMoneyCents(r.active_lease.rent_cents, selectedBuilding.display_round_to_yuan) : '--' }}
                  </td>
                  <td class="p-2.5 font-mono">
                    {{ formatReadingX10(r.last_water_reading_x10) }} / {{ formatReadingX10(r.last_electricity_reading_x10) }}
                  </td>
                  <td class="p-2.5 flex flex-wrap gap-1.5">
                    <button v-if="!r.is_archived && r.status === 'vacant'" type="button" class="px-2.5 py-1 rounded bg-brand text-white text-xs" @click="openCheckInModal(r)">入住</button>
                    <button type="button" class="px-2.5 py-1 rounded border border-gray-300 bg-white text-xs" @click="openRoomDrawer(r)">详情</button>
                    <button v-if="!r.is_archived && r.status === 'occupied'" type="button" class="px-2.5 py-1 rounded border border-red-200 text-danger bg-white text-xs" @click="openCheckOutModal(r)">退租</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <!-- Modal: Create/Edit Building (supports 1-click Excel import when creating) -->
    <div v-if="buildingModal.open" class="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-[2px] flex items-center justify-center p-4" @click.self="buildingModal.open = false">
      <div
        class="bg-white rounded-2xl w-full p-6 space-y-4 shadow-2xl border border-slate-200 max-h-[90vh] overflow-y-auto ledger-scroll"
        :class="buildingModal.mode === 'import' && !buildingModal.id ? 'max-w-3xl' : 'max-w-lg'"
      >
        <div class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
          <h3 class="text-xl font-bold text-ink">{{ buildingModal.id ? '编辑楼栋与单价' : '新建楼栋' }}</h3>

          <!-- Mode Switcher (Admin only, when creating new building) -->
          <div v-if="!buildingModal.id && isAdmin" class="inline-flex rounded-xl border border-slate-300 overflow-hidden bg-slate-50 text-sm">
            <button
              type="button"
              class="px-3.5 py-1.5 font-semibold transition-colors"
              :class="buildingModal.mode === 'manual' ? 'bg-brand text-white' : 'text-slate-700 hover:bg-white'"
              @click="buildingModal.mode = 'manual'"
            >
              手动新建
            </button>
            <button
              type="button"
              class="px-3.5 py-1.5 font-semibold border-l border-slate-300 transition-colors"
              :class="buildingModal.mode === 'import' ? 'bg-brand text-white' : 'text-slate-700 hover:bg-white'"
              @click="buildingModal.mode = 'import'"
            >
              导入 Excel 一键建楼
            </button>
          </div>
        </div>

        <!-- Mode A: Manual Create / Edit Building -->
        <form v-if="buildingModal.id || buildingModal.mode === 'manual'" class="space-y-3.5" @submit.prevent="submitBuilding">
          <div>
            <label class="block text-sm font-semibold text-ink mb-1">楼栋名称</label>
            <input v-model.trim="buildingModal.name" required class="ui-input w-full px-3.5 py-2.5 tap-target" />
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-sm font-semibold text-ink mb-1">默认水价（元/吨）</label>
              <input v-model="buildingModal.waterRate" type="text" inputmode="decimal" required class="ui-input w-full px-3.5 py-2.5 tap-target" />
            </div>
            <div>
              <label class="block text-sm font-semibold text-ink mb-1">默认电价（元/度）</label>
              <input v-model="buildingModal.elecRate" type="text" inputmode="decimal" required class="ui-input w-full px-3.5 py-2.5 tap-target" />
            </div>
          </div>
          <div>
            <label class="block text-sm font-semibold text-ink mb-1">启用的杂费列（逗号分隔）</label>
            <input v-model="buildingModal.feeNamesText" placeholder="卫生费,网络费,电梯费" class="ui-input w-full px-3.5 py-2.5 tap-target" />
          </div>
          <label
            v-if="buildingModal.id"
            class="flex items-start gap-2 text-sm bg-brand-soft/60 p-3 rounded-xl cursor-pointer text-ink"
          >
            <input v-model="buildingModal.syncCurrentMonthUnpaid" type="checkbox" class="w-4 h-4 mt-0.5 accent-brand" />
            <span>同步将本月（{{ currentYear }}.{{ currentMonth }}）整栋未收款房间的单价统一更新为新单价（历史已存月份不受影响）</span>
          </label>
          <div class="flex justify-end gap-2.5 pt-2">
            <button type="button" class="ui-btn-secondary px-4 py-2" :disabled="buildingModal.submitting" @click="buildingModal.open = false">取消</button>
            <button type="submit" class="ui-btn-primary px-5 py-2" :disabled="buildingModal.submitting">
              {{ buildingModal.submitting ? '保存中...' : '保存' }}
            </button>
          </div>
        </form>

        <!-- Mode B: 1-Click Create Building & Import History from Excel -->
        <div v-else class="space-y-4">
          <div class="flex flex-wrap items-center gap-3">
            <label class="ui-btn-primary px-4 py-2.5 cursor-pointer tap-target inline-flex items-center gap-2">
              <span v-if="importBuild.parsing" class="w-4 h-4 rounded-full border-2 border-white border-t-transparent animate-spin"></span>
              <span>{{ importBuild.parsing ? '正在解析工作表...' : '选择现有 Excel 账本 (.xlsx)' }}</span>
              <input
                type="file"
                accept=".xlsx"
                class="hidden"
                :disabled="importBuild.parsing"
                @change="handleBuildingExcelSelected"
              />
            </label>
            <span v-if="importBuild.file" class="text-sm font-mono font-semibold text-ink bg-slate-100 border border-slate-300 px-3 py-1.5 rounded-lg">
              {{ importBuild.file.name }}
            </span>
          </div>

          <div v-if="importBuild.errorMsg" class="p-3 rounded-xl bg-red-50 border border-red-200 text-danger text-sm font-semibold">
            {{ importBuild.errorMsg }}
          </div>

          <div v-if="!importBuild.preview && !importBuild.parsing" class="space-y-4">
            <div class="rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50/70 p-8 text-center space-y-1.5">
              <div class="text-base font-semibold text-ink">上传传统多页收租 Excel（如：1号楼 2026.xlsx）</div>
              <div class="text-sm text-slate-600">自动识别楼栋名、房号、杂费列、水电单价与各月份历史账单，一键完成建楼、建房与历史数据导入</div>
            </div>
            <div class="flex justify-end">
              <button type="button" class="ui-btn-secondary px-4 py-2" @click="buildingModal.open = false">取消</button>
            </div>
          </div>

          <div v-if="importBuild.preview" class="space-y-4">
            <!-- Editable Building Name + Metadata -->
            <div class="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 items-end">
                <div>
                  <label class="block text-sm font-semibold text-ink mb-1">楼栋名称（可修改）</label>
                  <input v-model.trim="importBuild.buildingName" required class="ui-input w-full px-3.5 py-2 font-bold text-ink" />
                </div>
                <div class="flex flex-wrap items-center gap-2 text-sm font-semibold">
                  <span class="px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-ink">
                    识别 {{ importBuild.preview.room_count }} 间房
                  </span>
                  <span class="px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-ink">
                    杂费：{{ (importBuild.preview.fee_names || []).join('、') || '无' }}
                  </span>
                </div>
              </div>

              <div v-if="importBuildingNameExists" class="flex flex-wrap items-center justify-between gap-2 text-sm bg-amber-50 border border-amber-300 text-amber-900 rounded-lg px-3 py-2">
                <span class="font-semibold">楼栋「{{ importBuild.buildingName }}」已存在，将直接导入到该楼栋（或修改上方名称新建独立楼栋）</span>
                <select v-model="importBuild.conflictMode" class="ui-input px-2.5 py-1 text-sm font-medium">
                  <option value="skip">同年月跳过已有</option>
                  <option value="overwrite">同年月覆盖已有</option>
                </select>
              </div>

              <div v-if="importBuild.preview.ignored_sheets?.length" class="text-sm text-slate-700">
                已自动过滤 {{ importBuild.preview.ignored_sheets.length }} 张打印副本/非月份表：{{ importBuild.preview.ignored_sheets.join('、') }}
              </div>
            </div>

            <!-- Monthly Sheets Selection Table -->
            <div class="overflow-x-auto rounded-xl border border-slate-300 bg-white max-h-72 overflow-y-auto ledger-scroll">
              <table class="w-full text-sm text-left border-collapse">
                <thead class="sticky top-0 bg-slate-100 border-b-2 border-slate-300 text-ink font-bold">
                  <tr>
                    <th class="p-2.5 text-center w-14">导入</th>
                    <th class="p-2.5">月份表</th>
                    <th class="p-2.5">电价 / 水价</th>
                    <th class="p-2.5">在租 / 已填</th>
                    <th class="p-2.5">精确总计</th>
                    <th class="p-2.5">说明</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-slate-200 text-ink">
                  <tr v-for="sh in importBuild.preview.sheets" :key="sh.sheet_name" class="hover:bg-slate-50">
                    <td class="p-2.5 text-center">
                      <input
                        v-model="importBuild.selectedSheets"
                        type="checkbox"
                        :value="sh.sheet_name"
                        class="w-4 h-4 accent-brand"
                      />
                    </td>
                    <td class="p-2.5 font-bold tabular-nums">{{ sh.sheet_name }}</td>
                    <td class="p-2.5 font-mono tabular-nums">{{ (sh.elec_rate_cents / 100).toFixed(2) }} / {{ (sh.water_rate_cents / 100).toFixed(2) }}</td>
                    <td class="p-2.5 tabular-nums">{{ sh.occupied_count }} / {{ sh.readings_filled_count }}</td>
                    <td class="p-2.5 font-mono font-semibold tabular-nums">{{ (sh.exact_total_cents / 100).toFixed(2) }}</td>
                    <td class="p-2.5 text-slate-700">{{ sh.note || '正常' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="flex justify-end gap-2.5 pt-1">
              <button type="button" class="ui-btn-secondary px-4 py-2" @click="buildingModal.open = false">取消</button>
              <button
                type="button"
                :disabled="importBuild.committing || !importBuild.buildingName || importBuild.selectedSheets.length === 0"
                class="px-5 py-2 rounded-xl bg-ok hover:bg-emerald-600 text-white font-semibold shadow-sm disabled:opacity-50 transition-colors"
                @click="submitBuildingExcelImport"
              >
                {{ importBuild.committing ? '正在建楼并导入...' : `确认建楼并导入 (${importBuild.selectedSheets.length} 个月份)` }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Modal: Batch Create Rooms -->
    <div v-if="batchModal.open" class="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" @click.self="batchModal.open = false">
      <div class="bg-white rounded-2xl max-w-2xl w-full p-6 space-y-4 shadow-xl max-h-[90vh] overflow-y-auto">
        <h3 class="text-lg font-bold">按层批量建房 - {{ selectedBuilding?.name }}</h3>
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div>
            <label class="block text-xs text-gray-600 mb-1">起始楼层</label>
            <input v-model.number="batchModal.floorStart" type="number" min="1" max="50" class="w-full px-3 py-2 rounded-lg border border-gray-300" @input="regenerateBatchPreview" />
          </div>
          <div>
            <label class="block text-xs text-gray-600 mb-1">结束楼层</label>
            <input v-model.number="batchModal.floorEnd" type="number" min="1" max="50" class="w-full px-3 py-2 rounded-lg border border-gray-300" @input="regenerateBatchPreview" />
          </div>
          <div>
            <label class="block text-xs text-gray-600 mb-1">起始户号</label>
            <input v-model.number="batchModal.unitStart" type="number" min="1" max="99" class="w-full px-3 py-2 rounded-lg border border-gray-300" @input="regenerateBatchPreview" />
          </div>
          <div>
            <label class="block text-xs text-gray-600 mb-1">结束户号</label>
            <input v-model.number="batchModal.unitEnd" type="number" min="1" max="99" class="w-full px-3 py-2 rounded-lg border border-gray-300" @input="regenerateBatchPreview" />
          </div>
        </div>
        <div class="flex flex-wrap gap-4 text-sm">
          <label class="flex items-center gap-1.5 cursor-pointer">
            <input v-model="batchModal.excludeFloor4" type="checkbox" class="w-4 h-4" @change="regenerateBatchPreview" />
            <span>排除含 4 楼层</span>
          </label>
          <label class="flex items-center gap-1.5 cursor-pointer">
            <input v-model="batchModal.excludeUnit4" type="checkbox" class="w-4 h-4" @change="regenerateBatchPreview" />
            <span>排除尾数含 4 户号（04/14）</span>
          </label>
        </div>
        <div>
          <div class="text-sm text-gray-600 mb-2">点击可增删房号（已选 {{ batchModal.selected.size }} 间）：</div>
          <div class="grid grid-cols-5 sm:grid-cols-8 gap-2 max-h-60 overflow-y-auto p-2 bg-page rounded-xl border border-gray-200">
            <button
              v-for="rn in batchModal.candidates"
              :key="rn"
              type="button"
              class="py-1.5 rounded-lg text-sm font-semibold border transition-colors"
              :class="batchModal.selected.has(rn) ? 'bg-brand text-white border-brand' : 'bg-white text-slate-600 border-gray-200'"
              @click="toggleBatchRoom(rn)"
            >
              {{ rn }}
            </button>
          </div>
        </div>
        <div class="flex justify-end gap-2">
          <button type="button" class="px-4 py-2 rounded-lg border border-gray-300" :disabled="batchModal.submitting" @click="batchModal.open = false">取消</button>
          <button type="button" :disabled="batchModal.submitting || batchModal.selected.size === 0" class="px-5 py-2 rounded-lg bg-brand text-white font-semibold disabled:opacity-50" @click="submitBatchRooms">
            {{ batchModal.submitting ? '创建中...' : `确认创建 (${batchModal.selected.size} 间)` }}
          </button>
        </div>
      </div>
    </div>

    <!-- Modal: Check-In -->
    <div v-if="checkInModal.open" class="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" @click.self="checkInModal.open = false">
      <div class="bg-white rounded-2xl max-w-lg w-full p-6 space-y-4 shadow-xl max-h-[90vh] overflow-y-auto">
        <h3 class="text-lg font-bold">办理入住 - {{ checkInModal.room?.room_number }} 房</h3>
        <form class="space-y-3" @submit.prevent="submitCheckIn">
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-sm font-medium mb-1">月租金（元）*</label>
              <input v-model="checkInModal.rent" type="text" inputmode="decimal" required class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
            </div>
            <div>
              <label class="block text-sm font-medium mb-1">起租日期*</label>
              <input v-model="checkInModal.start_date" type="date" required class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
            </div>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-sm font-medium mb-1">入住初始水表底数*</label>
              <input v-model="checkInModal.initial_water" type="text" inputmode="decimal" required class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
            </div>
            <div>
              <label class="block text-sm font-medium mb-1">入住初始电表底数*</label>
              <input v-model="checkInModal.initial_elec" type="text" inputmode="decimal" required class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
            </div>
          </div>
          <div v-if="selectedBuilding?.enabled_fee_names?.length" class="space-y-2">
            <div class="text-sm font-medium">每月固定杂费（元，选填）</div>
            <div class="grid grid-cols-3 gap-2">
              <div v-for="fname in selectedBuilding.enabled_fee_names" :key="fname">
                <label class="block text-xs text-gray-600 mb-0.5">{{ fname }}</label>
                <input v-model="checkInModal.fees[fname]" type="text" inputmode="decimal" placeholder="0" class="w-full px-2.5 py-2 rounded-lg border border-gray-300" />
              </div>
            </div>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-sm text-gray-600 mb-1">押金（元，选填）</label>
              <input v-model="checkInModal.deposit" type="text" inputmode="decimal" placeholder="0" class="w-full px-3 py-2 rounded-lg border border-gray-300" />
            </div>
          </div>

          <!-- Multiple Occupants in Check-In -->
          <div class="pt-2 border-t border-gray-100 space-y-2.5">
            <div class="flex items-center justify-between">
              <span class="text-sm font-semibold text-ink">入住人员信息（支持多人同住，选填）</span>
              <button
                type="button"
                class="px-2.5 py-1 rounded-lg border border-brand text-brand text-xs font-medium bg-white hover:bg-blue-50"
                @click="addCheckInTenant"
              >
                + 添加同住人
              </button>
            </div>
            <div
              v-for="(t, idx) in checkInModal.tenants"
              :key="idx"
              class="p-3 rounded-lg border border-gray-200 bg-page/60 space-y-2"
            >
              <div class="flex items-center justify-between">
                <span class="text-xs font-semibold text-gray-700">入住人 {{ idx + 1 }}</span>
                <button
                  v-if="checkInModal.tenants.length > 1"
                  type="button"
                  class="text-xs text-danger hover:underline"
                  @click="removeCheckInTenant(idx)"
                >
                  移除
                </button>
              </div>
              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-xs text-gray-600 mb-0.5">姓名</label>
                  <input v-model.trim="t.name" placeholder="选填" class="w-full px-2.5 py-1.5 rounded-lg border border-gray-300 bg-white text-sm" />
                </div>
                <div>
                  <label class="block text-xs text-gray-600 mb-0.5">联系电话</label>
                  <input v-model.trim="t.phone" type="tel" placeholder="选填" class="w-full px-2.5 py-1.5 rounded-lg border border-gray-300 bg-white text-sm" />
                </div>
              </div>
              <div>
                <label class="block text-xs text-gray-600 mb-0.5">身份证号（脱敏展示）</label>
                <input v-model.trim="t.id_card" placeholder="选填，输入身份证号" class="w-full px-2.5 py-1.5 rounded-lg border border-gray-300 bg-white text-sm font-mono" />
              </div>
            </div>
          </div>
          <div class="flex justify-end gap-2 pt-2">
            <button type="button" class="px-4 py-2 rounded-lg border border-gray-300" :disabled="checkInModal.submitting" @click="checkInModal.open = false">取消</button>
            <button type="submit" class="px-5 py-2 rounded-lg bg-brand text-white font-semibold disabled:opacity-50" :disabled="checkInModal.submitting">
              {{ checkInModal.submitting ? '提交中...' : '确认入住' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- Modal: Check-Out (Post-paid with [0元]/[半月]/[整月] chips) -->
    <div v-if="checkOutModal.open" class="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" @click.self="checkOutModal.open = false">
      <div class="bg-white rounded-2xl max-w-lg w-full p-6 space-y-4 shadow-xl max-h-[90vh] overflow-y-auto">
        <h3 class="text-lg font-bold text-danger">退租结算 - {{ checkOutModal.room?.room_number }} 房</h3>
        <form class="space-y-3" @submit.prevent="submitCheckOut">
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-sm font-medium mb-1">退租日期*</label>
              <input v-model="checkOutModal.end_date" type="date" required class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
            </div>
            <div>
              <label class="block text-sm font-medium mb-1">本期结算租金（元）</label>
              <input v-model="checkOutModal.rent" type="text" inputmode="decimal" class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
            </div>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-xs text-gray-600">快捷填入本期租金：</span>
            <button type="button" class="px-3 py-1 rounded-full text-xs border border-brand text-brand bg-brand-soft" @click="checkOutModal.rent = '0'">0元</button>
            <button type="button" class="px-3 py-1 rounded-full text-xs border border-brand text-brand bg-brand-soft" @click="setCheckOutHalfRent">半月</button>
            <button type="button" class="px-3 py-1 rounded-full text-xs border border-brand text-brand bg-brand-soft" @click="setCheckOutFullRent">整月</button>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-sm font-medium mb-1">退租最终水表（上次 {{ formatReadingX10(checkOutModal.room?.last_water_reading_x10) }}）</label>
              <input v-model="checkOutModal.final_water" type="text" inputmode="decimal" required class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
            </div>
            <div>
              <label class="block text-sm font-medium mb-1">退租最终电表（上次 {{ formatReadingX10(checkOutModal.room?.last_electricity_reading_x10) }}）</label>
              <input v-model="checkOutModal.final_elec" type="text" inputmode="decimal" required class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
            </div>
          </div>
          <div>
            <label class="block text-sm font-medium mb-1">
              押金退还/扣款调整（元，负数表示退给租户，已交押金 {{ formatMoneyCents(checkOutModal.room?.active_lease?.deposit_cents || 0, false) }}）
            </label>
            <input v-model="checkOutModal.adjustment" type="text" inputmode="decimal" placeholder="例如 -500 表示退还 500 元押金" class="w-full px-3 py-2.5 rounded-lg border border-gray-300 tap-target" />
          </div>
          <label class="flex items-center gap-2 text-sm cursor-pointer">
            <input v-model="checkOutModal.is_paid" type="checkbox" class="w-4 h-4" />
            <span>退租结算已当场结清</span>
          </label>
          <div class="flex justify-end gap-2 pt-2">
            <button type="button" class="px-4 py-2 rounded-lg border border-gray-300" :disabled="checkOutModal.submitting" @click="checkOutModal.open = false">取消</button>
            <button type="submit" class="px-5 py-2 rounded-lg bg-danger text-white font-semibold disabled:opacity-50" :disabled="checkOutModal.submitting">
              {{ checkOutModal.submitting ? '结算中...' : '确认退租结算' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- Drawer: Room Details, Edit Lease, Masked ID Card, 6-Month History & Logs -->
    <div v-if="drawer.open" class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-[2px] flex justify-end" @click.self="drawer.open = false">
      <div class="bg-white w-full max-w-xl h-full overflow-y-auto shadow-2xl flex flex-col">
        <div class="sticky top-0 z-10 bg-white/95 backdrop-blur-sm flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div class="flex items-center gap-2.5">
            <span class="px-2.5 py-1 rounded-xl bg-brand-soft text-brand font-bold text-lg tabular-nums">
              {{ drawer.data?.room?.room_number || '--' }}
            </span>
            <h3 class="text-lg font-bold text-ink">房详情与走势</h3>
          </div>
          <button type="button" class="ui-btn-secondary px-3.5 py-1.5 text-sm" @click="drawer.open = false">关闭</button>
        </div>

        <div class="p-5 space-y-5 flex-1">
        <div v-if="drawer.loading" class="py-10 text-center text-slate-600">加载中...</div>
        <template v-else-if="drawer.data">
          <!-- Active Lease Info + Edit -->
          <div v-if="drawer.data.room.active_lease" class="space-y-3 bg-slate-50/90 p-4 rounded-2xl border border-slate-200/90">
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                <span class="font-bold text-base">当前租户档案</span>
                <span
                  v-if="drawer.data.room.active_lease.tenants?.length"
                  class="px-2 py-0.5 text-xs rounded-full bg-blue-50 text-brand font-semibold"
                >
                  共 {{ drawer.data.room.active_lease.tenants.length }} 人
                </span>
                <button
                  v-if="drawer.data.room.active_lease.has_id_card && !drawer.idCardsRevealed"
                  type="button"
                  class="px-2 py-0.5 text-xs rounded border border-brand text-brand bg-white hover:bg-blue-50"
                  @click="revealIdCard(drawer.data.room.active_lease.id)"
                >
                  展开身份证原值
                </button>
              </div>
              <span class="text-xs text-slate-600">起租：{{ drawer.data.room.active_lease.start_date }}</span>
            </div>

            <div v-if="drawer.data.room.active_lease.tenants?.length" class="space-y-2">
              <div
                v-for="(t, idx) in drawer.data.room.active_lease.tenants"
                :key="t.uid"
                class="bg-white rounded-lg border border-gray-200 px-3 py-2 text-sm space-y-1"
              >
                <div class="flex items-center justify-between gap-2">
                  <div>
                    <span class="text-xs text-slate-600 mr-1.5">#{{ idx + 1 }}</span>
                    <strong>{{ t.name || '未填姓名' }}</strong>
                  </div>
                  <div>
                    <span class="text-xs text-slate-600">电话：</span>
                    <a v-if="t.phone" :href="`tel:${t.phone}`" class="text-brand font-bold underline">
                      {{ t.phone }}
                    </a>
                    <span v-else class="text-slate-600">未填</span>
                  </div>
                </div>
                <div class="text-xs text-gray-600 flex items-center gap-1.5">
                  <span>身份证：</span>
                  <span class="font-mono text-gray-800">
                    {{ drawer.revealedIdMap[t.uid] || t.id_card_masked || '未登记' }}
                  </span>
                </div>
              </div>
            </div>
            <div v-else class="text-sm text-slate-600">暂未登记入住人信息，可在下方直接添加。</div>

            <form class="pt-3 border-t border-gray-200 space-y-3" @submit.prevent="submitLeaseEdit">
              <div class="flex items-center justify-between">
                <div class="text-sm font-semibold text-ink">编辑租户信息与租金/杂费</div>
                <button
                  type="button"
                  class="px-2.5 py-1 rounded-lg border border-brand text-brand text-xs font-medium bg-white hover:bg-blue-50"
                  @click="addLeaseEditTenant"
                >
                  + 添加同住人
                </button>
              </div>

              <div class="space-y-2.5">
                <div
                  v-for="(t, idx) in leaseEdit.tenants"
                  :key="t._key"
                  class="p-3 rounded-lg border border-gray-200 bg-white space-y-2"
                >
                  <div class="flex items-center justify-between">
                    <span class="text-xs font-semibold text-gray-700">入住人 {{ idx + 1 }}</span>
                    <button
                      v-if="leaseEdit.tenants.length > 1"
                      type="button"
                      class="text-xs text-danger hover:underline"
                      @click="removeLeaseEditTenant(idx)"
                    >
                      移除
                    </button>
                  </div>
                  <div class="grid grid-cols-2 gap-2">
                    <div>
                      <label class="block text-xs text-gray-600">姓名</label>
                      <input v-model.trim="t.name" placeholder="选填" class="w-full px-2.5 py-1.5 rounded border border-gray-300 bg-white text-sm" />
                    </div>
                    <div>
                      <label class="block text-xs text-gray-600">联系电话</label>
                      <input v-model.trim="t.phone" type="tel" placeholder="选填" class="w-full px-2.5 py-1.5 rounded border border-gray-300 bg-white text-sm" />
                    </div>
                    <div class="col-span-2">
                      <label class="block text-xs text-gray-600">身份证号</label>
                      <input
                        v-model.trim="t.id_card"
                        :placeholder="
                          t.has_id_card && !t.id_card_revealed
                            ? '已登记，留空保持不变（点上方“展开身份证原值”可回填修改）'
                            : '选填，输入身份证号'
                        "
                        class="w-full px-2.5 py-1.5 rounded border border-gray-300 bg-white text-sm font-mono"
                      />
                    </div>
                  </div>
                </div>
              </div>

              <div class="grid grid-cols-2 gap-2 pt-1">
                <div>
                  <label class="block text-xs text-gray-600">月租金（元）</label>
                  <input v-model="leaseEdit.rent" class="w-full px-2.5 py-1.5 rounded border border-gray-300 bg-white" />
                </div>
                <div>
                  <label class="block text-xs text-gray-600">押金（元）</label>
                  <input v-model="leaseEdit.deposit" class="w-full px-2.5 py-1.5 rounded border border-gray-300 bg-white" />
                </div>
              </div>
              <div v-if="selectedBuilding?.enabled_fee_names?.length" class="grid grid-cols-3 gap-2">
                <div v-for="fname in selectedBuilding.enabled_fee_names" :key="fname">
                  <label class="block text-xs text-gray-600">{{ fname }}（元）</label>
                  <input v-model="leaseEdit.fees[fname]" class="w-full px-2.5 py-1.5 rounded border border-gray-300 bg-white" />
                </div>
              </div>
              <button type="submit" class="px-5 py-2 rounded-lg bg-brand text-white text-sm font-medium disabled:opacity-50" :disabled="leaseEdit.submitting">
                {{ leaseEdit.submitting ? '保存中...' : '保存' }}
              </button>
            </form>
          </div>

          <!-- Recent Bills -->
          <div>
            <h4 class="font-bold text-base mb-2">近期水电与账单走势（最近 {{ drawer.data.bills.length }} 期）</h4>
            <div v-if="drawer.data.bills.length === 0" class="text-sm text-slate-600">暂无历史账单</div>
            <div v-else class="overflow-x-auto border border-gray-200 rounded-lg">
              <table class="w-full text-xs text-left border-collapse">
                <thead>
                  <tr class="bg-gray-50 border-b border-gray-200">
                    <th class="p-2">月份</th>
                    <th class="p-2">水读数/量</th>
                    <th class="p-2">电读数/量</th>
                    <th class="p-2">合计</th>
                    <th class="p-2">状态</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-gray-100">
                  <tr v-for="b in drawer.data.bills" :key="b.id">
                    <td class="p-2 font-semibold">
                      {{ b.year }}.{{ b.month }}
                      <span v-if="b.bill_type === 'checkout'" class="text-danger">[退租]</span>
                    </td>
                    <td class="p-2 font-mono">{{ formatReadingX10(b.water_end_x10) }} ({{ formatReadingX10(b.water_usage_x10) }})</td>
                    <td class="p-2 font-mono">{{ formatReadingX10(b.elec_end_x10) }} ({{ formatReadingX10(b.elec_usage_x10) }})</td>
                    <td class="p-2.5 font-semibold tabular-nums" :class="isNegativeMoney(b.total_cents, selectedBuilding?.display_round_to_yuan) ? 'money-negative' : ''">
                      {{ formatMoneyCents(b.total_cents, selectedBuilding?.display_round_to_yuan) }}
                    </td>
                    <td class="p-2.5">
                      <span
                        class="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                        :class="b.is_paid ? 'bg-emerald-50 text-ok' : 'bg-red-50 text-danger'"
                      >
                        {{ b.is_paid ? '已收' : '未收' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- Room Recent Audit Logs -->
          <div>
            <h4 class="font-bold text-base mb-2 text-ink">本房最近操作记录</h4>
            <div v-if="drawer.data.recent_logs.length === 0" class="text-sm text-slate-600">暂无记录</div>
            <ul v-else class="space-y-2 text-xs">
              <li v-for="lg in drawer.data.recent_logs" :key="lg.id" class="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 flex flex-wrap items-center gap-x-2 gap-y-1">
                <span class="px-2 py-0.5 rounded-md bg-brand-soft text-brand font-semibold">{{ lg.user_display_name }}</span>
                <span class="text-slate-600 tabular-nums">{{ formatLocalDateTime(lg.created_at) }}</span>
                <span class="text-ink">{{ lg.summary }}</span>
              </li>
            </ul>
          </div>
        </template>
        </div>
      </div>
    </div>

    <!-- Modal: Admin-only Soft Delete Confirmation (hides from UI completely, retains DB records) -->
    <div
      v-if="deleteModal.open"
      class="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-[2px] flex items-center justify-center p-4"
      @click.self="deleteModal.open = false"
    >
      <div class="bg-white rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl border border-slate-200">
        <h3 class="text-lg font-bold text-danger">
          确认删除{{ deleteModal.kind === 'building' ? '楼栋' : '房间' }}
        </h3>
        <p class="text-base text-ink leading-relaxed">
          确定要删除{{ deleteModal.kind === 'building' ? `楼栋「${deleteModal.label}」` : `房间 ${deleteModal.label}` }}吗？
        </p>
        <div class="p-3 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-700 leading-relaxed">
          <template v-if="deleteModal.mode === 'archive_as_delete'">
            删除后该{{ deleteModal.kind === 'building' ? '楼栋' : '房间' }}将从列表中移除，历史收租账单仍会安全保留。如需恢复，请联系管理员。
          </template>
          <template v-else>
            删除后将从前端页面（含「显示已归档」）<strong>完全隐藏</strong>并自动释放原{{ deleteModal.kind === 'building' ? '楼栋名称' : '房号' }}；数据库中的历史账单与操作记录<strong>不会清空</strong>，仍完整留存备查。
          </template>
        </div>
        <div class="flex justify-end gap-2.5 pt-1">
          <button type="button" class="ui-btn-secondary px-4 py-2" @click="deleteModal.open = false">取消</button>
          <button
            type="button"
            :disabled="deleteModal.submitting"
            class="px-5 py-2 rounded-xl bg-danger hover:bg-rose-700 text-white font-semibold shadow-sm disabled:opacity-50 transition-colors"
            @click="confirmSoftDelete"
          >
            {{ deleteModal.submitting ? '正在删除...' : '确认删除' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { apiRequest, authState } from '@/api/client'
import { pickInitialBuilding, saveSelectedBuildingId } from '@/utils/userPrefs'
import {
  formatLocalDateTime,
  formatMoneyCents,
  formatReadingX10,
  getLocalTodayIso,
  isNegativeMoney,
  isValidNumberInput,
  parseReadingToX10,
  parseYuanToCents,
} from '@/utils/format'

const isAdmin = computed(() => authState.user?.role === 'admin')
const now = new Date()
const currentYear = now.getFullYear()
const currentMonth = now.getMonth() + 1

const buildings = ref([])
const selectedBuildingId = ref(null)
const rooms = ref([])
const loadingRooms = ref(false)
const showArchived = ref(false)
const viewMode = ref('cards')
const selectedFloor = ref('')
const statusFilter = ref('')
const searchQuery = ref('')

const notice = ref('')
const noticeType = ref('ok')

const selectedBuilding = computed(() => buildings.value.find((b) => b.id === selectedBuildingId.value) || null)

const floors = computed(() => {
  const set = new Set(rooms.value.map((r) => r.floor))
  return Array.from(set).sort((a, b) => a - b)
})

const filteredRooms = computed(() => {
  const q = searchQuery.value.toLowerCase()
  return rooms.value.filter((r) => {
    if (selectedFloor.value !== '' && r.floor !== selectedFloor.value) return false
    if (statusFilter.value && r.status !== statusFilter.value) return false
    if (q) {
      const rn = r.room_number.toLowerCase().includes(q)
      const tn = (r.active_lease?.tenant_name || '').toLowerCase().includes(q)
      const tp = (r.active_lease?.tenant_phone || '').toLowerCase().includes(q)
      const anyTenant = (r.active_lease?.tenants || []).some(
        (t) => (t.name || '').toLowerCase().includes(q) || (t.phone || '').toLowerCase().includes(q)
      )
      if (!rn && !tn && !tp && !anyTenant) return false
    }
    return true
  })
})

function showMsg(msg, type = 'ok') {
  notice.value = msg
  noticeType.value = type
}

async function loadBuildings() {
  try {
    buildings.value = await apiRequest(`/api/v1/buildings?include_archived=${showArchived.value}`)
    if (buildings.value.length > 0) {
      const picked = pickInitialBuilding(buildings.value, authState.user?.id, selectedBuildingId.value)
      selectedBuildingId.value = picked ? picked.id : buildings.value[0].id
      await loadRooms()
    } else {
      selectedBuildingId.value = null
      rooms.value = []
    }
  } catch (err) {
    showMsg(err.detail || '加载楼栋失败', 'error')
  }
}

async function loadRooms() {
  if (!selectedBuildingId.value) return
  loadingRooms.value = true
  try {
    rooms.value = await apiRequest(
      `/api/v1/buildings/${selectedBuildingId.value}/rooms?include_archived=${showArchived.value}`
    )
  } catch (err) {
    showMsg(err.detail || '加载房间失败', 'error')
  } finally {
    loadingRooms.value = false
  }
}

function selectBuilding(b) {
  selectedBuildingId.value = b.id
  saveSelectedBuildingId(authState.user?.id, b.id)
  selectedFloor.value = ''
  loadRooms()
}

// Drag-and-drop building reorder
const draggingBuildingId = ref(null)
const dragOverBuildingId = ref(null)

function onBuildingDragStart(ev, b) {
  draggingBuildingId.value = b.id
  if (ev.dataTransfer) {
    ev.dataTransfer.effectAllowed = 'move'
    ev.dataTransfer.setData('text/plain', String(b.id))
  }
}

function onBuildingDragOver(b) {
  if (draggingBuildingId.value !== null && draggingBuildingId.value !== b.id) {
    dragOverBuildingId.value = b.id
  }
}

function onBuildingDragLeave(b) {
  if (dragOverBuildingId.value === b.id) {
    dragOverBuildingId.value = null
  }
}

function onBuildingDragEnd() {
  draggingBuildingId.value = null
  dragOverBuildingId.value = null
}

async function onBuildingDrop(target) {
  const fromId = draggingBuildingId.value
  draggingBuildingId.value = null
  dragOverBuildingId.value = null
  if (fromId === null || fromId === target.id) return

  const list = [...buildings.value]
  const fromIdx = list.findIndex((x) => x.id === fromId)
  const toIdx = list.findIndex((x) => x.id === target.id)
  if (fromIdx < 0 || toIdx < 0) return

  const [moved] = list.splice(fromIdx, 1)
  list.splice(toIdx, 0, moved)
  buildings.value = list

  try {
    await apiRequest('/api/v1/buildings/reorder', {
      method: 'POST',
      body: { building_ids: list.map((x) => x.id) },
    })
    showMsg('已保存楼栋排列顺序')
  } catch (err) {
    showMsg(err.detail || '保存楼栋顺序失败', 'error')
    await loadBuildings()
  }
}

// Delete confirmation modal (admin soft-delete OR family archive-as-delete)
const deleteModal = reactive({
  open: false,
  mode: 'soft_delete', // 'soft_delete' | 'archive_as_delete'
  kind: 'building',
  id: null,
  label: '',
  submitting: false,
})

function askSoftDelete(kind, item) {
  deleteModal.mode = 'soft_delete'
  deleteModal.kind = kind
  deleteModal.id = item.id
  deleteModal.label = kind === 'building' ? item.name : item.room_number
  deleteModal.submitting = false
  deleteModal.open = true
}

function askArchiveAsDelete(kind, item) {
  deleteModal.mode = 'archive_as_delete'
  deleteModal.kind = kind
  deleteModal.id = item.id
  deleteModal.label = kind === 'building' ? item.name : item.room_number
  deleteModal.submitting = false
  deleteModal.open = true
}

async function confirmSoftDelete() {
  if (!deleteModal.id) return
  deleteModal.submitting = true
  try {
    if (deleteModal.mode === 'archive_as_delete') {
      const endpoint =
        deleteModal.kind === 'building'
          ? `/api/v1/buildings/${deleteModal.id}/archive`
          : `/api/v1/rooms/${deleteModal.id}/archive`
      await apiRequest(endpoint, { method: 'PATCH', body: { is_archived: true } })
      deleteModal.open = false
      showMsg(
        deleteModal.kind === 'building'
          ? `已删除楼栋「${deleteModal.label}」`
          : `已删除房间 ${deleteModal.label}`
      )
    } else {
      const endpoint =
        deleteModal.kind === 'building'
          ? `/api/v1/buildings/${deleteModal.id}`
          : `/api/v1/rooms/${deleteModal.id}`
      const res = await apiRequest(endpoint, { method: 'DELETE' })
      deleteModal.open = false
      showMsg(res.message || '已从前端隐藏删除，数据库历史记录已留存')
    }
    await loadBuildings()
  } catch (err) {
    showMsg(err.detail || '删除失败', 'error')
  } finally {
    deleteModal.submitting = false
  }
}

// Building Modal
const buildingModal = reactive({
  open: false,
  submitting: false,
  id: null,
  mode: 'manual',
  name: '',
  waterRate: '5',
  elecRate: '1.2',
  feeNamesText: '卫生费,网络费,电梯费',
  syncCurrentMonthUnpaid: true,
})

const importBuild = reactive({
  file: null,
  parsing: false,
  committing: false,
  preview: null,
  buildingName: '',
  selectedSheets: [],
  conflictMode: 'skip',
  errorMsg: '',
})

const importBuildingNameExists = computed(() => {
  const n = (importBuild.buildingName || '').trim()
  if (!n) return false
  return buildings.value.some((b) => b.name === n)
})

function resetImportBuild() {
  importBuild.file = null
  importBuild.parsing = false
  importBuild.committing = false
  importBuild.preview = null
  importBuild.buildingName = ''
  importBuild.selectedSheets = []
  importBuild.conflictMode = 'skip'
  importBuild.errorMsg = ''
}

function openBuildingModal(b) {
  buildingModal.open = true
  resetImportBuild()
  if (b) {
    buildingModal.id = b.id
    buildingModal.mode = 'manual'
    buildingModal.name = b.name
    buildingModal.waterRate = String(b.default_water_rate_cents / 100)
    buildingModal.elecRate = String(b.default_electricity_rate_cents / 100)
    buildingModal.feeNamesText = (b.enabled_fee_names || []).join(',')
    buildingModal.syncCurrentMonthUnpaid = true
  } else {
    buildingModal.id = null
    buildingModal.mode = 'manual'
    buildingModal.name = ''
    buildingModal.waterRate = '5'
    buildingModal.elecRate = '1.2'
    buildingModal.feeNamesText = '卫生费,网络费,电梯费'
    buildingModal.syncCurrentMonthUnpaid = true
  }
}

async function handleBuildingExcelSelected(ev) {
  const file = ev.target.files?.[0]
  ev.target.value = ''
  if (!file) return
  importBuild.file = file
  importBuild.preview = null
  importBuild.errorMsg = ''
  importBuild.parsing = true
  try {
    const fd = new FormData()
    fd.append('file', file)
    const data = await apiRequest('/api/v1/excel/migrate-preview', { method: 'POST', body: fd })
    importBuild.preview = data
    importBuild.buildingName = data.building_name || ''
    importBuild.selectedSheets = (data.sheets || [])
      .filter((s) => s.default_selected)
      .map((s) => s.sheet_name)
  } catch (err) {
    importBuild.errorMsg = err.detail || '解析 Excel 账本失败'
  } finally {
    importBuild.parsing = false
  }
}

async function submitBuildingExcelImport() {
  if (!importBuild.file || !importBuild.buildingName || importBuild.selectedSheets.length === 0) return
  importBuild.committing = true
  importBuild.errorMsg = ''
  try {
    const fd = new FormData()
    fd.append('file', importBuild.file)
    fd.append('selected_sheets', JSON.stringify(importBuild.selectedSheets))
    fd.append('conflict_mode', importBuild.conflictMode)
    fd.append('building_name', importBuild.buildingName.trim())
    const res = await apiRequest('/api/v1/excel/migrate-commit', { method: 'POST', body: fd })
    buildingModal.open = false
    selectedBuildingId.value = res.building_id
    showMsg(
      `已通过 Excel 一键创建/导入楼栋「${res.building_name}」：导入 ${res.imported_months} 个月，共 ${res.imported_bills} 条记录`
    )
    await loadBuildings()
  } catch (err) {
    importBuild.errorMsg = err.detail || '导入建楼失败'
  } finally {
    importBuild.committing = false
  }
}

async function submitBuilding() {
  if (buildingModal.submitting) return
  if (!isValidNumberInput(buildingModal.waterRate, { allowNegative: false, allowEmpty: false })) {
    showMsg('水费单价必须是有效非负数字', 'error')
    return
  }
  if (!isValidNumberInput(buildingModal.elecRate, { allowNegative: false, allowEmpty: false })) {
    showMsg('电费单价必须是有效非负数字', 'error')
    return
  }
  const feeNames = buildingModal.feeNamesText
    .split(/[,，、]/)
    .map((s) => s.trim())
    .filter(Boolean)
  const payload = {
    name: buildingModal.name,
    default_water_rate_cents: parseYuanToCents(buildingModal.waterRate),
    default_electricity_rate_cents: parseYuanToCents(buildingModal.elecRate),
    enabled_fee_names: feeNames,
  }
  buildingModal.submitting = true
  try {
    if (buildingModal.id) {
      payload.sync_current_month_unpaid = buildingModal.syncCurrentMonthUnpaid
      const res = await apiRequest(`/api/v1/buildings/${buildingModal.id}`, { method: 'PUT', body: payload })
      showMsg(
        res.synced_unpaid_bills_count > 0
          ? `已保存楼栋配置，并同步更新了本月 ${res.synced_unpaid_bills_count} 户未收房间单价`
          : '已保存楼栋配置'
      )
    } else {
      const created = await apiRequest('/api/v1/buildings', { method: 'POST', body: payload })
      selectedBuildingId.value = created.id
      saveSelectedBuildingId(authState.user?.id, created.id)
      showMsg(`已新建楼栋「${created.name}」`)
    }
    buildingModal.open = false
    await loadBuildings()
  } catch (err) {
    showMsg(err.detail || '保存楼栋失败', 'error')
  } finally {
    buildingModal.submitting = false
  }
}

async function toggleArchiveBuilding(b) {
  try {
    const res = await apiRequest(`/api/v1/buildings/${b.id}/archive`, {
      method: 'PATCH',
      body: { is_archived: !b.is_archived },
    })
    if (!b.is_archived) {
      showMsg(`已归档隐藏楼栋，原名称「${b.name}」已自动释放（历史记录更名为「${res.name}」）`)
    } else {
      showMsg(`已恢复显示楼栋「${res.name}」`)
    }
    await loadBuildings()
  } catch (err) {
    showMsg(err.detail || '操作失败', 'error')
  }
}

async function toggleArchiveRoom(r) {
  try {
    await apiRequest(`/api/v1/rooms/${r.id}/archive`, {
      method: 'PATCH',
      body: { is_archived: !r.is_archived },
    })
    showMsg(`${r.is_archived ? '已恢复' : '已归档隐藏'}房间 ${r.room_number}`)
    await loadBuildings()
  } catch (err) {
    showMsg(err.detail || '操作失败', 'error')
  }
}

// Batch Create Rooms Modal
const batchModal = reactive({
  open: false,
  submitting: false,
  floorStart: 2,
  floorEnd: 6,
  unitStart: 1,
  unitEnd: 10,
  excludeFloor4: false,
  excludeUnit4: true,
  candidates: [],
  selected: new Set(),
})

function openBatchModal() {
  batchModal.open = true
  regenerateBatchPreview()
}

function regenerateBatchPreview() {
  const list = []
  for (let f = batchModal.floorStart; f <= batchModal.floorEnd; f++) {
    if (batchModal.excludeFloor4 && String(f).includes('4')) continue
    for (let u = batchModal.unitStart; u <= batchModal.unitEnd; u++) {
      if (batchModal.excludeUnit4 && u % 10 === 4) continue
      list.push(`${f}${String(u).padStart(2, '0')}`)
    }
  }
  batchModal.candidates = list
  batchModal.selected = new Set(list)
}

function toggleBatchRoom(rn) {
  const next = new Set(batchModal.selected)
  if (next.has(rn)) next.delete(rn)
  else next.add(rn)
  batchModal.selected = next
}

async function submitBatchRooms() {
  if (batchModal.submitting || batchModal.selected.size === 0) return
  batchModal.submitting = true
  try {
    const res = await apiRequest('/api/v1/rooms/batch', {
      method: 'POST',
      body: {
        building_id: selectedBuildingId.value,
        room_numbers: Array.from(batchModal.selected),
      },
    })
    batchModal.open = false
    showMsg(`批量建房完成：新建 ${res.created_count} 间` + (res.skipped_room_numbers.length ? `，跳过已存在 ${res.skipped_room_numbers.length} 间` : ''))
    await loadBuildings()
  } catch (err) {
    showMsg(err.detail || '批量建房失败', 'error')
  } finally {
    batchModal.submitting = false
  }
}

// Check-In Modal
const checkInModal = reactive({
  open: false,
  submitting: false,
  room: null,
  rent: '',
  deposit: '',
  start_date: getLocalTodayIso(),
  initial_water: '0',
  initial_elec: '0',
  tenants: [{ name: '', phone: '', id_card: '' }],
  fees: {},
})

function addCheckInTenant() {
  checkInModal.tenants.push({ name: '', phone: '', id_card: '' })
}

function removeCheckInTenant(idx) {
  if (checkInModal.tenants.length > 1) {
    checkInModal.tenants.splice(idx, 1)
  }
}

function openCheckInModal(r) {
  checkInModal.open = true
  checkInModal.submitting = false
  checkInModal.room = r
  checkInModal.rent = ''
  checkInModal.deposit = ''
  checkInModal.start_date = getLocalTodayIso()
  checkInModal.initial_water = r.last_water_reading_x10 !== null ? formatReadingX10(r.last_water_reading_x10) : '0'
  checkInModal.initial_elec = r.last_electricity_reading_x10 !== null ? formatReadingX10(r.last_electricity_reading_x10) : '0'
  checkInModal.tenants = [{ name: '', phone: '', id_card: '' }]
  checkInModal.fees = {}
  for (const fn of selectedBuilding.value?.enabled_fee_names || []) {
    checkInModal.fees[fn] = ''
  }
}

async function submitCheckIn() {
  if (checkInModal.submitting) return
  if (!isValidNumberInput(checkInModal.rent, { allowNegative: false, allowEmpty: false })) {
    showMsg('月租金必须是有效非负数字', 'error')
    return
  }
  if (!isValidNumberInput(checkInModal.deposit, { allowNegative: false, allowEmpty: true })) {
    showMsg('押金必须是有效非负数字', 'error')
    return
  }
  if (!isValidNumberInput(checkInModal.initial_water, { allowNegative: false, allowEmpty: false })) {
    showMsg('入住水表底数必须是有效非负数字', 'error')
    return
  }
  if (!isValidNumberInput(checkInModal.initial_elec, { allowNegative: false, allowEmpty: false })) {
    showMsg('入住电表底数必须是有效非负数字', 'error')
    return
  }
  const fixedFees = {}
  for (const [k, v] of Object.entries(checkInModal.fees)) {
    if (!isValidNumberInput(v, { allowNegative: false, allowEmpty: true })) {
      showMsg(`${k} 必须是有效非负数字`, 'error')
      return
    }
    const cents = parseYuanToCents(v)
    if (cents > 0) fixedFees[k] = cents
  }
  const tenantsPayload = checkInModal.tenants
    .filter((t) => t.name || t.phone || t.id_card)
    .map((t) => ({
      name: t.name || null,
      phone: t.phone || null,
      id_card: t.id_card || null,
    }))
  checkInModal.submitting = true
  try {
    await apiRequest('/api/v1/leases/check-in', {
      method: 'POST',
      body: {
        room_id: checkInModal.room.id,
        tenants: tenantsPayload,
        rent_cents: parseYuanToCents(checkInModal.rent),
        deposit_cents: parseYuanToCents(checkInModal.deposit),
        fixed_fees: fixedFees,
        initial_water_reading_x10: parseReadingToX10(checkInModal.initial_water) ?? 0,
        initial_elec_reading_x10: parseReadingToX10(checkInModal.initial_elec) ?? 0,
        start_date: checkInModal.start_date,
      },
    })
    checkInModal.open = false
    showMsg(`已为 ${checkInModal.room.room_number} 房办理入住`)
    await loadBuildings()
  } catch (err) {
    showMsg(err.detail || '办理入住失败', 'error')
  } finally {
    checkInModal.submitting = false
  }
}

// Check-Out Modal
const checkOutModal = reactive({
  open: false,
  submitting: false,
  room: null,
  end_date: getLocalTodayIso(),
  rent: '0',
  final_water: '',
  final_elec: '',
  adjustment: '0',
  is_paid: true,
})

function openCheckOutModal(r) {
  checkOutModal.open = true
  checkOutModal.submitting = false
  checkOutModal.room = r
  checkOutModal.end_date = getLocalTodayIso()
  checkOutModal.rent = '0'
  checkOutModal.final_water = r.last_water_reading_x10 !== null ? formatReadingX10(r.last_water_reading_x10) : ''
  checkOutModal.final_elec = r.last_electricity_reading_x10 !== null ? formatReadingX10(r.last_electricity_reading_x10) : ''
  const dep = r.active_lease?.deposit_cents || 0
  checkOutModal.adjustment = dep > 0 ? String(-(dep / 100)) : '0'
  checkOutModal.is_paid = true
}

function setCheckOutHalfRent() {
  const full = checkOutModal.room?.active_lease?.rent_cents || 0
  checkOutModal.rent = String(Math.round(full / 2) / 100)
}

function setCheckOutFullRent() {
  const full = checkOutModal.room?.active_lease?.rent_cents || 0
  checkOutModal.rent = String(full / 100)
}

async function submitCheckOut() {
  const leaseId = checkOutModal.room?.active_lease?.id
  if (!leaseId || checkOutModal.submitting) return
  if (!isValidNumberInput(checkOutModal.rent, { allowNegative: false, allowEmpty: true })) {
    showMsg('本期结算租金必须是有效非负数字', 'error')
    return
  }
  if (!isValidNumberInput(checkOutModal.final_water, { allowNegative: false, allowEmpty: false })) {
    showMsg('退租最终水表必须是有效非负数字', 'error')
    return
  }
  if (!isValidNumberInput(checkOutModal.final_elec, { allowNegative: false, allowEmpty: false })) {
    showMsg('退租最终电表必须是有效非负数字', 'error')
    return
  }
  if (!isValidNumberInput(checkOutModal.adjustment, { allowNegative: true, allowEmpty: true })) {
    showMsg('押金退还/扣款调整必须是有效数字', 'error')
    return
  }
  checkOutModal.submitting = true
  try {
    const res = await apiRequest(`/api/v1/leases/${leaseId}/check-out`, {
      method: 'POST',
      body: {
        end_date: checkOutModal.end_date,
        final_water_reading_x10: parseReadingToX10(checkOutModal.final_water) ?? 0,
        final_elec_reading_x10: parseReadingToX10(checkOutModal.final_elec) ?? 0,
        rent_cents: parseYuanToCents(checkOutModal.rent),
        adjustment_cents: parseYuanToCents(checkOutModal.adjustment),
        is_paid: checkOutModal.is_paid,
      },
    })
    checkOutModal.open = false
    showMsg(`已为 ${checkOutModal.room.room_number} 房办理退租结算，实结 ${formatMoneyCents(res.total_cents, false)} 元`)
    await loadBuildings()
  } catch (err) {
    showMsg(err.detail || '退租结算失败', 'error')
  } finally {
    checkOutModal.submitting = false
  }
}

// Room History Drawer
let tenantRowSeq = 1
function makeEditTenantRow(src = null) {
  return {
    _key: tenantRowSeq++,
    uid: src?.uid || '',
    name: src?.name || '',
    phone: src?.phone || '',
    id_card: '',
    has_id_card: Boolean(src?.has_id_card),
    id_card_revealed: false,
  }
}

const drawer = reactive({
  open: false,
  loading: false,
  data: null,
  idCardsRevealed: false,
  revealedIdMap: {},
})

const leaseEdit = reactive({
  id: null,
  submitting: false,
  version: 1,
  tenants: [],
  rent: '',
  deposit: '',
  fees: {},
})

function addLeaseEditTenant() {
  leaseEdit.tenants.push(makeEditTenantRow())
}

function removeLeaseEditTenant(idx) {
  if (leaseEdit.tenants.length > 1) {
    leaseEdit.tenants.splice(idx, 1)
  }
}

async function openRoomDrawer(r) {
  drawer.open = true
  drawer.loading = true
  drawer.data = null
  drawer.idCardsRevealed = false
  drawer.revealedIdMap = {}
  try {
    const data = await apiRequest(`/api/v1/rooms/${r.id}/history`)
    drawer.data = data
    const le = data.room.active_lease
    if (le) {
      leaseEdit.id = le.id
      leaseEdit.version = le.version
      const list = le.tenants && le.tenants.length > 0 ? le.tenants : []
      leaseEdit.tenants = list.length > 0 ? list.map((t) => makeEditTenantRow(t)) : [makeEditTenantRow()]
      leaseEdit.rent = String(le.rent_cents / 100)
      leaseEdit.deposit = String(le.deposit_cents / 100)
      leaseEdit.fees = {}
      for (const fn of selectedBuilding.value?.enabled_fee_names || []) {
        const c = le.fixed_fees?.[fn] || 0
        leaseEdit.fees[fn] = c ? String(c / 100) : ''
      }
    }
  } catch (err) {
    showMsg(err.detail || '加载房间详情失败', 'error')
  } finally {
    drawer.loading = false
  }
}

async function revealIdCard(leaseId) {
  try {
    const res = await apiRequest(`/api/v1/leases/${leaseId}/id-card`)
    const map = {}
    for (const t of res.tenants || []) {
      map[t.uid] = t.id_card || ''
    }
    drawer.revealedIdMap = map
    drawer.idCardsRevealed = true
    for (const row of leaseEdit.tenants) {
      if (row.uid && Object.prototype.hasOwnProperty.call(map, row.uid)) {
        row.id_card = map[row.uid]
        row.id_card_revealed = true
      }
    }
  } catch (err) {
    showMsg(err.detail || '获取身份证原值失败', 'error')
  }
}

async function submitLeaseEdit() {
  if (!leaseEdit.id || leaseEdit.submitting) return
  if (!isValidNumberInput(leaseEdit.rent, { allowNegative: false, allowEmpty: false })) {
    showMsg('月租金必须是有效非负数字', 'error')
    return
  }
  if (!isValidNumberInput(leaseEdit.deposit, { allowNegative: false, allowEmpty: true })) {
    showMsg('押金必须是有效非负数字', 'error')
    return
  }
  const fixedFees = {}
  for (const [k, v] of Object.entries(leaseEdit.fees)) {
    if (!isValidNumberInput(v, { allowNegative: false, allowEmpty: true })) {
      showMsg(`${k} 必须是有效非负数字`, 'error')
      return
    }
    const cents = parseYuanToCents(v)
    if (cents > 0) fixedFees[k] = cents
  }
  const tenantsPayload = leaseEdit.tenants
    .map((t) => {
      const keepExistingId = t.has_id_card && !t.id_card_revealed && t.id_card === ''
      return {
        uid: t.uid || null,
        name: t.name,
        phone: t.phone,
        id_card: keepExistingId ? null : t.id_card,
      }
    })
    .filter((t) => t.name || t.phone || t.id_card || t.id_card === null)
  leaseEdit.submitting = true
  try {
    await apiRequest(`/api/v1/leases/${leaseEdit.id}`, {
      method: 'PUT',
      body: {
        version: leaseEdit.version,
        tenants: tenantsPayload,
        rent_cents: parseYuanToCents(leaseEdit.rent),
        deposit_cents: parseYuanToCents(leaseEdit.deposit),
        fixed_fees: fixedFees,
        sync_unpaid_bills: true,
      },
    })
    showMsg('租约信息已更新')
    await loadRooms()
    if (drawer.data?.room) await openRoomDrawer(drawer.data.room)
  } catch (err) {
    showMsg(err.detail || '保存租约失败', 'error')
  } finally {
    leaseEdit.submitting = false
  }
}

onMounted(loadBuildings)
</script>
