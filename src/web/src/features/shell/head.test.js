import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const root = resolve(import.meta.dirname, '../../..')
const html = readFileSync(resolve(root, 'index.html'), 'utf8')
const manifestText = readFileSync(resolve(root, 'public/manifest.webmanifest'), 'utf8')
const manifest = JSON.parse(manifestText)
const css = readFileSync(resolve(root, 'src/styles/style.css'), 'utf8')

const doc = new DOMParser().parseFromString(html, 'text/html')
const links = [...doc.head.querySelectorAll('link')]
const hrefs = links.map((l) => l.getAttribute('href'))
const isRelative = (v) => !/^([a-z][a-z0-9+.-]*:|\/)/i.test(v)

describe('index.html head', () => {
  it('links the icons and manifest, and every file exists in public/ (E1)', () => {
    expect(links.find((l) => l.rel === 'icon' && l.type === 'image/svg+xml')).toBeTruthy()
    expect(links.find((l) => l.rel === 'icon' && l.type === 'image/png' && l.getAttribute('sizes') === '32x32')).toBeTruthy()
    expect(links.find((l) => l.rel === 'apple-touch-icon')).toBeTruthy()
    expect(links.find((l) => l.rel === 'manifest')).toBeTruthy()
    for (const href of hrefs) expect(existsSync(resolve(root, 'public', href))).toBe(true)
  })

  it('has one theme-color per scheme matching the background tokens (E3)', () => {
    const metas = [...doc.head.querySelectorAll('meta[name="theme-color"]')]
    expect(metas).toHaveLength(2)
    const byMedia = Object.fromEntries(metas.map((m) => [m.getAttribute('media'), m.getAttribute('content')]))
    const light = css.match(/--background:\s*(#[0-9a-fA-F]{6})/)?.[1]
    const dark = css.match(/prefers-color-scheme: dark[\s\S]*?--background:\s*(#[0-9a-fA-F]{6})/)?.[1]
    expect(light).toBeTruthy()
    expect(dark).toBeTruthy()
    expect(byMedia['(prefers-color-scheme: light)']).toBe(light)
    expect(byMedia['(prefers-color-scheme: dark)']).toBe(dark)
  })

  it('is titled Wellspent (E4)', () => {
    expect(doc.title).toBe('Wellspent')
  })

  it('uses only relative addresses in the head and manifest (N1)', () => {
    for (const href of hrefs) expect(isRelative(href)).toBe(true)
    for (const v of [manifest.start_url, manifest.scope, ...manifest.icons.map((i) => i.src)]) {
      expect(isRelative(v)).toBe(true)
    }
  })
})

describe('manifest', () => {
  it('names the app, starts at ./, is standalone and lists the 192 and 512 icons (E2)', () => {
    expect(manifest.name).toBe('Wellspent')
    expect(manifest.short_name).toBe('Wellspent')
    expect(manifest.start_url).toBe('./')
    expect(manifest.display).toBe('standalone')
    expect(manifest.icons.map((i) => i.sizes).sort()).toEqual(['192x192', '512x512'])
    expect(manifest.icons.every((i) => i.type === 'image/png')).toBe(true)
    expect(manifest.background_color).toBe(css.match(/--background:\s*(#[0-9a-fA-F]{6})/)?.[1])
    expect(manifest.theme_color).toBe(manifest.background_color)
    for (const i of manifest.icons) expect(existsSync(resolve(root, 'public', i.src))).toBe(true)
  })
})
