import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { test } from 'node:test'

const repoRoot = resolve(import.meta.dirname, '../../..')
const webRoot = resolve(repoRoot, 'apps/web')
const portalRoot = resolve(repoRoot, 'apps/portal')

await test('Brand assets (logo & banner) exist in both web and portal public folders', () => {
  for (const rel of ['logo.png', 'logo-icon.png', 'banner.jpg', 'favicon.ico']) {
    assert.ok(existsSync(resolve(webRoot, 'public', rel)), `Missing apps/web/public/${rel}`)
  }
  for (const rel of ['logo-mark.png', 'logo-full.png', 'banner.jpg', 'favicon.ico']) {
    assert.ok(existsSync(resolve(portalRoot, 'public', rel)), `Missing apps/portal/public/${rel}`)
  }
})

await test('Both apps expose Button/Modal/Card/MapShell and new UrbanNexaAI branding', () => {
  const webUi = readFileSync(resolve(webRoot, 'src/components/common/UIKit.tsx'), 'utf8')
  const webMapShell = readFileSync(resolve(webRoot, 'src/components/map/MapShell.tsx'), 'utf8')
  assert.match(webUi, /export function Button/)
  assert.match(webUi, /export function Card/)
  assert.match(webUi, /export function Modal/)
  assert.match(webMapShell, /export function MapShell/)

  const portalUi = readFileSync(resolve(portalRoot, 'src/components/ui.tsx'), 'utf8')
  assert.match(portalUi, /export function Button/)
  assert.match(portalUi, /export function Card/)
  assert.match(portalUi, /export function Modal/)
  assert.match(portalUi, /export function MapShell/)

  const webHome = readFileSync(resolve(webRoot, 'src/pages/HomePage.tsx'), 'utf8')
  const frames = [...webHome.matchAll(/photo: '([^']+)'/g)].map(match => match[1])
  assert.ok(frames.length >= 10)
  for (const file of [...frames.map(frame => frame + '.webp'), 'hoang-hon.mp4', 'hoang-hon.webp', 'ngay-dem.mp4', 'ngay-dem.webp']) {
    assert.ok(existsSync(resolve(webRoot, 'public/cinema', file)), `Missing apps/web/public/cinema/${file}`)
  }
  assert.match(webHome, /<Composer/)
  const composer = readFileSync(resolve(webRoot, 'src/components/agent/Composer.tsx'), 'utf8')
  assert.match(composer, /<form[^>]*onSubmit=\{send\}/)
  assert.match(composer, /name="prompt"/)
  assert.match(webHome, /\/chat\?mode=workspace/)

  const portalHome = readFileSync(resolve(portalRoot, 'src/pages/HomePage.tsx'), 'utf8')
  assert.match(portalHome, /className="gate-top"/)
  assert.ok(existsSync(resolve(portalRoot, 'public/images/river.webp')))
})

await test('Legacy routes preserved alongside M1-M5 placeholder screens in both apps', () => {
  const webRouter = readFileSync(resolve(webRoot, 'src/router.tsx'), 'utf8')
  for (const route of ['/explore', '/chat', '/planner', '/map-3d', '/places', '/modules', '/m1-m5']) {
    assert.ok(webRouter.includes(`path: '${route}'`), `Missing web route ${route}`)
  }

  const portalApp = readFileSync(resolve(portalRoot, 'src/App.tsx'), 'utf8')
  for (const route of ['"/partner"', '"/operator"', '"/admin"', '"module-hub"']) {
    assert.ok(portalApp.includes(route), `Missing portal route ${route}`)
  }
})

await test('CSS tokens align with DESIGN_TOKENS.json and docs/design-tokens.json', () => {
  const source = readFileSync(resolve(repoRoot, 'DESIGN_TOKENS.json'), 'utf8')
  assert.equal(readFileSync(resolve(repoRoot, 'docs/design-tokens.json'), 'utf8'), source, 'Copy DESIGN_TOKENS.json over docs/design-tokens.json')
  const tokens = JSON.parse(source)
  const css = readFileSync(resolve(repoRoot, 'packages/shared/src/design.css'), 'utf8')
  for (const theme of ['light', 'dark']) {
    for (const [name, value] of Object.entries(tokens[theme])) assert.ok(css.includes(`--nx-${name}: ${value};`), `${theme} ${name}`)
  }
  for (const name of ['plate', 'mark', 'night', 'control', 'radius']) assert.ok(css.includes(`--nx-${name}: ${tokens.shared[name]};`), name)
  for (const [hue, value] of Object.entries(tokens.hues)) assert.ok(css.includes(`[data-hue="${hue}"]`) && css.includes(value.plate), `hue ${hue}`)
})
