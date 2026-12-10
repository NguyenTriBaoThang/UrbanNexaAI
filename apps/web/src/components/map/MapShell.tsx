import type { ReactNode } from 'react'
import { Compass, Layers } from 'lucide-react'

export type MapShellLayer = '2d' | '3d' | 'h3'

export function MapShell({
  title,
  subtitle,
  activeLayer = '3d',
  onLayerChange,
  rightControls,
  footerLeft,
  footerRight,
  children,
}: {
  title: string
  subtitle?: string
  activeLayer?: MapShellLayer
  onLayerChange?: (layer: MapShellLayer) => void
  rightControls?: ReactNode
  footerLeft?: ReactNode
  footerRight?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="map-shell" aria-label={title}>
      <div className="map-shell-bar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <Compass size={18} className="text-emerald" aria-hidden="true" />
          <div>
            <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>{title}</div>
            {subtitle && (
              <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>{subtitle}</div>
            )}
          </div>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
          {onLayerChange && (
            <div className="map-shell-tabs" role="tablist" aria-label="Map layer mode">
              {(
                [
                  { id: '2d', label: '2D OSM/Goong' },
                  { id: '3d', label: '3D Digital Twin' },
                  { id: 'h3', label: 'H3 Res 9' },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={activeLayer === tab.id}
                  className={`map-shell-tab ${activeLayer === tab.id ? 'active' : ''}`}
                  onClick={() => onLayerChange(tab.id)}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          )}
          {rightControls}
        </div>
      </div>

      <div className="map-shell-stage">{children}</div>

      <div className="map-shell-footer">
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <Layers size={14} className="text-cyan" aria-hidden="true" />
          <span>{footerLeft ?? 'WGS84 (SRID 4326) · Asia/Ho_Chi_Minh'}</span>
        </div>
        <div>{footerRight ?? 'UrbanNexaAI GeoAI Shell'}</div>
      </div>
    </section>
  )
}
