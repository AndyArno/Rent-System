<template>
  <div
    v-if="visible"
    class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-[2px] flex items-center justify-center p-4"
    @click.self="$emit('close')"
  >
    <div class="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200/80">
      <h3 class="text-lg font-bold text-ink">微信内置浏览器操作提示</h3>
      <p class="mt-3 text-slate-600 leading-relaxed">
        微信内暂不支持直接{{ actionText }}，请点击微信右上角
        <span class="font-bold text-ink">「···」</span>
        选择
        <span class="font-bold text-brand">「在默认浏览器中打开」</span>，或在电脑浏览器中操作。
      </p>
      <div class="mt-5 flex justify-end gap-3">
        <button
          type="button"
          class="ui-btn-primary px-5 py-2.5 tap-target"
          @click="$emit('close')"
        >
          我知道了
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
defineProps({
  visible: { type: Boolean, default: false },
  actionText: { type: String, default: '打印或下载文件' },
})
defineEmits(['close'])
</script>
