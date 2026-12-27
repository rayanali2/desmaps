import { openCalculator, clickMath } from '../demo/browser.mjs'
import { writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'
const { page, browser } = await openCalculator()
try {
  const expressions = [
    'a=1',
    'b=2',
    'L=[1,3,5]',
    'L\\to L+1',
    'a\\to b,b\\to a',
    'c=L[1]',
    'H=L[[3,1]]',
    'M=[i^2\\operatorname{for}i=[1...3]]',
    'd=\\min(L)',
    'S=\\operatorname{sort}(L,-L)',
    '(0,0)',
    'p=0',
    'A=\\left\\{p<3:p\\to p+1\\right\\}',
  ]
  const initial = await page.evaluate((expressions) => {
    const state = Calc.getState()
    state.expressions.list = expressions.map((latex, i) => ({
      type: 'expression',
      id: 'p' + i,
      latex,
      ...(i === 10
        ? { clickableInfo: { enabled: true, latex: 'p\\to 1', description: 'Set p' } }
        : {}),
    }))
    state.expressions.ticker = { handlerLatex: 'A', minStepLatex: '40', playing: false }
    Calc.setState(state)
    return Calc.getState()
  }, expressions)
  writeFileSync('docs/probe-state.json', JSON.stringify(initial, null, 2))
  await page.evaluate((state) => Calc.setState(state), initial)
  await page.waitForTimeout(500)

  const observe = () =>
    page.evaluate(() =>
      Object.entries(Calc.expressionAnalysis)
        .map(([id, e]) => {
          if (e.isError) throw new Error(id + ' ' + e.errorMessage)
          return [id, e.evaluation?.value]
        })
        .reduce((acc, [id, v]) => ({ ...acc, [id]: v }), {}),
    )
  const first = await observe()
  assert.deepEqual(first.p6, [5, 1])
  assert.deepEqual(first.p7, [1, 4, 9])
  assert.deepEqual(first.p9, [5, 3, 1])
  assert.equal(first.p5, 1)
  assert.equal(first.p8, 1)
  for (const i of [0, 1]) await page.getByLabel('Run Action', { exact: true }).nth(i).click()
  await clickMath(page, 0, 0)
  await page.waitForFunction(() => Calc.expressionAnalysis.p11?.evaluation?.value === 1)
  const after = await observe()
  assert.deepEqual(after.p2, [2, 4, 6])
  assert.deepEqual([after.p0, after.p1], [2, 1])
  await page.evaluate(() => {
    const s = Calc.getState()
    s.expressions.ticker.playing = true
    Calc.setState(s)
  })
  await page.waitForFunction(() => Calc.expressionAnalysis.p11?.evaluation?.value === 3)
  await page.waitForTimeout(300)
  const end = await observe()
  assert.equal(end.p11, 3)
  const log = { timestamp: new Date().toISOString(), browser: browser.version(), first, after, end }
  writeFileSync('docs/probe-results.json', JSON.stringify(log, null, 2))
  console.log('Native round-trip, lists, simultaneous actions, clickable point, ticker PASS', log)
} finally {
  await browser.close()
}
