// Times routing-only states on the public calculator in a signed-out headless browser. Saves nothing online.
// node experiments/scale/bench_route.mjs STATE_DIR [file regex]
import { readFileSync, writeFileSync, existsSync } from 'node:fs'
import { openCalculator, install } from '../../demo/browser.mjs'
const dir = process.argv[2]
const only = process.argv[3] ?? ''
const out = new URL('./results/route-benchmark.json', import.meta.url)
const saved = existsSync(out) ? JSON.parse(readFileSync(out)) : { runs: [] }
for (const item of JSON.parse(readFileSync(dir + '/index.json')).filter((v) => new RegExp(only).test(v.file))) {
  const { page, browser } = await openCalculator()
  const row = { ...item }
  try {
    const state = JSON.parse(readFileSync(dir + '/' + item.file))
    const t0 = Date.now()
    await install(page, state)
    await page.waitForFunction(() => Calc.expressionAnalysis.p?.evaluation?.value === 0, null, { timeout: 25000 })
    row.load_ms = Date.now() - t0
    row.errors = await page.evaluate(() =>
      Object.entries(Calc.expressionAnalysis).filter(([, e]) => e.isError).map(([id, e]) => id + ': ' + e.errorMessage).slice(0, 4))
    if (!row.errors.length) {
      const button = page.getByLabel('Run Action', { exact: true }).first()
      await button.waitFor({ timeout: 5000 })
      // The page times itself from the real click on the native Run action.
      await page.evaluate(() => addEventListener('pointerdown', () => { window.t0 = performance.now() }, { capture: true, once: true }))
      await button.click()
      Object.assign(row, await page.evaluate(async (limit) => {
        const read = (id) => Calc.expressionAnalysis[id]?.evaluation?.value
        const spent = () => performance.now() - window.t0
        while (spent() < limit && !(read('p') >= 3) && !(spent() > 4000 && !read('k'))) await new Promise((r) => setTimeout(r, 10))
        const D = read('D')
        return { run_ms: Math.round(spent()), phase: read('p'), ticks: read('k'), native_m: D?.[read('g') - 1],
          route: read('Q'), heap_mb: Math.round(performance.memory.usedJSHeapSize / 1e6) }
      }, 20000))
      row.ms_per_tick = +(row.run_ms / row.ticks).toFixed(1)
      row.finished = row.phase === 3
      row.matches_oracle = row.finished && Math.abs(row.native_m - row.oracle_m) < 1e-6 * Math.max(1, row.oracle_m)
      row.route_hops = row.route?.filter((v) => v > 0).length - (row.kernel === 'frontier' ? 1 : 0)
      delete row.route
    }
  } catch (e) {
    row.failure = String(e).slice(0, 200)
    row.errors = await page.evaluate(() => Object.entries(Calc.expressionAnalysis).filter(([, e]) => e.isError).map(([id, e]) => id + ': ' + e.errorMessage).slice(0, 4)).catch(() => [])
  } finally {
    row.browser = browser.version()
    await browser.close()
  }
  console.log(JSON.stringify(row))
  saved.runs = saved.runs.filter((v) => v.file !== row.file).concat(row)
  writeFileSync(out, JSON.stringify({ measured: new Date().toISOString(), ...saved }, null, 1) + '\n')
}
