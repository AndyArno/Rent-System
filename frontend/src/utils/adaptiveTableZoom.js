import { computed, nextTick, onUnmounted, ref, watch } from 'vue'

export const MIN_AUTO_BASE_SCALE = 0.72
export const MAX_AUTO_BASE_SCALE = 1.3
export const MIN_USER_ZOOM = 0.7
export const MAX_USER_ZOOM = 2.0
export const ZOOM_PRESETS = [0.75, 0.9, 1.0, 1.25, 1.5, 1.75, 2.0]

/**
 * Pure calculation for the dynamic 100% auto-fit baseline scale.
 * Accounts for vertical scrollbar appearance deterministically so ResizeObserver never oscillates.
 */
export function computeAutoBaseScale({
  containerOuterWidth,
  containerClientWidth,
  containerClientHeight = 0,
  intrinsicTableWidth,
  intrinsicTableHeight = 0,
  userZoom = 1,
  minScale = MIN_AUTO_BASE_SCALE,
  maxScale = MAX_AUTO_BASE_SCALE,
  fallbackScrollbarWidth = 12,
  safetyBufferPx = 2,
}) {
  if (
    !Number.isFinite(containerOuterWidth) ||
    containerOuterWidth <= 0 ||
    !Number.isFinite(intrinsicTableWidth) ||
    intrinsicTableWidth <= 0
  ) {
    return null
  }

  const clamp = (v) => Math.min(maxScale, Math.max(minScale, v))
  const effectiveClientWidth =
    Number.isFinite(containerClientWidth) && containerClientWidth > 0
      ? containerClientWidth
      : containerOuterWidth
  const currentScrollbarW = Math.max(0, containerOuterWidth - effectiveClientWidth)

  const availNoScroll = Math.max(1, containerOuterWidth - safetyBufferPx)
  const scaleNoScroll = clamp(availNoScroll / intrinsicTableWidth)

  const needsVScroll =
    containerClientHeight > 0 && intrinsicTableHeight > 0
      ? intrinsicTableHeight * userZoom * scaleNoScroll > containerClientHeight - 1
      : currentScrollbarW > 0

  let finalScale = scaleNoScroll
  if (needsVScroll) {
    const vBarW = currentScrollbarW > 0 ? currentScrollbarW : fallbackScrollbarWidth
    const availWithScroll = Math.max(1, containerOuterWidth - vBarW - safetyBufferPx)
    finalScale = clamp(availWithScroll / intrinsicTableWidth)
  }

  return Math.round(finalScale * 10000) / 10000
}

