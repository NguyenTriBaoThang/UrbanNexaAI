import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { matchPath, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Globe, Menu, Moon, Sun, X, type LucideIcon } from 'lucide-react'
import { BrandLogo } from './Brand'
import { UserMenu } from './UserMenu'

export type Hue = 'cobalt' | 'orange' | 'pink' | 'green' | 'teal' | 'plum' | 'gold'
/** `hue` is the page's line colour: its stop in the rail, its sign and its main buttons. */
export type NavItem = { hue: Hue; to: string; label: string; icon: LucideIcon; end?: boolean; badge?: number }
export type NavGroup = { title?: string; items: NavItem[] }

const english: Record<string, string> = {
  'Portal Đối tác': 'Partner portal',
  'Tổng quan': 'Overview',
  'Thống kê': 'Analytics',
  'Kinh doanh': 'Business',
  'Trải nghiệm & Slot': 'Experiences & slots',
  'Lịch slot': 'Slot calendar',
  'Đặt chỗ': 'Bookings',
  'Địa điểm của tôi': 'My places',
  'Đánh giá': 'Reviews',
  'Nguồn xác minh': 'Evidence',
  'Trợ lý cập nhật ca': 'Slot assistant',
  'Tài khoản': 'Account',
  'Trung tâm Tính năng GeoAI': 'GeoAI modules',
  'Hồ sơ đối tác': 'Partner profile',
  'Nhật ký hoạt động': 'Activity log',
  'Portal Quản trị': 'Administration',
  'Quản lý': 'Management',
  'Đối tác': 'Partners',
  'Người dùng': 'Users',
  'Phân quyền': 'Access control',
  'Nội dung': 'Content',
  'Bản sao Số 3D & Hiệu chỉnh': 'Digital twin calibration',
  'Tạo mô hình 3D': 'Generate 3D models',
  'Địa điểm & Danh thắng': 'Places & landmarks',
  'Quản lý POI theo ô H3': 'H3 cell manager',
  'Bản đồ H3 & Địa giới': 'H3 & boundaries',
  'Câu chuyện địa danh 3D': 'Landmark stories',
  'Nội dung website': 'Site content',
  'Nhập liệu & Trùng lặp': 'Import & duplicates',
  'Hệ thống': 'System',
  'Vận hành': 'Operations',
  'Tích hợp & API keys': 'Integrations & API keys',
  'Cài đặt website': 'Site settings',
  'Công cụ AI': 'AI tools',
  'Rủi ro ngập': 'Flood risk',
  'Nhật ký hệ thống': 'Audit log',
  'Báo giá': 'Tour quotes',
  'Bảng giá': 'Rate cards',
  'Đối chiếu': 'Reconciliation',
  'Biên lợi nhuận': 'Margins',
  'ROI': 'ROI',
  'Cài đặt': 'Settings',
  'Portal Điều hành tour': 'Tour operations'
}

const PortalDisplay = createContext<{ locale: 'vi' | 'en'; night: boolean }>({ locale: 'vi', night: false })

export function usePortalDisplay() {
  return useContext(PortalDisplay)
}

function usePortalLocale() {
  const [locale, setLocaleState] = useState<'vi' | 'en'>(() => {
    try {
      return localStorage.getItem('locale') === 'en' ? 'en' : 'vi'
    } catch {
      return 'vi'
    }
  })

  const toggleLocale = () => {
    const next = locale === 'vi' ? 'en' : 'vi'
    setLocaleState(next)
    try {
      localStorage.setItem('locale', next)
    } catch {
      // ignore
    }
  }

  return { locale, toggleLocale, label: (text: string) => locale === 'en' ? english[text] ?? text : text }
}

/** Sidebar + topbar frame shared by the partner, operator, and admin areas. */
export function PortalShell({ area, nav, sidebarFooter, banner }: { area: string; nav: NavGroup[]; sidebarFooter?: ReactNode; banner?: ReactNode }) {
  const [night, setNight] = useState(() => document.documentElement.dataset.theme === 'dark')
  function toggleTheme() {
    const theme = night ? 'light' : 'dark'
    document.documentElement.dataset.theme = theme
    setNight(!night)
    try { localStorage.setItem('urbannexa_theme', theme) } catch { /* Session only */ }
  }
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  const { locale, toggleLocale, label } = usePortalLocale()
  useEffect(() => setMobileOpen(false), [location.pathname])

  useEffect(() => {
    if (!mobileOpen) return
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') setMobileOpen(false) }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [mobileOpen])

  const here = nav.flatMap((group) => group.items).find((item) => matchPath({ path: item.to, end: !!item.end }, location.pathname))
  const drawer = useRef<HTMLElement>(null)
  useEffect(() => { if (mobileOpen) drawer.current?.querySelector('button')?.focus() }, [mobileOpen])

  const sidebar = (
    <div lang={locale} className="portal-rail">
      <div className="rail-brand"><BrandLogo subtitle={label(area)} /></div>
      <nav aria-label={label(area)}>
        {nav.map((group, index) => (
          <div key={group.title ?? index} className="rail-group">
            {group.title && <p>{label(group.title)}</p>}
            {group.items.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end} data-hue={item.hue} className="rail-stop" viewTransition>
                <i className="rail-icon"><item.icon aria-hidden="true" /></i>
                <span>{label(item.label)}</span>
                {!!item.badge && <span className="rail-badge">{item.badge}</span>}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      {sidebarFooter && <div className="rail-foot">{sidebarFooter}</div>}
    </div>
  )

  return (
    <div className="portal-frame min-h-screen" data-hue={here?.hue}>
      <a href="#portal-main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-brand-600 focus:px-4 focus:py-3 focus:text-sm focus:font-semibold focus:text-plate-ink">
        {locale === 'en' ? 'Skip to main content' : 'Chuyển tới nội dung chính'}
      </a>
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-[272px] lg:block">{sidebar}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="animate-fade-in absolute inset-0 bg-[#111a24]/55" onClick={() => setMobileOpen(false)} />
          <aside ref={drawer} className="rail-drawer absolute inset-y-0 left-0 w-[min(20rem,88vw)] shadow-pop">
            <button type="button" aria-label={locale === 'vi' ? 'Đóng menu' : 'Close menu'} onClick={() => setMobileOpen(false)} className="bar-button absolute right-2 top-3.5 z-10"><X size={20} /></button>
            {sidebar}
          </aside>
        </div>
      )}
      <header lang={locale} className="portal-bar">
        <button type="button" aria-expanded={mobileOpen} aria-label={locale === 'vi' ? 'Mở menu' : 'Open menu'} onClick={() => setMobileOpen(true)} className="bar-button is-menu"><Menu size={20} /></button>
        <span className="portal-area">{label(area)}</span>
        <button type="button" onClick={toggleTheme} aria-pressed={night} aria-label={locale === 'vi' ? 'Chế độ tối' : 'Dark mode'} className="bar-button">
          {night ? <Sun size={19} /> : <Moon size={19} />}
        </button>
        <button type="button" onClick={toggleLocale} className="bar-button" aria-label={locale === 'vi' ? 'Chuyển điều hướng sang tiếng Anh' : 'Switch navigation to Vietnamese'}>
          <Globe size={18} />{locale.toUpperCase()}
        </button>
        <UserMenu />
      </header>
      <main id="portal-main" tabIndex={-1}>{banner && <div className="mb-5">{banner}</div>}<PortalDisplay.Provider value={{ locale, night }}><Outlet /></PortalDisplay.Provider></main>
    </div>
  )
}
