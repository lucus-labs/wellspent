// Starts, updates and removes a throwaway copy of Wellspent. Section 6 of SKILL.md says how.
//
// Everything it creates in Docker has its label, and its folder has a marker file. It removes
// only what has them, so it can't remove an installed copy, or a trial started by hand.
import { execFileSync } from 'node:child_process'
import { randomBytes, randomInt } from 'node:crypto'
import { existsSync, lstatSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const LABEL = 'wellspent.trial'
const MARKER = 'made-by-trial.mjs'

// What a trial's settings.json holds. Nothing else in it is used.
const SETTINGS = [
  'COMPOSE_PROJECT_NAME',
  'POSTGRES_PASSWORD',
  'APP_PORT',
  'LOCAL_HTTPS_PORT',
  'FRONTEND_SUBNET',
  'LOCAL_PROXY_SUBNET',
  'LOCAL_PROXY_POOL',
  'LOCAL_PROXY_IP',
  'LOCAL_TLS_CERT_FILE',
  'LOCAL_TLS_KEY_FILE',
  'LOCAL_CSRF_FILE',
]

// Compose reads settings from the environment, so pass on only what Docker itself needs.
const KEPT = ['PATH', 'HOME', 'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG']
const environment = Object.fromEntries(
  KEPT.filter((name) => process.env[name]).map((name) => [name, process.env[name]]),
)

function run(command, args, options = {}) {
  const defaults = { encoding: 'utf8', stdio: 'pipe', env: environment, maxBuffer: 2 ** 28 }
  return execFileSync(command, args, { ...defaults, ...options }).trim()
}

export const docker = (args, options) => run('docker', args, options)
const lines = (text) => [...new Set(text.split('\n').filter(Boolean))]

function projectFor(name) {
  if (!/^[a-z0-9][a-z0-9-]{0,30}$/.test(name ?? '')) {
    throw new Error('Name the trial with small letters, numbers and dashes, such as story-79.')
  }
  return `wellspent-try-${name}`
}

function running(name, format) {
  return docker(['ps', '--filter', `label=${LABEL}=${projectFor(name)}`, '--format', format])
}

export function trialAddress(name) {
  const ports = running(name, '{{.Ports}}').split(/, |\n/)
  const published = ports.filter((port) => port.includes('->'))
  const https = published.filter((port) => /^127\.0\.0\.1:\d+->443\/tcp$/.test(port))
  if (https.length !== 1 || !published.every((port) => port.startsWith('127.0.0.1:'))) {
    throw new Error(`There's no trial called ${name} running on this computer only.`)
  }
  return `https://localhost:${https[0].match(/:(\d+)/)[1]}`
}

// Services can be split or combined, so this looks for the setting that turns sign-in on, which
// only the API uses. It reads the names of settings, never their values.
export function apiContainer(name) {
  const settings = '{{range .Config.Env}}{{println (index (split . "=") 0)}}{{end}}'
  const found = lines(running(name, '{{.ID}}')).filter((id) =>
    lines(docker(['inspect', id, '--format', settings])).includes('AUTH_MODE'),
  )
  if (found.length !== 1) {
    throw new Error(`Expected one container in ${name} to run the API, but found ${found.length}.`)
  }
  return found[0]
}

// The networks an installed copy uses unless it's told otherwise. It may be stopped, or be from
// before the app had one container, when it used both.
const INSTALLED = ['172.30.57.0/24', '172.30.58.0/24']

function range(subnet) {
  const [address, bits] = subnet.split('/')
  const first = address.split('.').reduce((total, part) => total * 256 + Number(part), 0)
  return [first, first + 2 ** (32 - Number(bits)) - 1]
}

export function freeNetwork(taken) {
  const used = [...INSTALLED, ...taken].map(range)
  const isFree = (subnet) => {
    const [first, last] = range(subnet)
    return used.every(([start, end]) => last < start || first > end)
  }
  const start = randomInt(512)
  for (let step = 0; step < 512; step += 1) {
    const number = (start + step) % 512
    const network = `172.${30 + Math.floor(number / 256)}.${number % 256}`
    if (isFree(`${network}.0/24`)) return network
  }
  throw new Error('No network range is free. Remove a trial you have finished with.')
}

function networksInUse() {
  const ids = lines(docker(['network', 'ls', '--quiet']))
  const format = '{{range .IPAM.Config}}{{println .Subnet}}{{end}}'
  const subnets = lines(docker(['network', 'inspect', ...ids, '--format', format]))
  return subnets.filter((subnet) => !subnet.includes(':'))
}

async function freePorts(count) {
  const servers = Array.from({ length: count }, () => createServer())
  await Promise.all(
    servers.map((server) => new Promise((done) => server.listen(0, '127.0.0.1', done))),
  )
  const ports = servers.map((server) => server.address().port)
  await Promise.all(servers.map((server) => new Promise((done) => server.close(done))))
  return ports
}

function inDocker(label) {
  const filter = ['--filter', `label=${label}`]
  return {
    container: lines(docker(['ps', '--all', '--quiet', ...filter])),
    network: lines(docker(['network', 'ls', '--quiet', ...filter])),
    volume: lines(docker(['volume', 'ls', '--quiet', ...filter])),
    // An update leaves the image it replaced without a name, and only --all lists those.
    image: lines(docker(['image', 'ls', '--all', '--quiet', ...filter])),
  }
}

function removeContainers({ container, network }) {
  if (container.length) docker(['rm', '--force', '--volumes', ...container])
  if (network.length) docker(['network', 'rm', ...network])
}

// Checks who owns a trial's folder before using it. Call this before reading anything in it.
function madeHere(project, folder) {
  const found = lstatSync(folder, { throwIfNoEntry: false })
  if (!found) return false
  if (!found.isDirectory() || found.uid !== process.getuid() || found.mode & 0o022) {
    throw new Error(
      `${folder} must be a folder, not a link, that you own and only you can change. ` +
        "Nothing was read from it. Move it if it's yours, or use another name.",
    )
  }
  const marker = join(folder, MARKER)
  return existsSync(marker) && readFileSync(marker, 'utf8') === project
}

async function chooseSettings(project, folder) {
  const network = freeNetwork(networksInUse())
  const [web, https] = await freePorts(2)
  const file = (name) => join(folder, name)

  // Making the folder fails if it exists, so two trials can't share one.
  mkdirSync(folder, { mode: 0o700 })
  writeFileSync(file(MARKER), project)
  const certificate = ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '7']
  const subject = ['-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost']
  run('openssl', [...certificate, ...subject, '-keyout', file('tls.key'), '-out', file('tls.crt')])
  writeFileSync(file('csrf'), randomBytes(48).toString('base64'), { mode: 0o600 })
  return {
    COMPOSE_PROJECT_NAME: project,
    POSTGRES_PASSWORD: randomBytes(24).toString('hex'),
    APP_PORT: String(web),
    LOCAL_HTTPS_PORT: String(https),
    FRONTEND_SUBNET: `${network}.0/24`,
    LOCAL_PROXY_SUBNET: `${network}.0/24`,
    LOCAL_PROXY_POOL: `${network}.0/25`,
    LOCAL_PROXY_IP: `${network}.254`,
    LOCAL_TLS_CERT_FILE: file('tls.crt'),
    LOCAL_TLS_KEY_FILE: file('tls.key'),
    LOCAL_CSRF_FILE: file('csrf'),
  }
}

