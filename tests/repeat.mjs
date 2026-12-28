// Optional soak test. Load via the standalone picker and use only visible controls.
import { openCalculator, clickMath } from '../demo/browser.mjs'
import { control } from './controls.mjs'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
const { page, browser } = await openCalculator(!process.argv.includes('--headed'))
const graph = JSON.parse(readFileSync('dist/graph-state.json'))
try {
  console.log("Browser", browser.version())
  const chooser = page.waitForEvent('filechooser')
  await page.evaluate(readFileSync('dist/import.js', 'utf8'))
  await (await chooser).setFiles('dist/graph-state.json')
  const wait = async (phase) =>
    page.waitForFunction((p) => Calc.expressionAnalysis.p?.evaluation?.value === p, phase, {
      timeout: 10000,
    })
  await wait(0)
  await page.waitForTimeout(300)
  for (let i = 0; i < 20; i++) {
    if (i) await clickMath(page, ...control(graph, 'blockBtnlbl0'))
    await wait(0)
    await clickMath(page, ...control(graph, 'goBtnlbl0'))
    await wait(3)
    const d = await page.evaluate(() => Calc.expressionAnalysis.distance.evaluation.value)
    assert.equal(Math.round(d), i % 2 ? 529 : 479)
    console.log(i + 1, d)
  }
  console.log('20 consecutive routes via native map controls passed.')
} finally {
  await browser.close()
}
