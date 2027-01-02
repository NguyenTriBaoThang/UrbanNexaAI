import { useRef, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { ArrowUp, Square } from 'lucide-react'
import { useTranslation } from '../../i18n'
import { BRIEF_HUE, readBrief } from '../trip/brief'

/** A request with every recognised detail set in the colour of its kind. */
export function BriefText({ text }: { text: string }) {
  return <>{readBrief(text).map((part, i) => part.kind
    ? <mark key={i} className="brief" data-hue={BRIEF_HUE[part.kind]}>{part.text}</mark>
    : part.text)}</>
}

/** One message box for every assistant. While you type it shows which details it can already read. */
export function Composer({ value, onChange, onSubmit, onStop, busy = false, disabled = false, autoFocus = false, label, placeholder, submit, id, maxLength = 2000, children, voice, capture }: {
  value: string
  onChange: (value: string) => void
  onSubmit: () => void
  onStop?: () => void
  busy?: boolean
  /** Sending waits. Typing does not, and the box keeps the focus. */
  disabled?: boolean
  autoFocus?: boolean
  label: string
  placeholder: string
  submit: string
  id?: string
  maxLength?: number
  children?: ReactNode
  voice?: ReactNode
  capture?: { finish: () => void; label: string }
}) {
  const { locale } = useTranslation()
  const box = useRef<HTMLTextAreaElement>(null)
  const seen = new Set<string>()
  const read = readBrief(value).filter((part) => {
    const key = part.text.toLowerCase()
    return part.kind && !seen.has(key) && seen.add(key)
  })
  const send = (event: FormEvent) => {
    event.preventDefault()
    if (busy || disabled) return
    if (capture) return capture.finish()
    if (value.trim()) onSubmit()
    else box.current?.focus()
  }
  const keys = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Vietnamese input methods use Enter to finish a word, so a composing Enter must not send.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
    if (event.key === 'Escape' && busy) onStop?.()
  }
  return (
    <form className={`composer ${busy ? 'is-busy' : ''}`} onSubmit={send}>
      <textarea ref={box} id={id} name="prompt" rows={2} maxLength={maxLength} aria-label={label} placeholder={placeholder}
        value={value} autoFocus={autoFocus} onChange={(event) => onChange(event.target.value)} onKeyDown={keys} />
      {voice}
      <div className="composer-foot">
        <p className="composer-read" aria-live="polite">
          {read.length > 0 && <span className="sr-only">{locale === 'en' ? 'Recognised:' : 'Đã nhận ra:'} </span>}
          {read.map((part) => <mark key={part.text} className="brief" data-hue={BRIEF_HUE[part.kind!]}>{part.text} </mark>)}
          {read.length === 0 && children}
        </p>
        {busy && onStop
          ? <button type="button" className="btn-line" onClick={onStop}><Square size={15} aria-hidden="true" /> {locale === 'en' ? 'Stop' : 'Dừng'}</button>
          : <button type="submit" className="btn-mark" disabled={busy || disabled}>{capture?.label ?? submit} <ArrowUp size={18} aria-hidden="true" /></button>}
      </div>
    </form>
  )
}

/** The assistant is working: a train runs along the coloured lines until the answer arrives. */
export function Working({ children }: { children: ReactNode }) {
  return <p className="working" role="status"><i aria-hidden="true" />{children}</p>
}
