import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Minus, Plus, RotateCcw } from 'lucide-react'
import { edges, entity, groups, nodes, frame } from './relations'
import { usePrefs } from './Prefs'
import { REPO_URL } from '../data/site'
import type { mountNetwork } from './network'
function fromUrl() {
  const id = new URLSearchParams(location.hash.split('?')[1]).get('node')
  return nodes.find((n) => n.id === id)?.id ?? 'api'
}
export default function Knowledge() {
  const { vi } = usePrefs()
  const [selected, pick] = useState(fromUrl),
    [near, filter] = useState(false),
    [flat, mode] = useState(false)
  const [zoom, scale] = useState(1)
  const [ready, show] = useState(false)
  const info = useRef<HTMLElement>(null)
  const dom = useRef<HTMLDivElement>(null)
  const graph = useRef<ReturnType<typeof mountNetwork> | undefined>(undefined)
  const current = entity(selected)
  const related = edges.filter((e) => e.from === selected || e.to === selected)
  const ids = new Set(related.flatMap((e) => [e.from, e.to]))
  const area = frame(near ? ids : undefined)
  const width = area.width / zoom,
    height = area.height / zoom
  const centerX = (area.x - current.x) / zoom + current.x
  const centerY = (area.y - current.y) / zoom + current.y
  const t = (vn: string, en: string) => (vi ? vn : en)
  useEffect(() => {
    const sync = () => {
      pick(fromUrl())
      filter(false)
      scale(1)
    }
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])
  useEffect(() => {
    if (flat) return
    const probe = document.createElement('canvas').getContext('webgl2')
    if (!probe) {
      mode(true)
      return
    }
    probe.getExtension('WEBGL_lose_context')?.loseContext()
    const el = dom.current!
    let alive = true
    const fail = () => {
      if (alive) mode(true)
    }
    const font = document.fonts.load('600 38px "Be Vietnam Pro"', vi ? 'Định tuyến' : 'Routing').catch(() => [])
    Promise.all([import('./network'), font])
      .then(([m]) => {
        if (!alive) return
        graph.current = m.mountNetwork(el, vi, pick, fail)
        show(true)
      })
      .catch(fail)
    return () => {
      alive = false
      graph.current?.dispose()
      graph.current = undefined
      show(false)
    }
  }, [vi, flat])
  useEffect(() => {
    graph.current?.select(selected, near)
  }, [ready, selected, near, vi])
  useEffect(() => {
    graph.current?.zoom(zoom)
  }, [ready, zoom])
  useEffect(() => {
    info.current?.scrollTo(0, 0)
  }, [selected])
  const name = (id: string) => t(entity(id).vi, entity(id).en)
  return (
    <section className="wrap laboratory">
      <p className="kicker">
        <span />
        UrbanNexaAI / {t('Kiến trúc', 'Architecture')}
      </p>
      <h1>{t('Đồ thị tri thức', 'Knowledge graph')}</h1>
      <p className="lab-lead">
        {t(
          'Chọn một nút để xem dữ liệu đi đâu, dịch vụ nào xử lý và mã nguồn nằm ở đâu.',
          'Select a node to trace data between services and open its source file.',
        )}
      </p>
      <div className="graph-layout">
        <div className="graph-board">
          <div className="graph-tools">
            <select
              value={selected}
              aria-label={t('Thành phần', 'Component')}
              onChange={(e) => pick(e.target.value)}
            >
              {groups.map((g, i) => (
                <optgroup key={i} label={t(g[0], g[1])}>
                  {nodes
                    .filter((n) => n.group === i)
                    .map((n) => (
                      <option key={n.id} value={n.id}>
                        {name(n.id)}
                      </option>
                    ))}
                </optgroup>
              ))}
            </select>
            <button aria-pressed={near} onClick={() => filter(!near)}>
              {t('Liên kết trực tiếp', 'Direct links')}
            </button>
            <button onClick={() => mode(!flat)}>{flat ? '3D' : '2D'}</button>
            <button aria-label={t('Phóng to', 'Zoom in')} onClick={() => scale((z) => Math.min(z + 0.5, 4))}>
              <Plus size={16} />
            </button>
            <button aria-label={t('Thu nhỏ', 'Zoom out')} onClick={() => scale((z) => Math.max(z - 0.5, 1))}>
              <Minus size={16} />
            </button>
            <button
              title={t('Đặt lại', 'Reset')}
              aria-label={t('Đặt lại', 'Reset')}
              onClick={() => {
                pick('api')
                filter(false)
                scale(1)
                graph.current?.reset()
              }}
            >
              <RotateCcw size={16} />
            </button>
          </div>
          {flat ? (
            <div className="net-flat">
              <svg
                viewBox={[centerX - width / 2, -centerY - height / 2, width, height].join(' ')}
                role="img"
                aria-label={t('Sơ đồ hệ thống', 'System graph')}
              >
                {(near ? related : edges).map((e) => (
                  <line
                    key={e.from + e.to}
                    x1={entity(e.from).x}
                    y1={-entity(e.from).y}
                    x2={entity(e.to).x}
                    y2={-entity(e.to).y}
                    stroke={related.includes(e) ? '#ff994d' : '#455474'}
                    strokeWidth={2}
                  />
                ))}
                {nodes
                  .filter((n) => !near || ids.has(n.id))
                  .map((n) => (
                    <g
                      key={n.id}
                      transform={'translate(' + n.x + ' ' + -n.y + ')'}
                      onClick={() => pick(n.id)}
                      style={{ cursor: 'pointer' }}
                    >
                      <circle
                        r={n.id === selected ? 13 : 8}
                        stroke={n.id === selected ? 'white' : 'none'}
                        strokeWidth={3}
                        fill={groups[n.group][2]}
                      />
                      <text
                        className={
                          near ||
                          zoom > 1 ||
                          n.id === selected ||
                          ['portal', 'web', 'api', 'planner', 'meteo'].includes(n.id)
                            ? 'important'
                            : ''
                        }
                        y={27}
                        textAnchor="middle"
                        fontSize={13}
                        fill="#fff"
                      >
                        {name(n.id)}
                      </text>
                    </g>
                  ))}
              </svg>
            </div>
          ) : (
            <>
              <div className="network" ref={dom} />
              {!ready && (
                <div className="city-loader" role="status">
                  <i />
                  {t('Đang dựng đồ thị…', 'Loading graph…')}
                </div>
              )}
            </>
          )}
          <div className="keys">
            {groups.map(([v, e, c]) => (
              <span key={e}>
                <i style={{ background: c }} />
                {t(v, e)}
              </span>
            ))}
          </div>
        </div>
        <aside ref={info} className="info">
          <span className="kicker">{t(groups[current.group][0], groups[current.group][1])}</span>
          <h2 aria-live="polite">{name(selected)}</h2>
          <a className="file" href={REPO_URL + '/blob/main/' + current.src} target="_blank" rel="noreferrer">
            {current.src} <ArrowUpRight size={14} />
          </a>
          <a className="more" href={'#/' + current.page}>
            {t('Xem tài liệu', 'Read documentation')} →
          </a>
          <h3>
            {related.length} {t('quan hệ', 'links')}
          </h3>
          {related.map((e) => {
            const out = e.from === selected
            return (
              <button className="rel" key={e.from + e.to} onClick={() => pick(out ? e.to : e.from)}>
                <span>{out ? '→' : '←'}</span>
                <span>
                  <strong>{name(out ? e.to : e.from)}</strong>
                  <small>
                    {name(e.from)} · {t(e.vi, e.en)} · {name(e.to)}
                  </small>
                </span>
              </button>
            )
          })}
        </aside>
      </div>
      <p className="lab-note">
        {nodes.length} {t('nút', 'nodes')} · {edges.length}{' '}
        {t(
          'quan hệ được biên soạn từ mã nguồn. Đây là sơ đồ chức năng, không đo lưu lượng hệ thống.',
          'relationships curated from source code. This functional view does not measure live traffic.',
        )}
      </p>
      <details className="diagram">
        <summary>{t('Sơ đồ kiến trúc gốc', 'Original architecture diagram')} · GitDiagram</summary>
        <a href="./img/architecture-reference.png" target="_blank" rel="noreferrer">
          <img
            src="./img/architecture-reference.png"
            alt={t('Luồng kết nối dịch vụ UrbanNexaAI', 'UrbanNexaAI service map')}
            loading="lazy"
          />
        </a>
      </details>
    </section>
  )
}
