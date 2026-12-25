# UrbanNexaAI: Intelligent GeoAI Platform — Traveler Web (`apps/web`)

> **Saigon Editorial Travel Guide & Interactive WebGL 3D Frontend**  
> **Stack:** React 18.3 · TypeScript 5.6 · Vite 6 · Three.js 0.162 · Goong Maps GL · Leaflet · Tailwind CSS  
> **Default Port:** `8080` (Proxies `/api` and `/health` to `http://127.0.0.1:8000`)

---

## 1. 3D City Visualization Pipeline & Design Philosophy

`apps/web` is the traveler-facing web application of **UrbanNexaAI**, blending a warm **Saigon Editorial Travel Magazine** aesthetic (`#FAF7F0` paper cream, `#08705C` jade emerald, `#B95132` terracotta clay in Light Mode; `#0A1815` tropical night in Dark Mode) with hardware-accelerated **WebGL 3D geospatial visualization**.

<p align="center">
  <img src="../../assets/diagrams/3d-city-visualization-pipeline.jpg" alt="UrbanNexaAI 3D City Visualization Pipeline" width="100%"/>
</p>

### Key UI & 3D Capabilities
- **WebGL 3D Saigon Landmarks (`MapGL3DHero.tsx`, `Map3DLandmarkViewer.tsx`):** Synchronizes an independent WebGL 2 Three.js scene with Goong GL 3D vector tiles to render calibrated `.glb` models (*Dinh Độc Lập, Bitexco Financial Tower, Nhà thờ Đức Bà, Chợ Bến Thành, Nhà hát Thành phố, Landmark 81*) with quick camera fly-to presets.
- **Tactile 3D Perspective Postcards (`TiltCard3D.tsx`, `TravelHeroDeck3D.tsx`):** 60fps `requestAnimationFrame` pointer-tracked 3D tilt, specular glare, multi-plane `translateZ` depth badges, and gyroscopic compass rings (with automatic `prefers-reduced-motion` and touch-device fallbacks).
- **Network-Aware Directions & Detour Studio (`DirectionsPage.tsx`):** Visualizes real street-network routes, entrance selection notices, weather/traffic context, turn-by-turn maneuvers, and low-detour POI stops along the route without inventing straight-line or client-side fallback ETAs.
- **Conversational AI Concierge & Slot-Aware Planner (`ChatPage`, `ExplorePage`, `PlannerPage`):** Streams multi-turn trip proposals over SSE and verifies opening windows, budgets, and travel legs.

---

## 2. Product UI Previews

<table align="center" width="100%">
<tr>
<td align="center" width="50%">
  <img src="../../assets/screenshots/home_3d.png" width="100%" alt="3D WebGL Saigon Cityscape"/>
  <br/><b>Homepage & WebGL 3D Saigon Map</b>
</td>
<td align="center" width="50%">
  <img src="../../assets/screenshots/map_3d.png" width="100%" alt="3D Landmark Viewer"/>
  <br/><b>3D Landmark Calibration & Heritage Viewer (GLB)</b>
</td>
</tr>
<tr>
<td align="center" width="33%">
  <img src="../../assets/screenshots/explore.png" width="100%" alt="Explore Experiences & 3D Tilt Cards"/>
  <br/><b>Experience Discovery & 3D Postcards</b>
</td>
<td align="center" width="33%">
  <img src="../../assets/screenshots/planner.png" width="100%" alt="Slot-Aware Route Planner"/>
  <br/><b>Slot-Aware Trip Planner</b>
</td>
<td align="center" width="33%">
  <img src="../../assets/screenshots/itinerary.png" width="100%" alt="Itinerary Timeline & Road Segments"/>
  <br/><b>Timeline & Directed Road Segments</b>
</td>
</tr>
</table>

---

## 3. Primary Routes

| Route | Page Component | Description |
|---|---|---|
| `/` | `HomePage.tsx` | Saigon sunset hero with 3D postcard deck, curated 3D travel trails, featured places, and full-width WebGL 3D landmark map |
| `/explore` | `ExplorePage.tsx` | Time-window, party-size & budget experience finder with synchronized 2D/3D map |
| `/places` | `PlacesPage.tsx` | Saigon Destination Guide with featured-photo sorting, district chips, category filters & 3D postcards |
| `/places/:placeId` | `PlaceDetailPage.tsx` | Verified place profile, photo attributions, dated slots, open-data provenance & 3D boarding-pass sidebar |
| `/directions` | `DirectionsPage.tsx` | Real street-network directions, entrance picker, corridor POI detours & departure window comparison |
| `/map-3d` | `Map3DPage.tsx` | Full-screen interactive 3D GLB landmark explorer and architectural stories |
| `/guides` | `GuidesPage.tsx` | Editorial Saigon travel magazine with featured lead story and topic filters |
| `/chat` | `ChatPage.tsx` | Bilingual AI Travel Concierge with streaming SSE itinerary generation |
| `/planner` | `PlannerPage.tsx` | Multi-stop deterministic itinerary builder |
| `/itinerary/:id` | `ItineraryPage.tsx` | Saved itinerary timeline, road polylines, collaboration & 15-min booking holds |
| `/compare` | `ComparePage.tsx` | Side-by-side itinerary version comparison |
| `/modules` | `ModulesHubPage.tsx` | Interactive overview of platform GeoAI capabilities and shared map state |

---

## 4. Directory Layout

```text
apps/web/src/
├── api/                  # Typed Axios clients (catalog, routing, content, siteConfig)
├── components/
│   ├── 3d/               # TiltCard3D, TravelHeroDeck3D, Map3DLandmarkViewer, GLB calibration
│   ├── common/           # LanguageSwitcher, SiteNotice, UIKit, StatusBadge
│   ├── content/          # ArticleCard, ReviewsPanel, HomeContentSections
│   ├── experience/       # ExperienceCard with 3D tilt & verified badges
│   ├── map/              # MapGL3DHero (Three.js + Goong GL), MapAdapter, MapShell
│   └── trip/             # Directions helpers, SSE parser, timeline & road leg utilities
├── layouts/              # AppLayout (Sticky glass navbar, "Thêm" menu, theme toggle, footer)
├── pages/                # Route page components
├── styles.css            # Tailwind entry; imports styles/*.css in cascade order (order matters)
├── styles/               # Base tokens & layout rules, one file per screen
├── design-system.css     # Shared typography, radii & elevation scale
├── home-saigon-guide.css # Saigon guidebook hero & grid foundations
└── travel-3d.css         # Unified Light/Dark Saigon palette & 3D perspective system
```

---

## 5. Local Development & Testing

```powershell
cd apps/web

# Install dependencies
npm ci

# Start Vite dev server at http://localhost:8080
npm run dev

# Run 30 unit tests (routing helpers, SSE parser, trip legs, schedule logic)
npm test

# Type-check & build production bundle
npm run lint
npm run build
```
