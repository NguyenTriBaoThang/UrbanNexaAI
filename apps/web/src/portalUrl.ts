/** Shared destination for staff login, registration and portal redirects. */
const defaultPortalUrl = ['www.urbannexa.ai', 'urbannexa.ai'].includes(window.location.hostname)
  ? 'https://portal.urbannexa.ai'
  : window.location.hostname === 'staging.urbannexa.ai'
    ? 'https://portal-staging.urbannexa.ai'
    : ['www.localexplorerai.site', 'localexplorerai.site'].includes(window.location.hostname)
      ? 'https://portal.localexplorerai.site'
      : 'http://localhost:8081'

const configuredPortal = ((import.meta as unknown as { env?: Record<string, string> }).env?.VITE_PORTAL_URL || defaultPortalUrl).replace(/\/$/, '')

// Match the loopback hostname used by the Portal's links back to Web.
export const PORTAL_URL = ['localhost', '127.0.0.1'].includes(window.location.hostname)
  && /^http:\/\/(?:localhost|127\.0\.0\.1):8081$/.test(configuredPortal)
  ? 'http://' + window.location.hostname + ':8081'
  : configuredPortal
