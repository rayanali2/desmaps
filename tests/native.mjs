// Tests only. Supply inputs and click native objects. Read results from Desmos.
import { openCalculator, install, clickMath } from '../demo/browser.mjs'
import { control } from './controls.mjs'
import { readFileSync, writeFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { execFileSync } from 'node:child_process'
import assert from 'node:assert/strict'

let { browser, page } = await openCalculator()
const report = {
  timestamp: new Date().toISOString(),
  browser: browser.version(),
  platform: process.platform + ' ' + process.arch,
  viewport: page.viewportSize(),
  states: {},
  checks: [],
  routes: [],
}
let key, graph
page.on('crash', () => console.error('Calculator renderer crashed'))
page.on('pageerror', (error) => console.error('Page error', error.message))
const read = () =>
  page.evaluate(() => {
    const output = { errors: [] }
    for (const [id, e] of Object.entries(Calc.expressionAnalysis)) {
      if (e.isError) output.errors.push([id, e.errorMessage])
      if ('s g b m p k r a distance minutes expanded Q D C H P active u target compare extra o_l o_h'.split(' ').includes(id))
        output[id] = e.evaluation?.value
    }
    return output
  })
const wait = async (values, timeout = 3500) => {
  await page.waitForFunction(
    (values) =>
      Object.entries(values).every(
        ([id, v]) => Calc.expressionAnalysis[id]?.evaluation?.value === v,
      ),
    values,
    { timeout },
  )
}
async function load(name) {
  key = name
  const file = readFileSync('dist/' + (name === 'network' ? 'graph-state' : name) + '.json')
  graph = JSON.parse(file)
  await install(page, graph)
  await wait({ k: 0, p: 0, r: 0 })
  await page.waitForTimeout(240)
  const ids = graph.expressions.list.filter((e) => e.type === 'expression').map((e) => e.id)
  const observed = await page.evaluate(() => Object.keys(Calc.expressionAnalysis))
  assert.deepEqual(
    ids.filter((i) => !observed.includes(i)),
    [],
  )
  assert.deepEqual((await read()).errors, [])
  report.states[name] = {
    sha256: createHash('sha256').update(file).digest('hex'),
    expressions: ids.length,
    errors: [],
  }
  console.log(name, ids.length, 'native expressions accepted')
}
const clicks = {
  go: 'goBtnlbl0',
  reset: 'resetBtnlbl0',
  step: 'stepBtnlbl0',
  dijkstra: 'dijkstraBtnlbl0',
  block: 'blockBtnlbl0',
  swap: 'swap',
  start: 'captions',
  end: 'captiong',
}
async function press(name) {
  await clickMath(page, ...control(graph, clicks[name]))
}
async function pin(id) {
  const coord = await page.evaluate(
    (id) => ['posX', 'posY'].map((key) => Calc.expressionAnalysis[key].evaluation.value[id - 1]),
    id,
  )
  await clickMath(page, ...coord)
}
async function shot(name) {
  await page.mouse.move(14, 55)
  await page.waitForTimeout(180)
  await page.screenshot({ path: 'docs/' + name + '.png' })
}
async function input(values) {
  await page.evaluate(
    (values) =>
      Calc.setExpressions(
        Object.entries(values).map(([id, value]) => ({ id, latex: id + '=' + value })),
      ),
    values,
  )
  await wait(values)
}
async function run(s, g, b = 0, m = 0, options = {}) {
  if (!options.ui) {
    await press('reset')
    await wait({ p: 0, r: 0, k: 0 })
    await input({ s, g, b, m })
  }
  await wait({ s, g, b, m, p: 0, r: 0 })
  const now = performance.now()
  await press('go')
  if (options.progress) {
    await page.waitForFunction(() => Calc.expressionAnalysis.k?.evaluation?.value > 22)
    await shot('search')
  }
  await page.waitForFunction(
    () => {
      const a = Calc.expressionAnalysis
      return a.p?.evaluation?.value >= 3 && a.r?.evaluation?.value === 0
    },
    null,
    { timeout: 12000 },
  )
  const ms = Math.round(performance.now() - now)
  const result = await read()
  const { p, k, expanded, Q, distance, minutes, H, active } = result
  assert.deepEqual(result.errors, [])
  assert.ok([3, 4].includes(p))
  assert.equal(Q.at(-1), 0)
  assert.equal(
    expanded,
    result.C.reduce((sum, x) => sum + x, 0),
  )
  assert.ok(k <= 2 * result.D.length + 5)
  const record = {
    key,
    s,
    g,
    b,
    m,
    phase: p,
    ticks: k,
    expanded,
    ms,
    distance: p === 3 ? distance : null,
    minutes: p === 3 ? minutes : null,
    edges: Q.slice(0, -1),
    highlighted: H.flatMap((v, i) => (v ? [i + 1] : [])),
    segments: active.filter((x) => x === 1).length,
  }
  if (options.shot) await shot(options.shot)
  if (options.terminal) {
    await press('step')
    await page.waitForTimeout(160)
    assert.deepEqual(await read(), result)
    report.checks.push(key + ' terminal Step and ticker no-op, phase ' + p)
  }
  console.log(
    key,
    s,
    '→',
    g,
    'block',
    b,
    m ? 'A*' : 'Dijkstra',
    record.distance,
    'm',
    ms,
    'ms',
    k,
    'ticks',
  )
  report.routes.push(record)
}
try {
  await load('fixture')
  await press('step')
  await wait({ p: 1, k: 0, r: 0 })
  await press('step')
  await wait({ p: 1, k: 1 })
  let snap = await read()
  assert.deepEqual(snap.D, [0, 2, 5, 1e12, 1e12])
  assert.deepEqual(snap.P, [0, 1, 3, 0, 0])
  report.checks.push('first expansion D=' + snap.D + ' P=' + snap.P)
  await press('reset')
  await wait({ p: 0, k: 0 })
  assert.deepEqual((await read()).C, [0, 0, 0, 0, 0])
  await run(1, 5, 0, 0, { ui: true, terminal: true, shot: 'fixture' })
  await press('block')
  await run(1, 5, 5, 0, { ui: true, shot: 'fixture-blocked' })
  await run(3, 3, 0, 0, { terminal: true })
  await run(5, 1, 0, 1)
  await run(1, 5)
  await input({ s: 2 })
  await wait({ p: 0, distance: -1 })
  assert.ok(!(await read()).active.some(Boolean))
  report.checks.push('numeric query change hides previous path and distance')
  // Remove slider bounds for an intentionally malformed query.
  await page.evaluate(() =>
    Calc.setExpression({ id: 's', latex: 's=0', sliderBounds: { min: '', max: '', step: '' } }),
  )
  await wait({ s: 0, p: 5 })
  report.checks.push('invalid start 0 rejected')
  await load('isolated')
  await run(1, 5, 0, 0, { terminal: true, shot: 'unreachable' })
  await run(5, 1, 0, 1)
  await load('directed')
  await run(1, 5)
  await run(1, 5, 2)
  await run(1, 5, 5)
  await run(5, 1)
  await load('network')
  await shot('ready')
  await pin(99)
  await wait({ s: 99, a: 1 })
  await pin(24)
  await wait({ g: 24, a: 0 })
  await press('swap')
  await wait({ s: 24, g: 99 })
  await press('end')
  await wait({ a: 1 })
  await press('start')
  await wait({ a: 0 })
  await press('end')
  await wait({ a: 1 })
  await press('reset')
  await wait({ a: 0 })
  await pin(43)
  await wait({ s: 43, a: 1 })
  await pin(93)
  await wait({ g: 93, a: 0 })
  report.checks.push('clicked MC and DC, swapped, used the Start and End tabs, selected SLC and LIB')
  await press('go')
  await wait({ r: 1, p: 1 })
  await page.waitForFunction(() => Calc.expressionAnalysis.k?.evaluation?.value > 10)
  await press('go')
  await wait({ r: 0, p: 1 })
  const paused = await read()
  await page.waitForTimeout(160)
  assert.equal((await read()).k, paused.k)
  await press('step')
  await wait({ k: paused.k + 1 })
  await press('reset')
  await wait({ p: 0, k: 0 })
  report.checks.push('pause, one manual tick, mid-run reset')
  await run(43, 93, 0, 1, { ui: true, progress: true, shot: 'route', terminal: true })
  await press('block')
  await wait({ b: 51, p: 0, compare: 1 })
  await shot('blocked')
  await run(43, 93, 51, 1, { ui: true, shot: 'detour' })
  assert.equal((await read()).extra, 50)
  await press('block')
  await press('dijkstra')
  await run(43, 93, 0, 0, { ui: true })
  // A trip that never uses path 51. Block must close a path on its own route.
  await press('reset')
  await pin(99)
  await wait({ s: 99, a: 1 })
  await pin(5)
  await wait({ g: 5, a: 0 })
  await press('block')
  await page.waitForTimeout(160)
  assert.equal((await read()).b, 0)
  await run(99, 5, 0, 0, { ui: true })
  const open = await read()
  assert.equal(open.H[open.target - 1], 1)
  assert.equal(open.H[50], 0)
  await clickMath(
    page,
    ...(await page.evaluate(
      (id) => ['midX', 'midY'].map((k) => Calc.expressionAnalysis[k].evaluation.value[id - 1]),
      open.target,
    )),
  )
  await wait({ b: open.target, p: 0, compare: 1 })
  const closed = await read()
  assert.deepEqual(closed.o_h, open.H)
  assert.equal(closed.o_l, open.distance)
  await run(99, 5, open.target, 0, { ui: true })
  assert.ok((await read()).distance >= open.distance)
  await press('swap')
  await wait({ s: 5, g: 99, compare: 0 })
  await press('block')
  await wait({ b: 0 })
  report.checks.push('Block before a route is a no-op, map marker closed path ' + open.target)
  // Bound session history from hundreds of native list updates per route.
  let count = 0
  for (const pair of [
    [43, 93, 39, 1],
    [43, 43, 0, 1],
    [43, 45],
    [93, 43],
    [11, 5],
    [131, 23],
    [24, 42],
    [99, 86],
    [45, 5],
    [5, 94],
    [23, 11],
    [86, 43],
    [42, 99],
    [94, 24],
    [43, 11, 52],
    [45, 43, 15],
    [93, 24],
    [11, 86],
    [24, 5],
    [131, 45],
    [5, 43],
    [99, 11],
    [94, 42],
    [1, 147],
    [72, 114],
    [116, 27],
  ]) {
    if (count++ % 7 === 0) {
      await browser.close()
      ;({ browser, page } = await openCalculator())
      await load('network')
    }
    const [s, g, b = 0, m = report.routes.length % 2] = pair
    await run(s, g, b, m)
  }
  writeFileSync('docs/native-results.json', JSON.stringify(report, null, 2) + '\n')
  execFileSync('python3', ['-m', 'tests.verify_native'], { stdio: 'inherit' })
} catch (e) {
  console.error('FAILED', key, e)
  if (!page.isClosed()) {
    console.error(
      await page.evaluate(() =>
        Object.fromEntries(
          ['s', 'g', 'b', 'm', 'p', 'k', 'r', 'a'].map((id) => [
            id,
            Calc.expressionAnalysis[id]?.evaluation?.value,
          ]),
        ),
      ),
    )
    await shot('failure').catch(() => {})
  }
  throw e
} finally {
  await browser.close()
}
