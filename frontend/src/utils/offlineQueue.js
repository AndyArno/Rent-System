const STORAGE_KEY = 'rent_offline_reading_queue_v1'

function loadRaw() {
  try {
    const text = localStorage.getItem(STORAGE_KEY)
    const parsed = text ? JSON.parse(text) : []
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function saveRaw(items) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items))
  } catch {
    // Ignore storage quota errors
  }
}

export function getOfflineQueue() {
  return loadRaw()
}

export function getOfflineQueueCount() {
  return loadRaw().length
}

export function enqueueReadingUpdate(entry) {
  const key = `${entry.building_id}:${entry.year}:${entry.month}:${entry.item.room_id}`
  const list = loadRaw()
  const idx = list.findIndex((x) => x.key === key)
  const record = {
    key,
    building_id: entry.building_id,
    year: entry.year,
    month: entry.month,
    room_number: entry.room_number || '',
    item: entry.item,
    queued_at: new Date().toISOString(),
  }
  if (idx >= 0) {
    list[idx] = {
      ...record,
      item: { ...list[idx].item, ...record.item },
    }
  } else {
    list.push(record)
  }
  saveRaw(list)
  return list.length
}

export function removeOfflineKey(key) {
  const list = loadRaw().filter((x) => x.key !== key)
  saveRaw(list)
  return list.length
}

export function clearOfflineMonthQueue(buildingId, year, month) {
  const bId = Number(buildingId)
  const y = Number(year)
  const m = Number(month)
  const list = loadRaw().filter(
    (x) =>
      !(
        Number(x.building_id) === bId &&
        Number(x.year) === y &&
        Number(x.month) === m
      )
  )
  saveRaw(list)
  return list.length
}

export async function flushOfflineQueue(apiRequestFn) {
  const list = loadRaw()
  if (list.length === 0) return { synced: 0, conflicts: [], remaining: 0 }

  let synced = 0
  const conflicts = []
  const remaining = []

  for (const entry of list) {
    try {
      await apiRequestFn('/api/v1/bills/batch-readings', {
        method: 'POST',
        body: {
          building_id: entry.building_id,
          year: entry.year,
          month: entry.month,
          items: [entry.item],
        },
      })
      synced += 1
    } catch (err) {
      if (err && (err.status === 409 || err.status === 400)) {
        // Conflict or paid lock: do not retry silently, surface to user
        conflicts.push({
          room_number: entry.room_number,
          detail: err.detail || '数据冲突或已锁定，请刷新确认',
        })
      } else {
        // Still offline / transient 5xx: keep queued
        remaining.push(entry)
      }
    }
  }

  saveRaw(remaining)
  return { synced, conflicts, remaining: remaining.length }
}
