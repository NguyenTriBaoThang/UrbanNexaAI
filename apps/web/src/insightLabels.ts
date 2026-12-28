/** Visitor-story labels: names and the filter rule. No React or DOM here, so the node test can load it. */
import data from '../../../packages/shared/src/insight-labels.json'
import type { Locale } from './i18n'
import type { PlaceInsight } from './types'

/** Every label under its full code ("ai:mot_minh"), in the order of the shared file. */
export const insightGroups = data.groups.map((group) => ({
  ...group,
  labels: group.labels.map((label) => ({ ...label, id: `${group.id}:${label.id}` })),
}))
export const filterGroups = insightGroups.filter((group) => group.filter)

const byCode = new Map(insightGroups.flatMap((group) => group.labels.map((label) => [label.id, label] as const)))
export const labelName = (code: string, locale: Locale): string => byCode.get(code)?.[locale] ?? code

const filterCodes = new Set(filterGroups.flatMap((group) => group.labels.map((label) => label.id)))

/** The place's own description when it says something the visitor summary does not (an admin's edit, say); otherwise ''. */
export function ownText(description: string | null | undefined, insight: Pick<PlaceInsight, 'summary'>): string {
  const text = description?.trim() ?? ''
  return text === insight.summary?.trim() ? '' : text
}

/** Selected labels from the URL (?label=…&label=…): known filter codes only, each once, in URL order. */
export const readLabels = (params: URLSearchParams): string[] =>
  [...new Set(params.getAll('label'))].filter((code) => filterCodes.has(code))

export function writeLabels(params: URLSearchParams, selected: string[]): URLSearchParams {
  const next = new URLSearchParams(params)
  next.delete('label')
  for (const code of selected) next.append('label', code)
  return next
}

/** Or within a group, and across groups. Only what a visitor told ("ke") counts, never an inference. */
export function matchesLabels(insight: PlaceInsight | null | undefined, selected: string[]): boolean {
  const groups = new Set(selected.map((code) => code.split(':')[0]))
  return [...groups].every((group) =>
    selected.some((code) => code.startsWith(`${group}:`) && insight?.labels[code] === 'ke')
  )
}
