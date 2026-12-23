FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --no-audit --no-fund
RUN node -e 'const { execFileSync } = require("node:child_process"); const arch = process.arch === "arm64" ? "arm64" : "x64"; const r = require("./node_modules/rollup/package.json").version; const e = require("./node_modules/esbuild/package.json").version; execFileSync("npm", ["install", "--no-save", "--no-audit", "--no-fund", `@rollup/rollup-linux-${arch}-musl@${r}`, `@esbuild/linux-${arch}@${e}`], { stdio: "inherit" })'
COPY --from=urban_shared / /packages/shared/src/
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
