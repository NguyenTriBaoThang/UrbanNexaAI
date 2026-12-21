import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { Globe, Menu, Moon, Sun, X, type LucideIcon } from 'lucide-react'
import { BrandLogo } from './Brand'
import { UserMenu } from './UserMenu'
import { cx } from './ui'

export type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean; badge?: number }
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
  'Tạo mô hình 3D · Meshy': 'Generate 3D · Meshy',
  'Địa điểm & Danh thắng': 'Places & landmarks',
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

  const sidebar = (
    <div lang={locale} className="portal-rail flex h-full flex-col bg-white">
      <div className="flex h-16 items-center border-b border-slate-100 px-5"><BrandLogo dark subtitle={label(area)} /></div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4" aria-label={label(area)}>
        {nav.map((group, index) => (
          <div key={group.title ?? index} className="space-y-0.5">
            {group.title && <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">{label(group.title)}</p>}
            {group.items.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end}
                className={({ isActive }) => cx(
                  'group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition',
                  isActive ? 'bg-brand-50 text-brand-700 ring-1 ring-brand-200/70' : 'text-slate-600 hover:bg-slate-100 hover:text-ink',
                )}>
                {({ isActive }) => (
                  <>
                    <item.icon className={cx('h-[18px] w-[18px]', isActive ? 'text-brand-600' : 'text-slate-400 group-hover:text-ink')} />
                    <span className="flex-1">{label(item.label)}</span>
                    {!!item.badge && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-700">{item.badge}</span>}
                  </>
                )}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      {sidebarFooter && <div className="border-t border-slate-200 p-4">{sidebarFooter}</div>}
    </div>
  )

  return (
    <div className="portal-frame min-h-screen">
      <a href="#portal-main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-brand-600 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white">
        {locale === 'en' ? 'Skip to main content' : 'Chuyển tới nội dung chính'}
      </a>
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 border-r border-slate-200 bg-white lg:block">{sidebar}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="animate-fade-in absolute inset-0 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
          <aside className="animate-slide-in absolute inset-y-0 left-0 w-72 bg-white shadow-pop">
            <button type="button" aria-label={locale === "vi" ? "Đóng menu" : "Close menu"} onClick={() => setMobileOpen(false)} className="absolute right-3 top-4 rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"><X className="h-5 w-5" /></button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header lang={locale} className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/85 px-4 backdrop-blur sm:px-6 lg:px-8">
          <button type="button" aria-expanded={mobileOpen} aria-label={locale === "vi" ? "Mở menu" : "Open menu"} onClick={() => setMobileOpen(true)} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 lg:hidden"><Menu className="h-5 w-5" /></button>
          <span className="portal-area">{label(area)}</span>
          <div className="flex-1" />
          <button type="button" onClick={toggleTheme} aria-pressed={night}
            aria-label={locale === 'vi' ? 'Chế độ tối' : 'Dark mode'} className="portal-theme">
            {night ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          <button
            type="button"
            onClick={toggleLocale}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-ink transition hover:border-brand-400"
            aria-label={locale === "vi" ? "Chuyển điều hướng sang tiếng Anh" : "Switch navigation to Vietnamese"}
          >
            <Globe className="h-3.5 w-3.5 text-brand-600" />
            <span>{locale.toUpperCase()}</span>
          </button>
          <UserMenu />
        </header>
        <main id="portal-main" tabIndex={-1} className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">{banner && <div className="mb-6">{banner}</div>}<Outlet /></main>
      </div>
    </div>
  )
}
