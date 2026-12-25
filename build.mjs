import {mkdirSync,readFileSync,writeFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
const files = 'index.html styles.css local.css app.js store.js archive.js share.js ui.js favicon.svg icon192.png icon512.png apple-touch-icon.png manifest.webmanifest'.split(' ')
const worker = readFileSync('src/sw.js','utf8')
const hash = createHash('sha256').update(worker)
mkdirSync('dist',{recursive:true})
for (const file of files) {
  let bytes = readFileSync('src/'+file)
  if (file === 'index.html') {
    const sprite = readFileSync('src/icons.svg','utf8').replace('<svg ', '<svg class="sprite" aria-hidden="true" ')
    const scenes = readFileSync('src/scenes.svg','utf8')
    bytes = bytes.toString().replace('<body>',()=>'<body>'+sprite+scenes)
  }
  hash.update(file).update(bytes)
  writeFileSync('dist/'+file,bytes)
}
writeFileSync('dist/sw.js',worker.replace('__FILES__',JSON.stringify(files)).replace('__VERSION__',hash.digest('hex')))
