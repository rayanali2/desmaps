// Drawing cost and calculator limits. Signed-out headless browser, nothing saved online.
// node experiments/scale/bench_render.mjs TILE.json limits|draw|cull|labels|bulk [screenshot dir]
import { readFileSync, writeFileSync, existsSync } from 'node:fs'
import { openCalculator } from '../../demo/browser.mjs'
const [, , tile, suite, shots] = process.argv
const out = new URL('./results/render-benchmark.json', import.meta.url)
const saved = existsSync(out) ? JSON.parse(readFileSync(out)) : {}
const num = (v) => (+v.toFixed(1)).toString()
const list = (v) => '[' + v.join(',') + ']'
const chunks = (v, n) => Array.from({ length: Math.ceil(v.length / n) }, (_, i) => v.slice(i * n, i * n + n))
const lines = JSON.parse(readFileSync(tile)).edges.filter((e) => e.id % 2).map((e) => e.geometry)
const { page, browser } = await openCalculator()
const rows = []

async function load(expressions, ticker) {
  return page.evaluate(async ([expressions, ticker]) => {
    const s = Calc.getState()
    s.graph = { viewport: { xmin: -750, xmax: 750, ymin: -470, ymax: 470 }, showGrid: false, showXAxis: false, showYAxis: false }
    s.expressions = { list: expressions.map((e, i) => ({ type: 'expression', id: 'e' + i, color: '#446079', ...e })), ...(ticker ? { ticker } : {}) }
    const t = performance.now()
    Calc.setState(s, { allowUndo: false })
    const last = 'e' + (expressions.length - 1)
    while (!Calc.expressionAnalysis[last] && performance.now() - t < 25000) await new Promise((r) => setTimeout(r, 5))
    return { load_ms: Math.round(performance.now() - t), errors: Object.values(Calc.expressionAnalysis).filter((e) => e.isError).map((e) => e.errorMessage).slice(0, 2), heap_mb: Math.round(performance.memory.usedJSHeapSize / 1e6) }
  }, [expressions, ticker])
}
// The ticker moves the map each tick, so elapsed / ticks is the cost of evaluating and redrawing one pan step.
// The calculator ignores a loaded ticker until someone runs an action, so click one first.
async function pan(ms = 3000) {
  await page.getByLabel('Run Action', { exact: true }).first().click()
  return page.evaluate(async (ms) => {
    const read = () => Calc.expressionAnalysis.e0?.evaluation?.value
    await new Promise((r) => setTimeout(r, 700))
    const k = read(), t = performance.now()
    let gap = 0, before = t
    while (performance.now() - t < ms) { await new Promise(requestAnimationFrame); const now = performance.now(); gap = Math.max(gap, now - before); before = now }
    const steps = read() - k
    return { steps, ms_per_pan_step: steps ? +((performance.now() - t) / steps).toFixed(1) : null, longest_frame_ms: Math.round(gap) }
  }, ms)
}
const base = [{ latex: 'k=0' }, { latex: 'z=1' }, { latex: 'c=20\\sin(k/10)' }, { latex: 'k\\to k+1' }]
const ticker = { handlerLatex: 'k\\to k+1', minStepLatex: '0', playing: true }

