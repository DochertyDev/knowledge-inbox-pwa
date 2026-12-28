export {landscapes} from './share.js'
import {webLink, landscapes} from './share.js'
import {planArchives, pack, unpackArchive, digest} from './archive.js'

const MiB = 1024 ** 2
const maxFiles = 5, maxBytes = 10*MiB
const name = 'knowledge-inbox:' + new URL('.', import.meta.url).pathname
let connection

export function openDatabase() {
  if (connection) return connection
  const attempt = new Promise((resolve, reject) => {
    const request = indexedDB.open(name, 3)
    request.onupgradeneeded = ({oldVersion}) => {
      if (oldVersion < 1) request.result.createObjectStore('captures', {keyPath:'id'})
      if (oldVersion < 2) request.transaction.objectStore('captures').createIndex('created','created')
      if (oldVersion < 3) {
        // Move existing blobs atomically, one capture at a time. Keep the
        // created index and revision tokens unchanged across the upgrade.
        const attachments = request.result.createObjectStore('attachments')
        const scan = request.transaction.objectStore('captures').openCursor()
        scan.onsuccess = ()=>{
          const cursor = scan.result
          if (!cursor) return
          const {blobs,...row} = cursor.value
          if (blobs?.length) attachments.add(blobs,row.id)
          cursor.update(row)
          cursor.continue()
        }
      }
    }
    // A second open can queue behind a blocked upgrade without its own blocked event.
    let expired = false
    const timeout = setTimeout(() => {
      expired = true
      reject(new DOMException('Storage did not respond.', 'TimeoutError'))
    }, 15000)
    request.onblocked = () => {
      clearTimeout(timeout)
      expired = true
      reject(new DOMException('Close other Inbox tabs and retry.', 'BlockedError'))
    }
    request.onerror = () => { clearTimeout(timeout); reject(request.error) }
    request.onsuccess = () => {
      const db = request.result
      clearTimeout(timeout)
      if (expired) return db.close()
      const forget = () => { if (connection === attempt) connection = null }
      db.onclose = forget
      db.onversionchange = () => { db.close(); forget() }
      resolve(db)
    }
  })
  connection = attempt
  attempt.catch(() => { if (connection === attempt) connection = null })
  return attempt
}

// A failed read can also leave a resolved promise pointing at a closed database.
export async function reopen() {
  const previous = connection
  connection = null
  if (previous) (await previous).close()
  return openDatabase()
}

// Schedule only IndexedDB operations inside the transaction. Resolve on commit.
async function transaction(mode, run) {
  const db = await openDatabase()
  return new Promise((resolve,reject) => {
    const tx = db.transaction(['captures','attachments'],mode)
    let result, failure
    tx.oncomplete = () => resolve(result)
    tx.onabort = () => reject(failure || tx.error || Error('Write interrupted. No changes made.'))
    function abort(error) { failure = error; tx.abort() }
    try { run(tx.objectStore('captures'), value => result = value, abort) }
    catch (error) { abort(error) }
  })
}

function attachments(store) {
  return store.transaction.objectStore('attachments')
}

// Keep metadata and bytes in the same transaction, including on restore.
function writeCapture(store,{blobs,...row},insert=false) {
  if (insert) store.add(row)
  else store.put(row)
  if (blobs.length) attachments(store).put(blobs,row.id)
  else if (!insert) attachments(store).delete(row.id)
}

function withFiles(store,row,done) {
  if (!row) return done()
  if (!row.files.length) return done({...row,blobs:[]})
  const read = attachments(store).get(row.id)
  read.onsuccess = ()=>done({...row,blobs:read.result})
}

export function list(includeFiles=false) {
  return transaction('readonly',(store,done) => {
    // Index order is (created, primary key), including timestamp ties.
    const request = store.index('created').getAll()
    request.onsuccess = ()=>{
      const rows = request.result.reverse()
      if (includeFiles) rows.forEach((row,i)=>withFiles(store,row,full=>rows[i]=full))
      done(rows)
    }
  })
}

export function displayTitle(row) {
  return row.title || (row.original.trim() ? '' : row.files[0].name)
}

export function matchingFiles(row,query) {
  const q = query.trim().toLowerCase()
  return q ? (row.files || []).filter(file=>file.name.toLowerCase().includes(q)) : []
}

export function search(rows,query) {
  const q = query.trim().toLowerCase()
  return rows.filter(r => [r.title || '',r.original,r.note || '',...(r.categories || [])]
    .some(v => v.toLowerCase().includes(q)) || matchingFiles(r,q).length)
}

function check(ok) {
  if (!ok) throw Error('Invalid or unsupported backup or capture.')
}

export function hasContent(original,files) {
  return !!original.trim() || files.length > 0
}

