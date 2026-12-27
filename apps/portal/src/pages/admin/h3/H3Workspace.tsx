import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { usePortalDisplay } from '../../../components/PortalShell'
import { cellArea, cellToLatLng, getResolution, gridDisk, isValidCell, latLngToCell, UNITS } from 'h3-js'
import type { LatLngTuple } from 'leaflet'
import { ChevronLeft, ChevronRight, Download, Focus, Hexagon, LocateFixed, MapPinPlus, RefreshCw, Search, X } from 'lucide-react'
import { DraftPanel, categoryName, coordinates, moved, type Edit } from './DraftPanel'
import { WorkspaceMap, home, type Layers, type Target } from './WorkspaceMap'
import { groupCells, indexPoints, normalize, osmUrl, type IndexedRoad, type Point, type Source } from './h3Index'
import { useH3Data } from './useH3Data'
import { exportLayer } from './exportLayer'
import './workspace.css'

const perPage = 8
const levels = [7, 8, 9, 10, 11]
type View = 'cells' | 'points' | 'roads'
const reviewUrl = (id: string, version?: number) => '/admin/geo-catalog?poi=' + encodeURIComponent(id)
  + (version ? '&version=' + version : '')
const labelId = (id: string) => 'R' + getResolution(id) + ' · ' + id
const format = (lat: number, lon: number) => lat.toFixed(6) + ', ' + lon.toFixed(6)

