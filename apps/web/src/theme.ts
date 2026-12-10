import { useSyncExternalStore } from 'react'

// Initial theme is applied by the inline script in index.html (before first paint).
export type Theme = 'light' | 'dark'

const META_COLOR: Record<Theme, string> = { dark: '#06101E', light: '#FAF7F0' }

export function getTheme(): Theme {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

export function setTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme
  try {
    localStorage.setItem('urbannexa_theme', theme)
  } catch {
    // storage blocked (private mode) — theme still applies for this session
  }
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', META_COLOR[theme])
  window.dispatchEvent(new Event('themechange'))
}

function subscribe(onChange: () => void) {
  window.addEventListener('themechange', onChange)
  return () => window.removeEventListener('themechange', onChange)
}

export function useTheme() {
  return useSyncExternalStore(subscribe, getTheme)
}
