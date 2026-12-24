import { useRef, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { ArrowRight, ArrowUp } from 'lucide-react'
import { Button } from './ui'

/** One message box for every assistant in the portal. Enter sends, Shift+Enter starts a new line. */
export function Composer({ value, onChange, onSubmit, busy = false, disabled = false, label, placeholder, submit, minLength = 1, maxLength = 2000, rows = 3, children }: {
  value: string
  onChange: (value: string) => void
  onSubmit: () => void
  busy?: boolean
  disabled?: boolean
  label: string
  placeholder: string
  submit: string
  minLength?: number
  maxLength?: number
  rows?: number
  children?: ReactNode
}) {
  const box = useRef<HTMLTextAreaElement>(null)
  const send = (event: FormEvent) => {
    event.preventDefault()
    if (busy || disabled) return
    if (value.trim().length >= minLength) onSubmit()
    else box.current?.focus()
  }
  const keys = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Vietnamese input methods use Enter to finish a word, so a composing Enter must not send.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }
  return (
    <form className="composer" onSubmit={send}>
      <label>
        <span>{label}</span>
        <textarea ref={box} rows={rows} maxLength={maxLength} placeholder={placeholder} value={value} readOnly={busy}
          onChange={(event) => onChange(event.target.value)} onKeyDown={keys} />
      </label>
      <div className="composer-foot">
        <div>{children}</div>
        <Button type="submit" loading={busy} disabled={disabled}>{submit}{!busy && <ArrowUp className="h-4 w-4" />}</Button>
      </div>
    </form>
  )
}

/** The assistant is working: a train runs along the coloured lines until the answer arrives. */
export function Working({ children }: { children: ReactNode }) {
  return <p className="working" role="status"><i aria-hidden="true" />{children}</p>
}

/** What the assistant wants to do. Nothing is written until the person presses the button in `actions`. */
export function Proposal({ title, description, children, actions }: { title: string; description?: ReactNode; children: ReactNode; actions: ReactNode }) {
  return (
    <section className="proposal" aria-label={title}>
      <header>
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </header>
      <div className="proposal-body">{children}</div>
      <footer>{actions}</footer>
    </section>
  )
}

/** Old value, arrow, new value. */
export function Change({ from, to }: { from: ReactNode; to: ReactNode }) {
  return <span className="change"><span className="sr-only">Từ </span>{from}<ArrowRight aria-hidden="true" /><span className="sr-only">thành </span>{to}</span>
}