// Keep the six numeric IDs and Automatic hash pool stable. Older readers
// ignore landscapeArt and symbolArt and can still show an Automatic cover for those rows.
export const scenes = ['coast','alpine','forest','dunes','moon','isles']
export const hues = ['Violet','Blue','Teal','Amber','Rose']
export const symbols = {
  Star:'Star', Link2:'Link', FileText:'Document', Tag:'Tag', CalendarDays:'Calendar',
  Moon:'Moon', Sun:'Sun', Clock3:'Clock', Paperclip:'Paperclip', Database:'Database'
}
export function validArt({scene, symbolArt, landscapeArt}) {
  if (landscapeArt != null) return scene === null && symbolArt == null && landscapes.includes(landscapeArt)
  if (symbolArt == null) return scene === null || (Number.isInteger(scene) && scene >= 0 && scene < scenes.length)
  if (scene !== null || typeof symbolArt !== 'string') return false
  const parts = symbolArt.split(':')
  return parts.length === 2 && hues.includes(parts[0]) && Object.hasOwn(symbols,parts[1])
}

function normalize(row,files) {
  check(typeof row?.id === 'string' && /^[\w-]{1,128}$/.test(row.id))
  const {id, original, created} = row
  const title = row.title ?? '', note = row.note ?? ''
  check(typeof original === 'string' && hasContent(original,files) && typeof title === 'string' && typeof note === 'string')
  check(['number','string'].includes(typeof created) && Number.isFinite(new Date(created).getTime()))
  check(new Blob([title,original,note]).size <= 512*1024)
  const {starred=false, archived=false, categories=[], scene=null} = row
  check(typeof starred === 'boolean' && typeof archived === 'boolean')
  check(Array.isArray(categories) && categories.length <= 20 &&
    categories.every(value=>typeof value === 'string' && value.trim() && value.length <= 100))
  check(validArt({scene,symbolArt:row.symbolArt,landscapeArt:row.landscapeArt}))
  return {id, original, title, note, created:new Date(created).getTime(),
    starred, archived, categories:[...new Set(categories.map(value=>value.trim()))], scene,
    ...(row.landscapeArt && {landscapeArt:row.landscapeArt}),
    ...(row.symbolArt && {symbolArt:row.symbolArt})}
}

export function checkFiles(files) {
  if (files.length > maxFiles || files.reduce((n,f)=>n+f.size,0)>maxBytes)
    throw Error('Choose up to 5 files totalling at most 10 MiB.')
  for (const f of files) {
    check(typeof f.name === 'string' && f.name.length > 0 && f.name.length <= 512 && !/[\\/\x00-\x1f]/.test(f.name))
    check(Number.isSafeInteger(f.size) && f.size >= 0)
  }
}

export class DuplicateLink extends Error {
  constructor(matches) {
    super('Link already saved')
    this.matches = matches
  }
}

export function readCapture(id) {
  return transaction('readonly',(store,done)=>{
    const request = store.get(id)
    request.onsuccess = ()=>withFiles(store,request.result,done)
  })
}

export async function save(fields,files,previous,confirmedLink) {
  checkFiles(files)
  const row = normalize({...previous, ...fields, id:previous?.id ?? crypto.randomUUID(), created:previous?.created ?? Date.now()},files)
  row.revision = crypto.randomUUID()
  row.files = await Promise.all(files.map(async f => ({
    name:f.name, size:f.size, type:f.type, sha256:await digest(f)
  })))
  row.blobs = files.map(f=>f.slice(0,f.size,f.type))
  if (previous) return replace(previous,row)
  const link = row.original.trim()
  // Serialize the check and insert across tabs. Never wait for user input
  // inside the transaction. Only an explicit retry for this URL skips it.
  return transaction('readwrite',(store,done,abort)=>{
    function insert() { writeCapture(store,row,true); done(row) }
    if (confirmedLink===link || !webLink(link)) return insert()
    const request = store.index('created').getAll()
    request.onsuccess = ()=>{
      const matches = request.result.filter(r=>r.original.trim()===link).reverse()
      if (matches.length) return abort(new DuplicateLink(matches))
      try { insert() }
      catch (error) { abort(error) }
    }
  })
}

function replace(previous,row) {
  return transaction('readwrite',(store,done,abort)=>{
    const read = store.get(previous.id)
    read.onsuccess = () => {
      if (!read.result || previous.revision !== read.result.revision)
        return abort(Error('Capture changed elsewhere. Reload to see the latest copy.'))
      try {
        if (!row) {
          store.delete(previous.id)
          attachments(store).delete(previous.id)
        } else if (row.blobs) writeCapture(store,row)
        else store.put(row)
        done(row)
      } catch (error) { abort(error) }
    }
  })
}
// A quick action keeps the original files and participates in revision checks.
export function toggle(previous,field) {
  check(['starred','archived'].includes(field))
  const {blobs,...metadata} = previous
  return replace(previous,{...metadata,[field]:!previous[field],revision:crypto.randomUUID()})
}

export class SelectionConflict extends Error {}

