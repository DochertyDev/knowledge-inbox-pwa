import {mkdirSync,readFileSync,writeFileSync} from 'node:fs'
import {landscapes} from './src/share.js'
import {createHash} from 'node:crypto'
// Scope each illustration's gradient to avoid collisions in the inline sprite.
const gallery = landscapes.map(name=>{
  const art = readFileSync('src/gallery/'+name+'.svg','utf8')
  return art.replace('<svg xmlns="http://www.w3.org/2000/svg"', '<symbol id="gallery-'+name+'" preserveAspectRatio="xMidYMid slice"')
    .replace('</svg>','</symbol>').replaceAll('sky','sky-'+name)
}).join('')
const files = 'index.html styles.css local.css offline.js app.js store.js archive.js share.js ui.js favicon.svg icon192.png icon512.png apple-touch-icon.png manifest.webmanifest'.split(' ')
const integrity = []
const worker = readFileSync('src/sw.js','utf8')
const hash = createHash('sha256').update(worker)
mkdirSync('dist',{recursive:true})
for (const file of files) {
  let bytes = readFileSync('src/'+file)
  if (file === 'index.html') {
    const sprite = readFileSync('src/icons.svg','utf8').replace('<svg ', '<svg class="sprite" aria-hidden="true" ')
    const scenes = readFileSync('src/scenes.svg','utf8').replace('</svg>',()=>gallery+'</svg>')
    bytes = bytes.toString().replace('<body>',()=>'<body>'+sprite+scenes)
  }
  integrity.push('sha256-'+createHash('sha256').update(bytes).digest('base64'))
  hash.update(file).update(bytes)
  writeFileSync('dist/'+file,bytes)
}
writeFileSync('dist/sw.js',worker.replace('__FILES__',JSON.stringify(files))
  .replace('__INTEGRITY__',JSON.stringify(integrity)).replace('__VERSION__',hash.digest('hex')))
