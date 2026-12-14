<template>
  <div class="space-y-5">
    <div class="flex items-center justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold text-ink tracking-tight">系统设置</h1>
        <p class="text-sm text-slate-600 mt-0.5">
          当前登录：<span class="font-semibold text-ink">{{ authState.user?.display_name }}</span>（{{ isAdmin ? '系统管理员' : '家庭管理' }}）
        </p>
      </div>
      <RouterLink
        v-if="isMobile"
        to="/audit-logs"
        class="ui-btn-secondary px-3.5 py-2 text-sm"
      >
        查看操作记录
      </RouterLink>
    </div>

    <!-- Floating Viewport Toast (visible regardless of scroll position) -->
    <div
      v-if="notice"
      class="fixed top-4 left-1/2 -translate-x-1/2 z-[60] w-[calc(100%-2rem)] max-w-xl px-4 py-3 rounded-2xl border shadow-lg text-sm font-semibold flex items-center justify-between gap-3"
      :class="
        noticeType === 'error'
          ? 'bg-red-50 border-red-300 text-danger'
          : 'bg-emerald-50 border-emerald-300 text-ok'
      "
    >
      <span>{{ notice }}</span>
      <button type="button" class="text-xs underline shrink-0" @click="notice = ''">关闭</button>
    </div>

    <!-- Section 1: My Account Security (Visible to all roles) -->
    <section class="ui-card p-5 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-100">
        <div class="flex items-center gap-2.5">
          <span class="w-7 h-7 rounded-lg bg-brand-soft text-brand text-xs font-bold flex items-center justify-center">01</span>
          <h2 class="text-lg font-bold text-ink">我的账号安全</h2>
        </div>
        <button
          type="button"
          class="px-4 py-1.5 rounded-xl border border-red-200 text-danger hover:bg-red-50 text-sm font-semibold transition-colors"
          @click="handleLogout"
        >
          退出登录
        </button>
      </div>

      <form class="flex flex-col sm:flex-row sm:items-end gap-3" @submit.prevent="handleChangePassword">
        <div class="flex-1">
          <label class="block text-sm font-medium text-slate-700 mb-1">原密码</label>
          <input
            v-model="pwdForm.old_password"
            type="password"
            required
            placeholder="请输入当前密码"
            class="ui-input w-full px-3.5 py-2.5 tap-target"
          />
        </div>
        <div class="flex-1">
          <label class="block text-sm font-medium text-slate-700 mb-1">新密码（至少 6 位）</label>
          <input
            v-model="pwdForm.new_password"
            type="password"
            minlength="6"
            required
            placeholder="请输入新密码"
            class="ui-input w-full px-3.5 py-2.5 tap-target"
          />
        </div>
        <button
          type="submit"
          :disabled="changingPassword"
          class="ui-btn-primary px-6 py-2.5 shrink-0 whitespace-nowrap tap-target"
        >
          {{ changingPassword ? '修改中...' : '修改本人密码' }}
        </button>
      </form>
    </section>

    <!-- Section 2: Yearly Excel Export Fallback (Visible to all roles) -->
    <section class="ui-card p-5 space-y-3.5">
      <div class="flex items-center gap-2.5 pb-3 border-b border-slate-100">
        <span class="w-7 h-7 rounded-lg bg-emerald-50 text-ok text-xs font-bold flex items-center justify-center">02</span>
        <div>
          <h2 class="text-lg font-bold text-ink">全年 Excel 账本导出兜底</h2>
        </div>
      </div>
      <p class="text-sm text-slate-600">随时将整栋楼全年 12 个月数据导出为带完整公式的传统 Excel (.xlsx) 账本留存。</p>
      <div class="flex flex-wrap items-center gap-3">
        <select
          v-model="exportBuildingId"
          class="ui-input px-3.5 py-2.5 font-semibold tap-target"
        >
          <option value="">请选择楼栋</option>
          <option v-for="b in buildings" :key="b.id" :value="String(b.id)">{{ b.name }}</option>
        </select>
        <select
          v-model.number="exportYear"
          class="ui-input px-3 py-2.5 tap-target"
        >
          <option v-for="y in yearOptions" :key="y" :value="y">{{ y }}年</option>
        </select>
        <button
          type="button"
          :disabled="!exportBuildingId"
          class="ui-btn-primary px-5 py-2.5 tap-target"
          @click="handleYearlyExport"
        >
          导出全年 12 页 Excel
        </button>
      </div>
    </section>

    <!-- Admin-only sections -->
    <template v-if="isAdmin">
      <!-- Section 3: Family Member Accounts -->
      <section class="ui-card p-5 space-y-4">
        <div class="flex items-center justify-between pb-3 border-b border-slate-100">
          <div class="flex items-center gap-2.5">
            <span class="w-7 h-7 rounded-lg bg-brand-soft text-brand text-xs font-bold flex items-center justify-center">03</span>
            <h2 class="text-lg font-bold text-ink">家庭成员账号管理</h2>
          </div>
          <span class="text-xs px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 font-medium">仅管理员</span>
        </div>

        <div class="overflow-x-auto rounded-xl border border-slate-200">
          <table class="w-full text-left border-collapse">
            <thead>
              <tr class="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                <th class="py-2.5 px-3.5">显示名</th>
                <th class="py-2.5 px-3.5">登录名</th>
                <th class="py-2.5 px-3.5">角色</th>
                <th class="py-2.5 px-3.5">状态</th>
                <th class="py-2.5 px-3.5">操作</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 text-sm">
              <tr v-for="u in users" :key="u.id" class="hover:bg-slate-50/60">
                <td class="py-2.5 px-3.5 font-semibold text-ink">{{ u.display_name }}</td>
                <td class="py-2.5 px-3.5 font-mono text-slate-600">{{ u.username }}</td>
                <td class="py-2.5 px-3.5">
                  <span
                    class="px-2 py-0.5 rounded-md text-xs font-semibold"
                    :class="u.role === 'admin' ? 'bg-brand-soft text-brand' : 'bg-slate-100 text-slate-600'"
                  >
                    {{ u.role === 'admin' ? '系统管理员' : '家庭管理' }}
                  </span>
                </td>
                <td class="py-2.5 px-3.5">
                  <span
                    class="px-2.5 py-0.5 rounded-full text-xs font-semibold"
                    :class="u.is_active ? 'bg-emerald-50 text-ok' : 'bg-slate-200 text-slate-600'"
                  >
                    {{ u.is_active ? '启用中' : '已停用' }}
                  </span>
                </td>
                <td class="py-2.5 px-3.5 flex flex-wrap gap-2">
                  <button
                    type="button"
                    class="px-3 py-1 rounded-lg border border-slate-300 bg-white text-xs font-medium hover:bg-slate-50 transition-colors"
                    @click="openResetPwdModal(u)"
                  >
                    重置密码
                  </button>
                  <button
                    v-if="u.id !== authState.user?.id"
                    type="button"
                    class="px-3 py-1 rounded-lg border text-xs font-medium transition-colors"
                    :class="
                      u.is_active
                        ? 'border-red-200 text-danger bg-white hover:bg-red-50'
                        : 'border-green-200 text-ok bg-white hover:bg-green-50'
                    "
                    @click="handleToggleUserActive(u)"
                  >
                    {{ u.is_active ? '停用' : '启用' }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <form class="pt-3 border-t border-slate-100 grid grid-cols-1 sm:grid-cols-5 gap-3 items-end" @submit.prevent="handleCreateUser">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">显示名</label>
            <input v-model.trim="newUser.display_name" required placeholder="请输入显示名称" class="ui-input w-full px-3 py-2 tap-target" />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">登录名</label>
            <input v-model.trim="newUser.username" required placeholder="请输入登录用户名" class="ui-input w-full px-3 py-2 tap-target" />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">初始密码</label>
            <input v-model="newUser.password" type="password" minlength="6" required placeholder="至少 6 位" class="ui-input w-full px-3 py-2 tap-target" />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">角色</label>
            <select v-model="newUser.role" class="ui-input w-full px-3 py-2 tap-target">
              <option value="member">家庭管理</option>
              <option value="admin">系统管理员</option>
            </select>
          </div>
          <button type="submit" :disabled="creatingUser" class="ui-btn-primary px-4 py-2.5 tap-target">
            {{ creatingUser ? '创建中...' : '+ 新建账号' }}
          </button>
        </form>
      </section>

      <!-- Section 4: Native Excel Migration -->
      <section class="ui-card p-5 space-y-4">
        <div class="flex items-center justify-between pb-3 border-b border-slate-100">
          <div class="flex items-center gap-2.5">
            <span class="w-7 h-7 rounded-lg bg-brand-soft text-brand text-xs font-bold flex items-center justify-center">04</span>
            <h2 class="text-lg font-bold text-ink">原生 Excel 账本一键迁移</h2>
          </div>
          <span class="text-xs px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 font-medium">仅管理员</span>
        </div>
        <p class="text-sm text-slate-600">
          支持直接上传传统多页账本（.xlsx），自动过滤打印副本表并支持逐月勾选导入。
        </p>
        <div class="flex flex-wrap items-center gap-3">
          <label class="ui-btn-secondary px-4 py-2.5 cursor-pointer tap-target inline-flex items-center gap-2">
            <span>选择 Excel 文件 (.xlsx)</span>
            <input
              ref="excelFileInput"
              type="file"
              accept=".xlsx"
              class="hidden"
              @change="onExcelFileSelected"
            />
          </label>
          <span v-if="selectedExcelFile" class="text-sm font-medium text-ink bg-slate-100 px-3 py-1.5 rounded-lg">
            {{ selectedExcelFile.name }}
          </span>
          <button
            type="button"
            :disabled="!selectedExcelFile || migrating"
            class="ui-btn-primary px-5 py-2.5 tap-target"
            @click="handlePreviewExcel"
          >
            {{ migrating ? '解析中...' : '解析并预览工作表' }}
          </button>
        </div>

        <div v-if="migratePreview" class="border border-slate-200 rounded-2xl p-4 space-y-4 bg-slate-50/70">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div class="font-bold text-lg text-ink">
                目标楼栋：{{ migratePreview.building_name }}（共 {{ migratePreview.room_count }} 间房）
              </div>
              <div class="text-sm text-slate-600">
                杂费列：{{ (migratePreview.fee_names || []).join('、') || '无' }}
                <span v-if="migratePreview.ignored_sheets?.length" class="ml-2 text-warn font-medium">
                  已自动忽略 {{ migratePreview.ignored_sheets.length }} 张打印副本/非月份表：{{ migratePreview.ignored_sheets.join('、') }}
                </span>
              </div>
            </div>
            <div class="flex items-center gap-2 text-sm">
              <label class="font-medium text-slate-700">同年月冲突策略：</label>
              <select v-model="conflictMode" class="ui-input px-2.5 py-1.5 text-sm">
                <option value="skip">跳过已有（默认）</option>
                <option value="overwrite">覆盖已有</option>
              </select>
            </div>
          </div>

          <div class="overflow-x-auto bg-white rounded-xl border border-slate-200">
            <table class="w-full text-sm text-left border-collapse">
              <thead>
                <tr class="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <th class="p-2.5">导入</th>
                  <th class="p-2.5">工作表</th>
                  <th class="p-2.5">电价/水价</th>
                  <th class="p-2.5">在租户数</th>
                  <th class="p-2.5">已填读数</th>
                  <th class="p-2.5">精确总计</th>
                  <th class="p-2.5">说明</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                <tr v-for="sh in migratePreview.sheets" :key="sh.sheet_name" class="hover:bg-slate-50/60">
                  <td class="p-2.5">
                    <input
                      v-model="selectedSheets"
                      type="checkbox"
                      :value="sh.sheet_name"
                      class="w-4 h-4 accent-brand"
                    />
                  </td>
                  <td class="p-2.5 font-semibold">{{ sh.sheet_name }}</td>
                  <td class="p-2.5 tabular-nums">{{ (sh.elec_rate_cents / 100).toFixed(2) }} / {{ (sh.water_rate_cents / 100).toFixed(2) }}</td>
                  <td class="p-2.5 tabular-nums">{{ sh.occupied_count }}</td>
                  <td class="p-2.5 tabular-nums">{{ sh.readings_filled_count }}</td>
                  <td class="p-2.5 font-mono tabular-nums">{{ (sh.exact_total_cents / 100).toFixed(2) }}</td>
                  <td class="p-2.5 text-slate-600">
                    {{ sh.note || (sh.already_exists ? '库中已存在' : '正常') }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <div v-if="migratePreview.warnings?.length" class="text-sm text-warn space-y-1">
            <div class="font-semibold">解析核对提示（{{ migratePreview.warnings.length }} 条）：</div>
            <ul class="list-disc pl-5 max-h-40 overflow-y-auto space-y-0.5">
              <li v-for="(w, idx) in migratePreview.warnings" :key="idx">{{ w }}</li>
            </ul>
          </div>

          <div class="flex justify-end gap-3">
            <button
              type="button"
              class="ui-btn-secondary px-4 py-2"
              @click="migratePreview = null"
            >
              取消
            </button>
            <button
              type="button"
              :disabled="committingMigrate || selectedSheets.length === 0"
              class="px-5 py-2.5 rounded-xl bg-ok hover:bg-emerald-600 text-white font-semibold shadow-sm disabled:opacity-50 transition-colors tap-target"
              @click="handleCommitExcel"
            >
              {{ committingMigrate ? '正在导入...' : `确认导入已选 ${selectedSheets.length} 个月份` }}
            </button>
          </div>
        </div>
      </section>

      <!-- Section 5: Database Backup -->
      <section class="ui-card p-5 space-y-3.5">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-start gap-2.5">
            <span class="w-7 h-7 rounded-lg bg-brand-soft text-brand text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">05</span>
            <div>
              <h2 class="text-lg font-bold text-ink">SQLite 数据库备份</h2>
              <p class="text-sm text-slate-600 mt-0.5">使用在线一致性快照导出完整数据库，不中断日常抄表。</p>
            </div>
          </div>
          <button
            type="button"
            class="ui-btn-primary px-5 py-2.5 tap-target"
            @click="handleDownloadDb"
          >
            下载最新数据库备份 (.db)
          </button>
        </div>

        <div v-if="settingsData.recent_backups?.length" class="pt-3 border-t border-slate-100">
          <div class="text-xs font-semibold text-slate-600 mb-2">服务器自动备份记录（保留 20 天内全部备份，更早按月永久保留 1 份）</div>
          <div class="flex flex-wrap gap-2 max-h-44 overflow-y-auto">
            <span
              v-for="b in settingsData.recent_backups"
              :key="b.filename"
              class="px-3 py-1 rounded-lg bg-slate-50 border border-slate-200 text-xs font-mono text-slate-600 tabular-nums"
            >
              {{ b.filename }} ({{ (b.size_bytes / 1024).toFixed(1) }} KB)
            </span>
          </div>
        </div>
      </section>

      <!-- Section 6: External Vision AI Config -->
      <section class="ui-card p-5 space-y-4">
        <div class="flex items-center justify-between pb-3 border-b border-slate-100">
          <div class="flex items-center gap-2.5">
            <span class="w-7 h-7 rounded-lg bg-brand-soft text-brand text-xs font-bold flex items-center justify-center">06</span>
            <h2 class="text-lg font-bold text-ink">外部 AI 视觉识表配置</h2>
          </div>
          <span class="text-xs px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 font-medium">仅管理员</span>
        </div>

        <form class="space-y-4" @submit.prevent="handleSaveSettings">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label class="block text-sm font-medium text-slate-700 mb-1">外部 OpenAI 兼容 Base URL</label>
              <input
                v-model.trim="settingsForm.llm_base_url"
                type="text"
                placeholder="例如：https://api.openai.com/v1"
                class="ui-input w-full px-3.5 py-2.5 tap-target"
              />
            </div>
            <div>
              <label class="block text-sm font-medium text-slate-700 mb-1">
                API Key
                <span v-if="settingsData.llm_api_key_configured" class="text-ok font-normal text-xs ml-1">
                  （已加密保存：{{ settingsData.llm_api_key_masked }}）
                </span>
              </label>
              <input
                v-model.trim="settingsForm.llm_api_key"
                type="password"
                placeholder="留空则保持已存密钥不变"
                class="ui-input w-full px-3.5 py-2.5 tap-target"
              />
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end">
            <div>
              <label class="block text-sm font-medium text-slate-700 mb-1">视觉模型名称</label>
              <input
                v-model.trim="settingsForm.llm_vision_model"
                list="llm-vision-models-list"
                type="text"
                placeholder="可手动输入，或点击下方拉取模型列表后选择"
                class="ui-input w-full px-3.5 py-2.5 tap-target"
              />
              <datalist id="llm-vision-models-list">
                <option v-for="m in fetchedModels" :key="m" :value="m" />
              </datalist>
            </div>

            <div v-if="fetchedModels.length > 0">
              <label class="block text-sm font-medium text-slate-700 mb-1">
                已拉取可用模型（共 {{ fetchedModels.length }} 个，点击速选）
              </label>
              <select
                v-model="settingsForm.llm_vision_model"
                class="ui-input w-full px-3.5 py-2.5 !border-brand tap-target"
              >
                <option value="">-- 请从拉取列表中选择模型 --</option>
                <option v-for="m in fetchedModels" :key="m" :value="m">{{ m }}</option>
              </select>
            </div>
          </div>

          <div>
            <div class="flex items-center justify-between mb-1.5">
              <label class="block text-sm font-medium text-slate-700">AI 视觉识别提示词</label>
              <button
                type="button"
                class="px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700 transition-colors"
                @click="handleResetPrompt"
              >
                恢复默认
              </button>
            </div>
            <textarea
              v-model="settingsForm.llm_vision_prompt"
              rows="14"
              class="ui-input w-full px-3.5 py-2.5 font-mono text-sm leading-relaxed"
            ></textarea>
            <div class="text-xs text-slate-600 mt-1.5">
              可用动态变量：<code class="px-1.5 py-0.5 rounded bg-slate-100 text-brand font-mono">{room_refs}</code>（系统自动从数据库注入该楼栋真实房号与上月抄表底数，仅在字迹模糊时辅助判断）。请保留 JSON 输出格式（含 <code class="px-1 py-0.5 rounded bg-slate-100 font-mono">notebook_date</code> 与 <code class="px-1 py-0.5 rounded bg-slate-100 font-mono">items</code>）以便系统核对月份与解析读数。
            </div>
          </div>

          <div class="flex flex-wrap gap-3 pt-1">
            <button type="submit" :disabled="savingSettings" class="ui-btn-primary px-6 py-2.5 tap-target">
              {{ savingSettings ? '保存中...' : '保存配置' }}
            </button>
            <button
              type="button"
              :disabled="fetchingModels"
              class="px-4 py-2.5 rounded-xl border border-brand/70 text-brand bg-white hover:bg-brand-soft font-semibold transition-colors disabled:opacity-50 tap-target"
              @click="handleFetchModels"
            >
              {{ fetchingModels ? '拉取中...' : '拉取模型列表' }}
            </button>
            <button
              type="button"
              :disabled="testingLlm"
              class="ui-btn-secondary px-4 py-2.5 tap-target inline-flex items-center gap-2"
              @click="handleTestLlm"
            >
              <span
                v-if="testingLlm"
                class="w-3.5 h-3.5 rounded-full border-2 border-brand border-t-transparent animate-spin"
              ></span>
              <span>{{ testingLlm ? '测试连接中...' : '测试外部 AI 连通性' }}</span>
            </button>
          </div>

          <!-- Inline AI Section Feedback -->
          <div
            v-if="llmFeedback.message"
            class="p-3.5 rounded-xl border text-sm font-medium flex items-center justify-between gap-2"
            :class="
              llmFeedback.type === 'error'
                ? 'bg-red-50 border-red-200 text-danger'
                : llmFeedback.type === 'loading'
                  ? 'bg-brand-soft border-brand/20 text-brand'
                  : 'bg-emerald-50 border-emerald-200 text-ok'
            "
          >
            <div class="flex items-center gap-2">
              <span
                v-if="llmFeedback.type === 'loading'"
                class="w-3.5 h-3.5 rounded-full border-2 border-brand border-t-transparent animate-spin shrink-0"
              ></span>
              <span v-else-if="llmFeedback.type === 'ok'">✓</span>
              <span v-else>✕</span>
              <span>{{ llmFeedback.message }}</span>
            </div>
            <button
              v-if="llmFeedback.type !== 'loading'"
              type="button"
              class="text-xs underline shrink-0"
              @click="llmFeedback.message = ''"
            >
              关闭
            </button>
          </div>
        </form>
      </section>
    </template>

    <!-- In-app Reset User Password Modal -->
    <div
      v-if="resetPwdModal.open"
      class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-[2px] flex items-center justify-center p-4"
      @click.self="resetPwdModal.open = false"
    >
      <div class="bg-white rounded-2xl max-w-sm w-full p-6 space-y-4 shadow-2xl border border-slate-200/80">
        <h3 class="text-lg font-bold text-ink">
          重置密码 - {{ resetPwdModal.user?.display_name }}
        </h3>
        <form class="space-y-4" @submit.prevent="submitResetUserPassword">
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">新密码（至少 6 位）</label>
            <input
              v-model="resetPwdModal.password"
              type="password"
              minlength="6"
              required
              placeholder="请输入新密码"
              class="ui-input w-full px-3.5 py-2.5 tap-target"
            />
          </div>
          <div class="flex justify-end gap-2.5">
            <button type="button" class="ui-btn-secondary px-4 py-2" :disabled="resetPwdModal.submitting" @click="resetPwdModal.open = false">取消</button>
            <button type="submit" class="ui-btn-primary px-5 py-2" :disabled="resetPwdModal.submitting">
              {{ resetPwdModal.submitting ? '重置中...' : '确认重置' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <WeChatNoticeModal
      :visible="wechatModalVisible"
      action-text="下载文件"
      @close="wechatModalVisible = false"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { apiDownload, apiRequest, authState, clearAuthSession, setAuthSession } from '@/api/client'
import WeChatNoticeModal from '@/components/WeChatNoticeModal.vue'
import { isWeChatBrowser } from '@/utils/format'
import { pickInitialBuilding } from '@/utils/userPrefs'
import { useDeviceLayout } from '@/utils/device'

const router = useRouter()
const { isMobile } = useDeviceLayout()
const now = new Date()
const isAdmin = computed(() => authState.user?.role === 'admin')

const notice = ref('')
const noticeType = ref('ok')
const wechatModalVisible = ref(false)

const pwdForm = reactive({ old_password: '', new_password: '' })
const changingPassword = ref(false)
const creatingUser = ref(false)
const savingSettings = ref(false)
const buildings = ref([])
const exportBuildingId = ref('')
const exportYear = ref(now.getFullYear())

const yearOptions = computed(() => {
  const minY = Math.min(2020, exportYear.value)
  const maxY = Math.max(now.getFullYear() + 2, exportYear.value)
  const arr = []
  for (let y = maxY; y >= minY; y--) arr.push(y)
  return arr
})

const users = ref([])
const newUser = reactive({ display_name: '', username: '', password: '', role: 'member' })
const resetPwdModal = reactive({ open: false, submitting: false, user: null, password: '' })

const settingsData = ref({
  water_usage_warn_threshold_x10: 300,
  elec_usage_warn_threshold_x10: 5000,
  llm_base_url: '',
  llm_vision_model: '',
  llm_vision_prompt: '',
  default_llm_vision_prompt: '',
  llm_api_key_configured: false,
  llm_api_key_masked: '',
  recent_backups: [],
})

const settingsForm = reactive({
  llm_base_url: '',
  llm_vision_model: '',
  llm_vision_prompt: '',
  llm_api_key: '',
})
const fetchingModels = ref(false)
const fetchedModels = ref([])
const testingLlm = ref(false)
const llmFeedback = reactive({ message: '', type: 'ok' })

function setLlmFeedback(message, type = 'ok') {
  llmFeedback.message = message
  llmFeedback.type = type
}

// Excel migration state
const excelFileInput = ref(null)
const selectedExcelFile = ref(null)
const migrating = ref(false)
const committingMigrate = ref(false)
const migratePreview = ref(null)
const selectedSheets = ref([])
const conflictMode = ref('skip')

let noticeTimer = null
function showNotice(msg, type = 'ok') {
  notice.value = msg
  noticeType.value = type
  if (noticeTimer) clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => {
    notice.value = ''
  }, 5000)
}

async function loadData() {
  try {
    buildings.value = await apiRequest('/api/v1/buildings')
    if (buildings.value.length > 0 && !exportBuildingId.value) {
      const picked = pickInitialBuilding(buildings.value, authState.user?.id, null)
      exportBuildingId.value = String(picked ? picked.id : buildings.value[0].id)
    }
  } catch {
    buildings.value = []
  }

  if (isAdmin.value) {
    try {
      users.value = await apiRequest('/api/v1/users')
      const s = await apiRequest('/api/v1/settings')
      settingsData.value = s
      settingsForm.llm_base_url = s.llm_base_url || ''
      settingsForm.llm_vision_model = s.llm_vision_model || ''
      settingsForm.llm_vision_prompt = s.llm_vision_prompt || s.default_llm_vision_prompt || ''
      settingsForm.llm_api_key = ''
    } catch (err) {
      showNotice(err.detail || '加载管理员设置失败', 'error')
    }
  }
}

async function handleLogout() {
  try {
    await apiRequest('/api/v1/auth/logout', { method: 'POST' }, { retryOn401: false })
  } finally {
    clearAuthSession()
    await router.replace('/login')
  }
}

async function handleChangePassword() {
  if (changingPassword.value) return
  changingPassword.value = true
  try {
    const data = await apiRequest('/api/v1/auth/password', {
      method: 'PUT',
      body: { old_password: pwdForm.old_password, new_password: pwdForm.new_password },
    })
    setAuthSession(data.access_token, data.user)
    pwdForm.old_password = ''
    pwdForm.new_password = ''
    showNotice('密码已修改，其他旧设备已自动下线')
  } catch (err) {
    showNotice(err.detail || '修改密码失败', 'error')
  } finally {
    changingPassword.value = false
  }
}

async function handleCreateUser() {
  if (creatingUser.value) return
  creatingUser.value = true
  try {
    await apiRequest('/api/v1/users', { method: 'POST', body: { ...newUser } })
    newUser.display_name = ''
    newUser.username = ''
    newUser.password = ''
    newUser.role = 'member'
    await loadData()
    showNotice('已创建新家庭成员账号')
  } catch (err) {
    showNotice(err.detail || '创建账号失败', 'error')
  } finally {
    creatingUser.value = false
  }
}

function openResetPwdModal(u) {
  resetPwdModal.user = u
  resetPwdModal.password = ''
  resetPwdModal.submitting = false
  resetPwdModal.open = true
}

async function submitResetUserPassword() {
  const u = resetPwdModal.user
  const nextPwd = resetPwdModal.password
  if (!u || !nextPwd || resetPwdModal.submitting) return
  if (nextPwd.length < 6) {
    showNotice('密码长度不能少于 6 位', 'error')
    return
  }
  resetPwdModal.submitting = true
  try {
    await apiRequest(`/api/v1/users/${u.id}`, {
      method: 'PATCH',
      body: { reset_password: nextPwd },
    })
    resetPwdModal.open = false
    showNotice(`已重置 ${u.display_name} 的密码，旧登录凭证立即失效`)
  } catch (err) {
    showNotice(err.detail || '重置密码失败', 'error')
  } finally {
    resetPwdModal.submitting = false
  }
}

async function handleToggleUserActive(u) {
  try {
    await apiRequest(`/api/v1/users/${u.id}`, {
      method: 'PATCH',
      body: { is_active: !u.is_active },
    })
    await loadData()
    showNotice(`已${u.is_active ? '停用' : '启用'}账号 ${u.display_name}`)
  } catch (err) {
    showNotice(err.detail || '操作失败', 'error')
  }
}

function handleResetPrompt() {
  settingsForm.llm_vision_prompt = settingsData.value.default_llm_vision_prompt || ''
  const msg = '已恢复默认提示词，点击「保存配置」后生效'
  showNotice(msg)
  setLlmFeedback(msg, 'ok')
}

async function handleSaveSettings() {
  if (savingSettings.value) return
  savingSettings.value = true
  try {
    const payload = {
      llm_base_url: settingsForm.llm_base_url,
      llm_vision_model: settingsForm.llm_vision_model,
      llm_vision_prompt: settingsForm.llm_vision_prompt,
    }
    if (settingsForm.llm_api_key) {
      payload.llm_api_key = settingsForm.llm_api_key
    }
    settingsData.value = await apiRequest('/api/v1/settings', { method: 'PUT', body: payload })
    settingsForm.llm_vision_prompt =
      settingsData.value.llm_vision_prompt || settingsData.value.default_llm_vision_prompt || ''
    settingsForm.llm_api_key = ''
    showNotice('外部 AI 配置已保存')
    setLlmFeedback('外部 AI 配置已保存', 'ok')
  } catch (err) {
    const msg = err.detail || '保存设置失败'
    showNotice(msg, 'error')
    setLlmFeedback(msg, 'error')
  } finally {
    savingSettings.value = false
  }
}

async function handleFetchModels() {
  fetchingModels.value = true
  setLlmFeedback('正在从外部 API 拉取可用模型列表...', 'loading')
  try {
    const body = {
      llm_base_url: settingsForm.llm_base_url || undefined,
      llm_api_key: settingsForm.llm_api_key || undefined,
    }
    const res = await apiRequest('/api/v1/settings/fetch-llm-models', {
      method: 'POST',
      body,
    })
    fetchedModels.value = res.models || []
    if (fetchedModels.value.length > 0) {
      const msg = `成功拉取 ${fetchedModels.value.length} 个可用模型，请在上方右侧下拉框中选择`
      showNotice(msg)
      setLlmFeedback(msg, 'ok')
    } else {
      const msg = '连接成功，但接口返回的模型列表为空，请手动填写模型名'
      showNotice(msg, 'error')
      setLlmFeedback(msg, 'error')
    }
  } catch (err) {
    const msg = err.detail || '拉取模型列表失败'
    showNotice(msg, 'error')
    setLlmFeedback(msg, 'error')
  } finally {
    fetchingModels.value = false
  }
}

async function handleTestLlm() {
  testingLlm.value = true
  const t0 = performance.now()
  setLlmFeedback('正在向外部视觉模型发送连通性测试请求，请稍候...', 'loading')
  try {
    const body = {
      llm_base_url: settingsForm.llm_base_url || undefined,
      llm_api_key: settingsForm.llm_api_key || undefined,
      llm_vision_model: settingsForm.llm_vision_model || undefined,
    }
    const res = await apiRequest('/api/v1/settings/test-llm', { method: 'POST', body })
    const elapsedSec = ((performance.now() - t0) / 1000).toFixed(2)
    const msg = `${res.message || '外部视觉大模型 API 连接正常'}（耗时 ${elapsedSec}s）`
    showNotice(msg)
    setLlmFeedback(msg, 'ok')
  } catch (err) {
    const msg = err.detail || '连通性测试失败'
    showNotice(msg, 'error')
    setLlmFeedback(msg, 'error')
  } finally {
    testingLlm.value = false
  }
}

async function handleDownloadDb() {
  if (isWeChatBrowser()) {
    wechatModalVisible.value = true
    return
  }
  try {
    await apiDownload('/api/v1/backups/download-db', 'rent-data-backup.db')
  } catch (err) {
    showNotice(err.detail || '下载数据库备份失败', 'error')
  }
}

async function handleYearlyExport() {
  if (isWeChatBrowser()) {
    wechatModalVisible.value = true
    return
  }
  try {
    await apiDownload(
      `/api/v1/excel/export?mode=yearly_workbook&building_id=${exportBuildingId.value}&year=${exportYear.value}`,
      `rent-${exportYear.value}.xlsx`
    )
  } catch (err) {
    showNotice(err.detail || '导出失败', 'error')
  }
}

function onExcelFileSelected(ev) {
  selectedExcelFile.value = ev.target.files?.[0] || null
  migratePreview.value = null
}

async function handlePreviewExcel() {
  if (!selectedExcelFile.value) return
  migrating.value = true
  notice.value = ''
  try {
    const fd = new FormData()
    fd.append('file', selectedExcelFile.value)
    const data = await apiRequest('/api/v1/excel/migrate-preview', { method: 'POST', body: fd })
    migratePreview.value = data
    selectedSheets.value = (data.sheets || [])
      .filter((s) => s.default_selected)
      .map((s) => s.sheet_name)
  } catch (err) {
    showNotice(err.detail || 'Excel 解析失败', 'error')
  } finally {
    migrating.value = false
  }
}

async function handleCommitExcel() {
  if (!selectedExcelFile.value || selectedSheets.value.length === 0) return
  committingMigrate.value = true
  notice.value = ''
  try {
    const fd = new FormData()
    fd.append('file', selectedExcelFile.value)
    fd.append('selected_sheets', JSON.stringify(selectedSheets.value))
    fd.append('conflict_mode', conflictMode.value)
    const res = await apiRequest('/api/v1/excel/migrate-commit', { method: 'POST', body: fd })
    migratePreview.value = null
    selectedExcelFile.value = null
    if (excelFileInput.value) excelFileInput.value.value = ''
    await loadData()
    showNotice(
      `迁移成功：楼栋「${res.building_name}」，导入 ${res.imported_months} 个月，共 ${res.imported_bills} 条记录`
    )
  } catch (err) {
    showNotice(err.detail || '导入提交失败', 'error')
  } finally {
    committingMigrate.value = false
  }
}

onMounted(loadData)
</script>
