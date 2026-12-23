import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Bike, Footprints, Minus, Pause, Play, Plus, RotateCcw, Scan, X } from 'lucide-react'
import { motorbike, sites } from './routes.json'
import { usePrefs } from './Prefs'
import type { View } from './scene'

const landmarksVi = ['Bitexco', 'Chợ Bến Thành', 'Dinh Độc Lập', 'Nhà thờ Đức Bà', 'Nhà hát Thành phố']
const landmarksEn = [
  'Bitexco',
  'Bến Thành Market',
  'Independence Palace',
  'Notre-Dame Cathedral',
  'Saigon Opera House',
]
const labels = (vi: boolean) =>
  vi ? ['Bưu điện Trung tâm', 'Chợ Bến Thành', 'Bitexco'] : ['Central Post Office', 'Bến Thành Market', 'Bitexco']
const siteLabels: Record<string, string> = {
  Chợ: 'Market',
  Dinh: 'Palace',
  'Nhà thờ': 'Cathedral',
  'Nhà hát': 'Opera House',
}
const homeRoutes = [motorbike]

function Flat({ points, progress }: { points: number[][]; progress: number }) {
  const { vi } = usePrefs()
  const names = labels(vi)
  const [blocks, setBlocks] = useState('')
  const path = useRef<SVGPolylineElement>(null)
  const pin = useRef<SVGCircleElement>(null)
  useEffect(() => {
    const ctrl = new AbortController()
    fetch('./city/district.json', { signal: ctrl.signal })
      .then((r) => r.json())
      .then(({ buildings }: { buildings: number[][] }) => {
        // Project the same decorative blocks as the WebGL view into a single SVG path.
        const angle = (43 * Math.PI) / 180
        const c = Math.cos(angle),
          s = Math.sin(angle)
        setBlocks(
          buildings
            .map(([x, z, w, d]) => {
              const left = Math.round(c * x - s * z - w / 2)
              const top = Math.round(s * x + c * z - d / 2)
              return 'M' + left + ' ' + top + 'h' + w + 'v' + d + 'h-' + w + 'Z'
            })
            .join(''),
        )
      })
      .catch(() => {})
    return () => ctrl.abort()
  }, [])
  useEffect(() => {
    if (!path.current || !pin.current) return
    const pos = path.current.getPointAtLength(progress * path.current.getTotalLength())
    pin.current.setAttribute('cx', String(pos.x))
    pin.current.setAttribute('cy', String(pos.y))
  }, [progress, points])
  return (
    <svg
      className="atlas-flat"
      viewBox="-650 -640 1300 1280"
      role="img"
      aria-label={vi ? 'Tuyến đường nhìn từ trên cao' : 'Route from above'}
    >
      <path d={blocks} transform="rotate(-43)" fill="#242f46" stroke="#455579" strokeWidth="1.5" />
      <g fill="#ffc693" fontSize={33}>
        {Object.entries(sites).map(([name, [x, y]]) => (
          <g key={name}>
            <circle cx={x} cy={y} r={11} />
            <text x={x - 16} y={y - 10} textAnchor="end">
              {vi ? name : (siteLabels[name] ?? name)}
            </text>
          </g>
        ))}
      </g>
      <polyline
        ref={path}
        points={points.join(' ')}
        stroke="#ff894b"
        strokeLinejoin="round"
        strokeWidth={11}
        fill="none"
      />
      <circle ref={pin} r="19" stroke="#ff7935" strokeWidth="6" fill="#fff" />
      {['A', 'B'].map((n, i) => {
        const [x, y] = i ? points.at(-1)! : points[0]
        return (
          <text key={n} x={x + 27} y={y + 18} fontSize={39} fill="white">
            {names[i]}
          </text>
        )
      })}
    </svg>
  )
}

type CityProps = { hero: true; paths?: never } | { hero?: false; paths: (typeof motorbike)[] }

