// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const stylesheet = readFileSync(fileURLToPath(new URL('./style.css', import.meta.url)), 'utf8')
const root = stylesheet.match(/:root\s*\{([^}]*)\}/)[1]
const dark = stylesheet.match(/@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root\s*\{([^}]*)\}/)[1]

function token(name, theme = root) {
  return theme.match(new RegExp(`--${name}:\\s*([^;]+);`))[1].trim()
}

function luminance(color) {
  const neutral = color.match(/^oklch\(([\d.]+) 0 0\)$/)
  if (neutral) return Number(neutral[1]) ** 3
  expect(color).toMatch(/^#[0-9a-f]{6}$/i)
  const channels = color.slice(1).match(/../g).map((channel) => {
    const value = parseInt(channel, 16) / 255
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
  })
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722
}

function contrast(first, second) {
  const values = [luminance(first), luminance(second)].sort((a, b) => b - a)
  return (values[0] + 0.05) / (values[1] + 0.05)
}

function channels(color) {
  if (color.startsWith('#')) return color.slice(1).match(/../g).map((part) => parseInt(part, 16))
  const lightness = Number(color.match(/^oklch\(([\d.]+) 0 0\)$/)[1])
  const linear = lightness ** 3
  const channel = Math.round(255 * (linear <= 0.0031308 ? 12.92 * linear : 1.055 * linear ** (1 / 2.4) - 0.055))
  return [channel, channel, channel]
}

function blend(hex, surface, opacity) {
  return `#${channels(hex).map((channel, index) =>
    Math.round(channel * opacity + channels(surface)[index] * (1 - opacity)).toString(16).padStart(2, '0'),
  ).join('')}`
}

describe('light theme form borders', () => {
  it('contrasts with the page and white card backgrounds', () => {
    expect(token('card')).toBe('oklch(1 0 0)')
    expect(contrast(token('input'), token('background'))).toBeGreaterThanOrEqual(3)
    expect(contrast(token('input'), '#ffffff')).toBeGreaterThanOrEqual(3)
  })

  it('keeps semantic status colors readable on light and dark surfaces', () => {
    for (const name of ['success', 'warning', 'info']) {
      expect(contrast(token(name), token('background'))).toBeGreaterThanOrEqual(4.5)
      expect(contrast(token(name, dark), token('card', dark))).toBeGreaterThanOrEqual(4.5)
    }
    expect(contrast(token('brand-green'), token('background'))).toBeGreaterThanOrEqual(4.5)
    expect(contrast(token('brand-green', dark), token('background', dark))).toBeGreaterThanOrEqual(4.5)
  })

  describe('device dark theme', () => {
    it('uses the system dark variant rather than a class override', () => {
      expect(stylesheet).not.toMatch(/@custom-variant\s+dark/)
      expect(dark).toContain('color-scheme: dark')
    })

    it('keeps text and controls distinguishable on dark surfaces', () => {
      for (const surface of ['background', 'card', 'popover', 'muted', 'secondary']) {
        expect(contrast(token('foreground', dark), token(surface, dark))).toBeGreaterThanOrEqual(4.5)
        expect(contrast(token('muted-foreground', dark), token(surface, dark))).toBeGreaterThanOrEqual(4.5)
      }
      for (const surface of ['background', 'card', 'popover']) {
        expect(contrast(token('input', dark), token(surface, dark))).toBeGreaterThanOrEqual(3)
        expect(contrast(blend(token('ring', dark), token(surface, dark), 0.5), token(surface, dark))).toBeGreaterThanOrEqual(3)
        expect(contrast(token('input', dark), blend(token('input', dark), token(surface, dark), 0.3))).toBeGreaterThanOrEqual(3)
        expect(contrast(token('primary', dark), token(surface, dark))).toBeGreaterThanOrEqual(4.5)
      }
      expect(contrast(token('primary-foreground', dark), token('primary', dark))).toBeGreaterThanOrEqual(4.5)
    })
  })
})
