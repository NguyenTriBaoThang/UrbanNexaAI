import { useEffect, useState } from 'react'
import { Compass, Wrench, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { loadSiteConfig, type SiteConfig } from '../../api/siteConfig'
import { useTranslation } from '../../i18n'

function normalizeAnnouncement(raw: string): string {
  const trimmed = raw.trim()
  if (!trimmed) return ''
  return trimmed
    .replace(/Local Explorer\s*AI/gi, 'UrbanNexaAI')
    .replace(/UrbanNexaAI\s*[-–—]\s*/g, 'UrbanNexaAI: ')
}

/** Editorial announcement and maintenance notice synced from admin settings. */
export function SiteNotice() {
  const { locale } = useTranslation()
  const isVi = locale === 'vi'
  const [config, setConfig] = useState<SiteConfig | null>(null)
  const [dismissed, setDismissed] = useState(false)

  useEffect(() => {
    loadSiteConfig().then(setConfig)
  }, [])

  if (!config) return <div className="nx-notice-pending" aria-hidden="true" />
  const announcement = normalizeAnnouncement(config.site_announcement)
  const showAnnouncement = Boolean(announcement && !dismissed)
  if (!showAnnouncement && !config.maintenance_mode) return null

  return (
    <div className="site-notice-editorial-wrap" role="status">
      {config.maintenance_mode && (
        <div className="site-notice-editorial warn">
          <span className="site-notice-badge warn" aria-hidden="true">
            <Wrench size={14} />
          </span>
          <span className="site-notice-copy">
            {isVi
              ? 'Hệ thống đang bảo trì một số phân hệ, trải nghiệm của bạn có thể tạm gián đoạn.'
              : 'The platform is undergoing brief maintenance; some features may be temporarily interrupted.'}
          </span>
        </div>
      )}

      {showAnnouncement && (
        <div className="site-notice-editorial">
          <span className="site-notice-badge" aria-hidden="true">
            <Compass size={14} />
          </span>
          <span className="site-notice-copy">{announcement}</span>
          <Link to="/guides" className="site-notice-link">
            {isVi ? 'Xem cẩm nang →' : 'Read guides →'}
          </Link>
          <button
            type="button"
            className="site-notice-dismiss"
            onClick={() => setDismissed(true)}
            aria-label={isVi ? 'Ẩn thông báo' : 'Dismiss announcement'}
            title={isVi ? 'Ẩn thông báo' : 'Dismiss'}
          >
            <X size={14} />
          </button>
        </div>
      )}
    </div>
  )
}
