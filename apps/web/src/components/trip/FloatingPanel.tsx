import { useTranslation } from '../../i18n'
import type { ReactNode } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'

/** Khung nổi trên bản đồ; thu gọn thành nút nhỏ ghi tiêu đề (+ badge). Không biết gì về nội dung. */
export default function FloatingPanel({ side, title, subtitle, open, onToggle, badge = 0, switchTo, children }: {
  side: 'left' | 'right'; title: string; subtitle?: string; open: boolean; onToggle: () => void
  badge?: number; children: ReactNode
  switchTo?: { label: string; open: boolean; show: () => void }
}) {
  const { locale } = useTranslation()
  const collapse = locale === 'en' ? 'Collapse' : 'Thu gọn'
  const pos = side === 'left' ? 'left-20' : 'right-4'
  if (!open && switchTo?.open) return null
  if (!open) {
    return (
      <button type="button" onClick={onToggle} aria-expanded={false}
        className={`absolute top-4 ${pos} z-10 flex items-center gap-2 rounded-xl bg-[var(--bg-elevated)] px-3.5 py-2 text-sm font-semibold shadow-lg`}>
        {switchTo && side === 'left' ? 'Chat' : title}
        {badge > 0 && <span className="rounded-full bg-amber-400 px-1.5 text-xs text-[var(--text-main)]">{badge}</span>}
      </button>
    )
  }
  return (
    <section aria-label={title}
      className={`absolute inset-y-4 ${pos} z-10 flex ${side === 'left' ? 'w-[340px]' : 'w-96'} max-w-[calc(100vw-6rem)] flex-col overflow-hidden rounded-2xl bg-[var(--bg-elevated)] shadow-xl backdrop-blur`}>
      <header className="flex items-center gap-2 border-b border-[var(--border)] px-4 py-3">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-[15px] font-bold">{title}</h2>
          {subtitle && <p className="truncate text-xs text-[var(--text-muted)]">{subtitle}</p>}
        </div>
        {switchTo && (
          <button type="button" onClick={switchTo.show}
            className="shrink-0 rounded-lg border border-[var(--border)] px-2 py-2 text-xs font-semibold">
            {switchTo.label}
          </button>
        )}
        <button type="button" onClick={onToggle} aria-expanded aria-label={`${collapse} ${title}`} title={collapse}
          className="grid size-7 place-items-center rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-muted)]">
          {side === 'left' ? <ChevronLeft size={17} aria-hidden="true" /> : <ChevronRight size={17} aria-hidden="true" />}
        </button>
      </header>
      {children}
    </section>
  )
}
