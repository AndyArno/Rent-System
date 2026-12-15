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

export function buildSummaryPrintPages({
  buildingSections = [],
  orientation = 'portrait',
  fontScale = 1.0,
} = {}) {
  const scale = clampPrintFontScale(fontScale)
  const isLandscape = orientation === 'landscape'
  const colsPerPage = isLandscape ? 5 : 4
  const usableMm = isLandscape ? 191 : 278

  const rowScale = Number((0.35 + 0.65 * scale).toFixed(3))
  const titleMm = Number((6.6 * rowScale).toFixed(2))
  const titlePt = Number((10.5 * scale).toFixed(2))
  const headerMm = Number((6.4 * rowScale).toFixed(2))
  const headerPt = Number((9.5 * scale).toFixed(2))
  const roomMm = Number((8.0 * rowScale).toFixed(2))
  const roomPt = Number((13.5 * scale).toFixed(2))
  const totalMm = Number((8.6 * rowScale).toFixed(2))
  const totalPt = Number((13.5 * scale).toFixed(2))

  const allColumns = []

  for (const section of buildingSections) {
    const rows = section?.rows || []
    if (rows.length === 0) continue

    const floorMap = new Map()
    for (const r of rows) {
      const fl = r.floor ?? 0
      if (!floorMap.has(fl)) floorMap.set(fl, [])
      floorMap.get(fl).push(r)
    }
    const floorGroups = Array.from(floorMap.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([floor, floorRooms]) => ({ floor, rooms: floorRooms }))

    let col = {
      buildingId: section.buildingId,
      buildingName: section.buildingName || '',
      year: section.year,
      month: section.month,
      isFirstColOfBuilding: true,
      titleText: `${section.buildingName || ''} ${section.year}/${section.month}`.trim(),
      items: [],
      usedMm: titleMm,
    }

    const openContinuationCol = () => {
      allColumns.push(col)
      col = {
        buildingId: section.buildingId,
        buildingName: section.buildingName || '',
        year: section.year,
        month: section.month,
        isFirstColOfBuilding: false,
        titleText: '',
        items: [],
        usedMm: titleMm,
      }
    }

    for (const group of floorGroups) {
      // Never orphan a floor header at the bottom of a column without at least 1 room beneath it
      if (col.usedMm + headerMm + roomMm > usableMm && col.items.length > 0) {
        openContinuationCol()
      }
      col.items.push({ type: 'header', floor: group.floor, continued: false })
      col.usedMm += headerMm

      for (const room of group.rooms) {
        if (col.usedMm + roomMm > usableMm && col.items.length > 0) {
          openContinuationCol()
          col.items.push({ type: 'header', floor: group.floor, continued: true })
          col.usedMm += headerMm
        }
        col.items.push({
          type: 'room',
          room_id: room.room_id,
          room_number: room.room_number,
          floor: room.floor,
          total_cents: room.total_cents ?? 0,
        })
        col.usedMm += roomMm
      }
    }

    const buildingTotalCents = rows.reduce((acc, r) => acc + (r.total_cents || 0), 0)
    if (col.usedMm + totalMm > usableMm && col.items.length > 0) {
      openContinuationCol()
    }
    col.items.push({
      type: 'total',
      total_cents: buildingTotalCents,
    })
    col.usedMm += totalMm

    allColumns.push(col)
  }

  const pages = []
  for (let i = 0; i < allColumns.length; i += colsPerPage) {
    const pageCols = allColumns.slice(i, i + colsPerPage)
    if (pages.length > 0 && pageCols[0] && !pageCols[0].isFirstColOfBuilding && !pageCols[0].titleText) {
      const c0 = pageCols[0]
      c0.titleText = `${c0.buildingName} ${c0.year}/${c0.month}（续）`.trim()
    }
    pages.push(pageCols)
  }

  return {
    pages,
    colsPerPage,
    totalColumns: allColumns.length,
    metrics: {
      titleMm,
      titlePt,
      headerMm,
      headerPt,
      roomMm,
      roomPt,
      totalMm,
      totalPt,
    },
  }
}
