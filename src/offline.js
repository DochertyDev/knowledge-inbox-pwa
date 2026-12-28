// Run independently of the app's module graph so a failed import can still
// show retry instructions and watch for a safely installed replacement.
const $ = id => document.getElementById(id)
$('repair').textContent = ''
$('ready').textContent = 'Preparing offline access…'
let failed = false
function incomplete() {
  $('ready').textContent = 'Offline access unconfirmed'
  $('repair').textContent = (failed ? 'Inbox couldn’t start.' : 'Offline cache incomplete.') +
    ($('update').textContent ? '' : ' Finish saving in all tabs and let transfers complete. Reconnect and reload to retry.')
}
$('app-script').addEventListener('error',()=>{
  failed = true
  $('load-status').textContent = ''
  $('list').setAttribute('aria-busy','false')
  incomplete()
})

function watchUpdates(registration) {
  // A worker is ready to replace this shell only after installation succeeds.
  function sync() {
    const waiting = registration.waiting
    $('update').textContent = waiting && registration.active
      ? 'Update ready. Finish saving and let transfers complete. Close all Inbox tabs and installed windows, then reopen Inbox.'
      : ''
    if ($('repair').textContent) incomplete()
    waiting?.addEventListener('statechange',sync)
    registration.installing?.addEventListener('statechange',sync)
  }
  registration.addEventListener('updatefound',sync)
  sync()
}

async function readiness() {
  // A failed install can leave serviceWorker.ready pending indefinitely.
  const waiting = setTimeout(incomplete,15000)
  try {
    await navigator.serviceWorker.register('./sw.js')
    const registration = await navigator.serviceWorker.ready
    watchUpdates(registration)
    const channel = new MessageChannel()
    channel.port1.onmessage = e=>{
      clearTimeout(waiting)
      if (e.data && !failed) {
        $('ready').textContent = 'App cached offline'
        $('repair').textContent = ''
      } else incomplete()
    }
    registration.active.postMessage('ready',[channel.port2])
  } catch {
    clearTimeout(waiting)
    incomplete()
  }
}

readiness()
