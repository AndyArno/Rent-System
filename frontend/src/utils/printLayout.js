export const PRINT_FONT_PRESETS = [0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4]

export function clampPrintFontScale(value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return 1.0
  return Math.round(Math.min(1.5, Math.max(0.7, n)) * 100) / 100
}

export function computeDetailedSlipMetrics({
  orientation = 'portrait',
  showCutSpacing = false,
  fontScale = 1.0,
} = {}) {
  const scale = clampPrintFontScale(fontScale)
  const isLandscape = orientation === 'landscape'

  const baseHdrPt = isLandscape ? 12.2 : 9.6
  const baseDataPt = isLandscape ? 17.0 : 14.5
  const baseHdrMm = isLandscape ? 10.2 : 9.2
  const baseDataMm = isLandscape ? 13.3 : 11.6
  const usableMm = isLandscape ? 190 : 273
  const cutGapMm = isLandscape ? 5.2 : 4.6

  const headerPt = Number((baseHdrPt * scale).toFixed(2))
  const dataPt = Number((baseDataPt * scale).toFixed(2))

  // Keep cell heights stable for small adjustments so 13/8 slips per page never jitter;
  // expand row height proportionally beyond 115% and shrink slipsPerPage to guarantee zero A4 overflow.
  const rowGrow = scale <= 1.15 ? 1 : scale / 1.15
  const headerMm = Number((baseHdrMm * rowGrow).toFixed(2))
  const dataMm = Number((baseDataMm * rowGrow).toFixed(2))

  const slipTotalMm = headerMm + dataMm + (showCutSpacing ? cutGapMm : 0)
  const effectiveUsableMm = usableMm + (showCutSpacing ? cutGapMm : 0)
  const slipsPerPage = Math.max(1, Math.floor(effectiveUsableMm / slipTotalMm))

  return {
    headerPt,
    dataPt,
    headerMm,
    dataMm,
    slipsPerPage,
  }
}
