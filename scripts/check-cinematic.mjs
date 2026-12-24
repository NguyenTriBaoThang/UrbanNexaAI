// Local visual regression check. See VISUAL_QA_REPORT.md for dependencies.
import { createRequire } from 'node:module'
import { mkdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import assert from 'node:assert/strict'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright-core')
const base = new URL(process.env.WEB_URL || 'http://127.0.0.1:8080/')
assert(['localhost', '127.0.0.1'].includes(base.hostname), 'Use a local preview')
const output = process.env.QA_OUT || 'visual-results'
const results = []
await mkdir(output, { recursive: true })
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || 'chrome', headless: true,
  args: ['--enable-unsafe-swiftshader'],
})

try {
  for (const [width, height] of [[360,800], [390,844], [768,1024], [1024,768], [1440,900], [1920,1080]]) {
    for (const theme of ['light', 'dark']) {
      const reduced = theme === 'dark'
      const lang = reduced ? 'en' : 'vi'
      const ctx = await browser.newContext({ viewport: { width, height }, locale: lang, deviceScaleFactor: 1,
        serviceWorkers: 'block', reducedMotion: reduced ? 'reduce' : 'no-preference' })
      try {
        await ctx.addInitScript(({ theme, lang }) => {
          if (window.top !== window.self) return
          localStorage.setItem('urbannexa_theme', theme)
          localStorage.setItem('locale', lang)
          const sample = window.visualSample = { lcp: 0, cls: 0, maxInteraction: 0 }
          for (const type of ['largest-contentful-paint', 'layout-shift', 'event']) {
            if (!PerformanceObserver.supportedEntryTypes.includes(type)) continue
            new PerformanceObserver(entries => {
              for (const e of entries.getEntries()) {
                if (type === 'largest-contentful-paint') sample.lcp = Math.round(e.startTime)
                if (type === 'layout-shift' && !e.hadRecentInput) sample.cls += e.value
                if (type === 'event' && e.interactionId) sample.maxInteraction = Math.max(sample.maxInteraction, e.duration)
              }
            }).observe({ type, buffered: true, durationThreshold: 16 })
          }
        }, { theme, lang })
        const page = await ctx.newPage()
        let errors = 0
        page.on('pageerror', () => { errors += 1 })
        await page.goto(base.href, { waitUntil: 'domcontentloaded' })
        await page.locator('.hero .composer textarea').waitFor()
        await page.evaluate(async () => {
          await document.fonts.ready
          const poster = new Image()
          poster.src = document.querySelector('.hero .film').poster
          await poster.decode()
        })
        await page.waitForTimeout(1500)
        const initial = await page.evaluate(() => ({
          title: document.querySelector('h1').textContent,
          width: document.documentElement.scrollWidth,
          theme: document.documentElement.dataset.theme,
          modelRequests: performance.getEntriesByType('resource').filter(e => /[.]glb($|[?])/.test(e.name)).length,
          bytes: performance.getEntriesByType('resource').reduce((n, r) => n + r.transferSize, 0),
        }))
        assert.equal(initial.title, lang === 'vi' ? 'Sài Gòn' : 'Saigon')
        assert.equal(initial.theme, theme)
        assert.equal(initial.modelRequests, 0)
        assert(initial.width <= width, 'Horizontal overflow')
        await page.screenshot({ path: join(output, width + '-' + theme + '.jpg'), quality: 87 })
        const film = page.locator('.hero .film')
        const paused = () => film.evaluate(video => video.paused)
        assert.equal(await paused(), reduced, 'Film must run only when motion is welcome')
        if (!reduced) {
          await page.getByRole('button', { name: 'Dừng phim nền' }).click()
          assert.equal(await paused(), true)
        }
        await page.locator('.home-hours').scrollIntoViewIfNeeded()
        await page.waitForTimeout(400)
        await page.locator('.hero .composer textarea').fill('Sài Gòn 2 ngày')
        await page.waitForTimeout(220)
        const sample = await page.evaluate(() => window.visualSample)
        if (width === 390 || width === 1440) {
          await page.locator('.hero .composer button[type="submit"]').click()
          await page.waitForURL(url => url.pathname === '/chat' && url.searchParams.get('prompt') === 'Sài Gòn 2 ngày')
        }
        const row = { width, height, theme, lang, reduced, errors, ...initial, ...sample }
        results.push(row)
        console.log(JSON.stringify(row))
        assert.equal(errors, 0)
      } finally {
        await ctx.close()
      }
    }
  }
} finally {
  await browser.close()
  await writeFile(join(output, 'measurements.json'), JSON.stringify(results, null, 2))
}
