import { useSyncExternalStore } from 'react'

export interface SharedSelectionState {
  selectedPOIId: string | null
  selectedEntranceId: string | null
  selectedPlanId: string | null
  planVersion: number | null
  selectedLegId: string | null
}

const INITIAL_STATE: SharedSelectionState = {
  selectedPOIId: null,
  selectedEntranceId: null,
  selectedPlanId: null,
  planVersion: null,
  selectedLegId: null,
}

let state: SharedSelectionState = { ...INITIAL_STATE }
const listeners = new Set<() => void>()

function commit(next: SharedSelectionState) {
  if (
    next.selectedPOIId === state.selectedPOIId &&
    next.selectedEntranceId === state.selectedEntranceId &&
    next.selectedPlanId === state.selectedPlanId &&
    next.planVersion === state.planVersion &&
    next.selectedLegId === state.selectedLegId
  ) {
    return
  }
  state = next
  for (const listener of listeners) listener()
}

export const sharedSelectionStore = {
  getSnapshot: () => state,
  subscribe(listener: () => void) {
    listeners.add(listener)
    return () => listeners.delete(listener)
  },
  selectPOI(poiId: string | null, entranceId?: string | null) {
    const nextEntrance = entranceId !== undefined ? entranceId : poiId === state.selectedPOIId ? state.selectedEntranceId : null
    commit({ ...state, selectedPOIId: poiId, selectedEntranceId: poiId === null ? null : nextEntrance })
  },
  selectEntrance(entranceId: string | null) {
    commit({ ...state, selectedEntranceId: entranceId })
  },
  selectPlan(planId: string | null, version?: number | null) {
    const nextVersion = version !== undefined ? version : planId === null ? null : state.planVersion ?? 1
    commit({ ...state, selectedPlanId: planId, planVersion: nextVersion, selectedLegId: planId === state.selectedPlanId ? state.selectedLegId : null })
  },
  setPlanVersion(version: number | null) {
    commit({ ...state, planVersion: version, selectedLegId: null })
  },
  selectLeg(legId: string | null) {
    commit({ ...state, selectedLegId: legId })
  },
  reset() {
    commit({ ...INITIAL_STATE })
  },
}

export function useSharedSelection() {
  const selection = useSyncExternalStore(sharedSelectionStore.subscribe, sharedSelectionStore.getSnapshot)
  return {
    selection,
    selectPOI: sharedSelectionStore.selectPOI,
    selectEntrance: sharedSelectionStore.selectEntrance,
    selectPlan: sharedSelectionStore.selectPlan,
    setPlanVersion: sharedSelectionStore.setPlanVersion,
    selectLeg: sharedSelectionStore.selectLeg,
    resetSelection: sharedSelectionStore.reset,
  }
}

export const PAGE7_PILOT_MOCK = [
  { ward: 'Sài Gòn', poi_id: 'poi-buu-dien-trung-tam', entrance_id: 'ent-buu-dien-main-gate', name: 'Bưu điện Trung tâm Sài Gòn', h3: '8965b566a3fffff' },
  { ward: 'Bến Thành', poi_id: 'poi-dinh-doc-lap', entrance_id: 'ent-dinh-main-gate', name: 'Dinh Độc Lập', h3: '8965b56632bffff' },
  { ward: 'Tân Định', poi_id: 'poi-tan-dinh-church', entrance_id: 'ent-tan-dinh-main', name: 'Nhà thờ Tân Định', h3: '8965b566253ffff' },
  { ward: 'Cầu Ông Lãnh', poi_id: 'poi-bao-tang-my-thuat', entrance_id: 'ent-my-thuat-main', name: 'Bảo tàng Mỹ thuật TP.HCM', h3: '8965b566347ffff' },
] as const
