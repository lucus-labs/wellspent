// Collect the license of each npm package that ends up in the web app.
//
//   node collect_web_licenses.mjs <folder with package-lock.json and node_modules> <new folder>
//
// Each package gets one file, such as "@vue/shared@3.5.48.txt". A package without a license
// text stops the build, because leaving it out would go unnoticed.
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'

const LICENSE = /^(un)?licen[cs]e|^copying/i
// Some packages add one of these to their license. It can't replace it.
const NOTICE = /^(copyright|notice)/i
// Only for development in the lock file, but its styles end up in the app.
const ALSO = 'node_modules/tailwindcss'

const [source, target] = process.argv.slice(2)
if (!source || !target) {
  console.error('Use: node collect_web_licenses.mjs <web folder> <new folder>')
  process.exit(2)
}

const { packages } = JSON.parse(readFileSync(join(source, 'package-lock.json'), 'utf8'))
if (!packages?.[ALSO]) throw new Error('package-lock.json has no Tailwind')

const problems = []
let count = 0
for (const [path, { dev, version }] of Object.entries(packages)) {
  // The empty path is the web app itself.
  if (!path || (dev && path !== ALSO)) continue
  const name = `${path.split('node_modules/').at(-1)}@${version}`
  try {
    const folder = join(source, path)
    const files = readdirSync(folder, { withFileTypes: true })
      .filter((file) => file.isFile() && (LICENSE.test(file.name) || NOTICE.test(file.name)))
      .map((file) => file.name)
      .sort()
    const texts = files.map((file) => readFileSync(join(folder, file), 'utf8').trim())
    if (!texts.some((text, index) => text && LICENSE.test(files[index]))) {
      throw new Error('it has no license text')
    }
    const file = join(target, `${name}.txt`)
    mkdirSync(dirname(file), { recursive: true })
    writeFileSync(file, `${name}\n\n${texts.filter(Boolean).join('\n\n')}\n`)
    count += 1
  } catch (error) {
    problems.push(`${name}: ${error.message}`)
  }
}

if (problems.length) {
  console.error(`Some licenses are missing:\n${problems.join('\n')}`)
  process.exit(1)
}
console.log(`Collected ${count} licenses.`)