export function useAdaptiveTableZoom({
  storageKey,
  scrollContainerRef,
  tableRef,
  shouldPause = null,
  minScale = MIN_AUTO_BASE_SCALE,
  maxScale = MAX_AUTO_BASE_SCALE,
}) {
  let initialZoom = 1
  try {
    const saved = Number(localStorage.getItem(storageKey) || '1')
    if (Number.isFinite(saved) && saved >= MIN_USER_ZOOM && saved <= MAX_USER_ZOOM) {
      initialZoom = saved
    }
  } catch {
    // ignore storage errors
  }

  const tableZoom = ref(initialZoom)
  const autoBaseScale = ref(1.0)
  const zoomMenuOpen = ref(false)
  const effectiveZoom = computed(() =>
    Number((tableZoom.value * autoBaseScale.value).toFixed(4))
  )

  let isMeasuring = false
  let rafId = null

  function measureNow({ force = false } = {}) {
    if (isMeasuring) return
    if (!force && shouldPause?.()) return
    const scrollEl = scrollContainerRef.value
    const tableEl = tableRef.value
    if (!scrollEl || !tableEl) return
    const outerW = scrollEl.offsetWidth
    if (outerW <= 0) return

    isMeasuring = true
    try {
      const prevScrollTop = scrollEl.scrollTop
      const prevScrollLeft = scrollEl.scrollLeft
      const prevWidth = tableEl.style.width
      const prevMinWidth = tableEl.style.minWidth

      tableEl.style.zoom = '1'
      tableEl.style.width = 'max-content'
      tableEl.style.minWidth = '0'

      const rect = tableEl.getBoundingClientRect()
      const intrinsicW = Math.max(tableEl.scrollWidth, Math.ceil(rect.width))
      const intrinsicH = Math.max(tableEl.scrollHeight, Math.ceil(rect.height))

      tableEl.style.width = prevWidth
      tableEl.style.minWidth = prevMinWidth

      const nextBase = computeAutoBaseScale({
        containerOuterWidth: outerW,
        containerClientWidth: scrollEl.clientWidth,
        containerClientHeight: scrollEl.clientHeight,
        intrinsicTableWidth: intrinsicW,
        intrinsicTableHeight: intrinsicH,
        userZoom: tableZoom.value,
        minScale,
        maxScale,
      })

      if (nextBase !== null && Math.abs(nextBase - autoBaseScale.value) >= 0.002) {
        autoBaseScale.value = nextBase
      }

      const targetZoomStr = String(
        Number((tableZoom.value * autoBaseScale.value).toFixed(4))
      )
      tableEl.style.zoom = targetZoomStr

      if (scrollEl.scrollTop !== prevScrollTop) scrollEl.scrollTop = prevScrollTop
      if (scrollEl.scrollLeft !== prevScrollLeft) scrollEl.scrollLeft = prevScrollLeft
    } finally {
      isMeasuring = false
    }
  }

  function cancelPendingMeasure() {
    if (rafId !== null && typeof cancelAnimationFrame === 'function') {
      cancelAnimationFrame(rafId)
      rafId = null
    }
  }

  function scheduleMeasure({ force = false } = {}) {
    cancelPendingMeasure()
    if (typeof requestAnimationFrame === 'function') {
      rafId = requestAnimationFrame(() => {
        rafId = null
        measureNow({ force })
      })
    } else {
      nextTick(() => measureNow({ force }))
    }
  }

  watch(
    [scrollContainerRef, tableRef],
    ([scrollEl, tableEl], _, onCleanup) => {
      if (!scrollEl || !tableEl) return

      let lastOuterW = scrollEl.offsetWidth
      let lastClientH = scrollEl.clientHeight
      let observer = null

      if (typeof ResizeObserver !== 'undefined') {
        observer = new ResizeObserver(() => {
          if (isMeasuring) return
          const nextOuterW = scrollEl.offsetWidth
          const nextClientH = scrollEl.clientHeight
          if (
            Math.abs(nextOuterW - lastOuterW) >= 1 ||
            Math.abs(nextClientH - lastClientH) >= 1
          ) {
            lastOuterW = nextOuterW
            lastClientH = nextClientH
            scheduleMeasure()
          }
        })
        observer.observe(scrollEl)
      }

      measureNow({ force: true })

      onCleanup(() => {
        if (observer) observer.disconnect()
        cancelPendingMeasure()
      })
    },
    { flush: 'post', immediate: true }
  )

  onUnmounted(() => {
    cancelPendingMeasure()
  })

  function setZoom(val) {
    const clamped = Math.min(
      MAX_USER_ZOOM,
      Math.max(MIN_USER_ZOOM, Math.round(val * 100) / 100)
    )
    tableZoom.value = clamped
    try {
      localStorage.setItem(storageKey, String(clamped))
    } catch {
      // ignore storage errors
    }
    scheduleMeasure({ force: true })
  }

  function adjustZoom(delta) {
    setZoom(tableZoom.value + delta)
  }

  function selectZoomPreset(preset) {
    setZoom(preset)
    zoomMenuOpen.value = false
  }

  function closeZoomMenu() {
    zoomMenuOpen.value = false
  }

  return {
    tableZoom,
    autoBaseScale,
    effectiveZoom,
    zoomPresets: ZOOM_PRESETS,
    zoomMenuOpen,
    setZoom,
    adjustZoom,
    selectZoomPreset,
    closeZoomMenu,
    measureNow,
    scheduleMeasure,
  }
}
