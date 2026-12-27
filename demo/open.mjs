// Loader only. An isolated, unsigned browser receives the entire graph once.
import { readFileSync } from 'node:fs'
import { openCalculator, install } from './browser.mjs'

const name = process.argv.slice(2).find((v) => !v.startsWith('--')) ?? 'graph-state'
if (!['graph-state', 'fixture', 'directed', 'isolated'].includes(name)) {
  throw new Error('Choose graph-state, fixture, directed or isolated.')
}
const state = JSON.parse(readFileSync(new URL('../dist/' + name + '.json', import.meta.url)))
const check = process.argv.includes('--check')
const { page, browser } = await openCalculator(check)
try {
  await install(page, state)
  await page.waitForFunction(() => Calc.expressionAnalysis.p?.evaluation?.value === 0)
  const errors = await page.evaluate(() =>
    Object.entries(Calc.expressionAnalysis)
      .filter(([, e]) => e.isError)
      .map(([id, e]) => [id, e.errorMessage]),
  )
  if (errors.length) throw new Error(JSON.stringify(errors))
  console.log('DesMaps loaded. Click Run on the graph. Close the test window to quit.')
  if (!check && !process.argv.includes('--check-ui')) await page.waitForEvent('close', { timeout: 0 })
} finally {
  await browser.close()
}