export default function H3Workspace() {
  const { locale, night } = usePortalDisplay()
  const en = locale === 'en'
  const tr = (vi: string, english: string) => en ? english : vi
  const count = (n: number) => n.toLocaleString(en ? 'en-US' : 'vi-VN')
  const [res, setRes] = useState(9)
  const [source, setSource] = useState<Source>('both')
  const [query, setQuery] = useState('')
  const [populated, setPopulated] = useState(false)
  const supported = useMemo(() => {
    try { return !!document.createElement('canvas').getContext('webgl') } catch { return false }
  }, [])
  const [category, setCategory] = useState('')
  const [kind, setKind] = useState('')
  const [filter, setFilter] = useState('')
  const [view, setView] = useState<View>('cells')
  const [page, setPage] = useState(0)
  const [focus, setFocus] = useState('')
  const [ring, setRing] = useState(0)
  const [selected, setSelected] = useState<Point | IndexedRoad | null>(null)
  const [target, setTarget] = useState<Target>(home)
  const [layers, setLayers] = useState<Layers>({ grid: true, dots: true, roads: true, base: true })
  const [edit, setEdit] = useState<Edit | null>(null)
  const [saved, setSaved] = useState<{ id: string; version: number } | null>(null)
  const { catalog, reference, roads, reload, pointsError, referenceError } = useH3Data(res)
  const loadingRoads = !!reference && !roads
  const canEdit = !!catalog && !pointsError
  const indexed = useMemo(() => indexPoints(catalog ?? [], reference?.places ?? [], source, res), [catalog, reference, source, res])
  const region = useMemo(() => focus ? new Set(gridDisk(focus, ring)) : null, [focus, ring])
  const categories = useMemo(() => [...new Set(indexed.map(p => p.category))].sort(), [indexed])
  const kinds = useMemo(() => [...new Set(roads?.map(r => r.kind))].sort(), [roads])
  const term = normalize(query)
  const cellQuery = isValidCell(term) && levels.includes(getResolution(term))
  const points = useMemo(() => indexed.filter(p => {
    if (region && !region.has(p.cell)) return false
    if (category && category !== p.category) return false
    if (filter === 'unnamed' && p.name) return false
    if (filter === 'no-hours' && p.hours) return false
    if (filter === 'draft' && (p.origin !== 'catalog' || p.status !== 'draft')) return false
    if (filter === 'verified' && (p.origin !== 'catalog' || p.verification !== 'verified')) return false
    return !term || normalize([p.name, p.id, p.cell, p.address, p.subtype].join(' ')).includes(term)
  }), [indexed, region, category, filter, term])
  const visibleRoads = useMemo(() => (roads ?? []).filter(r =>
    (!region || r.cells.some(c => region.has(c))) && (!kind || r.kind === kind)
    && (!term || normalize([r.name, r.kind, r.id].join(' ')).includes(term) || r.cells.includes(term))
  ), [roads, region, kind, term])
  const cells = useMemo(() => {
    const results = groupCells(points, visibleRoads, region)
    return populated ? results.filter(cell => cell.points > 0) : results
  }, [points, visibleRoads, region, populated])
  const matches = catalog && reference && source === 'both' ? catalog.length + reference.places.length - indexed.length : null
  const status = (p: Point) => {
    if (p.origin === 'reference') return tr('Đối chiếu', 'Reference')
    return 'UrbanNexaAI · ' + (p.status === 'draft' ? tr('Nháp', 'Draft') : tr('Đã phát hành', 'Published'))
  }
  const rows = view === 'cells' ? cells : view === 'points' ? points : visibleRoads
  const pages = Math.max(1, Math.ceil(rows.length / perPage))
  const current = Math.min(page, pages - 1)
  const tabs: [View, string, number][] = [
    ['cells', tr('Ô H3', 'Cells'), cells.length], ['points', 'POI', points.length],
    ['roads', tr('Đường', 'Roads'), visibleRoads.length],
  ]
  const point = selected && 'cell' in selected ? selected : null
  const road = selected && 'cells' in selected ? selected : null
  const linked = point?.origin === 'reference' && catalog?.find(c => c.source_url === osmUrl(point.id))
  const primary = (p: Point | IndexedRoad) => p.name || tr('Chưa có tên', 'Unnamed') + ' · ' + p.id
  const locate = (center: LatLngTuple, zoom = 17) => setTarget({ center, zoom })
  const changeView = (v: View) => {
    setView(v)
    setPage(0)
    setSelected(null)
    if (v === 'roads') setLayers(prev => ({ ...prev, roads: true }))
  }
  const reset = () => {
    setQuery(''); setCategory(''); setKind(''); setFilter(''); setSource('both'); setPopulated(false)
    setFocus(''); setRing(0); changeView('cells'); setRes(9); setTarget({ ...home })
  }
  const pick = (id: string) => {
    const level = getResolution(id)
    setRes(level); setFocus(id); changeView('points')
    if (cellQuery) setQuery('')
    locate(cellToLatLng(id), level + 7 - (ring > 0 ? 2 : 0))
  }
  const select = (p: Point | IndexedRoad) => {
    setSelected(p)
    if ('cell' in p) locate([p.lat, p.lon])
    else {
      const [x, y] = p.coordinates[Math.floor(p.coordinates.length / 2)]
      locate([y, x])
    }
  }
  const begin = (p: Point | null) => {
    setSaved(null)
    setEdit({ point: p, positions: [[p ? String(p.lat) : '', p ? String(p.lon) : '']], cursor: 0 })
  }
  useEffect(() => {
    if (!edit) return
    const keydown = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.target instanceof HTMLInputElement) return
      if (!['z', 'y'].includes(e.key.toLowerCase())) return
      e.preventDefault()
      const offset = e.key.toLowerCase() === 'y' || e.shiftKey ? 1 : -1
      setEdit({ ...edit, cursor: Math.max(0, Math.min(edit.cursor + offset, edit.positions.length - 1)) })
    }
    window.addEventListener('keydown', keydown)
    return () => window.removeEventListener('keydown', keydown)
  }, [edit])
  const position = coordinates(edit)
  const selectedCell = focus ? cellToLatLng(focus) : null

  return <section className="hx" lang={en ? 'en' : 'vi'}>
    <header className="hx-header">
      <div>
        <Link to="/admin/geo-catalog">{tr('Bản đồ H3 & Địa giới', 'H3 & boundaries')} ↗</Link>
        <h1>{tr('Quản lý POI theo ô H3', 'H3 cell manager')}</h1>
        <p>{tr('Chọn ô để xem địa điểm, đối chiếu đường và chỉnh vị trí trước khi duyệt.',
          'Inspect a cell, compare roads and adjust POI positions before review.')}</p>
      </div>
      <div className="hx-tools">
        <button disabled={!!edit} onClick={() => { setSelected(null); reload() }} aria-label={tr('Tải lại', 'Reload')}><RefreshCw size={16}/></button>
        <button disabled={!rows.length || !!edit || (view !== 'points' && loadingRoads)} onClick={() => exportLayer(view, res, points, visibleRoads, cells)}>
          <Download size={15}/> GeoJSON
        </button>
        <button disabled={!canEdit || !!edit} className="hx-primary" onClick={() => begin(null)}>
          <MapPinPlus size={16}/>{tr('Thêm POI', 'Add POI')}
        </button>
      </div>
    </header>
    {saved && <div role="status" className="hx-note">
      {tr('Đã lưu bản nháp', 'Saved draft')} v{saved.version}. {tr('Chưa phát hành.', 'Not published.')}
      <Link to={reviewUrl(saved.id, saved.version)}>{tr('Mở để kiểm duyệt', 'Review draft')} ↗</Link>
    </div>}
    {(pointsError || referenceError) && <div className="hx-warn" role="alert">
      {pointsError && tr('Không tải được danh mục. ', 'Catalog unavailable. ')}
      {referenceError && tr('Không tải được lớp Quận 1. ', 'District 1 layer unavailable. ')}
      <button onClick={reload}>{tr('Thử lại', 'Retry')}</button>
    </div>}
    <fieldset className="hx-filters" disabled={!!edit}>
      <form onSubmit={e => { e.preventDefault(); if (cellQuery) pick(term); else if (rows.length) {
        const first = rows[0]
        if ('points' in first) pick(first.id)
        else select(first)
      } }}>
        <input aria-label={tr('Tìm kiếm', 'Search')} type="search" placeholder={tr('Tên, địa chỉ, mã ô H3…', 'Name, address, H3 index…')}
          value={query} onChange={e => { setQuery(e.target.value); setSelected(null); setPage(0) }}/>
        <button type="submit" aria-label={tr('Đi tới kết quả', 'Go to result')}><Search size={17}/></button>
      </form>
      <select aria-label={tr('Nguồn POI', 'POI source')} value={source} onChange={e => {
        setSource(e.target.value as Source); setCategory(''); setFilter(''); changeView('points')
      }}>
        <option value="both">{tr('Hai nguồn POI', 'Both sources')}</option>
        <option value="catalog">UrbanNexaAI</option>
        <option value="reference">{tr('Đối chiếu Q.1', 'District 1')}</option>
      </select>
      <select aria-label={tr('Danh mục POI', 'POI category')} value={category} onChange={e => { setCategory(e.target.value); changeView('points') }}>
        <option value="">{tr('Mọi danh mục', 'All categories')}</option>
        {categories.map(k => <option key={k} value={k}>{categoryName(k, en)}</option>)}
      </select>
      <select aria-label={tr('Kiểm tra POI', 'POI quality')} value={filter} onChange={e => { setFilter(e.target.value); changeView('points') }}>
        <option value="">{tr('Trạng thái', 'Any status')}</option>
        <option value="verified">{tr('Đã xác minh', 'Verified')}</option>
        <option value="draft">{tr('Bản nháp', 'Draft')}</option>
        <option value="no-hours">{tr('Thiếu giờ mở cửa', 'Missing hours')}</option>
        <option value="unnamed">{tr('Thiếu tên', 'Missing name')}</option>
      </select>
      <button type="button" onClick={reset}>{tr('Đặt lại', 'Reset')}</button>
    </fieldset>
    <div className="hx-grid">
      <div className="hx-left">
        <div className="hx-row hx-levels">
          <Hexagon size={17}/>
          {levels.map(level => <button key={level} disabled={!!edit} aria-pressed={res === level} onClick={() => {
            setRes(level); setSelected(null); setPage(0); setQuery(cellQuery ? '' : query)
            if (selectedCell) {
              setFocus(latLngToCell(...selectedCell, level))
              locate(selectedCell, level + 7 - (ring > 0 ? 2 : 0))
            }
          }}>R{level}</button>)}
          <button className="hx-home" aria-label={tr('Về Quận 1', 'District 1 overview')} onClick={() => setTarget({ ...home })}>
            <LocateFixed size={16}/>{tr('Quận 1', 'District 1')}
          </button>
        </div>
        <WorkspaceMap supported={supported} dark={night} en={en} res={res} target={target} layers={layers} buckets={cells} points={points}
          roads={edit || point ? roads ?? [] : visibleRoads} selected={selected} focus={focus} draft={position} editing={!!edit} pick={pick}
          roadMode={view === 'roads'} select={select}
          move={pos => edit && setEdit(moved(edit, [pos[0].toFixed(7), pos[1].toFixed(7)]))} />
        <div className="hx-layers">
          {([['grid', tr('Mật độ H3', 'H3 density')], ['dots', 'POI'], ['roads', tr('Đường', 'Roads')], ['base', 'Goong']] as const)
            .map(([key, label]) => <label key={key}><input type="checkbox" disabled={key === 'base' && !supported}
              checked={layers[key] && (key !== 'base' || supported)}
              onChange={() => setLayers({ ...layers, [key]: !layers[key] })} />{label}</label>)}
          <label><input type="checkbox" checked={populated} onChange={() => { setPopulated(!populated); setPage(0) }}/>
            {tr('Chỉ ô có POI', 'Populated cells only')}</label>
        </div>
        <div className="hx-legend">
          <span><i/> UrbanNexaAI</span><span><i/> {tr('Đối chiếu', 'Reference')}</span>
          <span>{tr('Ít', 'Low')} <b/> {tr('Nhiều POI', 'High density')}</span>
        </div>
      </div>
      <aside className="hx-right">
        {edit ? <DraftPanel en={en} edit={edit} res={res} catalog={catalog ?? []} change={setEdit} locate={locate}
          saved={(id, version) => {
            setSaved({ id, version }); setEdit(null); setSelected(null); reload()
          }} /> : <>
          {focus && selectedCell && <div className="hx-cell">
            <div className="hx-row">
              <code>{labelId(focus)}</code>
              <button aria-label={tr('Bỏ chọn ô', 'Clear cell')} onClick={() => { setFocus(''); setRing(0); setSelected(null); setPage(0) }}><X size={15}/></button>
            </div>
            <p>{format(...selectedCell)} · {count(Math.round(cellArea(focus, UNITS.m2)))} m²</p>
            <label>{tr('Lân cận', 'Neighbors')}
              <select value={ring} onChange={e => {
                const k = Number(e.target.value)
                setRing(k); setSelected(null); setPage(0); locate(selectedCell, res + 7 - (k > 0 ? 2 : 0))
              }}>
                {[0,1,2,3,4,5].map(k => <option key={k} value={k}>{k === 0 ? tr('Chỉ ô này', 'This cell') : 'k = ' + k}</option>)}
              </select>
            </label>
          </div>}
          {selected ? <div className="hx-detail">
            <button onClick={() => setSelected(null)}><ChevronLeft size={15}/>{tr('Danh sách', 'Results')}</button>
            <h2>{primary(selected)}</h2>
            {point && <>
              <p>{categoryName(point.category, en)} · {status(point) + (point.origin === 'reference' ? ' · ' + (point.subtype || point.id) : '')}</p>
              <p>{point.address || tr('Thiếu địa chỉ', 'No address')}<br/>{point.hours || tr('Chưa có giờ mở cửa', 'Hours unavailable')}</p>
              <p>{format(point.lat, point.lon)}</p>
              <button onClick={() => pick(point.cell)}><Focus size={15}/>{labelId(point.cell)}</button>
              {point.origin === 'catalog' && <>
                <p>{tr('Ô nội bộ R9', 'Internal R9 cell')} · {point.internal_cell || '—'}</p>
                <Link to={reviewUrl(point.id)}>{tr('Phiên bản & kiểm duyệt', 'History & review')} ↗</Link>
              </>}
              {point.origin === 'reference' && <a target="_blank" rel="noreferrer" href={osmUrl(point.id)}>{tr('Nguồn', 'Source')} · {point.id} ↗</a>}
              {linked ? <Link to={reviewUrl(linked.id)}>{tr('Đã có trong danh mục. Mở POI', 'Already in catalog. Open POI')} ↗</Link>
                : <button disabled={!canEdit} className="hx-primary" onClick={() => begin(point)}>
                  {point.origin === 'catalog' ? tr('Chỉnh sửa vị trí & thông tin', 'Edit location & details') : tr('Tạo bản nháp từ điểm này', 'Draft from this point')}
                </button>}
            </>}
            {road && <>
              <p>{road.kind} · {road.id}</p>
              <p>{tr('Một chiều', 'One way')} · {road.oneway ?? tr('Chưa có thông tin', 'Unknown')}</p>
              <p>{tr('Các ô đường đi qua', 'Intersected cells')} ({road.cells.length})</p>
              <div className="hx-cross">{road.cells.map(id => <button key={id} onClick={() => pick(id)}>{labelId(id)}</button>)}</div>
            </>}
          </div> : <>
            <div className="hx-tabs" role="group" aria-label={tr('Xem dữ liệu', 'Browse data')}>
              {tabs.map(([key, label, n]) => <button key={key} aria-pressed={view === key} onClick={() => changeView(key)}>
                {label}<strong>{loadingRoads && key !== 'points' ? '…' : count(n)}</strong>
              </button>)}
            </div>
            {view === 'roads' && <select aria-label={tr('Loại đường', 'Road type')} value={kind}
              onChange={e => { setKind(e.target.value); setPage(0) }}>
              <option value="">{tr('Mọi loại đường', 'All road types')}</option>
              {kinds.map(k => <option key={k}>{k}</option>)}
            </select>}
            <div className="hx-results">
              {view === 'cells' && <div className="hx-head"><span>{tr('Mã ô', 'Cell ID')}</span><span>POI</span><span>{tr('Đường', 'Roads')}</span></div>}
              {rows.slice(current * perPage, (current + 1) * perPage).map(item => {
                if ('points' in item) return <button className="hx-bin" key={item.id} onClick={() => pick(item.id)}>
                  <code>{item.id}</code><span>{count(item.points)}</span><span>{count(item.roads)}</span>
                </button>
                const isPoi = 'origin' in item
                return <button className="hx-item" key={(isPoi ? item.origin : 'road') + item.id} onClick={() => select(item)}>
                  <span><strong>{primary(item)}</strong>
                    <small>{isPoi ? status(item)
                      + ' · ' + categoryName(item.category, en) : item.kind + ' · ' + item.cells.length + tr(' ô', ' cells')}</small>
                  </span><ChevronRight size={15}/>
                </button>
              })}
              {(!catalog && !pointsError || !reference && !referenceError || loadingRoads) ?
                <p role="status">{tr('Đang lập chỉ mục H3…', 'Indexing H3 cells…')}</p>
                : !rows.length && <p role="status">{tr('Không có kết quả. Hãy đổi bộ lọc hoặc chọn ô khác.', 'No results. Change filters or select another cell.')}</p>}
            </div>
            {pages > 1 && <div className="hx-row hx-pager">
              <button disabled={!current} onClick={() => setPage(current - 1)} aria-label={tr('Trang trước', 'Previous page')}><ChevronLeft size={16}/></button>
              <span>{current + 1} / {pages}</span>
              <button disabled={current >= pages - 1} onClick={() => setPage(current + 1)} aria-label={tr('Trang sau', 'Next page')}><ChevronRight size={16}/></button>
            </div>}
          </>}
        </>}
      </aside>
    </div>
    <footer>
      <p>{tr('H3 chuẩn tính từ tọa độ, tách biệt với mã lưới nội bộ. Phóng tới mức 15 để xem từng POI hoặc tắt lớp mật độ.',
        'Standard H3 is derived from coordinates separately from the internal grid. Zoom to 15 or hide density to see individual points.')}</p>
      {matches !== null && matches > 0 && <p>{tr('Đã gộp theo liên kết nguồn', 'Merged by source URL')} · {count(matches)} POI</p>}
      {reference && <p>{tr('Quận 1 · đối chiếu', 'District 1 · reference')} · {reference.poi_timestamp.slice(0, 10)} · {count(reference.places.length)} POI · {count(reference.roads.length)} {tr('đoạn đường', 'road segments')} · <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">{reference.attribution}</a></p>}
    </footer>
  </section>
}
