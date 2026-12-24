const base = self.registration.scope
const prefix = 'inbox:' + base + '|'
const version = prefix + '__VERSION__'
// Static hosts can redirect index.html to the canonical directory. Fetch
// that directory directly, retaining strict redirect checks for all assets.
const shell = __FILES__.map(path=>path === 'index.html' ? base : new URL(path,base).href)
self.addEventListener('install',event=>event.waitUntil((async()=>{
  const cache = await caches.open(version)
  await Promise.all(shell.map(async url=>{
    const response = await fetch(url,{referrer:'',referrerPolicy:'no-referrer',cache:'reload',redirect:'error'})
    if (!response.ok) throw Error('Offline asset unavailable')
    await cache.put(url,response)
  }))
})()))
// Let existing clients finish on their own version before retiring its assets.
self.addEventListener('activate',event=>event.waitUntil((async()=>{
  for (const key of await caches.keys())
    if (key.startsWith(prefix) && key !== version) await caches.delete(key)
  await self.clients.claim()
})()))
self.addEventListener('fetch',event=>{
  const {url,method} = event.request
  const key = url === base+'index.html' ? base : url
  if (method !== 'GET' || !shell.includes(key)) return
  event.respondWith(caches.open(version).then(async cache=>await cache.match(key) || fetch(key)))
})
self.addEventListener('message',event=>{
  if (event.data === 'ready') event.waitUntil((async()=>{
    const cache = await caches.open(version)
    const assets = await Promise.all(shell.map(url=>cache.match(url)))
    event.ports[0].postMessage(assets.every(Boolean))
  })())
})
