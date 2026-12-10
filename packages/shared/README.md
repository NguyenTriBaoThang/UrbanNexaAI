# `@urbannexa/shared-contracts`

Framework-free TypeScript contract types, pilot constants, and design token references shared across `apps/web`, `apps/portal`, and `docs-site`.

> **Docker Isolation Note:** `apps/web/Dockerfile` and `apps/portal/Dockerfile` build within their own directory contexts (`COPY package*.json ./`). To preserve standalone Docker builds, apps consume these contracts via TypeScript sync/path mapping (`M0-24`) rather than cross-directory `npm` workspace symlinks.
