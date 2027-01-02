import { SIZES } from '../../../.github/skills/designs-and-stories/sign-in.mjs'
import { test, expect, navigate, openEditor } from './fixtures.js'

const viewports = { ...SIZES, tablet: { width: 768, height: 1024 } }

async function noPageOverflow(page) {
  const { width, viewport } = await page.evaluate(() => ({
    width: document.documentElement.scrollWidth,
    viewport: document.documentElement.clientWidth,
  }))
  expect(width).toBeLessThanOrEqual(viewport)
}

test('@release loaded screens reflow at supported sizes in both themes', async ({ trial, member, admin }) => {
  const guest = await trial.newPage()
  try {
    const screens = [
      [guest, null, () => guest.getByRole('button', { name: 'Sign in' })],
      [member, 'Household profile', () => member.getByRole('group', { name: 'Household record actions' })],
      [member, 'Pay', () => member.getByRole('heading', { name: 'Pay entries' })],
      [member, 'Spending', () => member.getByRole('heading', { name: 'Spending entries' })],
      [member, 'Account', () => member.locator('#current-password')],
      [admin, 'Administration', () => admin.getByRole('heading', { name: 'User accounts' })],
    ]
    for (const [page, label, ready] of screens) {
      if (label) await navigate(page, label)
      await expect(ready()).toBeVisible()
      await expect(page.locator('main')).not.toContainText('Loading…')
      for (const colorScheme of ['light', 'dark']) {
        await page.emulateMedia({ colorScheme })
        for (const viewport of [...Object.values(viewports), { width: 640, height: 400 }]) {
          await page.setViewportSize(viewport)
          await noPageOverflow(page)
        }
      }
    }
  } finally {
    await guest.context().close()
  }
})

test('@release spending result is near the top before category entries on phones', async ({ member }) => {
  await navigate(member, 'Spending')
  const heading = member.getByRole('heading', { name: "What's left", exact: true })
  const firstCategory = member.getByRole('group', { name: 'Housing', exact: true })
  for (const viewport of [viewports.phone, viewports['small-phone']]) {
    await member.setViewportSize(viewport)
    await member.evaluate(() => window.scrollTo(0, 0))
    await expect(heading).toBeVisible()
    const resultBox = await heading.boundingBox()
    const categoryBox = await firstCategory.boundingBox()
    expect(resultBox.y).toBeLessThan(viewport.height + 80)
    expect(resultBox.y).toBeLessThan(categoryBox.y)
  }
})

test('@release spending validation is focused and visible at each size', async ({ member }) => {
  await navigate(member, 'Spending')
  const card = member.getByRole('group', { name: 'Housing', exact: true })
  for (const colorScheme of ['light', 'dark']) {
    await member.emulateMedia({ colorScheme })
    for (const viewport of Object.values(viewports)) {
      await member.setViewportSize(viewport)
      await openEditor(card, /^Enter Housing/, /^Change Housing/)
      const amount = card.locator('input[inputmode="decimal"]')
      await amount.fill('-5')
      await card.locator('button[type="submit"]').click()
      await expect(amount).toBeFocused()
      await expect.poll(() => card.evaluate((element) => {
        const invalid = element.querySelector('[aria-invalid="true"]')
        const reason = document.getElementById(invalid.getAttribute('aria-describedby'))
        const box = reason.getBoundingClientRect()
        return box.top >= 0 && box.bottom <= innerHeight
      }), { message: `Validation message is off-screen at ${viewport.width}×${viewport.height} in ${colorScheme}` }).toBe(true)
      await expect(amount).toBeInViewport({ ratio: 1 })
      await noPageOverflow(member)
      await card.getByRole('button', { name: /^Cancel editing Housing/ }).click()
    }
  }
})

const headerColours = {
  light: { background: 'rgb(244, 246, 241)', logo: 'light' },
  dark: { background: 'rgb(18, 50, 61)', logo: 'dark' },
}

function readHeader(page) {
  return page.evaluate(() => {
    const image = document.querySelector('header img')
    const dark = document.querySelector('header picture source').getAttribute('srcset')
    const light = image.getAttribute('src')
    return {
      background: getComputedStyle(document.querySelector('header.border-b')).backgroundColor,
      complete: image.complete,
      naturalWidth: image.naturalWidth,
      logo: image.currentSrc === dark ? 'dark' : image.currentSrc === light ? 'light' : 'other',
      text: document.querySelector('header').innerText,
    }
  })
}

