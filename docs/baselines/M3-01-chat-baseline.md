# M3-01 — Legacy AI Chat Baseline Audit & Migration Plan

**Date:** 2026-12-20  
**Baseline Commit:** `cbef683` (`main`)  
**Prompt Catalog Baseline:** `apps/api/app/prompts/manifest.json` (`v3.2.0`, 20 prompt templates)

## 1. Existing Chat Flows (As-Is)

```mermaid
flowchart LR
    U1[Traveler] -->|/api/chat/message| CRS[chat_response_service.py]
    CRS -->|3-way router| P1[planning -> CONVERSATION_PARSER / offline_chat_fallback.py]
    CRS -->|weather| W1[Open-Meteo daily_forecast]
    CRS -->|travel_info| C1[Substring search on ExperienceRepository.list_pois -> TRAVEL_ASSISTANT]

    U2[Traveler] -->|/api/trips SSE| FLOW[services/trip/flow.py]
    FLOW -->|LLM required, no offline fallback| AGENT[services/trip/agent.py]
    AGENT -->|search_places| TP[(TripPlace int IDs)]
    AGENT -->|distance.lookup| GOONG[Direct Goong DistanceMatrix]
```

## 2. Baseline Pass / Fail Matrix

| Scenario | Legacy `/api/chat/message` | Legacy `/api/trips` | Gap |
|---|---|---|---|
| Simple VN planning ("2 người 9h-17h 500k") | Pass (offline fallback works) | Pass with LLM; **Fail offline** (`LLMNotConfigured`) | M3-08 offline parity |
| Multi-intent ("tìm cafe gần Dinh Độc Lập rồi lập lịch 2 người") | **Fail** (single coarse route) | **Fail** (no M5 Top-5) | M3-02 multi-intent |
| Stateful session without resending client history | **Fail** (stateless, no DB session/revision) | Partial (`Trip.spec` only, no M5 plan/POI/entrance sync) | M3-06 session state & revision |
| Canonical M1 POI IDs matching Map/Planner | Partial (no H3/entrances/evidence cards) | **Fail** (reads isolated `TripPlace` table) | M3-09..M3-15 unified catalog & hybrid retrieval |
| Route / time-position / departure / delay queries | **Fail** (no M2 tool integration) | **Fail** (calls Goong directly, bypasses M2) | M3-18, M3-22 M2 orchestration |
| Top-5 plan comparison & safe diff edit | **Fail** | Partial (1 itinerary, no Top-5/Pareto/MMR) | M3-19, M3-20, M3-21 |
| User-confirmed booking hold | **Fail** | **Fail** | M3-24 HITL booking |
| Indirect prompt injection inside POI description | **Fail** (raw description serialized into prompt) | **Fail** | M3-29 OWASP LLM01 defense |

## 3. Non-Breaking Migration Plan
1. **Keep legacy endpoints & tests green:** `/api/chat/message` and `/api/trips*` remain functional with zero breaking schema changes (`tests/test_ai_workflows.py` + 240 `tests/trip/*` tests stay passing).
2. **Introduce canonical M3 Concierge layer (`apps/api/app/services/m3/`):** Exposed via `/api/chat/concierge`, `/api/chat/conversations/{id}`, `/api/chat/preferences`, `/api/chat/retrieval/search`, and `/api/chat/telemetry`.
3. **Bridge legacy `TripPlace` → M1 `POI`:** Map legacy `TripPlace.ext_id` / normalized name + coordinates onto published M1 `POI.id` so Chat, 2D/3D Map (M4), and Planner (M5) share one canonical ID space.
4. **Upgrade Web UI (`TripChatPage.tsx`):** Surface M3 Concierge cards (POI evidence, M2 route preview, M5 Top-5 comparison, clarification chips, time-position/departure, HITL booking confirm) and sync selections with `sharedSelectionStore` (M4).
