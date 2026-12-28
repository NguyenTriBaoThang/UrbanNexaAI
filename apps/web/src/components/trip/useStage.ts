import { useEffect, useRef, type RefObject } from 'react'

const LABELS = /^(poi-(?!tree)|place-(village|neighbourhood|town|suburb))/

/** Takes the map's own shops and quarters off, so the stops stand out. Returns what brings them back. */
export function hideLabels(m: any): () => void {
  const labels: string[] = m.getStyle().layers.filter((layer: any) => layer.type === 'symbol' && LABELS.test(layer.id) && layer.layout?.visibility !== 'none').map((layer: any) => layer.id)
  labels.forEach((id) => m.setLayoutProperty(id, 'visibility', 'none'))
  return () => labels.forEach((id) => m.setLayoutProperty(id, 'visibility', 'visible'))
}

/** Puts the map's dialog over the whole page, for the film and for the plan view. `onKey` returns true for a key it used. */
export function useStage(stage: RefObject<HTMLDialogElement | null>, focus: RefObject<HTMLElement | null>, onClose: () => void, onKey: (event: KeyboardEvent) => boolean) {
  const latest = useRef({ onClose, onKey })
  latest.current = { onClose, onKey }
  // The browser's own modal dialog: above the whole page, the rest of it out of reach, Escape closes.
  // Not a layout effect: on a narrow screen the dialog mounts together with the view, and its ref is set only after the view's layout effects.
  useEffect(() => {
    const dialog = stage.current!
    dialog.close()
    dialog.showModal()
    focus.current?.focus({ preventScroll: true })
    const closed = () => { if (!dialog.matches(':modal')) latest.current.onClose() }
    dialog.addEventListener('close', closed)
    return () => { dialog.removeEventListener('close', closed); dialog.close(); dialog.open = true }
  }, [stage, focus])
  useEffect(() => {
    const dialog = stage.current!
    const press = (event: KeyboardEvent) => {
      if (!latest.current.onKey(event)) return
      event.preventDefault()
      event.stopPropagation() // the map moves with the arrows too
    }
    dialog.addEventListener('keydown', press, true)
    return () => dialog.removeEventListener('keydown', press, true)
  }, [stage])
}
