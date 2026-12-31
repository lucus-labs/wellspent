import { readFileSync, statSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const here = (p) => resolve(import.meta.dirname, p)
const logoOnLight = readFileSync(here('logo-on-light.svg'), 'utf8')
const logoOnDark = readFileSync(here('logo-on-dark.svg'), 'utf8')
const favicon = readFileSync(here('../../../public/favicon.svg'), 'utf8')
const css = readFileSync(here('../../styles/style.css'), 'utf8')

const svgPaths = [
  ['logo-on-light.svg', here('logo-on-light.svg')],
  ['logo-on-dark.svg', here('logo-on-dark.svg')],
  ['favicon.svg', here('../../../public/favicon.svg')],
]
const pngPaths = {
  'favicon-32.png': [32, here('../../../public/favicon-32.png')],
  'icon-192.png': [192, here('../../../public/icon-192.png')],
  'icon-512.png': [512, here('../../../public/icon-512.png')],
  'apple-touch-icon.png': [180, here('../../../public/apple-touch-icon.png')],
}

const token = (name) => css.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`))[1]

function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

const colours = (text) => [...new Set(text.match(/#[0-9a-fA-F]{6}/g) ?? [])].map((c) => c.toLowerCase())
// Returns the whole <g id="..."> element, including any nested groups.
function group(svg, id) {
  const start = svg.indexOf(`<g id="${id}"`)
  expect(start).toBeGreaterThanOrEqual(0)
  let depth = 0
  for (const m of svg.slice(start).matchAll(/<g\b|<\/g>/g)) {
    depth += m[0] === '</g>' ? -1 : 1
    if (depth === 0) return svg.slice(start, start + m.index + m[0].length)
  }
  throw new Error(`<g id="${id}"> is not closed`)
}

function pngInfo(path) {
  const d = readFileSync(path)
  expect(d.subarray(1, 4).toString()).toBe('PNG')
  const types = []
  for (let i = 8; i < d.length; i += 12 + d.readUInt32BE(i)) types.push(d.toString('latin1', i + 4, i + 8))
  let palette = []
  for (let i = 8; i < d.length; i += 12 + d.readUInt32BE(i)) {
    if (d.toString('latin1', i + 4, i + 8) === 'PLTE') {
      const n = d.readUInt32BE(i) / 3
      palette = Array.from({ length: n }, (_, k) => '#' + [0, 1, 2].map((j) => d[i + 8 + k * 3 + j].toString(16).padStart(2, '0')).join(''))
    }
  }
  return { width: d.readUInt32BE(16), height: d.readUInt32BE(20), colourType: d[25], types, palette }
}

describe('brand files', () => {
  it('E1: each header logo is a symbol and the word drawn as paths, with an intrinsic size and different colours', () => {
    for (const svg of [logoOnLight, logoOnDark]) {
      expect(svg).toContain('<g id="symbol"')
      expect(svg).toContain('<g id="word"')
      expect(group(svg, 'word')).toContain('<path')
      expect(svg).not.toMatch(/<text/i)
      expect(svg.match(/<[a-z]+/gi).map((t) => t.slice(1))).not.toContain('tspan')
      expect(svg).toMatch(/viewBox="0 0 \d+ \d+"/)
      expect(svg).toMatch(/\swidth="\d+"/)
      expect(svg).toMatch(/\sheight="\d+"/)
      // The only text in the file is the title.
      expect(svg.replace(/<title>Wellspent<\/title>/, '').replace(/<[^>]*>/g, '').trim()).toBe('')
    }
    expect(colours(logoOnLight).sort()).not.toEqual(colours(logoOnDark).sort())
  })

  it('E2: the favicon has its own dark rule with colours that differ from its light ones', () => {
    const [light, dark] = favicon.split(/@media\s*\(prefers-color-scheme:\s*dark\)/)
    expect(dark).toBeDefined()
    const lightColours = colours(light)
    const darkColours = colours(dark)
    expect(lightColours.length).toBeGreaterThan(0)
    expect(darkColours.length).toBeGreaterThan(0)
    for (const c of darkColours) expect(lightColours).not.toContain(c)
  })

  it.each(Object.entries(pngPaths))('E3: %s has its size and no transparent pixels', (_name, [size, path]) => {
    const info = pngInfo(path)
    expect([info.width, info.height]).toEqual([size, size])
    // Colour types 2 (RGB) and 3 (palette) have no alpha unless there is a tRNS chunk.
    expect([2, 3]).toContain(info.colourType)
    expect(info.types).not.toContain('tRNS')
  })

  it('N1: the logos and favicon are readable on the backgrounds they sit on', () => {
    const ink = token('brand-ink')
    const paper = token('brand-paper')
    const check = (svg, background) => {
      for (const c of colours(group(svg, 'word'))) expect(contrast(c, background)).toBeGreaterThanOrEqual(4.5)
      for (const c of colours(group(svg, 'symbol'))) expect(contrast(c, background)).toBeGreaterThanOrEqual(3)
    }
    check(logoOnDark, ink)
    check(logoOnLight, paper)

    const [light, dark] = favicon.split(/@media\s*\(prefers-color-scheme:\s*dark\)/)
    for (const c of colours(light)) expect(contrast(c, '#ffffff')).toBeGreaterThanOrEqual(3)
    for (const c of colours(dark)) expect(contrast(c, '#202124')).toBeGreaterThanOrEqual(3)
  })

  it.each(Object.entries(pngPaths))('N1: the leaf in %s is at least 3:1 on its paper tile', (_name, [, path]) => {
    const { palette } = pngInfo(path)
    const sorted = [...palette].sort((a, b) => luminance(b) - luminance(a))
    expect(contrast(sorted[0], sorted.at(-1))).toBeGreaterThanOrEqual(3)
    expect(contrast(sorted[0], token('brand-paper'))).toBeLessThan(1.1)
  })

  it('N2: every SVG is at most 3 KB and every PNG at most 15 KB', () => {
    for (const [, path] of svgPaths) expect(statSync(path).size).toBeLessThanOrEqual(3 * 1024)
    for (const [, path] of Object.values(pngPaths)) expect(statSync(path).size).toBeLessThanOrEqual(15 * 1024)
  })

  it('N3: the SVGs have no script, handlers, foreignObject or links, and the logos are titled and sized', () => {
    for (const [, path] of svgPaths) {
      const svg = readFileSync(path, 'utf8')
      expect(svg).not.toMatch(/<script/i)
      expect(svg).not.toMatch(/\son\w+\s*=/i)
      expect(svg).not.toMatch(/<foreignObject/i)
      expect(svg).not.toMatch(/href\s*=/i)
      expect(svg).not.toMatch(/xlink:/i)
      expect(svg).not.toMatch(/\ssrc\s*=/i)
      expect(svg).not.toMatch(/@import/i)
      expect(svg).not.toMatch(/url\(/i)
      // The only address allowed is the standard SVG namespace declaration.
      expect(svg.replace('xmlns="http://www.w3.org/2000/svg"', '')).not.toMatch(/\/\/|https?:|data:/i)
      expect(svg).toMatch(/<title>Wellspent<\/title>/)
      expect(svg).toMatch(/viewBox="0 0 \d+ \d+"/)
      expect(svg).toMatch(/\swidth="\d+"/)
      expect(svg).toMatch(/\sheight="\d+"/)
    }
  })
})
