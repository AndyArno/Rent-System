/**
 * Per-account browser preferences stored in localStorage.
 */

function buildingKey(user) {
  const idPart = user?.id ?? user?.username ?? 'default'
  return `rent_last_building_id:${idPart}`
}

export function saveSelectedBuildingId(user, buildingId) {
  if (!buildingId) return
  try {
    localStorage.setItem(buildingKey(user), String(buildingId))
  } catch {
    // ignore storage errors (e.g. private browsing quota)
  }
}

export function pickInitialBuilding(user, buildings) {
  if (!Array.isArray(buildings) || buildings.length === 0) return null
  try {
    const raw = localStorage.getItem(buildingKey(user))
    if (raw) {
      const savedId = Number(raw)
      const matched = buildings.find((b) => b.id === savedId)
      if (matched) return matched
    }
  } catch {
    // ignore storage errors
  }
  return buildings[0]
}
