import { useSyncExternalStore } from 'react'

export interface SharedSelectionState {
  selectedPOIId: string | null
  selectedEntranceId: string | null
  selectedPlanId: string | null
  planVersion: number | null
  selectedLegId: string | null
  cursorTime: string | null
  mapMode: '2d' | '3d'
}

const INITIAL_STATE: SharedSelectionState = {
  selectedPOIId: null,
  selectedEntranceId: null,
  selectedPlanId: null,
  planVersion: null,
  selectedLegId: null,
  cursorTime: null,
  mapMode: '3d',
}

let state: SharedSelectionState = { ...INITIAL_STATE }
const listeners = new Set<() => void>()

function emit() {
  for (const listener of listeners) {
    listener()
  }
}

function commit(next: SharedSelectionState) {
  if (
    next.selectedPOIId === state.selectedPOIId &&
    next.selectedEntranceId === state.selectedEntranceId &&
    next.selectedPlanId === state.selectedPlanId &&
    next.planVersion === state.planVersion &&
    next.selectedLegId === state.selectedLegId &&
    next.cursorTime === state.cursorTime &&
    next.mapMode === state.mapMode
  ) {
    return
  }
  state = next
  emit()
}

export const sharedSelectionStore = {
  getSnapshot: () => state,
  subscribe(listener: () => void) {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  },
  selectPOI(poiId: string | null, entranceId?: string | null) {
    const nextEntrance =
      entranceId !== undefined
        ? entranceId
        : poiId === state.selectedPOIId
          ? state.selectedEntranceId
          : null
    commit({
      ...state,
      selectedPOIId: poiId,
      selectedEntranceId: poiId === null ? null : nextEntrance,
    })
  },
  selectEntrance(entranceId: string | null) {
    commit({ ...state, selectedEntranceId: entranceId })
  },
  selectPlan(planId: string | null, version?: number | null) {
    const nextVersion = version !== undefined ? version : planId === null ? null : state.planVersion ?? 1
    const nextLeg = planId === state.selectedPlanId ? state.selectedLegId : null
    commit({
      ...state,
      selectedPlanId: planId,
      planVersion: nextVersion,
      selectedLegId: nextLeg,
    })
  },
  setPlanVersion(version: number | null) {
    commit({ ...state, planVersion: version, selectedLegId: null })
  },
  selectLeg(legId: string | null) {
    commit({ ...state, selectedLegId: legId })
  },
  setCursorTime(cursorTime: string | null) {
    commit({ ...state, cursorTime })
  },
  setMapMode(mapMode: '2d' | '3d') {
    commit({ ...state, mapMode })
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
    setCursorTime: sharedSelectionStore.setCursorTime,
    setMapMode: sharedSelectionStore.setMapMode,
    resetSelection: sharedSelectionStore.reset,
  }
}

export const PAGE7_PILOT_MOCK = {
  pois: [
    {
      poi_id: 'poi-buu-dien-trung-tam',
      entrance_id: 'ent-buu-dien-main-gate',
      name: 'Bưu điện Trung tâm Sài Gòn',
      ward: 'Sài Gòn',
      h3_r9: '8965b566a3fffff',
      coords: '10.7798, 106.6999',
    },
    {
      poi_id: 'poi-dinh-doc-lap',
      entrance_id: 'ent-dinh-main-gate',
      name: 'Dinh Độc Lập',
      ward: 'Bến Thành',
      h3_r9: '8965b56632bffff',
      coords: '10.7770, 106.6953',
    },
    {
      poi_id: 'poi-tan-dinh-church',
      entrance_id: 'ent-tan-dinh-main',
      name: 'Nhà thờ Tân Định',
      ward: 'Tân Định',
      h3_r9: '8965b566253ffff',
      coords: '10.7891, 106.6908',
    },
    {
      poi_id: 'poi-bao-tang-my-thuat',
      entrance_id: 'ent-my-thuat-main',
      name: 'Bảo tàng Mỹ thuật TP.HCM',
      ward: 'Cầu Ông Lãnh',
      h3_r9: '8965b566347ffff',
      coords: '10.7699, 106.6992',
    },
  ],
  matrixCell: {
    origin_id: 'poi-buu-dien-trung-tam',
    destination_id: 'poi-dinh-doc-lap',
    distance_m: 620,
    duration_s: 480,
    status: 'ok' as const,
    network_version: 'hcmc-pilot-2026.12',
  },
  planPreview: {
    itinerary_id: 'itin-mock-001',
    version: 1,
    leg_id: 'leg-1-buu-dien-to-dinh',
    feasibility_status: 'feasible' as const,
    estimated_cost_vnd: 650000,
  },
  chatSample: {
    session_revision: 2,
    prompt: 'Nhóm 2 người, sáng Bưu điện Trung tâm & Dinh Độc Lập, đi bộ 620 m.',
    replyVi: 'Lộ trình 2 điểm khả thi: 09:00 Bưu điện Trung tâm -> đi bộ 620 m (8 phút) -> 10:38 Dinh Độc Lập.',
    replyEn: 'Feasible 2-stop route: 09:00 Central Post Office -> 620 m walk (8 min) -> 10:38 Independence Palace.',
  },
} as const
