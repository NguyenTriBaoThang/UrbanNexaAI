import type { SharedSelectionState } from './contracts'

export type SelectionListener = () => void

export const INITIAL_SELECTION_STATE: SharedSelectionState = {
  selectedPOIId: null,
  selectedEntranceId: null,
  selectedPlanId: null,
  planVersion: null,
  selectedLegId: null,
  cursorTime: null,
  mapMode: '3d',
}

export interface SharedSelectionStore {
  getSnapshot: () => SharedSelectionState
  subscribe: (listener: SelectionListener) => () => void
  selectPOI: (poiId: string | null, entranceId?: string | null) => void
  selectEntrance: (entranceId: string | null) => void
  selectPlan: (planId: string | null, version?: number | null) => void
  setPlanVersion: (version: number | null) => void
  selectLeg: (legId: string | null) => void
  setCursorTime: (cursorTime: string | null) => void
  setMapMode: (mapMode: '2d' | '3d') => void
  patch: (next: Partial<SharedSelectionState>) => void
  reset: () => void
}

/**
 * Create a reactive framework-free selection store shared across Web, Portal,
 * M1 Catalog, M2 Routing, M3 Chat, M4 3D GeoViz, and M5 Planner.
 */
export function createSharedSelectionStore(
  initial: Partial<SharedSelectionState> = {},
): SharedSelectionStore {
  let state: SharedSelectionState = { ...INITIAL_SELECTION_STATE, ...initial }
  const listeners = new Set<SelectionListener>()

  const emit = () => {
    for (const listener of listeners) {
      listener()
    }
  }

  const update = (next: SharedSelectionState) => {
    const changed =
      next.selectedPOIId !== state.selectedPOIId ||
      next.selectedEntranceId !== state.selectedEntranceId ||
      next.selectedPlanId !== state.selectedPlanId ||
      next.planVersion !== state.planVersion ||
      next.selectedLegId !== state.selectedLegId ||
      next.cursorTime !== state.cursorTime ||
      next.mapMode !== state.mapMode

    if (!changed) return
    state = next
    emit()
  }

  return {
    getSnapshot: () => state,
    subscribe: (listener) => {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    selectPOI: (poiId, entranceId) => {
      const nextEntrance =
        entranceId !== undefined
          ? entranceId
          : poiId === state.selectedPOIId
            ? state.selectedEntranceId
            : null
      update({
        ...state,
        selectedPOIId: poiId,
        selectedEntranceId: poiId === null ? null : nextEntrance,
      })
    },
    selectEntrance: (entranceId) => {
      update({ ...state, selectedEntranceId: entranceId })
    },
    selectPlan: (planId, version) => {
      const nextVersion =
        version !== undefined
          ? version
          : planId === null
            ? null
            : state.planVersion ?? 1
      const nextLeg = planId === state.selectedPlanId ? state.selectedLegId : null
      update({
        ...state,
        selectedPlanId: planId,
        planVersion: nextVersion,
        selectedLegId: nextLeg,
      })
    },
    setPlanVersion: (version) => {
      update({ ...state, planVersion: version, selectedLegId: null })
    },
    selectLeg: (legId) => {
      update({ ...state, selectedLegId: legId })
    },
    setCursorTime: (cursorTime) => {
      update({ ...state, cursorTime })
    },
    setMapMode: (mapMode) => {
      // Switching 2D <-> 3D strictly preserves POI, entrance, plan, leg, and cursorTime selection
      update({ ...state, mapMode })
    },
    patch: (next) => {
      update({ ...state, ...next })
    },
    reset: () => {
      update({ ...INITIAL_SELECTION_STATE })
    },
  }
}

export const sharedSelectionStore = createSharedSelectionStore()
