# UrbanNexaAI Technical Documentation

This independent React and Vite application explains the GeoAI travel platform. It runs without a database, backend, API credentials or login. Use **VI** or **EN** in the header to switch the navigation, chapters, examples, graph, route viewer and API reference. The site opens in Vietnamese by default and remembers your choice in `atlas.lang` when local storage is available. Search accepts Vietnamese with or without diacritics. Code identifiers, captured screenshots and the original architecture image retain their source text.

## Run locally

From the repository root, use the Node version in [`.nvmrc`](../.nvmrc) and a recent npm.

```sh
cd docs-site
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

| Local view | How to use it |
| --- | --- |
| [Documentation home](http://127.0.0.1:5173/) | Drag the city, play the saved route or open a chapter. Use Ctrl/Cmd + K for accent-insensitive search. |
| [GeoAI guide](http://127.0.0.1:5173/#/guide) | Compare three illustrative plans for a group of two. Change the group budget and the exhibition requirement. The original report follows the guide. |
| [Knowledge graph](http://127.0.0.1:5173/#/graph?node=planner) | Choose a service from the list or select a node. Inspect adjacent links, follow a code reference or open the original diagram. |
| [3D route simulation](http://127.0.0.1:5173/#/digital-twin) | Switch travel modes, scrub the route, change speed, rotate the scene or isolate a landmark. Use Escape to exit full screen. |
| [API reference](http://127.0.0.1:5173/#/api) | Filter by method, path or group. Expand a row for parameters, response codes and available examples. |
| [Project overview](http://127.0.0.1:5173/#/overview) | The previous introduction, historical snapshot, capability list and setup instructions. |

The routes use hashes and a relative Vite base for hosting under a project directory. [The Pages workflow](../.github/workflows/deploy-pages.yml) builds this directory on matching branch changes or manual dispatch. Running the development server or preview does not publish files.

## Check a change

```sh
# From docs-site on Node 22.6+ with TypeScript stripping
node --experimental-strip-types --test scripts/atlas.test.mjs
npm run build
npm run preview -- --host 127.0.0.1
```

The tests check graph references, the route geometry and estimates against the source fixtures, mesh indices, the report example, bilingual navigation data, English section summaries and Vietnamese OpenAPI coverage. Run `python -m pytest tests/test_api_contract.py -q` from the configured API environment in `apps/api` after updating the OpenAPI snapshot.

Verify both themes, both languages, keyboard navigation, narrow layouts and reduced motion. With WebGL2 disabled, check the SVG graph, the node selector, both routes and playback. The 3D code loads separately. The force graph and Three.js bundles exceed the 300 kB Vite warning threshold. The home page does not load the force graph.

## Content and provenance

- [Report text](src/atlas/report.json) preserves sections 2.2 through 2.6 of the supplied Vietnamese project report. In English mode, [translated headings and section summaries](src/atlas/report.en.json) accompany the Vietnamese original, which can be expanded inline. The worked example in section 2.2.7 describes hypothetical schedules and prices. The guide distinguishes the source proposal from [the exported pilot inventory](../data/portable/city-inventory.json). The simulator and guide make no booking or pricing calls.
- [System relationships](src/atlas/relations.ts) are an editorial map of responsibilities, with one repository reference per node. These relationships do not measure runtime calls. The supplied [GitDiagram](https://gitdiagram.com/nguyentribaothang/urbannexaai) PNG is stored in [public/img](public/img/architecture-reference.png) with its original credit.
- [OpenAPI](../docs/openapi.json) is reduced to operations, parameter names, body types and response signatures by [the Vite build](scripts/operations.ts). [Curated examples](src/data/api.ts) are matched by method and path. Authorization is enforced by [the API](../apps/api/app/api/router.py). The documentation sends no API requests. Restart Vite after changing the source snapshot.
- The home illustration draws the [saved Goong Directions motorbike route](../docs/baselines/artifacts/m2-01-hcmc.geojson) over five project landmarks and procedurally generated blocks. There is no street basemap or tile request. The traveler app uses Goong Maps. The [walking route](../docs/baselines/artifacts/m2-04-walking.geojson) is specific to the route comparison page and comes from Valhalla with © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. The attribution appears when that route is displayed. The player uses recorded estimates and simulates motion at constant speed.
- The five meshes are simplified derivatives of the [project GLBs](../apps/web/public/models_3d) for Bitexco, Bến Thành Market, Independence Palace, Notre-Dame Cathedral and the Opera House. See [NOTICE](../NOTICE) for third-party terms. To regenerate the compact assets, fetch the original Git LFS files and run `python scripts/atlas.py` from this folder in an isolated Python environment with NumPy and Shapely. A normal Vite build uses the precomputed assets.
- The interface and graph use [Be Vietnam Pro](public/fonts/be-vietnam-pro-LICENSE.txt) bundled through `@fontsource/be-vietnam-pro`. The wordmark uses [Manrope](public/fonts/manrope-LICENSE.txt). Both are served locally under the SIL Open Font License. [Three.js](https://github.com/mrdoob/three.js) and [3d-force-graph](https://github.com/vasturiano/3d-force-graph) render the interactive scenes. The [Capsule Hotel](https://motionsites.ai/design/capsule-hotel) and [Axon](https://motionsites.ai/design/axon) references informed the cutaway city composition and the use of contrast, scale and negative space. No reference template assets are embedded.
- Earlier demos, WebP screenshots and machine-learning caveats remain available. See [the ML guide](../docs/ml-training-and-data.md) for model limits. Historical test results and roadmap milestones describe their source snapshots.
