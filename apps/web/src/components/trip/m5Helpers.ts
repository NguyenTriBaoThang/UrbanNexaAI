/** Pure UI helpers for M5 Top-5 comparison and M4 selection synchronization (tested by Node unit suite). */

import type { M5PlanCandidate, M5Stop } from '../../api/m3m5'

export interface M4SelectionPayload {
  selectedPOIId: string | null
  selectedEntranceId: string | null
  selectedPlanId: string | null
  planVersion: number | null
  selectedLegId: string | null
}

export function buildM4SelectionForPlan(plan: M5PlanCandidate, stop?: M5Stop): M4SelectionPayload {
  const focusStop = stop ?? plan.stops[0]
  return {
    selectedPOIId: focusStop?.poi_id ?? null,
    selectedEntranceId: focusStop?.entrance_id ?? null,
    selectedPlanId: plan.plan_id,
    planVersion: plan.version,
    selectedLegId: plan.legs[0]?.leg_id ?? null,
  }
}

export function emitM4SelectionEvent(payload: M4SelectionPayload): void {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent('urbannexa:selection-sync', { detail: payload }))
}

export function formatUtilityPct(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return '—'
  return `${Math.round(Math.max(0, Math.min(1, value)) * 100)}%`
}

export function formatDurationMin(seconds: number): string {
  const mins = Math.max(0, Math.round(seconds / 60))
  if (mins < 60) return `${mins} phút`
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return m ? `${h}g ${m}p` : `${h}g`
}

export function buildIdempotencyKey(prefix: string, planId: string): string {
  return `${prefix}-${planId}-${Date.now().toString(36)}`
}
