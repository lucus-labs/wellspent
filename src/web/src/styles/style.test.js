// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const stylesheet = readFileSync(fileURLToPath(new URL('./style.css', import.meta.url)), 'utf8')
const root = stylesheet.match(/:root\s*\{([^}]*)\}/)[1]

function token(name) {
  return root.match(new RegExp(`--${name}:\\s*([^;]+);`))[1].trim()
}

function luminance(hex) {
  expect(hex).toMatch(/^#[0-9a-f]{6}$/i)
  const channels = hex.slice(1).match(/../g).map((channel) => {
    const value = parseInt(channel, 16) / 255
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
  })
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722
}

function contrast(first, second) {
  const values = [luminance(first), luminance(second)].sort((a, b) => b - a)
  return (values[0] + 0.05) / (values[1] + 0.05)
}

describe('light theme form borders', () => {
  it('contrasts with the page and white card backgrounds', () => {
    expect(token('card')).toBe('oklch(1 0 0)')
    expect(contrast(token('input'), token('background'))).toBeGreaterThanOrEqual(3)
    expect(contrast(token('input'), '#ffffff')).toBeGreaterThanOrEqual(3)
  })
})
