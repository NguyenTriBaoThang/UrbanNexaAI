import { Suspense, lazy, useEffect, useRef } from 'react'
import { useRoute } from './router'
import { useLabels, usePrefs } from './atlas/Prefs'
import { NAV } from './data/site'
import { Layout } from './components/Layout'

const pages: Record<string, React.LazyExoticComponent<() => React.JSX.Element>> = {
  '/': lazy(() => import('./atlas/Landing')),
  '/guide': lazy(() => import('./atlas/Guide')),
  '/graph': lazy(() => import('./atlas/Knowledge')),
  '/overview': lazy(() => import('./pages/Overview')),
  '/architecture': lazy(() => import('./pages/Architecture')),
  '/concierge': lazy(() => import('./pages/Concierge')),
  '/planning': lazy(() => import('./pages/Planning')),
  '/ml': lazy(() => import('./pages/ML')),
  '/digital-twin': lazy(() => import('./pages/DigitalTwin')),
  '/platform': lazy(() => import('./pages/Platform')),
  '/api': lazy(() => import('./pages/ApiExplorer')),
  '/demo': lazy(() => import('./pages/Demo')),
  '/roadmap': lazy(() => import('./pages/Roadmap')),
}

export function App() {
  const { vi } = usePrefs()
  const path = useRoute()
  const Page = pages[path]
  const label = useLabels()
  const item = NAV.find((n) => n.path === path)
  const first = useRef(true)
  const siteTitle = vi ? 'Tài liệu UrbanNexaAI' : 'UrbanNexaAI Docs'
  const title = item && item.id !== 'home' ? `${label(item)} · ${siteTitle}` : siteTitle

  useEffect(() => {
    document.title = title
  }, [title])

  // Move focus to the page on navigation so keyboard and screen-reader users start at the top.
  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    document.getElementById('main')?.focus({ preventScroll: true })
  }, [path])

  return (
    <Layout path={path}>
      <Suspense
        fallback={
          <p className="loading" role="status">
            {vi ? 'Đang tải…' : 'Loading…'}
          </p>
        }
      >
        {Page ? <Page /> : <NotFound />}
      </Suspense>
    </Layout>
  )
}

function NotFound() {
  const { vi } = usePrefs()
  return (
    <section className="page narrow">
      <h1>{vi ? 'Không tìm thấy trang' : 'Page not found'}</h1>
      <p>
        <a href="#/">{vi ? 'Về trang chủ' : 'Back to the overview'}</a>
      </p>
    </section>
  )
}
