import { Suspense, useState, useRef, useEffect } from 'react'
import {
  Menu,
  X,
  User,
  LogOut,
  GitCompare,
  History,
  ChevronDown,
  Sun,
  Moon,
} from 'lucide-react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { logout } from '../api/client'
import { setTheme, useTheme } from '../theme'
import { useTranslation } from '../i18n'
import { dropHandOver, withTabStore } from '../components/trip/draftStore'
import { LanguageSwitcher } from '../components/common/LanguageSwitcher'
import { SiteNotice } from '../components/common/SiteNotice'
import { usePageViewTracking } from '../analytics'
import { sectionHue } from '../categories'

export function AppLayout() {
  const [open, setOpen] = useState(false)
  const [moreOpen, setMoreOpen] = useState(false)
  const [logoutState, setLogoutState] = useState<'idle' | 'pending' | 'error'>('idle')
  const [userDropdown, setUserDropdown] = useState(false)
  const [isOnline, setIsOnline] = useState(() => typeof navigator === 'undefined' || navigator.onLine)
  const { user, loading, setUser } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const theme = useTheme()
  const { t, locale } = useTranslation()
  const dropdownRef = useRef<HTMLDivElement>(null)
  const moreRef = useRef<HTMLDivElement>(null)
  usePageViewTracking()

  useEffect(() => {
    const online = () => setIsOnline(true)
    const offline = () => setIsOnline(false)
    window.addEventListener('online', online)
    window.addEventListener('offline', offline)
    return () => {
      window.removeEventListener('online', online)
      window.removeEventListener('offline', offline)
    }
  }, [])

  const isStaff = user?.role === 'admin' || user?.role === 'provider'
  const isMapRoute = ['/map', '/map-3d', '/vietnam-map', '/directions', '/routing'].some(
    (prefix) => location.pathname === prefix || location.pathname.startsWith(`${prefix}/`),
  )
  const primaryLinks = loading ? [] : [
    { to: '/explore', label: t('nav.explore') },
    { to: '/map', label: locale === 'vi' ? 'Bản đồ' : 'Map' },
    { to: '/cuisine', label: locale === 'vi' ? 'Ẩm thực Việt' : 'Cuisine' },
    { to: '/places', label: t('nav.places') },
    { to: '/guides', label: t('nav.guides') },
  ]
  const moreLinks = loading ? [] : [
    { to: '/modules', label: t('nav.modules') },
    { to: '/provider', label: t('nav.provider') },
    { to: '/about', label: t('nav.about') },
    ...(isStaff ? [{ to: user?.role === 'admin' ? '/admin' : '/provider-portal', label: user?.role === 'admin' ? t('nav.admin') : t('nav.providerPortal') }] : []),
  ]
  const isMoreActive = ['/modules', '/m1-m5', '/provider', '/about', '/admin', '/provider-portal'].some(
    (prefix) => location.pathname === prefix || location.pathname.startsWith(`${prefix}/`)
  )
  const moreLabel = locale === 'vi' ? 'Thêm' : 'More'

  useEffect(() => {
    setMoreOpen(false)
    setOpen(false)
    setUserDropdown(false)
    if (!location.hash && window.scrollY > 0) window.scrollTo({ top: 0, behavior: 'instant' })
  }, [location.pathname])

  // A guest who turns back from signing in no longer hands their trip to the next account.
  useEffect(() => {
    if (!loading && !user && !/^\/(login|register|forgot-password)$/.test(location.pathname)) withTabStore(dropHandOver)
  }, [loading, user, location.pathname])

  // Close dropdowns on click outside or Escape
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setUserDropdown(false)
      }
      if (moreRef.current && !moreRef.current.contains(event.target as Node)) {
        setMoreOpen(false)
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        // Focus inside a menu that closes would fall back to the page, so hand it to the menu's button.
        for (const menu of [moreRef.current, dropdownRef.current]) if (menu?.contains(document.activeElement)) menu.querySelector('button')?.focus()
        setOpen(false)
        setMoreOpen(false)
        setUserDropdown(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [])

  const handleLogout = async () => {
    if (logoutState === 'pending') return
    setLogoutState('pending')
    setUserDropdown(false)
    setOpen(false)
    try {
      await logout()
      setLogoutState('idle')
      setUser(null)
      navigate('/', { replace: true })
    } catch {
      setLogoutState('error')
    }
  }

  const roleLabels: Record<string, { label: string; color: string }> = {
    traveler: { label: t('nav.role.traveler'), color: 'badge-role-traveler' },
    provider: { label: t('nav.role.provider'), color: 'badge-role-provider' },
    admin: { label: t('nav.role.admin'), color: 'badge-role-admin' },
  }

  const userInitials = (user?.display_name || user?.email || 'U')
    .slice(0, 2)
    .toUpperCase()

  return (
    <div className="app-frame-3d" data-page={location.pathname === '/' ? 'home' : location.pathname.split('/')[1]}>
      <a href="#main-content" className="skip-to-content">
        {t('common.skipToContent')}
      </a>
      {user && logoutState === 'error' && (
        <div role="alert" className="verify-bar" style={{ position: 'fixed', inset: '0 0 auto', zIndex: 2100 }}>
          {locale === 'vi' ? 'Chưa thể đăng xuất.' : 'Could not sign out.'}{' '}
          <button type="button" style={{ textDecoration: 'underline', color: 'inherit' }} onClick={handleLogout}>
            {locale === 'vi' ? 'Thử lại' : 'Retry'}
          </button>
        </div>
      )}
      {!isOnline && <div role="status" aria-live="polite" className="verify-bar">
        {t('common.offlineBanner')}
      </div>}
      <div className="header-outer-sticky">
        <header className="site-header-3d">
        <div className="header-inner">
          <NavLink to="/" className="brand-3d" aria-label={locale === "vi" ? "UrbanNexaAI, Trang chủ" : "UrbanNexaAI, Home"} onClick={() => setOpen(false)}>
            <div className="brand-gem-3d">
              <svg viewBox="0 0 44 44" width="40" height="40" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
                <path d="M22 2 40 12.5v19L22 42 4 31.5v-19Z" />
                <path d="M10 28V16l7 4v12l5 3V10l6 4v13l6-3v-8M28 31l6-3" />
              </svg>
            </div>
            <div className="brand-text">
              <span className="brand-title">
                UrbanNexa<span className="brand-ai-chip">AI</span>
              </span>
            </div>
          </NavLink>

          {/* Desktop Navigation: 4 primary items + "Thêm" dropdown */}
          <nav className="desktop-nav-3d" aria-label={locale === 'vi' ? 'Điều hướng chính' : 'Main navigation'}>
            {primaryLinks.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                viewTransition
                data-hue={sectionHue(link.to)}
                className={({ isActive }) =>
                  isActive || (link.to === '/map' && isMapRoute) ? 'nav-link-3d nav-link-active-3d' : 'nav-link-3d'
                }
              >
                {link.label}
              </NavLink>
            ))}

            {moreLinks.length > 0 && (
              <div className="nav-more-wrap" ref={moreRef}>
                <button
                  type="button"
                  className={`nav-link-3d nav-more-trigger ${isMoreActive || moreOpen ? 'nav-link-active-3d' : ''}`}
                  onClick={() => setMoreOpen((prev) => !prev)}
                  aria-expanded={moreOpen}
                >
                  <span>{moreLabel}</span>
                  <ChevronDown size={14} className={`nav-more-chevron ${moreOpen ? 'chevron-rotated' : ''}`} />
                </button>

                {moreOpen && (
                  <div className="nav-more-menu">
                    {moreLinks.map((link) => (
                      <NavLink
                        key={link.to}
                        to={link.to}
                        viewTransition
                        data-hue={sectionHue(link.to)}
                        onClick={() => setMoreOpen(false)}
                        className={({ isActive }) =>
                          isActive ? 'nav-more-item nav-more-item-active' : 'nav-more-item'
                        }
                      >
                        {link.label}
                      </NavLink>
                    ))}
                  </div>
                )}
              </div>
            )}
          </nav>

          {/* Header Action / User Menu Area */}
          <div className="header-actions-area">
            {!loading && (!user || user.role === 'traveler') && (
              <NavLink to="/chat" className="header-cta-3d">
                {t('nav.chat')}
              </NavLink>
            )}

            {/* Language Switcher (VN / EN) */}
            <LanguageSwitcher className="header-lang-desktop" />

            {/* User Account Menu */}
            {user ? (
              <div className="user-dropdown-container" ref={dropdownRef}>
                <button
                  type="button"
                  className="user-profile-trigger"
                  onClick={() => setUserDropdown(!userDropdown)}
                  aria-expanded={userDropdown}
                  aria-label={t('common.accountMenu')}
                >
                  <div className="user-avatar-gem">
                    <span>{userInitials}</span>
                  </div>
                  <div className="user-meta-brief">
                    <span className="user-brief-name">
                      {user.display_name || user.email.split('@')[0]}
                    </span>
                    <span className={`user-role-micro ${roleLabels[user.role]?.color || ''}`}>
                      {roleLabels[user.role]?.label || user.role}
                    </span>
                  </div>
                  <ChevronDown
                    size={14}
                    className={`dropdown-chevron ${userDropdown ? 'chevron-rotated' : ''}`}
                  />
                </button>

                {userDropdown && (
                  <div className="user-dropdown-panel animate-fadeIn">
                    <div className="dropdown-user-header">
                      <div className="user-avatar-large">{userInitials}</div>
                      <div className="header-info">
                        <strong>{user.display_name || user.email.split('@')[0]}</strong>
                        <small>{user.email}</small>
                        <span className="role-tag-pill">
                          {roleLabels[user.role]?.label || user.role}
                        </span>
                      </div>
                    </div>

                    <div className="dropdown-menu-list">
                      {staffPortal && (
                        <NavLink to={staffPortal.to} className="dropdown-menu-item" onClick={() => setUserDropdown(false)}>
                          {staffPortal.label}
                        </NavLink>
                      )}
                      <NavLink
                        to="/profile"
                        className="dropdown-menu-item"
                        onClick={() => setUserDropdown(false)}
                      >
                        <User size={16} className="text-emerald" />
                        <div>
                          <span>{t('nav.profile')}</span>
                          <small>{t('nav.profileDesc')}</small>
                        </div>
                      </NavLink>

                      {user.role === 'traveler' && (
                        <NavLink
                          to="/compare"
                          className="dropdown-menu-item"
                          onClick={() => setUserDropdown(false)}
                        >
                          <GitCompare size={16} className="text-cyan" />
                          <div>
                            <span>{t('nav.compare')}</span>
                            <small>{t('nav.compareDesc')}</small>
                          </div>
                        </NavLink>
                      )}

                      {user.role === 'traveler' && (
                        <NavLink
                          to="/history"
                          className="dropdown-menu-item"
                          onClick={() => setUserDropdown(false)}
                        >
                          <History size={16} className="text-emerald" />
                          <div>
                            <span>{t('nav.tripHistory')}</span>
                            <small>{t('nav.tripHistoryDesc')}</small>
                          </div>
                        </NavLink>
                      )}

                      <div className="dropdown-divider" />

                      <button
                        type="button"
                        className="dropdown-menu-item item-logout"
                        disabled={logoutState === 'pending'}
                        onClick={handleLogout}
                      >
                        <LogOut size={16} />
                        <span>{t('nav.logout')}</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="guest-action-group">
                <NavLink to="/login" className="btn-login-ghost">
                  {t('nav.login')}
                </NavLink>
              </div>
            )}

            {/* Dark / Light Theme Toggle */}
            <button
              type="button"
              className="theme-toggle-3d"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label={theme === 'dark' ? t('nav.themeLight') : t('nav.themeDark')}
              title={theme === 'dark' ? t('nav.themeLight') : t('nav.themeDark')}
            >
              {theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
            </button>

            {/* Mobile Burger Toggle */}
            <button
              className="menu-toggle-3d" aria-expanded={open}
              onClick={() => setOpen(!open)}
              aria-label={open ? t('nav.close') : t('nav.menu')}
            >
              {open ? <X size={22} /> : <Menu size={22} />}
            </button>
          </div>
        </div>

        {/* Mobile Slide-down Drawer */}
        {open && (
          <div className="mobile-nav-drawer animate-fadeIn">
            <div className="mobile-links-list">
              <div className="mobile-lang-row" style={{ padding: '8px 12px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--border-subtle)' }}>
                <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-muted)' }}>{t('common.langLabel')}:</span>
                <LanguageSwitcher />
              </div>

              {primaryLinks.map((link) => (
                <NavLink
                  key={link.to}
                  to={link.to}
                  data-hue={sectionHue(link.to)}
                  onClick={() => setOpen(false)}
                  className={({ isActive }) =>
                    isActive || (link.to === '/map' && isMapRoute) ? 'mobile-nav-item mobile-nav-active' : 'mobile-nav-item'
                  }
                >
                  {link.label}
                </NavLink>
              ))}

              {!loading && (!user || user.role === 'traveler') && (
                <NavLink
                  to="/chat"
                  onClick={() => setOpen(false)}
                  className={({ isActive }) =>
                    isActive ? 'mobile-nav-item mobile-nav-active' : 'mobile-nav-item'
                  }
                >
                  {t('nav.chat')}
                </NavLink>
              )}

              {moreLinks.length > 0 && (
                <>
                  <div className="mobile-nav-group-label">{moreLabel}</div>
                  {moreLinks.map((link) => (
                    <NavLink
                      key={link.to}
                      to={link.to}
                      onClick={() => setOpen(false)}
                      className={({ isActive }) =>
                        isActive ? 'mobile-nav-item mobile-nav-active' : 'mobile-nav-item'
                      }
                    >
                      {link.label}
                    </NavLink>
                  ))}
                </>
              )}

              <div className="mobile-nav-divider" />

              {user ? (
                <>
                  {staffPortal && (
                    <NavLink to={staffPortal.to} className="mobile-nav-item" onClick={() => setOpen(false)}>
                      {staffPortal.label}
                    </NavLink>
                  )}
                  <NavLink
                    to="/profile"
                    onClick={() => setOpen(false)}
                    className="mobile-nav-item"
                  >
                    <User size={16} className="text-emerald" />
                    <span>{t('nav.profile')} ({user.display_name || user.email.split('@')[0]})</span>
                  </NavLink>
                  {user.role === 'traveler' && (
                    <NavLink
                      to="/compare"
                      onClick={() => setOpen(false)}
                      className="mobile-nav-item"
                    >
                      <GitCompare size={16} className="text-cyan" />
                      <span>{t('nav.compare')}</span>
                    </NavLink>
                  )}
                  {user.role === 'traveler' && (
                    <NavLink
                      to="/history"
                      onClick={() => setOpen(false)}
                      className="mobile-nav-item"
                    >
                      <History size={16} className="text-emerald" />
                      <span>{t('nav.tripHistory')}</span>
                    </NavLink>
                  )}
                  <button
                    type="button"
                    className="mobile-nav-item text-rose"
                    disabled={logoutState === 'pending'}
                    onClick={handleLogout}
                  >
                    <LogOut size={16} />
                    <span>{t('nav.logout')}</span>
                  </button>
                </>
              ) : (
                <div className="mobile-guest-buttons">
                  <NavLink
                    to="/login"
                    onClick={() => setOpen(false)}
                    className="btn-secondary-3d w-full text-center"
                  >
                    {t('nav.login')}
                  </NavLink>
                  <NavLink
                    to="/register"
                    onClick={() => setOpen(false)}
                    className="btn-primary-3d w-full text-center"
                  >
                    {t('nav.register')}
                  </NavLink>
                </div>
              )}
            </div>
          </div>
        )}
      </header>
      </div>

      {/* Main Content Area */}
      <main id="main-content" className="main-content-3d" data-hue={sectionHue(location.pathname)}>
        {location.pathname !== '/' && <SiteNotice />}
        <Suspense fallback={<div className="nx-skeleton nx-route-load" role="status" aria-label={locale === 'vi' ? 'Đang tải' : 'Loading'} />}>
          <Outlet />
        </Suspense>
      </main>

      <footer className="site-footer-3d">
        <div className="footer-wrap">
          <div className="footer-top">
            <div className="footer-brand-col">
              <NavLink to="/" className="footer-brand-title">UrbanNexaAI</NavLink>
              <p className="footer-desc">{t('footer.desc')}</p>
            </div>

            <div className="footer-links-col">
              <span className="footer-col-title">{t('footer.colExplore')}</span>
              {loading ? null : (!user || user.role === 'traveler') ? (
                <>
                  <NavLink to="/explore">{t('nav.explore')}</NavLink>
                  <NavLink to="/chat">{t('nav.chat')}</NavLink>
                  <NavLink to="/guides">{t('nav.guides')}</NavLink>
                  <NavLink to="/modules">{t('nav.modules')}</NavLink>
                  <NavLink to="/provider">{t('nav.provider')}</NavLink>
                  <NavLink to="/about">{t('nav.about')}</NavLink>
                  {user && <NavLink to="/compare">{t('nav.compare')}</NavLink>}
                </>
              ) : (
                <NavLink to={user.role === 'admin' ? '/admin' : '/provider-portal'}>
                  {user.role === 'admin' ? t('nav.admin') : t('nav.providerPortal')}
                </NavLink>
              )}
            </div>

            <div className="footer-links-col">
              <span className="footer-col-title">{t('footer.colPolicy')}</span>
              <ul>
                <li>{t('footer.noHallucination')}</li>
                <li>{t('footer.timeTransparency')}</li>
                <li>{t('footer.noMiddleman')}</li>
              </ul>
            </div>
          </div>

          <div className="footer-bottom">
            <span>{t('footer.copyright')}</span>
            <span>{t('footer.coords')}</span>
          </div>
        </div>
      </footer>
    </div>
  )
}
