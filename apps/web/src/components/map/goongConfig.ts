import { useEffect, useState } from 'react'
import { loadSiteConfig } from '../../api/siteConfig'

const buildKey = import.meta.env.VITE_GOONG_MAPTILES_KEY?.trim() || ''

/** null while loading, empty string when no browser map token is configured. */
export function useGoongMapKey() {
  const [key, setKey] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    void loadSiteConfig().then(({ maptiles_key }) => {
      if (active) setKey(maptiles_key?.trim() || buildKey)
    })
    return () => { active = false }
  }, [])
  return key
}