function readSettings(saved) {
  const settings = JSON.parse(readFileSync(saved, 'utf8'))
  const missing = SETTINGS.filter((name) => typeof settings?.[name] !== 'string')
  if (missing.length) {
    throw new Error(
      `Not started. ${saved} has no usable ${missing.join(', ')}. ` +
        'Remove the trial, then start it again.',
    )
  }
  return Object.fromEntries(SETTINGS.map((name) => [name, settings[name]]))
}

// A service can be reached without publishing a port if it's on a network that isn't the trial's
// own, such as this computer's. So this lists the networks that are allowed.
function checkNetworks({ services, networks }) {
  for (const [name, { network_mode: mode, build }] of Object.entries(services)) {
    if (mode !== undefined && !/^(none|service:.+)$/.test(mode)) {
      throw new Error(
        `Not started. The ${name} service has network_mode: ${mode}, which could let other ` +
          "computers reach the trial. Use the trial's own networks.",
      )
    }
    if (!['default', 'none'].includes(build?.network ?? 'default')) {
      throw new Error(
        `Not started. The ${name} service's build uses network: ${build.network}, which could ` +
          'let other computers reach it. Remove that setting.',
      )
    }
  }
  for (const [name, network] of Object.entries(networks ?? {})) {
    if ((network?.driver ?? 'bridge') !== 'bridge' || network?.driver_opts) {
      throw new Error(
        `Not started. The ${name} network has its own driver or driver options, which could let ` +
          'other computers reach the trial. Use an ordinary network.',
      )
    }
  }
}

