// Framing at both supported desktop sizes. Controls must stay on the paper and
// clear of the calculator's own buttons, and text must scale with the sheet.
// Real wheel, pinch and drag input must leave the locked viewport alone.
import { openCalculator, install, clickMath } from '../demo/browser.mjs'
import { control } from './controls.mjs'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const graph = JSON.parse(readFileSync('dist/graph-state.json'))
const fixed = graph.expressions.list
  .filter((e) => e.clickableInfo && /^\\operatorname\{polygon\}/.test(e.latex))
  .map((e) => [
    e.id,
    Array.from(e.latex.matchAll(/\((-?[\d.]+),(-?[\d.]+)\)/g), (m) => [+m[1], +m[2]]),
  ])
const { page, browser } = await openCalculator()
const value = (id, v) =>
  page.waitForFunction(([id, v]) => Calc.expressionAnalysis[id]?.evaluation?.value === v, [id, v])
const press = (id) => clickMath(page, ...control(graph, id))
const bounds = () => page.evaluate(() => ({ ...Calc.graphpaperBounds.mathCoordinates }))
// Aim at blank paper: a drag that starts on a control would test the control instead.
async function gestures() {
  const [x, y] = await page.evaluate(() => {
    const b = Calc.graphpaperBounds.pixelCoordinates
    const rect = Array.from(document.querySelectorAll('canvas'), (c) =>
      c.getBoundingClientRect(),
    ).find((c) => Math.abs(c.width - b.width) < 2)
    return [rect.left + rect.width * 0.5, rect.top + rect.height * 0.5]
  })
  await page.mouse.move(x, y)
  for (const delta of [-240, -240, 240, -240]) await page.mouse.wheel(0, delta)
  await page.keyboard.down('Control')
  await page.mouse.wheel(0, -240)
  await page.keyboard.up('Control')
  await page.waitForTimeout(400)
  await page.mouse.down()
  await page.mouse.move(x + 120, y + 70, { steps: 5 })
  await page.mouse.up()
  await page.waitForTimeout(400)
}
const shot = async (name) => {
  await page.mouse.move(600, 20)
  await page.waitForTimeout(250)
  await page.screenshot({ path: 'docs/' + name + '.png' })
}
try {
  for (const [width, height] of [
    [1500, 940],
    [1280, 800],
  ]) {
    await page.setViewportSize({ width, height })
    await install(page, graph)
    await value('p', 0)
    await page.waitForTimeout(400)
    const seen = await page.evaluate((fixed) => {
      const b = Calc.graphpaperBounds.pixelCoordinates
      const canvas = Array.from(document.querySelectorAll('canvas'), (c) =>
        c.getBoundingClientRect(),
      ).find((c) => Math.abs(c.width - b.width) < 2)
      const settings = document.querySelector('.dcg-action-settings')?.getBoundingClientRect()
      return {
        unit: Calc.expressionAnalysis.unit.evaluation.value,
        expected: Math.min(b.width / 1000, b.height / 860),
        paper: [canvas.left, canvas.top, canvas.right, canvas.bottom],
        settings: settings?.left,
        zoomButtons: document.querySelectorAll('.dcg-action-zoomin').length,
        boxes: fixed.map(([id, points]) => {
          const px = points.map(([x, y]) => Calc.mathToPixels({ x, y }))
          const xs = px.map((p) => p.x + canvas.left - b.left)
          const ys = px.map((p) => p.y + canvas.top - b.top)
          return [id, Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
        }),
      }
    }, fixed)
    assert.ok(Math.abs(seen.unit - seen.expected) < 1e-6)
    assert.ok(seen.settings, 'calculator settings button not found')
    assert.equal(seen.zoomButtons, 0, 'zoom buttons should be hidden while locked')
    const [left, top, right, bottom] = seen.paper
    for (const [id, x0, y0, x1, y1] of seen.boxes) {
      assert.ok(x0 >= left + 8 && y0 >= top + 8 && y1 <= bottom - 8 && x1 <= right, id)
      assert.ok(x1 < seen.settings - 4, id + ' reaches the calculator buttons')
      assert.ok(y1 - y0 >= 25 || id.startsWith('tabbar'), id + ' is too short to click')
    }
    console.log(width + ' × ' + height, seen.boxes.length, 'control shapes framed')
    const before = await bounds()
    await gestures()
    assert.deepEqual(await bounds(), before, 'wheel, pinch or drag moved the locked sheet')
    // The same input has to move an unlocked copy, or the check above proves nothing.
    const open = structuredClone(graph)
    delete open.graph.userLockedViewport
    await install(page, open)
    await page.waitForTimeout(400)
    await gestures()
    assert.notDeepEqual(await bounds(), before, 'gesture control did not move an unlocked sheet')
    await install(page, graph)
    await value('p', 0)
    await page.waitForTimeout(400)
    assert.deepEqual(await bounds(), before)
    console.log(width + ' × ' + height, 'wheel, pinch and drag ignored, unlocked copy moved')
  }
  // Resizing in place, without a reload, must still refit the locked sheet.
  const small = await bounds()
  await page.setViewportSize({ width: 1500, height: 940 })
  await page.waitForFunction(() => Math.abs(Calc.expressionAnalysis.unit.evaluation.value - 1.04) < 0.01)
  const large = await bounds()
  assert.ok(large.left < 1 && large.right > 999 && large.bottom < 1 && large.top > 859)
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.waitForFunction(() => Math.abs(Calc.expressionAnalysis.unit.evaluation.value - 0.864) < 0.01)
  const back = await bounds()
  for (const k of ['left', 'right', 'bottom', 'top']) assert.ok(Math.abs(back[k] - small[k]) < 0.01, k)
  console.log('locked sheet refits when the window is resized')
  // Remaining 1280 × 800 frames, reached only through drawn controls.
  await shot('ready-1280')
  await press('captiong')
  await value('a', 1)
  await shot('choose-end-1280')
  await press('resetBtnlbl0')
  await value('a', 0)
  await press('goBtnlbl0')
  await value('p', 3)
  await shot('route-1280')
  await press('blockBtnlbl0')
  await value('b', 51)
  await shot('blocked-1280')
  await press('goBtnlbl0')
  await value('p', 3)
  await shot('detour-1280')
  console.log('1280 × 800 trip, closure and reroute captured')
} finally {
  await browser.close()
}
