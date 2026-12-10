/** Shared destination for staff login, registration and portal redirects. */
const defaultPortalUrl = ['www.urbannexa.ai', 'urbannexa.ai'].includes(window.location.hostname)
  ? 'https://portal.urbannexa.ai'
  : window.location.hostname === 'staging.urbannexa.ai'
    ? 'https://portal-staging.urbannexa.ai'
    : ['www.localexplorerai.site', 'localexplorerai.site'].includes(window.location.hostname)
      ? 'https://portal.localexplorerai.site'
      : 'http://localhost:8081'

export const PORTAL_URL = ((import.meta as unknown as { env?: Record<string, string> }).env?.VITE_PORTAL_URL || defaultPortalUrl).replace(/\/$/, '')
