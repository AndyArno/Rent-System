import { computed, ref } from 'vue'

export const MOBILE_BREAKPOINT_PX = 768

/**
 * Detect handheld mobile phones via Client Hints (`userAgentData.mobile`) + User-Agent.
 * Explicitly excludes tablets (iPad, Android tablets, HarmonyOS Pads) and desktop OS / PC WeChat
 * so high-DPI laptops, touch laptops, tablets, and "Request Desktop Site" keep desktop layout.
 */
export function isMobilePhoneUserAgent(ua, uaDataMobile) {
  const rawUa =
    ua !== undefined
      ? String(ua || '')
      : typeof navigator !== 'undefined'
        ? String(navigator.userAgent || '')
        : ''

  const hintMobile =
    uaDataMobile !== undefined
      ? uaDataMobile
      : typeof navigator !== 'undefined' && navigator.userAgentData
        ? navigator.userAgentData.mobile
        : undefined

  // Explicit exclusions: tablets & desktop WeChat clients
  if (
    /\b(iPad|Tablet|PlayBook|Silk)\b|Pad;\s*OpenHarmony|WindowsWechat|MacWechat/i.test(
      rawUa
    )
  ) {
    return false
  }

  // Explicit exclusions: desktop OS UAs (including mobile browser "Request Desktop Site")
  if (
    /(Windows NT|Macintosh|CrOS|X11;)/i.test(rawUa) &&
    !/Windows Phone|IEMobile/i.test(rawUa)
  ) {
    return false
  }

  if (hintMobile === true) {
    return true
  }

  if (/\b(iPhone|iPod|Windows Phone|IEMobile|Opera Mini)\b/i.test(rawUa)) {
    return true
  }

  if (/\bAndroid\b.*\bMobile\b/i.test(rawUa)) {
    return true
  }

  if (
    /\b(HarmonyOS|OpenHarmony|ArkWeb)\b.*\b(Mobile|Phone)\b/i.test(rawUa) ||
    /\bPhone;\s*OpenHarmony\b/i.test(rawUa)
  ) {
    return true
  }

  if (/\bMobile\b.*\b(Firefox|MicroMessenger|Safari)\b/i.test(rawUa)) {
    return true
  }

  return false
}

export function shouldUseMobileLayout({ width, ua, uaDataMobile } = {}) {
  if (isMobilePhoneUserAgent(ua, uaDataMobile)) {
    return true
  }
  return Number.isFinite(width) && width < MOBILE_BREAKPOINT_PX
}

// Module-level singleton state so only one resize/orientation listener is attached app-wide
let initialized = false
const viewportWidth = ref(
  typeof window !== 'undefined' ? window.innerWidth : 1280
)
const isPhoneDevice = ref(isMobilePhoneUserAgent())
const isMobile = computed(
  () => isPhoneDevice.value || viewportWidth.value < MOBILE_BREAKPOINT_PX
)

function syncDeviceState() {
  if (typeof window === 'undefined') return
  viewportWidth.value = window.innerWidth
  isPhoneDevice.value = isMobilePhoneUserAgent()
}

export function useDeviceLayout() {
  if (!initialized && typeof window !== 'undefined') {
    initialized = true
    syncDeviceState()
    window.addEventListener('resize', syncDeviceState, { passive: true })
    window.addEventListener('orientationchange', syncDeviceState, { passive: true })
  }
  return {
    isMobile,
    isPhoneDevice,
    viewportWidth,
  }
}
