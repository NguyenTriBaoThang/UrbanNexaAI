import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'

type Locale = 'vi' | 'en'
type Theme = 'dark' | 'light'
function setting<T extends string>(key: string, initial: T) {
  try {
    return (localStorage.getItem('atlas.' + key) as T) || initial
  } catch {
    return initial
  }
}
const Prefs = createContext({ vi: true, dark: true, language() {}, theme() {} })

export function Preferences({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>(() => setting<Locale>('lang', 'vi'))
  const [mode, setMode] = useState<Theme>(() => setting<Theme>('mode', 'dark'))
  const vi = locale === 'vi',
    dark = mode === 'dark'
  useEffect(() => {
    document.documentElement.lang = locale
    document.documentElement.dataset.mode = mode
    try {
      localStorage.setItem('atlas.lang', locale)
      localStorage.setItem('atlas.mode', mode)
    } catch {
      /* Private browsing */
    }
  }, [locale, mode])
  return (
    <Prefs.Provider
      value={{
        vi,
        dark,
        language: () => setLocale(vi ? 'en' : 'vi'),
        theme: () => setMode(dark ? 'light' : 'dark'),
      }}
    >
      {children}
    </Prefs.Provider>
  )
}
export const usePrefs = () => useContext(Prefs)
export const vietnamese: Record<string, string> = {
  home: 'Trang chủ',
  overview: 'Tổng quan dự án',
  architecture: 'Kiến trúc hệ thống',
  concierge: 'Trợ lý AI',
  planning: 'Tối ưu lịch trình',
  ml: 'Học máy',
  'digital-twin': 'Mô phỏng 3D',
  platform: 'Các cổng ứng dụng',
  api: 'Tra cứu API',
  demo: 'Hướng dẫn demo',
  roadmap: 'Hướng phát triển',
  graph: 'Đồ thị tri thức',
  guide: 'Cẩm nang GeoAI',
}
export function useLabels() {
  const { vi } = usePrefs()
  return (n: { id: string; label: string }) => (vi ? (vietnamese[n.id] ?? n.label) : n.label)
}
