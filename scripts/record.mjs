// Capture real calculator frames while exercising the shipped graph.
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { readFileSync } from 'node:fs'
import { openCalculator, install, clickMath } from '../demo/browser.mjs'
import { control } from '../tests/controls.mjs'
import assert from 'node:assert/strict'

const { browser, page } = await openCalculator()
const wait = (ms) => page.waitForTimeout(ms)
const graph = JSON.parse(readFileSync('dist/graph-state.json'))
const press = async (x, y, delay) => {
  await clickMath(page, x, y)
  await wait(400)
  await page.mouse.move(600, 352)
  await wait(delay)
}
const pin = async (id) => {
  const xy = await page.evaluate(
    (id) => ['posX', 'posY'].map((k) => Calc.expressionAnalysis[k].evaluation.value[id - 1]),
    id,
  )
  await press(...xy, 1400)
}
const result = async (meters) => {
  await page.waitForFunction(() => Calc.expressionAnalysis.p?.evaluation?.value === 3, null, {
    timeout: 10000,
  })
  const distance = await page.evaluate(() => Calc.expressionAnalysis.distance.evaluation.value)
  console.log('Observed Desmos distance', distance)
  assert.equal(Math.round(distance), meters)
}
let capture,
  recording = true
try {
  await install(page, graph)
  await wait(850)
  await press(...control(graph, 'swap'), 180)
  const fps = 16
  const encoder = spawn(
    'ffmpeg',
    [
      '-y',
      '-loglevel',
      'error',
      '-f',
      'image2pipe',
      '-framerate',
      String(fps),
      '-c:v',
      'mjpeg',
      '-i',
      'pipe:0',
      '-c:v',
      'libx264',
      '-preset',
      'fast',
      '-crf',
      '16',
      '-pix_fmt',
      'yuv420p',
      '-movflags',
      '+faststart',
      'docs/desmaps.mp4',
    ],
    { stdio: ['pipe', 'ignore', 'inherit'] },
  )
  const exit = once(encoder, 'exit')
  const start = performance.now()
  capture = (async () => {
    let frames = 0
    while (recording) {
      const image = await page.screenshot({ type: 'jpeg', quality: 94 })
      do {
        if (!encoder.stdin.write(image)) await once(encoder.stdin, 'drain')
        frames++
      } while ((frames * 1000) / fps < performance.now() - start)
      await wait(Math.max(0, (frames * 1000) / fps - performance.now() + start))
    }
    encoder.stdin.end()
    assert.equal((await exit)[0], 0)
    console.log(frames, 'frames', frames / fps, 'seconds')
  })()
  await wait(1300)
  await pin(43)
  await pin(93)
  await press(...control(graph, 'goBtnlbl0'), 200)
  await result(479)
  await wait(3000)
  await press(...control(graph, 'blockBtnlbl0'), 1550)
  await press(...control(graph, 'goBtnlbl0'), 200)
  await result(529)
  await wait(3000)
  await press(...control(graph, 'dijkstraBtnlbl0'), 900)
  await press(...control(graph, 'goBtnlbl0'), 200)
  await result(529)
  await wait(1300)
  const folder = page.getByText(/Actions\s+\/\s+run · step · reset/).first()
  if (await folder.isVisible()) {
    const bounds = await folder.boundingBox()
    await page.mouse.click(56, bounds.y + bounds.height / 2)
    await page.mouse.move(610, 371)
  }
  await wait(3800)
} finally {
  recording = false
  try {
    await capture
  } finally {
    await browser.close()
  }
}
