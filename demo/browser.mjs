import { chromium } from 'playwright'
import { existsSync } from 'node:fs'

export async function openCalculator(headless = true) {
  const browser = await chromium.launch({
    headless,
    ...(process.env.DESMAPS_BROWSER
      ? { executablePath: process.env.DESMAPS_BROWSER }
      : !existsSync(chromium.executablePath())
        ? { channel: 'chrome' }
        : {}),
  })
  try {
    const page = await browser.newPage({ viewport: { width: 1500, height: 940 }, locale: 'en-US' })
    await page.goto('https://www.desmos.com/calculator', { waitUntil: 'domcontentloaded' })
    await page.waitForFunction(() => typeof window.Calc?.getState === 'function')
    return { browser, page }
  } catch (e) {
    await browser.close()
    throw e
  }
}

export async function install(page, state) {
  await page.evaluate((state) => Calc.setState(state, { allowUndo: false }), state)
}

export async function clickMath(page, x, y) {
  const pos = await page.evaluate(
    ([x, y]) => {
      const rect = Array.from(document.querySelectorAll('canvas'), (c) =>
        c.getBoundingClientRect(),
      ).find((c) => Math.abs(c.width - Calc.graphpaperBounds.pixelCoordinates.width) < 2)
      const b = Calc.graphpaperBounds.pixelCoordinates
      const px = Calc.mathToPixels({ x, y })
      return [px.x + rect.left - b.left, px.y + rect.top - b.top]
    },
    [x, y],
  )
  await page.mouse.click(...pos)
}