// One transaction for the whole selection. Even a late conflict rolls back
// earlier writes. Keep blobs and metadata intact and skip unchanged records.
export function organize(selection,action,name) {
  check(['archive','restore','add','remove'].includes(action))
  const patches = new Map()
  for (const row of selection) {
    let patch
    if (action==='archive' || action==='restore') {
      const archived = action==='archive'
      if (!!row.archived===archived) continue
      patch = {archived}
    } else {
      check(name && name===name.trim() && name.length<=100)
      const categories = row.categories || []
      if (categories.includes(name)===(action==='add')) continue
      if (action==='add' && categories.length>=20)
        throw Error('A capture already has 20 categories.')
      patch = {categories:action==='add' ? [...categories,name] : categories.filter(n=>n!==name)}
    }
    patches.set(row.id,{...patch,revision:crypto.randomUUID()})
  }
  return transaction('readwrite',(store,done,abort)=>{
    const changed = new Map()
    for (const row of selection) {
      const read = store.get(row.id)
      read.onsuccess = ()=>{
        const stored = read.result
        if (!stored || row.revision!==stored.revision || !!stored.archived!==!!row.archived)
          return abort(new SelectionConflict('Capture changed elsewhere. Reload to see the latest copy.'))
        if (!patches.has(row.id)) return
        const updated = {...stored,...patches.get(row.id)}
        changed.set(row.id,updated)
        try { store.put(updated) }
        catch (error) { abort(error) }
      }
    }
    done(changed)
  })
}

export const remove = previous => replace(previous,null)

async function backupRows() {
  return (await list()).map(({revision,...data})=>data)
}

export async function planBackup() {
  return planArchives(await backupRows())
}

// Keep the metadata snapshot across downloads. Read one capture at a time
// and let pack verify its bytes against the snapshot before releasing a TAR.
export async function backup(full,captures) {
  captures ??= await backupRows()
  if (!full) {
    const json = new Blob([JSON.stringify({version:4,captures})], {type:'application/json'})
    if (json.size > 64*MiB) throw Error('JSON exceeds the 64 MiB restore limit.')
    return json
  }
  let current
  return pack({version:5,captures},async(id,index)=>{
    if (current?.id!==id) current = await readCapture(id)
    return current?.blobs?.[index]
  })
}

// Match each local file at most once, including duplicate names in a backup.
// Only append to the current IndexedDB record, never copy backup fields over it.
function recover(local, row, stats) {
  const unmatched = local.files.slice()
  const localNames = new Set(local.files.map(f=>f.name))
  const before = local.files.length
  const conflicts = stats.conflicts.length
  let size = local.files.reduce((sum,file)=>sum+file.size,0)
  for (const [i,file] of row.files.entries()) {
    const match = unmatched.findIndex(f=>f.name===file.name && f.sha256===file.sha256)
    if (match !== -1) {
      unmatched.splice(match,1)
      continue
    }
    const blob = row.blobs[i]
    let reason
    if (local.created !== row.created) reason = 'Different capture date'
    else if (localNames.has(file.name)) reason = 'Filename already in use'
    else if (local.files.length >= maxFiles || size+file.size > maxBytes) reason = 'Attachment limit reached'
    if (reason) {
      stats.conflicts.push({local,name:file.name,blob,reason})
      continue
    }
    local.files.push(file)
    local.blobs.push(blob)
    size += file.size
    stats.recovered++
  }
  if (local.files.length !== before) {
    local.revision = crypto.randomUUID()
    return true
  }
  if (stats.conflicts.length === conflicts) stats.skipped++
  return false
}

export async function restore(file) {
  check(file.size <= 64*MiB)
  const full = !/\.json$/i.test(file.name)
  const {manifest,parts} = full ? await unpackArchive(file) :
    {manifest:JSON.parse(await file.text())}
  check(manifest?.version === (full ? 5 : 4) && Array.isArray(manifest.captures))
  const rows = manifest.captures.map(raw=>{
    check(raw && Array.isArray(raw.files ?? []))
    const row = normalize(raw,raw.files ?? [])
    checkFiles(raw.files ?? [])
    const files = (raw.files ?? []).map(({name,size,type,sha256})=>{
      check(type == null || (typeof type === 'string' && type.length <= 255))
      check(!full || (typeof sha256 === 'string' && /^[a-f0-9]{64}$/.test(sha256)))
      return {name,size,type:type ?? '',sha256}
    })
    return {...row,revision:crypto.randomUUID(),files:full ? files : [],blobs:parts?.get(raw) ?? []}
  })
  return transaction('readwrite',(store,done,abort)=>{
    const stats = {added:0,skipped:0,recovered:0,conflicts:[]}
    const keys = store.getAllKeys()
    keys.onsuccess = () => {
      try {
        const existing = new Set(keys.result)
        const seen = new Set()
        for (const row of rows) {
          // JSON has metadata only. Leave file-only IDs available for TAR recovery.
          if (!hasContent(row.original,row.files)) { stats.skipped++; continue }
          if (seen.has(row.id)) {
            // Legacy JSON can repeat IDs. Ambiguous full archives must roll back.
            check(!full)
            stats.skipped++
            continue
          }
          seen.add(row.id)
          if (!existing.has(row.id)) {
            writeCapture(store,row,true)
            stats.added++
          } else if (!row.files.length) stats.skipped++
          else {
            const read = store.get(row.id)
            read.onsuccess = () => withFiles(store,read.result,local=>{
              try {
                if (recover(local,row,stats)) writeCapture(store,local)
              } catch (error) { abort(error) }
            })
          }
        }
        done(stats)
      } catch (error) { abort(error) }
    }
  })
}
