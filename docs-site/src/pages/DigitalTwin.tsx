import { useRef, useState } from 'react'
import { Minus, Plus, RotateCcw } from 'lucide-react'
import { examplesFor } from '../data/extra'
import { City } from '../atlas/City'
import { motorbike } from '../atlas/routes.json'
import walking from '../atlas/walking.json'
import { usePrefs } from '../atlas/Prefs'
import { DemoLabel, Callout } from '../components/ui'

const routes = [motorbike, walking]
const W = 760,
  H = 380,
  X0 = 120,
  Y0 = 100
export default function DigitalTwin() {
  const { vi } = usePrefs()
  const { TWIN_EXPERIENCES, TWIN_POIS } = examplesFor(vi)
  const routePts = ['p4', 'p2', 'p1', 'p5', 'p3'].map((id) => TWIN_POIS.find((p) => p.id === id)!)
  const [z, setZ] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [sel, setSel] = useState<string | null>('p1')
  const [hover, setHover] = useState<string | null>(null)
  const drag = useRef<{ x: number; y: number } | null>(null)

  const zoom = (d: number) => setZ((v) => Math.min(3, Math.max(1, +(v + d).toFixed(2))))
  const reset = () => {
    setZ(1)
    setPan({ x: 0, y: 0 })
  }
  const all = [
    ...TWIN_POIS.map((p) => ({ ...p, type: 'POI' })),
    ...TWIN_EXPERIENCES.map((e) => ({ ...e, kind: 'Experience', type: 'Experience' })),
  ]
  const active = all.find((a) => a.id === (hover ?? sel))

  return (
    <section className="wrap laboratory">
      <p className="kicker">
        <span />
        {vi ? 'Bản sao số / TP.HCM' : 'Digital twin / HCMC'}
      </p>
      <h1>{vi ? 'Mô phỏng tuyến đường 3D' : '3D route simulation'}</h1>
      <p className="lab-lead">
        {vi
          ? 'Cùng điểm đầu và điểm cuối, mỗi phương tiện có một mạng đường riêng. Thử hai lộ trình đã lưu để so sánh.'
          : 'Compare two recorded routes between the same places using different transport networks.'}
      </p>
      <City paths={routes} />
      <p className="lab-note">
        {vi
          ? 'Tuyến từ bộ dữ liệu kiểm thử, thời gian ước tính tại lúc lưu. Năm mô hình lấy từ dự án, các khối nhà và độ cao chỉ minh họa.'
          : 'Saved test routes with historical travel estimates. Five project landmarks, illustrative massing and heights.'}
      </p>
      <h2>{vi ? 'Địa điểm và trải nghiệm' : 'Places and experiences'}</h2>
      <div>
        <DemoLabel>
          {vi ? 'bố cục minh họa, không dùng tọa độ khảo sát' : 'schematic layout, not surveyed coordinates'}
        </DemoLabel>
        <div className="twin">
          <div className="twin-view">
            <div className="twin-tools" role="group" aria-label={vi ? 'Điều khiển bản đồ' : 'Map controls'}>
              <button
                type="button"
                className="icon-btn"
                onClick={() => zoom(0.4)}
                aria-label={vi ? 'Phóng to' : 'Zoom in'}
              >
                <Plus size={16} aria-hidden />
              </button>
              <button
                type="button"
                className="icon-btn"
                onClick={() => zoom(-0.4)}
                aria-label={vi ? 'Thu nhỏ' : 'Zoom out'}
              >
                <Minus size={16} aria-hidden />
              </button>
              <button
                type="button"
                className="icon-btn"
                onClick={reset}
                aria-label={vi ? 'Đặt lại góc nhìn' : 'Reset view'}
              >
                <RotateCcw size={16} aria-hidden />
              </button>
            </div>
            <svg
              viewBox={`${X0} ${Y0} ${W} ${H}`}
              role="group"
              aria-label={
                vi
                  ? 'Sơ đồ thành phố. Dùng phím Tab để chọn các điểm.'
                  : 'City schematic. Use Tab to move between markers.'
              }
              onPointerDown={(e) => {
                drag.current = { x: e.clientX, y: e.clientY }
              }}
              onPointerMove={(e) => {
                if (drag.current && z > 1) {
                  const d = drag.current
                  drag.current = { x: e.clientX, y: e.clientY }
                  setPan((p) => ({ x: p.x + (e.clientX - d.x) / z, y: p.y + (e.clientY - d.y) / z }))
                }
              }}
              onPointerUp={() => {
                drag.current = null
              }}
              onPointerLeave={() => {
                drag.current = null
              }}
            >
              <defs>
                <pattern id="tg" width="40" height="40" patternUnits="userSpaceOnUse">
                  <path d="M40 0H0V40" fill="none" stroke="var(--line)" />
                </pattern>
              </defs>
              <rect x={X0} y={Y0} width={W} height={H} fill="url(#tg)" />
              <g
                transform={`translate(${X0 + W / 2} ${Y0 + H / 2}) scale(${z}) translate(${-(X0 + W / 2) + pan.x} ${-(Y0 + H / 2) + pan.y})`}
              >
                <path
                  d="M-20 420 C150 380 260 470 420 430 S700 300 820 340 S980 380 1020 360"
                  className="river wide"
                />
                <text x="700" y="372" className="river-label">
                  {vi ? 'Sông Sài Gòn (minh họa)' : 'Saigon River (schematic)'}
                </text>
                <polyline points={routePts.map((p) => `${p.x},${p.y}`).join(' ')} className="route" />
                {TWIN_EXPERIENCES.map((e) => {
                  const poi = TWIN_POIS.find((p) => p.id === e.poi)!
                  return <line key={e.id} x1={poi.x} y1={poi.y} x2={e.x} y2={e.y} className="tether" />
                })}
                {all.map((a) => {
                  const isExp = a.type === 'Experience'
                  const on = active?.id === a.id
                  return (
                    <g
                      key={a.id}
                      transform={`translate(${a.x} ${a.y})`}
                      className={`marker${isExp ? ' exp' : ''}${on ? ' on' : ''}`}
                      tabIndex={0}
                      role="button"
                      aria-label={`${vi && isExp ? 'Trải nghiệm' : a.type}: ${a.name}`}
                      aria-pressed={sel === a.id}
                      onClick={() => setSel(a.id)}
                      onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), setSel(a.id))}
                      onPointerEnter={() => setHover(a.id)}
                      onPointerLeave={() => setHover(null)}
                      onFocus={() => setHover(a.id)}
                      onBlur={() => setHover(null)}
                    >
                      <circle r={isExp ? 9 : 14} className="halo" />
                      {isExp ? (
                        <rect x="-5" y="-5" width="10" height="10" transform="rotate(45)" />
                      ) : (
                        <circle r="6" />
                      )}
                      <text x={isExp ? 14 : 0} y={isExp ? 4 : 30} textAnchor={isExp ? 'start' : 'middle'}>
                        {a.name}
                      </text>
                    </g>
                  )
                })}
              </g>
            </svg>
            <ul className="legend">
              <li>
                <i className="lg poi" /> POI
              </li>
              <li>
                <i className="lg exp" /> {vi ? 'Trải nghiệm' : 'Experience'}
              </li>
              <li>
                <i className="lg rt" /> {vi ? 'Tuyến' : 'Route'}
              </li>
              <li>
                <i className="lg rv" /> {vi ? 'Sông' : 'River'}
              </li>
            </ul>
          </div>
          <aside className="detail" aria-live="polite">
            {active ? (
              <>
                <p className="mono dim">
                  {active.type === 'Experience' ? (vi ? 'Trải nghiệm' : 'Experience') : `POI · ${active.kind}`}
                </p>
                <h3>{active.name}</h3>
                <p>{active.note}</p>
              </>
            ) : (
              <p>{vi ? 'Chọn một điểm.' : 'Select a marker.'}</p>
            )}
            <p className="dim small">
              {vi
                ? 'Dùng nút để thu phóng và kéo để di chuyển khi đã phóng to. Di chuột hoặc dùng phím Tab để xem trước, chọn để ghim điểm.'
                : 'Zoom with the buttons and drag to pan when zoomed. Hover or focus a marker to preview it and select to pin.'}
            </p>
          </aside>
        </div>
        <Callout title={vi ? 'Mã nguồn mô hình 3D' : 'Where the real twin lives'}>
          {vi ? (
            <>
              Xem cảnh Three.js trong <code>apps/web/src/components/3d/CityHero3D.tsx</code> và trình xem GLB trong{' '}
              <code>Map3DLandmarkViewer.tsx</code>. Thông số hiệu chỉnh ở <code>models_3d/calibration.json</code>{' '}
              và <code>/api/models-3d/*</code>. Bản trình diễn dùng mô hình rút gọn và hai tuyến đã lưu.
            </>
          ) : (
            <>
              The Three.js scene is in <code>apps/web/src/components/3d/CityHero3D.tsx</code>, and the GLB landmark
              viewer with per-model calibration (<code>models_3d/calibration.json</code>,{' '}
              <code>/api/models-3d/*</code>) is in <code>Map3DLandmarkViewer.tsx</code>. The interactive viewer
              above uses lightweight geometry derived from the repository models and the two saved route fixtures.
            </>
          )}
        </Callout>
      </div>
    </section>
  )
}
