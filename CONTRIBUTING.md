# Contributing to UrbanNexaAI

Thank you for contributing to **UrbanNexaAI**! Please follow the rules below to keep all module tracks (`M0`–`M5`) synchronized.

1. **Setup & Environment:** Follow [docs/SETUP.md](./docs/SETUP.md) for clean installation (`Git LFS`, `.env`, RS256 keys, `alembic upgrade head`).
2. **Branching & Merge Order:** Follow [BRANCHING.md](./BRANCHING.md). Never push directly to `main`. Work on `foundation/m0`, `feature/m1`–`feature/m5`, `fix/*`, or `docs/*`.
3. **Commit Format:** Follow Conventional Commits enforced by [commitlint.config.js](./commitlint.config.js) (e.g., `feat(planner): add leg timing`, `docs(m0): update runbook`, keeping the subject lowercase).
4. **Pull Requests:** Use [.github/PULL_REQUEST_TEMPLATE.md](./.github/PULL_REQUEST_TEMPLATE.md), link your Task ID (`M0-XX`–`M5-XX`), attach verification output, and tag relevant [.github/CODEOWNERS](./.github/CODEOWNERS).
5. **Contracts & ADRs:** Breaking changes to shared schemas (`docs/DATA_DICTIONARY.md`), APIs (`docs/API_CONTRACT.md`), or UI store require an ADR in [docs/adr/](./docs/adr/README.md).
6. **Security & Secrets:** Never commit `.env`, SQLite files, or private keys (`python scripts/secret_scan.py` must pass). See [SECURITY.md](./SECURITY.md).
