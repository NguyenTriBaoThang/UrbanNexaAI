import { Suspense, lazy, useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowUpRight, ChevronDown, ChevronRight, Menu, Moon, Search, Sun, X } from 'lucide-react'
import { NAV, REPO_URL } from '../data/site'
import { usePrefs, useLabels } from '../atlas/Prefs'
const SearchDialog = lazy(() => import('./SearchDialog'))
const chapters = NAV.filter((n) => n.path !== '/')
const groups = [chapters.slice(0, 4), chapters.slice(4, 9), chapters.slice(9)]
export function Logo() {
  return (
    <a className="atlas-logo" href="#/" aria-label="UrbanNexaAI">
      <svg
        width="35"
        height="38"
        viewBox="0 0 36 38"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.5"
        strokeLinejoin="round"
        aria-hidden
      >
        <path d="M18 2 33 10.5v17L18 36 3 27.5v-17Z" />
        <path d="M10 14v10l5 3V11l11 6v9M21 14v16" />
      </svg>
      <span>
        UrbanNexa<span>AI</span>
      </span>
    </a>
  )
}
function RepoIcon() {
  return (
    <svg width="21" height="21" fill="currentColor" viewBox="0 0 24 24" aria-hidden>
      <path d="M12 .6a11.7 11.7 0 0 0-3.7 22.8c.58.1.8-.26.8-.56v-2.2c-3.26.7-3.95-1.37-3.95-1.37-.54-1.35-1.31-1.71-1.31-1.71-1.06-.73.08-.72.08-.72 1.17.08 1.79 1.2 1.79 1.2 1.04 1.8 2.74 1.28 3.41.98.11-.76.41-1.28.75-1.57-2.6-.3-5.34-1.3-5.34-5.79 0-1.28.46-2.33 1.21-3.15-.12-.3-.52-1.5.12-3.11 0 0 .99-.32 3.23 1.2 1.87-.52 3.95-.52 5.86 0 2.24-1.52 3.22-1.2 3.22-1.2.64 1.61.24 2.8.12 3.11.76.82 1.21 1.87 1.21 3.15 0 4.5-2.74 5.49-5.36 5.78.43.36.8 1.07.8 2.16v3.23c0 .31.22.67.81.56A11.7 11.7 0 0 0 12 .6Z" />
    </svg>
  )
}
function Index({ path, close }: { path: string; close?: () => void }) {
  const label = useLabels()
  const { vi } = usePrefs()
  return (
    <>
      {groups.map((group, i) => (
        <div key={i}>
          <span className="kicker">
            {(vi ? ['Nền tảng', 'Công nghệ', 'Tham khảo'] : ['Foundations', 'Technology', 'Reference'])[i]}
          </span>
          {group.map((n) => (
            <a
              key={n.path}
              href={'#' + n.path}
              aria-current={n.path === path ? 'page' : undefined}
              onClick={close}
            >
              {label(n)}
              <ChevronRight size={14} aria-hidden />
            </a>
          ))}
        </div>
      ))}
    </>
  )
}

