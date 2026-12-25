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

/** Or within a group, and across groups. Only what a visitor told ("ke") counts, never an inference. */
export function matchesLabels(insight: PlaceInsight | null | undefined, selected: string[]): boolean {
  const groups = new Set(selected.map((code) => code.split(':')[0]))
  return [...groups].every((group) =>
    selected.some((code) => code.startsWith(`${group}:`) && insight?.labels[code] === 'ke')
  )
}
