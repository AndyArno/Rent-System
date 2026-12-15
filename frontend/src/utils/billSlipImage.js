import {
  formatMoneyCents,
  formatReadingX10,
  isNegativeMoney,
  isWeChatBrowser,
} from '@/utils/format'

export const MONTH_CN = [
  '',
  '一',
  '二',
  '三',
  '四',
  '五',
  '六',
  '七',
  '八',
  '九',
  '十',
  '十一',
  '十二',
]

export function buildSingleBillTableSpec({
  row,
  year,
  month,
  enabledFeeNames = [],
  roundDisplay = true,
}) {
  const isCheckout = row?.bill_type === 'checkout'
  const feeNames = Array.isArray(enabledFeeNames) ? enabledFeeNames : []

  let headers
  if (isCheckout) {
    headers = [
      '房间号',
      '退租结算租金',
      ...feeNames,
      '退租水',
      '起算水',
      '水总计',
      '水费',
      '退租电',
      '起算电',
      '电总计',
      '电费',
      '实结总计',
    ]
  } else {
    const mNum = Number(month) || 1
    const mCn = MONTH_CN[mNum] || String(mNum)
    const prevM = mNum === 1 ? 12 : mNum - 1
    const prevMCn = MONTH_CN[prevM] || String(prevM)
    headers = [
      '房间号',
      `${mCn}月租金`,
      ...feeNames,
      `${mCn}月初水`,
      `${prevMCn}月初水`,
      '水总计',
      '水费',
      `${mCn}月初电`,
      `${prevMCn}月初电`,
      '电总计',
      '电费',
      '房租总计',
    ]
  }

  const hasWaterEnd = row?.water_end_x10 !== null && row?.water_end_x10 !== undefined
  const hasWaterStart = row?.water_start_x10 !== null && row?.water_start_x10 !== undefined
  const hasWaterBoth = hasWaterEnd && hasWaterStart

  const hasElecEnd = row?.elec_end_x10 !== null && row?.elec_end_x10 !== undefined
  const hasElecStart = row?.elec_start_x10 !== null && row?.elec_start_x10 !== undefined
  const hasElecBoth = hasElecEnd && hasElecStart

  const rentCents = row?.rent_cents ?? 0
  const totalCents = row?.total_cents ?? 0

  const cells = [
    { text: String(row?.room_number ?? '') },
    {
      text: formatMoneyCents(rentCents, roundDisplay),
      isNegative: isNegativeMoney(rentCents, roundDisplay),
    },
    ...feeNames.map((fn) => {
      const feeCents = row?.fee_items?.[fn] ?? 0
      return {
        text: formatMoneyCents(feeCents, roundDisplay),
        isNegative: isNegativeMoney(feeCents, roundDisplay),
      }
    }),
    { text: hasWaterEnd ? formatReadingX10(row.water_end_x10) : '--' },
    { text: hasWaterStart ? formatReadingX10(row.water_start_x10) : '--' },
    { text: hasWaterBoth ? formatReadingX10(row.water_usage_x10) : '--' },
    {
      text: hasWaterBoth ? formatMoneyCents(row.water_fee_cents, roundDisplay) : '--',
      isNegative: hasWaterBoth && isNegativeMoney(row.water_fee_cents, roundDisplay),
    },
    { text: hasElecEnd ? formatReadingX10(row.elec_end_x10) : '--' },
    { text: hasElecStart ? formatReadingX10(row.elec_start_x10) : '--' },
    { text: hasElecBoth ? formatReadingX10(row.elec_usage_x10) : '--' },
    {
      text: hasElecBoth ? formatMoneyCents(row.elec_fee_cents, roundDisplay) : '--',
      isNegative: hasElecBoth && isNegativeMoney(row.elec_fee_cents, roundDisplay),
    },
    {
      text: formatMoneyCents(totalCents, roundDisplay),
      isNegative: isNegativeMoney(totalCents, roundDisplay),
    },
  ]

  const bName = row?.building_name || '账单'
  const roomNo = row?.room_number || 'room'
  const filename = `${bName}-${roomNo}房-${year}.${month}.png`

  return { headers, cells, filename }
}

const FONT_STACK = '"Microsoft YaHei", "PingFang SC", "SimSun", sans-serif'

