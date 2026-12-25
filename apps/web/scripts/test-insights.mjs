import ts from 'typescript'
import assert from 'node:assert/strict'
import { mkdtemp, readFile, writeFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

// Node 20 does not strip TypeScript. Compile the pure helper into a disposable directory, with the label JSON inlined.
const dir = await mkdtemp(join(tmpdir(), 'local-explorer-insight-tests-'))
try {
  const data = await readFile(new URL('../../../packages/shared/src/insight-labels.json', import.meta.url), 'utf8')
  const source = await readFile(new URL('../src/insightLabels.ts', import.meta.url), 'utf8')
  const output = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } }).outputText
    .replace(/import (\w+) from ['"][^'"]+insight-labels\.json['"];?/, (_, name) => `const ${name} = ${data};`)
  await writeFile(join(dir, 'insightLabels.mjs'), output)
  const { filterGroups, labelName, matchesLabels } = await import(pathToFileURL(join(dir, 'insightLabels.mjs')))

  const insight = (...codes) => ({ labels: Object.fromEntries(codes.map((code) => [code, 'ke'])) })
  const a = insight('ai:cap_doi', 'gu:ca_phe')
  const b = insight('ai:ban_be', 'gu:ca_phe')
  const c = insight('ai:cap_doi')
  const match = (selected) => [a, b, c].map((item) => matchesLabels(item, selected))

  assert.deepEqual(match(['ai:cap_doi', 'ai:ban_be']), [true, true, true], 'or within a group')
  assert.deepEqual(match(['ai:cap_doi', 'ai:ban_be', 'gu:ca_phe']), [true, true, false], 'and across groups')
  assert.equal(matchesLabels({ labels: { 'ai:cap_doi': 'suy' } }, ['ai:cap_doi']), false, 'inferred never matches')
  assert.equal(matchesLabels(null, ['ai:cap_doi']), false, 'no insight')
  assert.equal(matchesLabels(undefined, []), true, 'nothing selected')

  for (const group of JSON.parse(data).groups) {
    for (const label of group.labels) {
      assert.ok(label.vi && label.en, `${group.id}:${label.id} has both names`)
      assert.equal(labelName(`${group.id}:${label.id}`, 'vi'), label.vi)
      assert.equal(labelName(`${group.id}:${label.id}`, 'en'), label.en)
    }
  }
  assert.deepEqual(filterGroups.map((group) => group.id), ['ai', 'gu', 'la'])
  assert.ok(filterGroups.every((group) => group.vi && group.en && group.labels.every((label) => label.id.startsWith(`${group.id}:`))))
  console.log('insight labels: ok')
} finally { await rm(dir, { recursive: true, force: true }) }
