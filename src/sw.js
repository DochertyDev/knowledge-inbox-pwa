const base = self.registration.scope
const prefix = 'inbox:' + base + '|'
const version = prefix + '__VERSION__'
// Static hosts can redirect index.html to the canonical directory. Fetch
// that directory directly, retaining strict redirect checks for all assets.
const shell = __FILES__.map(path=>path === 'index.html' ? base : new URL(path,base).href)
// Pin even a single cache miss to this build, including during a rolling deploy.
const integrity = __INTEGRITY__
// Integrity pins bytes, but a module served as text/plain still cannot run.
// Apply the same checks to downloads, existing entries and the final audit.
const types = {
  html:['text/html'],
  js:['text/javascript','application/javascript','text/ecmascript','application/ecmascript'],
  css:['text/css'],
  png:['image/png'],
  svg:['image/svg+xml'],
  webmanifest:['application/manifest+json','application/json']
}
function usable(url,response) {
  if (response?.status !== 200) return false
  const kind = url === base ? 'html' : url.split('.').pop()
  const type = response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()
  return types[kind]?.includes(type)
}
async function download(url) {
  const response = await fetch(url,{
    integrity:integrity[shell.indexOf(url)], signal:AbortSignal.timeout(10000),
    referrer:'',referrerPolicy:'no-referrer',cache:'reload',redirect:'error'
  })
  if (!usable(url,response)) throw Error('Offline asset unavailable')
  return response
}
self.addEventListener('install',event=>event.waitUntil((async()=>{
  const cache = await caches.open(version)
  await Promise.all(shell.map(async url=>cache.put(url,await download(url))))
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
  event.respondWith((async()=>{
    const cache = await caches.open(version)
    const hit = await cache.match(key)
    if (usable(key,hit)) return hit
    try {
      const response = await download(key)
      // A full cache needn't block online access to a verified module.
      await cache.put(key,response.clone()).catch(()=>{})
      return response
    } catch (error) {
      if (key !== base) throw error
      return new Response('Inbox couldn’t start. Finish saving and let transfers complete. Close all Inbox tabs and installed windows, then reopen online.',{
        status:503,headers:{'Content-Type':'text/plain; charset=utf-8'}
      })
    }
  })())
})
async function repair() {
  const cache = await caches.open(version)
  // Include assets that this page never requests. Only fill gaps, once.
  await Promise.all(shell.map(async url=>{
    if (!usable(url,await cache.match(url))) await cache.put(url,await download(url))
  }))
  const assets = await Promise.all(shell.map(url=>cache.match(url)))
  return assets.every((response,i)=>usable(shell[i],response))
}
self.addEventListener('message',event=>{
  if (event.data === 'ready') event.waitUntil(
    repair().catch(()=>false).then(ready=>event.ports[0].postMessage(ready))
  )
})
