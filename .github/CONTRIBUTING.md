# Contributing Guidelines

Thank you for contributing to **UrbanNexaAI**!

## Contribution Process
1. **Sync from `main`** (or `foundation/m0` during M0). Never push directly to `main`.
2. Create a branch following [BRANCHING.md](../BRANCHING.md):
   - Foundation work: `foundation/m0`
   - Module tracks (opened after `foundation-ready`): `feature/m1-*` .. `feature/m5-*`
   - Bug fixes / docs: `fix/<task-or-slug>`, `docs/<task-or-slug>`
3. Use **Conventional Commits** (`commitlint.config.js`):
   - `feat(planner): ...`
   - `fix(api): ...`
   - `docs(m0): ...`
4. Verify locally before opening a Pull Request:
   - Backend: `cd apps/api && ruff check app/ tests/ --select E9,F63,F7,F82` and `APP_ENV=test pytest -p no:cacheprovider -q`
   - Web: `cd apps/web && npm run lint && npm run test && npm run build`
   - Portal: `cd apps/portal && npm run lint && npm run build`
   - Docs: `cd docs-site && npm run build`
5. Open a **Pull Request** using `.github/PULL_REQUEST_TEMPLATE.md`, link the task ID (`M0-XX`..`M5-XX`), attach test evidence, and request review from the relevant `CODEOWNERS`.
