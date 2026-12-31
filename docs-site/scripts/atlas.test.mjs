import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFileSync, existsSync } from 'node:fs'
import { contentFor } from '../src/data/content.ts'
import { examplesFor } from '../src/data/extra.ts'
import { normalize } from '../src/data/search.ts'
import { edges, nodes, frame } from '../src/atlas/relations.ts'
import { operations } from './operations.ts'

const read = (relative) => readFileSync(new URL('../' + relative, import.meta.url))
const json = (relative) => JSON.parse(read(relative))

test('Each relationship connects tracked components to a source and a chapter', () => {
  const ids = new Set(nodes.map((node) => node.id))
  assert.equal(ids.size, nodes.length)
  const chapters = read('src/data/site.ts').toString()
  for (const node of nodes) {
    assert.ok(existsSync(new URL('../../' + node.src, import.meta.url)), node.src)
    assert.ok(chapters.includes("path: '/" + node.page + "'"), node.page)
    const related = edges.filter((e) => e.from === node.id || e.to === node.id)
    assert.ok(related.length, node.id)
    const bounds = frame(new Set(related.flatMap((e) => [e.from, e.to])))
    assert.ok(bounds.height > 0 && bounds.width > 0)
  }
  for (const edge of edges) {
    assert.ok(ids.has(edge.from) && ids.has(edge.to))
    assert.ok(edge.en && edge.vi)
  }
})

test('Route geometry and estimates match the two fixtures', () => {
  const { motorbike } = json('src/atlas/routes.json')
  const paths = [motorbike, json('src/atlas/walking.json')]
  const fixtures = [
    json('../docs/baselines/artifacts/m2-01-hcmc.geojson'),
    json('../docs/baselines/artifacts/m2-04-walking.geojson').features[0],
  ]
  assert.equal(paths.length, fixtures.length)
  for (const [index, fixture] of fixtures.entries()) {
    const route = paths[index]
    assert.equal(route.meters, fixture.properties.distance_m)
    assert.equal(route.minutes, fixture.properties.duration_min ?? fixture.properties.duration_sec / 60)
    assert.equal(route.points.length, fixture.geometry.coordinates.length)
    for (const [i, [lon, lat]] of fixture.geometry.coordinates.entries()) {
      const [x, y] = route.points[i]
      assert.ok(Math.abs(x - (lon - 106.699) * 109370) <= 0.051)
      assert.ok(Math.abs(y - (10.776 - lat) * 110610) <= 0.051)
    }
  }
})

test('The home scene contains only the Goong fixture, landmarks and decorative blocks', () => {
  const home = json('src/atlas/routes.json')
  const district = json('public/city/district.json')
  assert.deepEqual(Object.keys(home).sort(), ['motorbike', 'sites'])
  assert.deepEqual(Object.keys(district), ['buildings'])
  assert.ok(district.buildings.length > 0)
  assert.equal(json('../docs/baselines/artifacts/m2-01-hcmc.geojson').properties.provider, 'goong_directions_v2')
})

test('Every compact landmark has valid indexed triangles', () => {
  for (const id of ['tower', 'market', 'cathedral', 'palace', 'opera']) {
    const data = read('public/city/' + id + '.bin')
    const count = data.readUInt32LE(0)
    const offset = 4 + 6 * count
    assert.ok(offset < data.length && count < 65536)
    assert.equal((data.length - offset) % 6, 0)
    for (let i = offset; i < data.length; i += 2) assert.ok(data.readUInt16LE(i) < count)
  }
})

test('The report preserves all five chapters and the worked example', () => {
  const report = json('src/atlas/report.json')
  assert.deepEqual(
    report.map((ch) => ch.title.split(' ')[0]),
    ['2.2.', '2.3.', '2.4.', '2.5.', '2.6.'],
  )
  const study = report[0].sections.find((s) => s.title.startsWith('2.2.7.'))
  assert.match(study.body[1], /500\.000/)
  for (const amount of ['350.000', '316.000', '256.000']) {
    assert.ok(study.body.some((sentence) => sentence.includes(amount)))
  }
})

test('Each report chapter has an English title and each numbered section has a summary', () => {
  const report = json('src/atlas/report.json')
  const en = json('src/atlas/report.en.json')
  for (const chapter of report) {
    for (const item of [chapter, ...chapter.sections]) {
      if (!item.title) continue
      const key = item.title.split(' ')[0]
      assert.ok(en[key]?.title.startsWith(key + ' '), key)
      assert.notEqual(en[key].title, item.title)
      if (item !== chapter) assert.ok(en[key].summary?.trim(), key)
    }
  }
})

test('Every documented API operation has a Vietnamese summary', () => {
  const translations = json('src/data/api.vi.json')
  const { paths } = json('../docs/openapi.json')
  for (const methods of Object.values(paths)) {
    for (const [verb, op] of Object.entries(methods)) {
      if (['get', 'post', 'put', 'patch', 'delete'].includes(verb)) {
        assert.ok(translations[op.summary]?.trim(), op.summary)
      }
    }
  }
})

test('The assistant reference describes the actual stream and body', () => {
  const send = operations().find(([verb, path]) => verb === 'POST' && path === '/api/assistant/messages')
  assert.ok(send?.[4].includes('Body · TurnIn'))
  assert.ok(send[4].includes('200 · text/event-stream'))
})

test('Language changes preserve selections and support unaccented Vietnamese searches', () => {
  assert.equal(normalize('ĐỊNH TUYẾN'), 'dinh tuyen')
  const ids = (items) => items.map((item) => item.id)
  assert.deepEqual(ids(contentFor(true).ARCH_NODES), ids(contentFor(false).ARCH_NODES))
  for (const key of ['CHAT_EXAMPLES', 'TWIN_POIS', 'TWIN_EXPERIENCES']) {
    assert.deepEqual(ids(examplesFor(true)[key]), ids(examplesFor(false)[key]))
  }
  examplesFor(true).CHAT_EXAMPLES.forEach((example, i) => {
    const en = examplesFor(false).CHAT_EXAMPLES[i]
    assert.notEqual(example.prompt, en.prompt)
    assert.notEqual(example.reply, en.reply)
  })
})