function segments(count) {
  const s = lines.flatMap((l) => l.slice(1).map((b, i) => [...l[i], ...b])).slice(0, count)
  return [s.length, chunks(s, 10000).flatMap((c, i) => [
    ...['X_{a', 'Y_{a', 'X_{b', 'Y_{b'].map((n, j) => ({ latex: `${n}${i}}=` + list(c.map((v) => num(v[j]))) })),
    { latex: `(z(X_{a${i}}-c),zY_{a${i}})(1-t)+(z(X_{b${i}}-c),zY_{b${i}})t`, parametricDomain: { min: '0', max: '1' }, lineWidth: '1.5' }])]
}
function polylines(count, extra = '') {
  // One connected point list. An out-of-range point is undefined and breaks the stroke.
  const s = []
  let n = 0
  for (const l of lines) { if (n >= count) break; n += l.length - 1; s.push(...l, [1e7, 0]) }
  return [n, chunks(s, 9990).flatMap((c, i) => [
    { latex: `X_{${i}}=` + list(c.map((v) => num(v[0]))) }, { latex: `Y_{${i}}=` + list(c.map((v) => num(v[1]))) },
    { latex: `(z(X_{${i}}-c)\\left\\{X_{${i}}<10^{6}\\right\\},zY_{${i}})${extra.replaceAll('#', i)}`, lines: true, points: false, lineWidth: '1.5' }])]
}
try {
  if (suite === 'limits') {
    const value = async (latex) => { const r = await load([{ latex }]); return { latex: latex.slice(0, 60), ...r } }
    rows.push(await value('L=' + list(Array(10000).fill(1))), await value('L=' + list(Array(10001).fill(1))),
      await value('L=[1...10000]'), await value('L=[1...10001]'), await value('L=[i+j\\operatorname{for}i=[1...101],j=[1...100]]'),
      await value('L=\\operatorname{join}([1...10000],[1])'))
    await page.evaluate(() => { const s = Calc.getState(); s.expressions.list = [{ type: 'text', id: 'n', text: 'Next tile https://www.desmos.com/calculator/4jzkzljn1f and https://www.openstreetmap.org/copyright' }]; Calc.setState(s) })
    await page.waitForTimeout(500)
    rows.push({ note_links: await page.evaluate(() => [...document.querySelectorAll('.dcg-expressionlist a, .dcg-expressionitem a')].map((a) => a.href + ' ' + a.target)) })
  }
  if (suite === 'draw') for (const [kind, make, counts] of [['parametric segments, shipped style', segments, [1000, 4000, 10000]], ['connected point list', polylines, [1000, 4000, 10000, 20000]]]) for (const n of counts) {
    const [count, e] = make(n)
    const r = await load([...base, ...e], ticker)
    rows.push({ kind, segments: count, ...r, ...(await pan()) })
    if (shots) await page.screenshot({ path: `${shots}/${kind.split(' ')[0]}-${n}.png` })
  }
  if (suite === 'cull') for (const zoom of [1, 4]) for (const on of [false, true]) {
    const [count, e] = polylines(20000, on ? '[\\left|z(X_{#}-c)\\right|<800][1...9990]' : '')
    base[1].latex = 'z=' + zoom
    rows.push({ kind: on ? 'point list cut to the window first' : 'point list, no cut', zoom, segments: count, ...(await load([...base, ...e], ticker)), ...(await pan()) })
  }
  // A list label can only print numbers, so every place name is its own expression.
  if (suite === 'labels') for (const n of [50, 200, 800]) {
    const e = Array.from({ length: n }, (_, i) => ({ latex: `(${num(-700 + (i * 137) % 1400)}-c,${num(-440 + (i * 71) % 880)})`, hidden: true, showLabel: true, label: 'Place ' + i, labelSize: '0.9' }))
    rows.push({ kind: 'text labels', labels: n, ...(await load([...base, ...e], ticker)), ...(await pan()) })
  }
  if (suite === 'bulk') for (const lists of [20, 100, 300]) {
    const e = Array.from({ length: lists }, (_, i) => ({ latex: `A_{${i}}=` + list(Array.from({ length: 10000 }, (_, j) => (j * 7919 + i * 104729) % 100000)) }))
    e.push({ latex: 'R=' + e.length })
    rows.push({ kind: 'data only', numbers: lists * 10000, state_mb: +(JSON.stringify(e).length / 1e6).toFixed(1), ...(await load(e)) })
  }
} finally {
  for (const r of rows) console.log(JSON.stringify(r))
  saved[suite] = { measured: new Date().toISOString(), browser: browser.version(), rows }
  writeFileSync(out, JSON.stringify(saved, null, 1) + '\n')
  await browser.close()
}