// Starts the code in the current checkout. If the trial exists, this updates it to that code
// and keeps its data, even if the two have different services or networks.
export async function startTrial(name) {
  const project = projectFor(name)
  const folder = join(tmpdir(), project)
  const saved = join(folder, 'settings.json')
  const checkout = run('git', ['rev-parse', '--show-toplevel'])

  if (!madeHere(project, folder) || !existsSync(saved)) {
    const found = Object.values(inDocker(`com.docker.compose.project=${project}`)).flat()
    if (found.length || existsSync(folder)) {
      throw new Error(`Something called ${project} already exists. Use another name.`)
    }
    const settings = await chooseSettings(project, folder)
    writeFileSync(saved, JSON.stringify(settings), { mode: 0o600 })
  }

  const env = { ...environment, ...readSettings(saved) }
  const files = ['docker-compose.yml', 'docker-compose.local-https.yml']
  const compose = ['compose', '--env-file', '/dev/null', '--progress', 'quiet']
  for (const file of files) compose.push('--file', join(checkout, 'deploy', file))

  const plan = JSON.parse(docker([...compose, 'config', '--format', 'json'], { env }))
  const ports = Object.values(plan.services).flatMap((service) => service.ports ?? [])
  if (ports.some((port) => port.host_ip !== '127.0.0.1')) {
    throw new Error('Not started. This checkout would let other computers reach the trial.')
  }
  checkNetworks(plan)

  if (!Object.values(plan.services).some((service) => service.build)) {
    throw new Error("Not started. This checkout's Compose files don't build its own code.")
  }

  // The names are the trial's own even if the Compose files set one, so that it can't use an
  // installed copy's data or replace its image.
  const labels = { [LABEL]: project }
  const own = (items = {}) =>
    Object.fromEntries(
      Object.keys(items).map((key) => [key, { name: `${project}_${key}`, external: false, labels }]),
    )
  const services = Object.fromEntries(
    Object.entries(plan.services).map(([service, { build }]) => [
      service,
      build ? { labels, image: `${project}-${service}`, build: { labels } } : { labels },
    ]),
  )
  const override = join(folder, 'labels.json')
  const extra = { services, networks: own(plan.networks), volumes: own(plan.volumes) }
  writeFileSync(override, JSON.stringify(extra))
  compose.push('--file', override)

  // Builds first, so a failed build leaves the old version running. Then it takes away every old
  // container and network, because Compose leaves behind those that the new version doesn't have.
  docker([...compose, 'build'], { env })
  const old = inDocker(`${LABEL}=${project}`)
  if (old.container.length) docker(['stop', ...old.container])
  removeContainers(old)
  docker([...compose, 'up', '--detach', '--wait'], { env })
  return trialAddress(name)
}

export function removeTrial(name) {
  const project = projectFor(name)
  const folder = join(tmpdir(), project)
  const hasFolder = madeHere(project, folder)
  const found = inDocker(`${LABEL}=${project}`)
  if (!Object.values(found).flat().length && !hasFolder) {
    throw new Error(`This script hasn't started a trial called ${name}.`)
  }
  const { volume, image } = found
  removeContainers(found)
  if (volume.length) docker(['volume', 'rm', ...volume])
  if (image.length) docker(['image', 'rm', '--force', ...image])
  if (hasFolder) rmSync(folder, { recursive: true })
}

if (import.meta.main) {
  const [action, name] = process.argv.slice(2)
  try {
    if (action === 'start') {
      console.log(`${name} is running at ${await startTrial(name)}`)
    } else if (action === 'remove') {
      removeTrial(name)
      console.log(`${name} and its data are gone.`)
    } else {
      throw new Error('Use: node trial.mjs start <name>, or node trial.mjs remove <name>')
    }
  } catch (error) {
    console.error(error.message)
    process.exitCode = 1
  }
}