export function Layout({ path, children }: { path: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const [searching, setSearching] = useState(false)
  const { vi, dark, language, theme } = usePrefs()
  const label = useLabels()
  const nav = useRef<HTMLElement>(null)
  const mobile = useRef<HTMLButtonElement>(null)
  const docs = useRef<HTMLButtonElement>(null)
  const special = ['/', '/graph', '/digital-twin'].includes(path)
  useEffect(() => {
    setOpen(false)
    setSearching(false)
  }, [path])
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setSearching(true)
        setOpen(false)
      }
      if (e.key === 'Escape' && open) {
        setOpen(false)
        ;(mobile.current?.offsetWidth ? mobile : docs).current?.focus()
      }
    }
    const outside = (e: Event) => {
      if (!nav.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('keydown', key)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    return () => {
      document.removeEventListener('keydown', key)
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
    }
  }, [open])
  const index = chapters.findIndex((n) => n.path === path)
  const prev = chapters[index - 1],
    next = chapters[index + 1]
  const toggle = () => setOpen((v) => !v)
  return (
    <>
      <a
        className="skip"
        href="#main"
        onClick={(e) => {
          e.preventDefault()
          document.getElementById('main')?.focus()
        }}
      >
        {vi ? 'Đến nội dung' : 'Skip to content'}
      </a>
      <header className="topbar" ref={nav}>
        <div className="wrap">
          <Logo />
          <nav className="site-links" aria-label={vi ? 'Điều hướng' : 'Main'}>
            <a href="#/" aria-current={path === '/' ? 'page' : undefined}>
              {vi ? 'Tổng quan' : 'Overview'}
            </a>
            <button
              type="button"
              ref={docs}
              onClick={toggle}
              aria-expanded={open}
              aria-controls="directory"
              className={!special ? 'current' : ''}
            >
              {vi ? 'Tài liệu' : 'Docs'}
              <ChevronDown size={14} />
            </button>
            <a href="#/graph" aria-current={path === '/graph' ? 'page' : undefined}>
              {vi ? 'Đồ thị tri thức' : 'Knowledge graph'}
            </a>
            <a href="#/digital-twin" aria-current={path === '/digital-twin' ? 'page' : undefined}>
              {vi ? 'Mô phỏng 3D' : '3D simulation'}
            </a>
          </nav>
          <div className="tools">
            <button
              className="find"
              onClick={() => {
                setOpen(false)
                setSearching(true)
              }}
              aria-label={vi ? 'Tìm tài liệu' : 'Search docs'}
            >
              <Search size={16} />
              <span>{vi ? 'Tìm kiếm' : 'Search'}</span>
              <kbd>Ctrl K</kbd>
            </button>
            <div className="languages" role="group" aria-label={vi ? 'Ngôn ngữ' : 'Language'}>
              <button
                type="button"
                lang="vi"
                aria-label="Tiếng Việt"
                title="Tiếng Việt"
                aria-pressed={vi}
                onClick={() => language('vi')}
              >
                VI
              </button>
              <button
                type="button"
                lang="en"
                aria-label="English"
                title="English"
                aria-pressed={!vi}
                onClick={() => language('en')}
              >
                EN
              </button>
            </div>
            <button
              onClick={theme}
              aria-label={dark ? (vi ? 'Giao diện sáng' : 'Light theme') : vi ? 'Giao diện tối' : 'Dark theme'}
            >
              {dark ? <Sun size={19} /> : <Moon size={19} />}
            </button>
            <a className="repo-link" href={REPO_URL} aria-label="GitHub" target="_blank" rel="noreferrer">
              <RepoIcon />
            </a>
            <button
              className="hamb"
              ref={mobile}
              aria-label={vi ? 'Mục lục' : 'Menu'}
              onClick={toggle}
              aria-expanded={open}
              aria-controls="directory"
            >
              {open ? <X /> : <Menu />}
            </button>
          </div>
        </div>
        {open && (
          <nav id="directory" className="directory" aria-label={vi ? 'Mục lục' : 'Directory'}>
            <Index path={path} close={() => setOpen(false)} />
          </nav>
        )}
      </header>
      <main id="main" tabIndex={-1} className={special ? 'wide-doc' : 'reader wrap'}>
        {special ? (
          children
        ) : (
          <>
            <nav className="rail" aria-label={vi ? 'Mục lục' : 'Chapters'}>
              <Index path={path} />
            </nav>
            <article className="article">
              <div className="crumb">
                <a href="#/">{vi ? 'Trang chủ' : 'Home'}</a>
                <ChevronRight size={14} />
                {index >= 0 && label(chapters[index])}
              </div>
              <div key={path}>{children}</div>
              <nav className="adjacent">
                {prev ? <a href={'#' + prev.path}>← {label(prev)}</a> : <span />}
                {next && <a href={'#' + next.path}>{label(next)} →</a>}
              </nav>
            </article>
          </>
        )}
      </main>
      <footer className="wrap atlas-end">
        <Logo />
        <span>
          {vi
            ? 'Tài liệu kỹ thuật · Bản mô phỏng trên trình duyệt'
            : 'Technical documentation · Browser simulations'}
        </span>
        <a href={REPO_URL} target="_blank" rel="noreferrer">
          GitHub <ArrowUpRight size={15} />
        </a>
      </footer>
      {searching && (
        <Suspense fallback={null}>
          <SearchDialog onClose={() => setSearching(false)} />
        </Suspense>
      )}
    </>
  )
}
