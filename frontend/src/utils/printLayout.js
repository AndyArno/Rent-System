export const PRINT_FONT_PRESETS = [0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4]

export function clampPrintFontScale(value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return 1.0
  return Math.round(Math.min(1.5, Math.max(0.65, n)) * 100) / 100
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

  const headerPt = baseHdrPt
  const dataPt = Number((baseDataPt * scale).toFixed(2))

  // Keep headers fixed; keep data cell height stable for small adjustments so 13/8 slips per page never jitter,
  // and expand ONLY data row height proportionally beyond 115% while shrinking slipsPerPage to guarantee zero A4 overflow.
  const rowGrow = scale <= 1.15 ? 1 : scale / 1.15
  const headerMm = baseHdrMm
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

  // Keep all header/title/total-label fonts fixed; only scale numeric cells and row heights cleanly.
  const titlePt = 10.5
  const headerPt = 9.5
  const totalLabelPt = 10.5
  const roomPt = Number((13.5 * scale).toFixed(2))
  const totalPt = Number((13.5 * scale).toFixed(2))

  const titleMm = scale < 1 ? Number(Math.max(5.2, 6.4 * (0.3 + 0.7 * scale)).toFixed(2)) : 6.4
  const headerMm = scale < 1 ? Number(Math.max(4.9, 6.2 * (0.25 + 0.75 * scale)).toFixed(2)) : 6.2
  const roomFactor = scale < 1 ? scale : Number((0.35 + 0.65 * scale).toFixed(3))
  const roomMm = Number((8.0 * roomFactor).toFixed(2))
  const totalMm = Number((8.6 * roomFactor).toFixed(2))
  const gapMm = scale < 1 ? Number(Math.max(2.2, 3.2 * scale).toFixed(2)) : 3.2

  const allColumns = []
  let currentCol = null

  const startFreshCol = () => {
    if (currentCol && currentCol.segments.length > 0) {
      allColumns.push(currentCol)
    }
    currentCol = {
      usedMm: 0,
      segments: [],
    }
  }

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

    if (!currentCol) {
      startFreshCol()
    } else if (currentCol.segments.length > 0) {
      // Fill remaining blank space below the previous building in the same column whenever
      // gap + title + header + at least 1 room fits cleanly.
      const minStartMm = gapMm + titleMm + headerMm + roomMm
      if (currentCol.usedMm + minStartMm > usableMm) {
        startFreshCol()
      }
    }

    const hasTopGap = currentCol.segments.length > 0
    let seg = {
      buildingId: section.buildingId,
      buildingName: section.buildingName || '',
      year: section.year,
      month: section.month,
      titleText: `${section.buildingName || ''} ${section.year}/${section.month}`.trim(),
      hasTopGap,
      items: [],
    }
    currentCol.segments.push(seg)
    currentCol.usedMm += (hasTopGap ? gapMm : 0) + titleMm

    const wrapBuildingToNextCol = () => {
      startFreshCol()
      const isFirstColOnNewPage = allColumns.length > 0 && allColumns.length % colsPerPage === 0
      const contTitle = isFirstColOnNewPage
        ? `${section.buildingName || ''} ${section.year}/${section.month}（续）`.trim()
        : ''
      seg = {
        buildingId: section.buildingId,
        buildingName: section.buildingName || '',
        year: section.year,
        month: section.month,
        titleText: contTitle,
        hasTopGap: false,
        items: [],
      }
      currentCol.segments.push(seg)
      if (contTitle) {
        currentCol.usedMm += titleMm
      }
    }

    for (const group of floorGroups) {
      // Never orphan a floor header at the bottom of a column without at least 1 room beneath it
      if (currentCol.usedMm + headerMm + roomMm > usableMm && seg.items.length > 0) {
        wrapBuildingToNextCol()
      }
      seg.items.push({ type: 'header', floor: group.floor, continued: false })
      currentCol.usedMm += headerMm

      for (const room of group.rooms) {
        if (currentCol.usedMm + roomMm > usableMm && seg.items.length > 0) {
          wrapBuildingToNextCol()
          seg.items.push({ type: 'header', floor: group.floor, continued: true })
          currentCol.usedMm += headerMm
        }
        seg.items.push({
          type: 'room',
          room_id: room.room_id,
          room_number: room.room_number,
          floor: room.floor,
          total_cents: room.total_cents ?? 0,
        })
        currentCol.usedMm += roomMm
      }
    }

    const buildingTotalCents = rows.reduce((acc, r) => acc + (r.total_cents || 0), 0)
    if (currentCol.usedMm + totalMm > usableMm && seg.items.length > 0) {
      wrapBuildingToNextCol()
    }
    seg.items.push({
      type: 'total',
      total_cents: buildingTotalCents,
    })
    currentCol.usedMm += totalMm
  }

  if (currentCol && currentCol.segments.length > 0) {
    allColumns.push(currentCol)
  }

  const pages = []
  for (let i = 0; i < allColumns.length; i += colsPerPage) {
    pages.push(allColumns.slice(i, i + colsPerPage))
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
      totalLabelPt,
      roomMm,
      roomPt,
      totalMm,
      totalPt,
      gapMm,
    },
  }
}

export function computeAutoCompactSummaryScale({
  buildingSections = [],
  orientation = 'portrait',
} = {}) {
  const base = buildSummaryPrintPages({
    buildingSections,
    orientation,
    fontScale: 1.0,
  })
  if (base.pages.length <= 1) {
    return {
      scale: 1.0,
      pages: base.pages.length,
      totalColumns: base.totalColumns,
      savesPages: false,
    }
  }

  let bestScale = 1.0
  let bestPages = base.pages.length
  let bestCols = base.totalColumns

  for (let pct = 98; pct >= 66; pct -= 2) {
    const scale = pct / 100
    const res = buildSummaryPrintPages({
      buildingSections,
      orientation,
      fontScale: scale,
    })
    if (res.pages.length < bestPages) {
      bestPages = res.pages.length
      bestScale = scale
      bestCols = res.totalColumns
    }
  }

  return {
    scale: bestScale,
    pages: bestPages,
    totalColumns: bestCols,
    savesPages: bestPages < base.pages.length,
  }
}

export function formatDetailedPageHeader({ buildingName = '', year, month } = {}) {
  const name = String(buildingName || '').trim()
  const ym = year && month ? `${year}/${month}` : ''
  return [name, ym].filter(Boolean).join(' ')
}

export function formatPrintDocumentTitle({
  printMode = 'detailed',
  buildingName = '',
  summarySections = [],
  year,
  month,
} = {}) {
  const ym = year && month ? `${year}/${month}` : ''
  if (printMode === 'summary') {
    const names = (summarySections || [])
      .map((s) => String(s?.buildingName || '').trim())
      .filter(Boolean)
    const prefix = names.length > 0 ? names.join('·') : '简版核对表'
    return [prefix, ym].filter(Boolean).join(' ')
  }
  const detailHeader = formatDetailedPageHeader({ buildingName, year, month })
  return detailHeader || '打印收费条'
}