// Contrast of the text colour over the header's own background, read from the browser.
function contrastOnHeader(page, selector) {
  return page.evaluate((target) => {
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 1
    const context = canvas.getContext('2d', { willReadFrequently: true })
    const pixel = (paint) => {
      context.clearRect(0, 0, 1, 1)
      context.fillStyle = '#000'
      context.fillRect(0, 0, 1, 1)
      for (const colour of paint) {
        context.fillStyle = colour
        context.fillRect(0, 0, 1, 1)
      }
      return [...context.getImageData(0, 0, 1, 1).data].slice(0, 3)
    }
    const channel = (value) => {
      const v = value / 255
      return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
    }
    const luminance = ([r, g, b]) => 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
    const background = getComputedStyle(document.querySelector('header.border-b')).backgroundColor
    const colour = getComputedStyle(document.querySelector(target)).color
    const [a, b] = [luminance(pixel([background])), luminance(pixel([background, colour]))]
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
  }, selector)
}

test('@release the header shows the logo for the theme at each width, without a tagline', async ({ trial }) => {
  const page = await trial.newPage()
  try {
    const requests = []
    page.on('request', (request) => requests.push(request.url()))
    for (const [colorScheme, expected] of Object.entries(headerColours)) {
      await page.emulateMedia({ colorScheme })
      await page.goto('/')
      await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
      for (const viewport of Object.values(viewports)) {
        await page.setViewportSize(viewport)
        const header = await readHeader(page)
        expect(header.background).toBe(expected.background)
        expect(header.complete).toBe(true)
        expect(header.naturalWidth).toBeGreaterThan(0)
        expect(header.logo).toBe(expected.logo)
        expect(header.text).not.toMatch(/household planning/i)
        await noPageOverflow(page)
      }
    }
    expect(requests.filter((url) => /\.(woff2?|ttf|otf)(\?|$)/.test(url))).toEqual([])
  } finally {
    await page.context().close()
  }
})

test('@release the header follows the colour scheme without reloading', async ({ trial }) => {
  const page = await trial.newPage()
  try {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/')
    await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
    await page.evaluate(() => { window.headerMarker = 'kept' })
    expect(await readHeader(page)).toMatchObject({ background: headerColours.light.background, logo: 'light' })
    await page.emulateMedia({ colorScheme: 'dark' })
    await expect.poll(async () => (await readHeader(page)).background).toBe(headerColours.dark.background)
    await expect.poll(async () => (await readHeader(page)).logo).toBe('dark')
    expect(await page.evaluate(() => window.headerMarker)).toBe('kept')
  } finally {
    await page.context().close()
  }
})

test('@release the header names the link once and keeps the username and Sign out readable', async ({ member }) => {
  await expect(member.getByRole('link', { name: 'Wellspent home' })).toHaveCount(1)
  await expect(member.locator('header img')).toHaveAttribute('alt', '')
  for (const colorScheme of ['light', 'dark']) {
    await member.emulateMedia({ colorScheme })
    await expect(member.getByRole('banner').getByRole('button', { name: 'Sign out' })).toBeVisible()
    await expect(member.getByRole('banner')).not.toContainText(/household planning/i)
    // Colours ease between schemes, so wait for them to settle.
    await expect.poll(() => contrastOnHeader(member, 'header.border-b span.truncate')).toBeGreaterThanOrEqual(4.5)
    await expect.poll(() => contrastOnHeader(member, 'header.border-b button')).toBeGreaterThanOrEqual(4.5)
  }
})

test('@release the header shows the name as text when the logo fails to load', async ({ trial }) => {
  const page = await trial.newPage()
  try {
    // The logos are inlined as data: addresses, which can't be blocked on the network.
    await page.locator('header img').evaluate((image) => image.dispatchEvent(new Event('error')))
    await expect(page.locator('header img')).toHaveCount(0)
    await expect(page.getByRole('link', { name: 'Wellspent home' })).toHaveText('Wellspent')
  } finally {
    await page.context().close()
  }
})
