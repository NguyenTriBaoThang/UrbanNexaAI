import { reportEntry } from '../atlas/reportIndex'
import { normalize } from '../data/search'
import { useEffect, useMemo, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { nodes } from '../atlas/relations'
import { usePrefs, vietnamese } from '../atlas/Prefs'
import report from '../atlas/report.json'
import { NAV } from '../data/site'
import { groupsFor } from '../data/api'
import { capabilitiesFor } from '../data/capabilities'
import { contentFor } from '../data/content'
import { examplesFor } from '../data/extra'

interface Doc {
  hay?: string
  title: string
  kind: string
  path: string
  text: string
}

function reference(vi: boolean): Doc[] {
  const { CAPABILITIES } = capabilitiesFor(vi)
  const { ARCH_NODES, DECISIONS, ENTITIES } = contentFor(vi)
  const { FEATURES, PIPELINE, PROMPTS } = examplesFor(vi)
  const ALL_ENDPOINTS = groupsFor(vi).flatMap((g) => g.endpoints.map((e) => ({ ...e, group: g.title })))
  return [
    ...CAPABILITIES.map((c) => ({
      title: c.title,
      kind: vi ? 'Tính năng' : 'Capability',
      path: '/overview',
      text: `${c.body} ${c.evidence}`,
    })),
    ...ARCH_NODES.map((n) => ({
      title: n.label,
      kind: vi ? 'Kiến trúc' : 'Architecture',
      path: '/architecture',
      text: `${n.sub} ${n.responsibility} ${n.technology} ${n.location}`,
    })),
    ...ENTITIES.map((e) => ({
      title: e.name,
      kind: vi ? 'Mô hình dữ liệu' : 'Data model',
      path: '/architecture',
      text: `${e.table} ${e.note} ${e.fields.join(' ')}`,
    })),
    ...DECISIONS.map((d) => ({
      title: d.component,
      kind: vi ? 'Quyết định kỹ thuật' : 'Decision',
      path: '/architecture',
      text: `${d.owns} ${d.detail}`,
    })),
    ...PIPELINE.map((p) => ({
      title: p.title,
      kind: vi ? 'Lập lịch' : 'Pipeline',
      path: '/planning',
      text: `${p.where} ${p.text}`,
    })),
    ...FEATURES.map(([n, t]) => ({
      title: n,
      kind: vi ? 'Đặc trưng học máy' : 'ML feature',
      path: '/ml',
      text: t,
    })),
    ...PROMPTS.map(([n, t]) => ({ title: n, kind: vi ? 'Câu lệnh' : 'Prompt', path: '/ml', text: t })),
    ...ALL_ENDPOINTS.map((e) => ({
      title: `${e.method} ${e.path}`,
      kind: vi ? 'API' : 'Endpoint',
      path: '/api?q=' + encodeURIComponent(e.method + ' ' + e.path),
      text: `${e.summary} ${e.group}`,
      hay: e.alternateSummary,
    })),
  ]
}

export default function SearchDialog({ onClose }: { onClose: () => void }) {
  const { vi } = usePrefs()
  const [q, setQ] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const modal = dialog.current!
    const previous = document.body.style.overflow
    modal.showModal()
    document.body.style.overflow = 'hidden'
    return () => {
      modal.close()
      document.body.style.overflow = previous
    }
  }, [])

  const index = useMemo<Doc[]>(
    () =>
      [
        ...NAV.map((n) => ({
          title: vi ? vietnamese[n.id] : n.label,
          kind: vi ? 'Chương' : 'Chapter',
          path: n.path,
          text: vi ? 'Tài liệu kỹ thuật UrbanNexaAI' : n.blurb,
          hay: vi ? n.label : vietnamese[n.id],
        })),
        ...nodes.map((n) => ({
          title: vi ? n.vi : n.en,
          kind: vi ? 'Đồ thị' : 'Graph',
          path: '/graph?node=' + n.id,
          text: n.src,
          hay: vi ? n.en : n.vi,
        })),
        ...report.flatMap((c) =>
          c.sections
            .filter((s) => s.title)
            .map((s) => ({
              title: vi ? s.title : reportEntry(s.title).title,
              kind: vi ? 'Báo cáo' : 'Report',
              path: '/guide?topic=' + s.title.split(' ')[0].slice(0, -1),
              text: vi ? s.body.join(' ') : (reportEntry(s.title).summary ?? ''),
              hay: vi ? reportEntry(s.title).title : s.title,
            })),
        ),
        ...reference(vi),
      ].map((d) => ({ ...d, hay: normalize([d.title, d.text, d.kind, 'hay' in d ? d.hay : ''].join(' ')) })),
    [vi],
  )

  const results = useMemo(() => {
    const terms = normalize(q).split(/\s+/).filter(Boolean)
    if (!terms.length) return []
    return index
      .flatMap((d) => {
        if (!terms.every((t) => d.hay?.includes(t))) return []
        const title = normalize(d.title)
        return [
          { d, score: terms.reduce((s, t) => s + (title.includes(t) ? 3 : 1), title === terms.join(' ') ? 5 : 0) },
        ]
      })
      .sort((a, b) => b.score - a.score)
      .slice(0, 30)
  }, [q, index])

  function navigate(e: React.KeyboardEvent) {
    const list = Array.from(dialog.current!.querySelectorAll<HTMLElement>('input, a'))
    const i = list.indexOf(document.activeElement as HTMLElement)
    if (e.key === 'Enter' && i === 0) list[1]?.click()
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      list[(i + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length]?.focus()
    }
  }

  return (
    <dialog
      className="modal"
      ref={dialog}
      aria-label={vi ? 'Tìm tài liệu' : 'Search docs'}
      onCancel={onClose}
      onKeyDown={navigate}
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="modal-box search">
        <div className="search-row">
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={vi ? 'Tìm chủ đề, nút, API…' : 'Search topics, nodes, APIs…'}
            aria-label={vi ? 'Từ khóa' : 'Search query'}
          />
          <button aria-label={vi ? 'Đóng' : 'Close'} onClick={onClose}>
            <X size={18} />
          </button>
        </div>
        <ul>
          {results.map(({ d }, i) => (
            <li key={i}>
              <a
                href={'#' + d.path}
                onClick={() => {
                  if (location.hash === '#' + d.path) window.dispatchEvent(new HashChangeEvent('hashchange'))
                  onClose()
                }}
              >
                <span className="mono dim">{d.kind}</span>
                <strong>{d.title}</strong>
                <small>
                  {d.text.slice(0, 110)}
                  {d.text.length > 110 ? '…' : ''}
                </small>
              </a>
            </li>
          ))}
          {q && !results.length && <li className="empty">{vi ? 'Không tìm thấy kết quả.' : 'No matches.'}</li>}
          {!q && (
            <li className="empty">
              {vi
                ? 'Thử “định tuyến”, “H3” hoặc “/api/ml”. Dùng ↑ ↓ để chọn và Enter để mở.'
                : 'Try “routing”, “slot” or “/api/ml”. Use ↑ ↓ and Enter to open.'}
            </li>
          )}
        </ul>
      </div>
    </dialog>
  )
}
