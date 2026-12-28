// Run after build.mjs. Keep this independent allowlist small and review additions.
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'
import { lstatSync, readFileSync, readdirSync } from 'node:fs'

const assets = [
  'index.html', 'styles.css', 'local.css', 'offline.js', 'app.js', 'store.js', 'archive.js',
  'share.js', 'ui.js', 'favicon.svg', 'icon192.png', 'icon512.png', 'apple-touch-icon.png', 'manifest.webmanifest'
]
const files = [...assets, 'sw.js']
assert(lstatSync('dist').isDirectory())
assert.deepEqual(readdirSync('dist').sort(), files.sort())
for (const name of files) {
  const stat = lstatSync('dist/' + name)
  assert(stat.isFile() && stat.nlink === 1 && stat.size > 0, name)
}

const read = name => readFileSync('dist/' + name, 'utf8')
const base = new URL('https://dochertydev.github.io/knowledge-inbox-pwa/')
function checkAsset(ref) {
  const url = new URL(ref, base)
  assert(files.some(name => url.href === base.href + name), ref)
}

const manifest = JSON.parse(read('manifest.webmanifest'))
for (const key of ['id', 'scope', 'start_url']) {
  assert.equal(new URL(manifest[key], base).href, base.href, key)
}
for (const icon of manifest.icons) checkAsset(icon.src)
for (const [, ref] of read('index.html').matchAll(/(?:href|src)=["']([^"'#]+)["']/gi)) {
  checkAsset(ref)
}
for (const name of files.filter(name => name.endsWith('.js'))) {
  for (const [, ref] of read(name).matchAll(/(?:from\s+|register\(|import\()["']([^"']+)["']/g)) {
    checkAsset(ref)
  }
}
for (const name of ['local.css', 'styles.css']) {
  assert.doesNotMatch(read(name), /@import|url\s*\(/i, name)
}
const worker = read('sw.js')
assert.match(worker, /const version = prefix \+ '[a-f0-9]{64}'/)
const shell = JSON.parse(worker.match(/const shell = (\[.*\])\.map/)[1])
assert.deepEqual([...shell].sort(), assets.sort())
assert.deepEqual(JSON.parse(worker.match(/const integrity = (\[.*\])/)[1]),
  shell.map(name => 'sha256-' + createHash('sha256').update(readFileSync('dist/' + name)).digest('base64')))
console.log('Verified', files.length, 'static files at', base.pathname)
