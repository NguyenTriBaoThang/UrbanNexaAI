import { useState, type ReactNode } from 'react'
import { Search } from 'lucide-react'
import { useTranslation } from '../../i18n'
import { BriefText, Composer, Working } from '../agent/Composer'

export type ChatItem = { role: 'user' | 'ai' | 'tool' | 'error'; text: string; version?: number | null; hue?: string }
export type GroupReviewRetry = { feedback: string; sourceVersion: number; message: string }

const STYLE: Record<ChatItem['role'], string> = { user: 'ask-me', ai: 'ask-text', tool: 'trace-line', error: 'ask-note is-bad' }
const STARTS = ['pink', 'orange', 'teal']

export default function ChatPanel({ items, busy, onSend, children, versions = [], version = null, latest = null,
  onGroupReview, onRetryGroupReview, retry, reviewPending = false, initialDraft = '' }: {
  items: ChatItem[]; busy: boolean; onSend: (message: string) => void; children?: ReactNode
  versions?: number[]; version?: number | null; latest?: number | null
  onGroupReview?: (feedback: string, sourceVersion: number) => Promise<boolean>
  onRetryGroupReview?: (feedback: string, sourceVersion: number) => Promise<boolean>
  retry?: GroupReviewRetry | null
  reviewPending?: boolean
  initialDraft?: string
}) {
  const { t } = useTranslation()
  const [text, setText] = useState(initialDraft)
  const [groupMode, setGroupMode] = useState(false)
  const [sourceVersion, setSourceVersion] = useState<number | null>(null)
  const canGroupReview = version != null && versions.length > 0 && onGroupReview != null
  const selectedSource = sourceVersion ?? version
  const sourceIsOld = selectedSource != null && latest != null && selectedSource !== latest

  const suggestions = [
    t('tripChat.promptWeekend'),
    t('tripChat.promptFamily'),
    t('tripChat.promptSightseeing'),
  ]

  async function retryPreview() {
    if (!retry || busy || !onRetryGroupReview) return
    const draftAtRetry = text
    const succeeded = await onRetryGroupReview(retry.feedback, retry.sourceVersion)
    if (succeeded && draftAtRetry.trim() === retry.feedback) {
      setText((current) => current === draftAtRetry ? '' : current)
    }
  }

  function submit() {
    const message = text.trim()
    if (groupMode && selectedSource != null && onGroupReview) {
      const draftAtSubmit = text
      void onGroupReview(message, selectedSource).then((created) => {
        if (created) setText((current) => current === draftAtSubmit ? '' : current)
      })
    } else {
      setText('')
      onSend(message)
    }
  }

  return (
    <div className="journal-chat flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto p-4" aria-live="polite">
        {items.length === 0 && !groupMode && (
          <div className="journal-start grid gap-3 py-2">
            <h3 className="text-[var(--text-main)]">
              {t('tripChat.headerTitle')}
            </h3>
            <p className="text-sm text-[var(--text-muted)]">
              {t('tripChat.headerDesc')}
            </p>
            {suggestions.map((s, i) => (
              <button key={s} type="button" disabled={busy} onClick={() => onSend(s)}
                className="start-row" data-hue={STARTS[i]}>
                <BriefText text={s} />
              </button>
            ))}
          </div>
        )}
        {items.map((it, i) => (
          <div key={i} className={STYLE[it.role]} data-hue={it.hue}>
            {it.role === 'tool' && <Search size={15} aria-hidden="true" />}
            {it.version != null && <div className="mb-1 text-xs font-semibold opacity-75">
              {it.role === 'user' ? t('tripChat.feedbackFor', { version: it.version }) : t('tripChat.itineraryVersion', { version: it.version })}
            </div>}
            {it.role === 'user' ? <BriefText text={it.text} /> : it.text}
          </div>
        ))}
        {children}
        {busy && <Working>{t('tripChat.aiPlanning')}</Working>}
      </div>
      {canGroupReview && (
        <div className="border-t border-[var(--border)] px-3 pt-2">
          <button type="button" disabled={busy || (!groupMode && reviewPending)} onClick={() => {
            if (groupMode) setGroupMode(false)
            else { setSourceVersion(version); setGroupMode(true) }
          }} className="rounded-md border border-[var(--border)] px-3 py-1 text-xs font-semibold text-[var(--text-main)] disabled:opacity-50">
            {groupMode ? t('tripChat.backToNormalChat') : t('tripChat.groupFeedback')}
          </button>
          {groupMode && (
            <div className="mt-2 grid gap-2">
              {reviewPending && <p className="text-xs text-[var(--text-muted)]">{t('tripChat.pendingPreviewWarning')}</p>}
              <label className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                <span>{t('tripChat.feedbackVersion')}</span>
                <select aria-label={t('tripChat.feedbackVersion')} value={selectedSource ?? ''} disabled={busy}
                  onChange={(e) => setSourceVersion(Number(e.target.value))}
                  className="rounded border border-stone-300 bg-[var(--bg-surface)] px-2 py-1 text-[var(--text-main)]">
                  {versions.map((v) => <option key={v} value={v}>{t('tripChat.itineraryVersion', { version: v })}{v === latest ? ` (${t('tripChat.latest')})` : ''}</option>)}
                </select>
              </label>
              {sourceIsOld && (
                <p role="status" className="rounded-lg bg-amber-50 px-2.5 py-2 text-xs text-amber-900">
                  {t('tripChat.comparingNotice', { source: selectedSource, latest })}
                </p>
              )}
            </div>
          )}
        </div>
      )}
      {retry && (
        <div role="status" className="mx-3 mt-2 rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-xs text-amber-900">
          <p>{retry.message}</p>
          <button type="button" disabled={busy || !onRetryGroupReview} onClick={() => void retryPreview()}
            className="mt-2 btn-plate">
            {t('tripChat.recreatePreview')}
          </button>
        </div>
      )}
      <div className="p-3">
        <Composer value={text} onChange={setText} onSubmit={submit} busy={busy}
          disabled={groupMode && (selectedSource == null || reviewPending)}
          label={groupMode ? t('tripChat.groupFeedback') : t('tripChat.newTrip')}
          placeholder={groupMode ? t('tripChat.inputGroupPlaceholder', { version: selectedSource ?? 1 }) : t('tripChat.inputPlaceholder')}
          submit={groupMode ? t('tripChat.createPreviewBtn') : t('tripChat.sendBtn')} />
      </div>
    </div>
  )
}
