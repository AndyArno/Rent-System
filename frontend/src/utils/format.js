/**
 * Exact integer-based money & meter-reading formatting utilities.
 *
 * Rules:
 * - Money is always stored as integer cents (_cents).
 * - Option A display rounding uses exact integer ROUND_HALF_UP (NEVER JS Math.round on negatives).
 * - Negative values are always formatted with a leading minus '-xxx' (never '(xxx)').
 * - Meter readings are stored as integer _x10; whole readings render without '.0'.
 */

export function roundCentsToYuan(cents) {
  if (cents === null || cents === undefined || Number.isNaN(Number(cents))) {
    return 0
  }
  const n = Math.trunc(Number(cents))
  const sign = n < 0 ? -1 : 1
  const abs = Math.abs(n)
  const yuan = Math.floor((abs + 50) / 100)
  return yuan === 0 ? 0 : sign * yuan
}

export function formatMoneyCents(cents, roundToYuan = true) {
  if (cents === null || cents === undefined || Number.isNaN(Number(cents))) {
    return '--'
  }
  const n = Math.trunc(Number(cents))
  if (roundToYuan) {
    return String(roundCentsToYuan(n))
  }
  const sign = n < 0 ? '-' : ''
  const abs = Math.abs(n)
  const yuan = Math.floor(abs / 100)
  const rem = abs % 100
  return `${sign}${yuan}.${String(rem).padStart(2, '0')}`
}

export function isNegativeMoney(cents, roundToYuan = true) {
  if (cents === null || cents === undefined) return false
  const n = Math.trunc(Number(cents))
  return roundToYuan ? roundCentsToYuan(n) < 0 : n < 0
}

export function formatReadingX10(valueX10) {
  if (valueX10 === null || valueX10 === undefined || Number.isNaN(Number(valueX10))) {
    return '--'
  }
  const n = Math.trunc(Number(valueX10))
  if (n % 10 === 0) {
    const whole = n / 10
    return String(whole === 0 ? 0 : whole)
  }
  const sign = n < 0 ? '-' : ''
  const abs = Math.abs(n)
  const whole = Math.floor(abs / 10)
  const frac = abs % 10
  return `${sign}${whole}.${frac}`
}

export function parseYuanToCents(raw) {
  if (raw === null || raw === undefined) return 0
  const s = String(raw).trim()
  if (!s) return 0
  const m = s.match(/^([+-]?)(\d+)(?:\.(\d*))?$/)
  if (!m) {
    const num = Number(s)
    if (Number.isNaN(num)) return 0
    const sign = num < 0 ? -1 : 1
    return sign * Math.floor(Math.abs(num) * 100 + 0.5)
  }
  const sign = m[1] === '-' ? -1 : 1
  const intPart = parseInt(m[2], 10)
  const fracRaw = m[3] || ''
  const fracPadded = (fracRaw + '000').slice(0, 3)
  let cents = intPart * 100 + parseInt(fracPadded.slice(0, 2), 10)
  if (parseInt(fracPadded[2], 10) >= 5) {
    cents += 1
  }
  return cents === 0 ? 0 : sign * cents
}

export function parseReadingToX10(raw) {
  if (raw === null || raw === undefined) return null
  const s = String(raw).trim()
  if (!s || s === '--') return null
  const m = s.match(/^([+-]?)(\d+)(?:\.(\d*))?$/)
  if (!m) return null
  const sign = m[1] === '-' ? -1 : 1
  const intPart = parseInt(m[2], 10)
  const fracRaw = m[3] || ''
  const fracPadded = (fracRaw + '00').slice(0, 2)
  let val = intPart * 10 + parseInt(fracPadded[0], 10)
  if (parseInt(fracPadded[1], 10) >= 5) {
    val += 1
  }
  return val === 0 ? 0 : sign * val
}

export function isValidNumberInput(raw, { allowNegative = false, allowEmpty = true } = {}) {
  if (raw === null || raw === undefined) return allowEmpty
  const s = String(raw).trim()
  if (!s) return allowEmpty
  const pattern = allowNegative ? /^-?\d+(?:\.\d+)?$/ : /^\d+(?:\.\d+)?$/
  return pattern.test(s)
}

export function isWeChatBrowser(userAgent) {
  const ua =
    userAgent !== undefined
      ? String(userAgent)
      : typeof navigator !== 'undefined'
        ? navigator.userAgent
        : ''
  return /MicroMessenger/i.test(ua)
}

export function getLocalTodayIso(d = new Date()) {
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function formatLocalDateTime(isoStr) {
  if (!isoStr) return ''
  const raw = String(isoStr).trim()
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw)
  const d = new Date(hasTz ? raw : `${raw}Z`)
  if (Number.isNaN(d.getTime())) return raw.slice(0, 16).replace('T', ' ')
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
