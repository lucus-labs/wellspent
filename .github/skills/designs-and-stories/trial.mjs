// Starts, updates and removes a throwaway copy of Wellspent. Section 6 of SKILL.md says how.
//
// Everything it creates in Docker has its label, and its folder has a marker file. It removes
// only what has them, so it can't remove an installed copy, or a trial started by hand.
import { execFileSync } from 'node:child_process'
import { randomBytes, randomInt } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const LABEL = 'wellspent.trial'
const MARKER = 'made-by-trial.mjs'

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

export function trialContainer(name, service, format = '{{.ID}}') {
  const labels = [`${LABEL}=${projectFor(name)}`, `com.docker.compose.service=${service}`]
  const filters = labels.flatMap((label) => ['--filter', `label=${label}`])
  return docker(['ps', ...filters, '--format', format])
}

export function trialAddress(name) {
  const ports = trialContainer(name, 'local-https', '{{.Ports}}')
  const published = ports.split(', ').filter((port) => port.includes('->'))
  const local = published.length === 1 && published[0].match(/^127\.0\.0\.1:(\d+)->443\/tcp$/)
  if (!local) throw new Error(`There's no trial called ${name} running on this computer only.`)
  return `https://localhost:${local[1]}`
}

// The networks an installed copy uses unless it's told otherwise. It may be stopped.
const INSTALLED = ['172.30.57.0/24', '172.30.58.0/24']

function range(subnet) {
  const [address, bits] = subnet.split('/')
  const first = address.split('.').reduce((total, part) => total * 256 + Number(part), 0)
  return [first, first + 2 ** (32 - Number(bits)) - 1]
}

export function freeNetworks(taken) {
  const used = [...INSTALLED, ...taken].map(range)
  const isFree = (subnet) => {
    const [first, last] = range(subnet)
    return used.every(([start, end]) => last < start || first > end)
  }
  const start = randomInt(256)
  for (let step = 0; step < 256; step += 1) {
    const part = (start + step) % 256
    const pair = [`172.30.${part}`, `172.31.${part}`]
    if (pair.every((network) => isFree(`${network}.0/24`))) return pair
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
    image: lines(docker(['image', 'ls', '--quiet', ...filter])),
  }
}

function madeHere(project, folder) {
  const marker = join(folder, MARKER)
  return existsSync(marker) && readFileSync(marker, 'utf8') === project
}

async function chooseSettings(project, folder) {
  const [gateway, frontend] = freeNetworks(networksInUse())
  const [web, https] = await freePorts(2)
  const file = (name) => join(folder, name)

  // Making the folder fails if it exists, so two trials can't share one.
  mkdirSync(folder, { mode: 0o700 })
  writeFileSync(file(MARKER), project)
  const certificate = ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '7']
  const subject = ['-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost']
  run('openssl', [...certificate, ...subject, '-keyout', file('tls.key'), '-out', file('tls.crt')])
  writeFileSync(file('csrf'), randomBytes(48).toString('base64'))
  return {
    COMPOSE_PROJECT_NAME: project,
    POSTGRES_PASSWORD: randomBytes(24).toString('hex'),
    APP_PORT: String(web),
    LOCAL_HTTPS_PORT: String(https),
    GATEWAY_SUBNET: `${gateway}.0/24`,
    FRONTEND_SUBNET: `${frontend}.0/24`,
    LOCAL_PROXY_SUBNET: `${frontend}.0/24`,
    LOCAL_PROXY_POOL: `${frontend}.0/25`,
    LOCAL_PROXY_IP: `${frontend}.254`,
    LOCAL_TLS_CERT_FILE: file('tls.crt'),
    LOCAL_TLS_KEY_FILE: file('tls.key'),
    LOCAL_CSRF_FILE: file('csrf'),
  }
}

// Starts the code in the current checkout. If the trial exists, this updates it to that code
// and keeps its data.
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

  const env = { ...environment, ...JSON.parse(readFileSync(saved, 'utf8')) }
  const files = ['docker-compose.yml', 'docker-compose.local-https.yml']
  const compose = ['compose', '--env-file', '/dev/null', '--progress', 'quiet']
  for (const file of files) compose.push('--file', join(checkout, 'deploy', file))

  const plan = JSON.parse(docker([...compose, 'config', '--format', 'json'], { env }))
  const ports = Object.values(plan.services).flatMap((service) => service.ports ?? [])
  if (ports.some((port) => port.host_ip !== '127.0.0.1')) {
    throw new Error('Not started. This checkout would let other computers reach the trial.')
  }

  const labels = { [LABEL]: project }
  const labelled = (items) => Object.fromEntries(Object.keys(items).map((key) => [key, { labels }]))
  const services = labelled(plan.services)
  for (const [service, { build }] of Object.entries(plan.services)) {
    if (build) services[service].build = { labels }
  }
  const override = join(folder, 'labels.json')
  const { networks, volumes } = plan
  const extra = { services, networks: labelled(networks), volumes: labelled(volumes) }
  writeFileSync(override, JSON.stringify(extra))

  docker([...compose, '--file', override, 'up', '--build', '--detach', '--wait'], { env })
  return trialAddress(name)
}

export function removeTrial(name) {
  const project = projectFor(name)
  const folder = join(tmpdir(), project)
  const found = inDocker(`${LABEL}=${project}`)
  const hasFolder = madeHere(project, folder)
  if (!Object.values(found).flat().length && !hasFolder) {
    throw new Error(`This script hasn't started a trial called ${name}.`)
  }
  const { container, network, volume, image } = found
  if (container.length) docker(['rm', '--force', '--volumes', ...container])
  if (network.length) docker(['network', 'rm', ...network])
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