export function City({ hero = false, paths = homeRoutes }: CityProps) {
  const { vi } = usePrefs()
  const names = labels(vi)
  const landmarks = vi ? landmarksVi : landmarksEn
  const [focus, inspect] = useState(-1)
  const [mode, setMode] = useState(0),
    [zoom, setZoom] = useState(1)
  const [playing, play] = useState(false),
    [progress, seek] = useState(0)
  const [flat, setFlat] = useState(false),
    [attempt, retry] = useState(0)
  const [reset, home] = useState(0),
    [ready, setReady] = useState(false)
  const [expanded, expand] = useState(false),
    [visible, show] = useState(true)
  const [speed, rate] = useState(1)
  const box = useRef<HTMLDivElement>(null),
    canvas = useRef<HTMLCanvasElement>(null)
  const draw = useRef<((v: View) => void) | undefined>(undefined)
  const state = useRef<View>({ mode, progress, zoom, reset, focus })
  useEffect(() => {
    const node = box.current!
    const observer = new IntersectionObserver(([e]) => show(e.isIntersecting))
    observer.observe(node)
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') expand(false)
    }
    document.addEventListener('keydown', onKey)
    return () => {
      observer.disconnect()
      document.removeEventListener('keydown', onKey)
    }
  }, [])
  useEffect(() => {
    if (!expanded) return
    const dialog = box.current!
    const origin = document.activeElement
    const others: HTMLElement[] = []
    for (let node: HTMLElement | null = dialog; node?.parentElement; node = node.parentElement) {
      for (const el of node.parentElement.children)
        if (el !== node && el instanceof HTMLElement && !el.inert) {
          el.inert = true
          others.push(el)
        }
    }
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    dialog.querySelector<HTMLButtonElement>('.full')?.focus()
    return () => {
      document.body.style.overflow = overflow
      others.forEach((el) => (el.inert = false))
      if (origin instanceof HTMLElement) origin.focus()
    }
  }, [expanded])
  useEffect(() => {
    if (flat) return
    const controller = new AbortController()
    const fail = () => {
      if (!controller.signal.aborted) setFlat(true)
    }
    const surface = canvas.current!
    const tags = Array.from(box.current!.querySelectorAll<HTMLElement>('.place-tag'))
    if (!surface.getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'low-power' })) {
      fail()
      return
    }
    import('./scene')
      .then((m) => m.loadCity(surface, hero, paths, tags, fail, controller.signal))
      .then((paint) => {
        if (!paint || controller.signal.aborted) return
        draw.current = paint
        paint(state.current)
        setReady(true)
      })
      .catch(fail)
    return () => {
      draw.current = undefined
      controller.abort()
    }
  }, [flat, attempt, hero, paths])
  useEffect(() => {
    state.current = { mode, progress, zoom, reset, focus }
    draw.current?.(state.current)
  }, [mode, progress, zoom, reset, focus, vi])
  useEffect(() => {
    if (!playing || !visible || (!flat && !ready)) return
    let prev = performance.now(),
      id = 0
    const tick = (now: number) => {
      const dt = now - prev
      if (dt >= 33) {
        prev = now
        seek((t) => Math.min(1, t + (Math.min(120, dt) * speed) / 20000))
      }
      id = requestAnimationFrame(tick)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [playing, visible, speed, ready, flat])
  useEffect(() => {
    if (progress >= 1) play(false)
  }, [progress])
  const togglePlay = () => {
    if (focus >= 0) {
      inspect(-1)
      setZoom(1)
    }
    if (progress >= 1) seek(0)
    play(!playing)
  }
  const route = paths[mode]
  const text = (v: string, e: string) => (vi ? v : e)
  const title = playing ? text('Tạm dừng', 'Pause') : text('Phát hành trình', 'Play route')
  const replay = () => {
    inspect(-1)
    home((n) => n + 1)
    setZoom(1)
    play(false)
    seek(0)
  }
  const switchView = () => {
    inspect(-1)
    setZoom(1)
    setReady(false)
    setFlat(!flat)
    retry((n) => n + 1)
  }
  return (
    <div
      ref={box}
      className={'city ' + (hero ? 'is-cover' : 'is-lab') + (expanded ? ' expanded' : '')}
      role={expanded ? 'dialog' : 'region'}
      aria-label={text('Mô phỏng tuyến đường', 'Route simulation')}
      aria-modal={expanded || undefined}
    >
      <div className="map-window">
        {!flat ? (
          <canvas
            ref={canvas}
            key={attempt}
            aria-label={text('Kéo để xoay thành phố', 'Drag to orbit the city')}
            className={ready ? 'made' : ''}
          />
        ) : (
          <Flat points={route.points} progress={progress} />
        )}
        {!flat && (
          <div className="pins" style={{ visibility: ready ? 'visible' : 'hidden' }}>
            {names.map((name, i) => (
              <div key={i} className={'place-tag tag' + i}>
                {i < 2 && <i>{i ? 'B' : 'A'}</i>}
                {name}
              </div>
            ))}
          </div>
        )}
        {!ready && !flat && (
          <div className="city-loader" role="status">
            <i />
            {text('Đang dựng thành phố…', 'Rendering city…')}
          </div>
        )}
        {!hero && !flat && ready && (
          <select
            className="inspect"
            aria-label={text('Xem mô hình', 'Inspect landmark')}
            value={focus}
            onChange={(e) => {
              play(false)
              inspect(Number(e.target.value))
              setZoom(1)
            }}
          >
            <option value={-1}>{text('Toàn tuyến', 'Entire route')}</option>
            {landmarks.map((name, i) => (
              <option key={name} value={i}>
                {name}
              </option>
            ))}
          </select>
        )}
        {hero && (
          <div className="cover-legend">
            <span className="pulse-led" />
            {text('TP. HỒ CHÍ MINH', 'HO CHI MINH CITY')} <b>/</b> {text('MÔ PHỎNG', 'SIMULATION')}
          </div>
        )}
        <div className="scene-tools">
          {hero && (
            <button onClick={togglePlay} aria-label={title} title={title}>
              {playing ? <Pause /> : <Play />}
            </button>
          )}
          {!flat && !hero && (
            <>
              <button
                aria-label={text('Phóng to', 'Zoom in')}
                onClick={() => setZoom((z) => Math.min(2, z + 0.2))}
              >
                <Plus />
              </button>
              <button
                aria-label={text('Thu nhỏ', 'Zoom out')}
                onClick={() => setZoom((z) => Math.max(0.6, z - 0.2))}
              >
                <Minus />
              </button>
            </>
          )}
          <button onClick={replay} aria-label={text('Đặt lại', 'Reset')} title={text('Đặt lại', 'Reset')}>
            <RotateCcw />
          </button>
          {!hero && (
            <button onClick={switchView} aria-label={flat ? '3D' : '2D'}>
              {flat ? '3D' : '2D'}
            </button>
          )}
          {hero ? (
            <a aria-label={text('Xem tuyến đường', 'Inspect route')} href="#/digital-twin">
              <Scan />
            </a>
          ) : (
            <button
              className="full"
              aria-label={text('Toàn màn hình', 'Full screen')}
              onClick={() => expand(!expanded)}
            >
              {expanded ? <X /> : <Scan />}
            </button>
          )}
        </div>
      </div>
      {!hero && (
        <div className="lab-panel">
          <p className="kicker">
            {text('Hành trình mẫu', 'Saved route')} · {vi ? 'TP.HCM' : 'HCMC'}
          </p>
          <h2>
            {names[0]} <span>→</span> {names[1]}
          </h2>
          <div className="modes">
            {[Bike, Footprints].map((Icon, i) => (
              <button
                key={i}
                aria-pressed={mode === i}
                onClick={() => {
                  setMode(i)
                  replay()
                }}
              >
                <Icon size={17} />
                {i ? text('Đi bộ', 'Walk') : text('Xe máy', 'Motorbike')}
              </button>
            ))}
          </div>
          <div className="numbers">
            <strong>{(route.meters / 1000).toLocaleString(vi ? 'vi-VN' : 'en-US')} km</strong>
            <strong>
              {route.minutes} {text('phút', 'min')}
            </strong>
          </div>
          <div className="player">
            <button aria-label={title} onClick={togglePlay}>
              {playing ? <Pause size={17} /> : <Play size={17} />}
            </button>
            <input
              aria-label={text('Tiến trình', 'Progress')}
              type="range"
              min={0}
              max={1000}
              value={Math.round(progress * 1000)}
              onChange={(e) => {
                play(false)
                if (focus >= 0) {
                  inspect(-1)
                  setZoom(1)
                }
                seek(+e.target.value / 1000)
              }}
            />
            <button aria-label={text('Tốc độ', 'Speed')} onClick={() => rate(speed === 4 ? 1 : speed * 2)}>
              {speed}×
            </button>
          </div>
          <div className="player-time">
            <span>{Math.round(route.meters * progress)} m</span>
            <span>{Math.round(progress * 100)}%</span>
          </div>
          <p>
            {!flat && focus >= 0
              ? text(
                  'Đang xem mô hình thu gọn. Kéo để xoay hoặc chọn Toàn tuyến để trở lại bản đồ.',
                  'Simplified landmark model. Drag to rotate or choose Entire route to return.',
                )
              : flat
                ? text('Đang xem bản 2D. Chọn 3D để thử WebGL.', '2D view. Select 3D to try WebGL.')
                : text(
                    'Kéo để xoay. Thanh trượt mô phỏng chuyển động đều dọc theo tuyến.',
                    'Drag to orbit. Scrub the route to simulate movement at a constant speed.',
                  )}
          </p>
          <a
            className="route-src"
            href={
              'https://github.com/NguyenTriBaoThang/UrbanNexaAI/blob/main/docs/baselines/artifacts/' +
              (mode ? 'm2-04-walking' : 'm2-01-hcmc') +
              '.geojson'
            }
            target="_blank"
            rel="noreferrer"
          >
            {mode ? 'Valhalla' : 'Goong Directions'} · GeoJSON <ArrowUpRight size={15} />
          </a>
          {mode === 1 && (
            <p className="walk-credit">
              {text('Mạng đường đi bộ', 'Walking network')} ·{' '}
              <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
                © OpenStreetMap contributors
              </a>{' '}
              · ODbL
            </p>
          )}
        </div>
      )}
    </div>
  )
}
