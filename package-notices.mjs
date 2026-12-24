// Release-only step. Fail closed until the reviewed notices are present.
import assert from 'node:assert/strict'
import { constants, copyFileSync, lstatSync, mkdirSync, readFileSync } from 'node:fs'

const credit = readFileSync('src/icons.svg', 'utf8').match(/<!-- Lucide.*?-->/s)?.[0]
assert(credit?.includes('Feather') && readFileSync('dist/index.html', 'utf8').includes(credit),
  'The embedded icon notice must survive the build')

const notices = ['LICENSE', 'THIRD_PARTY_NOTICES.md', 'licenses/Feather-MIT.txt', 'licenses/Lucide-ISC.txt']
assert(lstatSync('licenses').isDirectory())
for (const path of notices) {
  const stat = lstatSync(path)
  assert(stat.isFile() && stat.nlink === 1 && stat.size > 0, path)
}
mkdirSync('dist/licenses')
for (const path of notices) copyFileSync(path, 'dist/' + path, constants.COPYFILE_EXCL)