export function renderSingleBillCanvas(spec, { scale = 2 } = {}) {
  const { headers = [], cells = [] } = spec || {}
  const colCount = headers.length
  const headerH = 48
  const dataH = 56
  const totalH = headerH + dataH
  const minColW = 68

  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    throw new Error('浏览器不支持 Canvas 绘图')
  }

  const headerFont = `15px ${FONT_STACK}`
  const dataFont = `22px ${FONT_STACK}`
  const dataBoldFont = `700 22px ${FONT_STACK}`

  const colWidths = []
  for (let i = 0; i < colCount; i++) {
    ctx.font = headerFont
    const hW = Math.ceil(ctx.measureText(String(headers[i] ?? '')).width + 18)
    const cell = cells[i] || { text: '' }
    ctx.font = cell.isNegative ? dataBoldFont : dataFont
    const dW = Math.ceil(ctx.measureText(String(cell.text ?? '')).width + 24)
    colWidths.push(Math.max(minColW, hW, dW))
  }

  const totalW = colWidths.reduce((acc, w) => acc + w, 0)
  canvas.width = Math.max(1, Math.round(totalW * scale))
  canvas.height = Math.max(1, Math.round(totalH * scale))
  ctx.scale(scale, scale)

  // Backgrounds
  ctx.fillStyle = '#FFFFFF'
  ctx.fillRect(0, 0, totalW, totalH)

  ctx.fillStyle = '#D9D9D9'
  ctx.fillRect(0, 0, totalW, headerH)

  // Texts
  let curX = 0
  for (let i = 0; i < colCount; i++) {
    const colW = colWidths[i]
    const hText = String(headers[i] ?? '')
    const cell = cells[i] || { text: '' }

    ctx.font = headerFont
    ctx.fillStyle = '#000000'
    ctx.textAlign = 'left'
    ctx.textBaseline = 'middle'
    ctx.fillText(hText, curX + 8, headerH / 2)

    ctx.font = cell.isNegative ? dataBoldFont : dataFont
    ctx.fillStyle = cell.isNegative ? '#D03050' : '#000000'
    ctx.textAlign = 'right'
    ctx.textBaseline = 'middle'
    ctx.fillText(String(cell.text ?? ''), curX + colW - 10, headerH + dataH * 0.56)

    curX += colW
  }

  // Crisp 1px black grid lines
  ctx.strokeStyle = '#000000'
  ctx.lineWidth = 1
  ctx.beginPath()

  // Outer border
  ctx.rect(0.5, 0.5, totalW - 1, totalH - 1)

  // Horizontal divider between header & data row
  ctx.moveTo(0.5, headerH + 0.5)
  ctx.lineTo(totalW - 0.5, headerH + 0.5)

  // Internal vertical borders
  let vx = 0
  for (let i = 0; i < colCount - 1; i++) {
    vx += colWidths[i]
    ctx.moveTo(vx + 0.5, 0.5)
    ctx.lineTo(vx + 0.5, totalH - 0.5)
  }

  ctx.stroke()
  return canvas
}

export async function copyOrPreviewBillImage(spec) {
  const canvas = renderSingleBillCanvas(spec)
  const filename = spec?.filename || 'bill.png'

  const canWriteClipboard =
    !isWeChatBrowser() &&
    typeof navigator !== 'undefined' &&
    typeof navigator.clipboard?.write === 'function' &&
    typeof ClipboardItem !== 'undefined'

  if (canWriteClipboard) {
    const blobPromise = new Promise((resolve, reject) => {
      canvas.toBlob((blob) => {
        if (blob) resolve(blob)
        else reject(new Error('生成图片失败'))
      }, 'image/png')
    })

    try {
      await navigator.clipboard.write([new ClipboardItem({ 'image/png': blobPromise })])
      return { copied: true, dataUrl: '', filename }
    } catch (err) {
      if (err instanceof TypeError) {
        try {
          const blob = await blobPromise
          await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })])
          return { copied: true, dataUrl: '', filename }
        } catch {
          // Fall through to preview modal
        }
      }
    }
  }

  return {
    copied: false,
    dataUrl: canvas.toDataURL('image/png'),
    filename,
  }
}
