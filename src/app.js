import {node,icon,stamp,resultTitle,passage} from './ui.js'
import {webLink,readerLink,proseLinks} from './share.js'
import * as db from './store.js'

const $ = id => document.getElementById(id)
const wide = matchMedia('(min-width:60rem)')
function label(r) {
  const title = db.displayTitle(r)
  if (title) return title
  const url=webLink(r.original)
  if (url) return url.host+(url.pathname==='/'?'':url.pathname)
  const text=r.original.trim().replace(/\s+/g,' ')
  return text.length>90 ? text.slice(0,89)+'…' : text
}
const message = e => e.name === 'QuotaExceededError' ?
  'Storage full. Free space and try again. No changes made.' : e.message
let rows = [], current, editing, files = [], panel = wide.matches ? 'browse' : 'quick', busy = false
let loaded = false
let timer
function notify(text,error=false) {
  $('notice').hidden = false
  $('notice').textContent = text
  clearTimeout(timer)
  if (!error) timer = setTimeout(()=> $('notice').hidden=true,2200)
}
const {scenes,landscapes,hues,symbols} = db
const artChoice = row => row?.landscapeArt ?? row?.symbolArt ?? row?.scene ?? null
function artFields(choice) {
  // Clear the previous selection when editing across cover types.
  const fields = {scene:null,symbolArt:null,landscapeArt:null}
  if (landscapes.includes(choice)) fields.landscapeArt = choice
  else if (typeof choice==='string') fields.symbolArt = choice
  else fields.scene = choice
  return fields
}
let quickDismissed = false
let scene = null, starred = false, view = 'inbox', category = ''
const systemDark = matchMedia('(prefers-color-scheme: dark)')
const decorations = ['desktopArt','mobileArt','intensity','pill']
const prefs = ['theme','accent','layout',...decorations]
for (const option of $('desktopArt').options) $('mobileArt').append(option.cloneNode(true))
const preferenceKey = 'inbox-ui:' + new URL('.',import.meta.url).pathname
function appearance() {
  const root = document.documentElement.dataset
  root.theme = $('theme').value==='system' ? (systemDark.matches?'dark':'light') : $('theme').value
  root.accent = $('accent').value
  const art = $(wide.matches?'desktopArt':'mobileArt').value
  root.art = art==='auto' ? (wide.matches?'orbit':'coast') : art
  root.pill = $('pill').value
  root.detail = root.art==='off' ? 'off' : $('intensity').value
  $('list').dataset.layout = $('layout').value
  const sceneArt = root.art==='contour' ? 'coast' : root.art
  for (const frame of document.querySelectorAll('.ornament')) {
    const kind = wide.matches && frame.closest('header') && sceneArt==='coast' ? 'panorama' : sceneArt
    frame.replaceChildren()
    if (kind!=='off') frame.append($('ki-'+kind).content.cloneNode(true))
  }
}
function remember() {
  appearance()
  try { localStorage.setItem(preferenceKey,JSON.stringify(Object.fromEntries(prefs.map(k=>[k,$(k).value])))) }
  catch { notify('Appearance will reset on reload.') }
}
try {
  const saved = JSON.parse(localStorage.getItem(preferenceKey))
  for (const k of prefs) {
    // Older profiles used one artwork choice for both breakpoints.
    const value = saved?.[k] ?? (k==='desktopArt' || k==='mobileArt' ? saved?.art : undefined)
    if ([...$(k).options].some(o=>o.value===value)) $(k).value = value
  }
} catch {}
for (const k of prefs) $(k).onchange = remember
$('defaults').onclick = ()=>{
  for (const k of decorations) $(k).selectedIndex = 0
  remember()
}
$('settings').onclick = ()=>{
  $('settings').focus()
  $('appearance').showModal()
}
$('shortcuts').onclick = ()=>{ $('utilities').hidePopover(); $('shortcuts-help').showModal() }
systemDark.onchange = appearance

function artwork(index) {
  const svg = icon(scenes[index] ?? 'gallery-'+index)
  svg.classList.add('scene')
  return svg
}
function renderEmptyArt(empty, kind) {
  if (empty.dataset.kind === kind) return
  empty.dataset.kind = kind
  const scene = empty.querySelector('.illustration')
  if (kind === 'search') {
    scene.replaceChildren(artwork(0))
    return
  }
  const badge = node('span', null, 'emblem')
  badge.append(icon(({starred:'Star',archive:'Archive'})[kind] || 'Inbox'))
  scene.replaceChildren($('empty-sky').content.cloneNode(true), badge)
}

// Editors keep the original metadata objects alongside newly chosen Files.
// Match by identity so removing one of two same-named files keeps the right bytes.
const pendingReads = new WeakMap()
async function attachment(row,file) {
  if (file instanceof File) return file
  // Share simultaneous reads (e.g. saving several retained files), without
  // caching blobs on search results or reusing them after a revision change.
  if (!row.blobs && !pendingReads.has(row)) {
    pendingReads.set(row,db.readCapture(row.id).finally(()=>pendingReads.delete(row)))
  }
  const saved = row.blobs ? row : await pendingReads.get(row)
  if (!saved || saved.revision!==row.revision)
    throw Error('Capture changed elsewhere. Reload to see the latest copy.')
  const blob = saved.blobs[row.files.indexOf(file)]
  if (!(blob instanceof Blob)) throw Error('Unable to open file.')
  return new File([blob],file.name,{type:file.type})
}

const isImage = file=>/^image\/(png|jpeg|gif|webp|avif|bmp)$/i.test(file.type)
const thumbnails = new IntersectionObserver(entries=>{
  for (const {target,isIntersecting} of entries) if (isIntersecting) {
    thumbnails.unobserve(target)
    preview(target,target.capture)
  }
})

// Each render owns its fallback node. A late decode can only replace that node.
async function preview(fallback,row) {
  for (const file of row.files) {
    if (!fallback.isConnected) return
    if (!isImage(file)) continue
    let blob
    try { blob = await attachment(row.source || row,file) }
    catch { continue }
    if (!fallback.isConnected) return
    const url = URL.createObjectURL(blob)
    try {
      const image = new Image()
      image.alt = ''
      image.src = url
      await image.decode()
      fallback.replaceWith(image)
      return
    } catch {
      // Keep the scene while trying the next local image.
    } finally {
      URL.revokeObjectURL(url)
    }
  }
}
function cover(row,lazy=false) {
  const {scene,id='',files} = row
  if (row.landscapeArt) return artwork(row.landscapeArt)
  if (row.symbolArt) {
    const [hue,symbol] = row.symbolArt.split(':')
    const tile = node('span',null,'symbol-cover')
    tile.dataset.hue = hue
    tile.append(icon(symbol))
    return tile
  }
  const fallback = artwork(scene ?? [...id].reduce((hash,c)=>(hash*31+c.charCodeAt(0))>>>0,0)%scenes.length)
  if (scene == null && files.some(isImage)) {
    if (lazy) {
      fallback.capture = row
      thumbnails.observe(fallback)
    } else queueMicrotask(()=>preview(fallback,row))
  }
  return fallback
}
// Existing records (including bulk-added names containing commas) are atomic.
// Only free text uses the original comma-separated entry convention.
let chosen = [], knownNames = []
const categoryInput = $('category')
function typedNames() {
  const value = categoryInput.value.trim()
  if (knownNames.includes(value) || chosen.includes(value)) return [value]
  return value.split(',').map(s=>s.trim()).filter(Boolean)
}
function mergedCategories(names=typedNames()) {
  return [...new Set([...chosen,...names])]
}
function categoryProblem(names) {
  if (names.some(s=>s.length>100)) return 'Use at most 100 characters per category.'
  if (names.length>20) return 'Use up to 20 categories.'
  return ''
}
function categoryStatus(text='',invalid=false) {
  $('category-status').textContent = text
  categoryInput.setAttribute('aria-invalid',invalid)
}
function categoryButton(name,action) {
  const button = node('button',name,'badge')
  button.type = 'button'
  button.setAttribute('aria-label',action+' '+name)
  return button
}
function suggestCategories() {
  const value = categoryInput.value.trim()
  const query = value.toLowerCase()
  const matches = knownNames.filter(n=>!chosen.includes(n) && n.toLowerCase().includes(query))
  const exact = matches.indexOf(value)
  if (exact>0) matches.unshift(...matches.splice(exact,1))
  $('category-options').replaceChildren(...matches.slice(0,5).map(name=>{
    const button = categoryButton(name,'Add category')
    button.onclick = ()=>addNames([name])
    return button
  }))
}
function paintCategories() {
  $('chosen').replaceChildren(...chosen.map(name=>{
    const button = categoryButton(name,'Remove category')
    button.append(icon('X'))
    button.onclick = ()=>{
      chosen = chosen.filter(n=>n!==name)
      paintCategories()
      categoryInput.focus()
      rememberDraft()
    }
    return button
  }))
  updateCategoryInput()
}
function addNames(names) {
  const next = mergedCategories(names)
  const problem = !names.length ? 'Enter a category name.' : categoryProblem(next)
  categoryInput.focus()
  if (problem) {
    categoryStatus(problem,true)
    return
  }
  const duplicate = next.length < chosen.length + names.length
  chosen = next
  categoryInput.value = ''
  paintCategories()
  if (duplicate) categoryStatus('Skipped categories already added.')
  rememberDraft()
}
// Until the first successful read, a comma may belong to a saved name.
function needsSavedNames() {
  return !loaded && categoryInput.value.includes(',')
}
function addTypedNames() {
  if (needsSavedNames()) {
    categoryInput.focus()
    categoryStatus('Wait for the inbox to load or choose Retry before adding names with commas.')
    return
  }
  addNames(typedNames())
}
$('add-category').onclick = addTypedNames
function updateCategoryInput() {
  if (needsSavedNames()) return categoryStatus()
  const problem = categoryProblem(mergedCategories())
  categoryStatus(problem,!!problem)
  suggestCategories()
}
categoryInput.oninput = updateCategoryInput
function composing(e) {
  // Some IMEs send key code 229 at the boundaries of composition.
  return e.isComposing || e.keyCode===229
}
categoryInput.onkeydown = e=>{
  if (composing(e) || e.ctrlKey || e.metaKey || e.altKey) return
  if (e.key==='Enter') {
    e.preventDefault()
    addTypedNames()
  } else if (e.key==='ArrowDown' && $('category-options').firstChild) {
    e.preventDefault()
    $('category-options').firstChild.focus()
  }
}
$('category-options').onkeydown = e=>{
  if (composing(e) || !['Escape','ArrowUp','ArrowDown'].includes(e.key)) return
  e.stopPropagation()
  e.preventDefault()
  if (e.key==='Escape') categoryInput.focus()
  else if (e.key==='ArrowUp') (e.target.previousElementSibling || categoryInput).focus()
  else (e.target.nextElementSibling || categoryInput).focus()
}

const draftKey = 'inbox-draft-v1:' + new URL('.',import.meta.url).pathname
const draftFields = ['original','title','note','category']
let missing = [], restored = false, storageError = ''

function draftStatus() {
  const dirty = !editing && hasChanges()
  $('draft-status').hidden = !!editing || (!dirty && !storageError)
  $('clear-draft').hidden = !dirty
  $('omit-files').hidden = !missing.length
  const status = []
  if (restored) status.push('Draft restored.')
  if (missing.length) status.push('Reselect with the paperclip: '+missing.map(f=>f.name).join(', ')+'.')
  else if (files.length) status.push('After reload, reselect your files.')
  if (storageError) status.push(storageError)
  const text = status.join(' ') || 'Draft kept in this tab.'
  if ($('draft-message').textContent!==text) $('draft-message').textContent = text
}

function draftStorageUpdated() {
  storageError = ''
  $('draft-warning').textContent = ''
}

function forgetDraft() {
  restored = false
  try {
    sessionStorage.removeItem(draftKey)
  } catch {
    try {
      sessionStorage.setItem(draftKey,'')
    } catch {
      // Save and discard can hide the composer and replace transient notices.
      storageError = ''
      $('draft-warning').textContent = 'Tab storage unavailable. An older draft may return on reload. If it does, choose Clear draft before saving again.'
      return
    }
  }
  draftStorageUpdated()
}

function rememberDraft() {
  if (editing) return
  if (!hasChanges()) forgetDraft()
  else {
    const draft = Object.fromEntries(draftFields.map(k=>[k,$(k).value]))
    // Keep the v1 string readable by older clients alongside exact chip boundaries.
    if (chosen.length) {
      draft.chosen = chosen
      draft.category = chosen.join(', ') + ', ' + draft.category
    }
    draft.starred = starred
    Object.assign(draft,artFields(scene))
    draft.files = files.map(({name,size})=>({name,size})).concat(missing)
    try {
      sessionStorage.setItem(draftKey,JSON.stringify(draft))
      draftStorageUpdated()
    } catch {
      // Don't restore an earlier, incomplete version after a failed overwrite.
      forgetDraft()
      storageError ||= 'Tab storage unavailable. Reloading will lose this draft.'
    }
  }
  draftStatus()
}

function restoreDraft() {
  let raw
  try {
    raw = sessionStorage.getItem(draftKey)
  } catch {
    storageError = 'Tab storage unavailable. Reloading will lose unsaved changes.'
    draftStatus()
    return
  }
  if (!raw) return
  // A newly opened tab can receive a copy of its opener's session storage.
  if (window.opener && performance.getEntriesByType('navigation')[0]?.type==='navigate') {
    forgetDraft()
    draftStatus()
    return
  }
  try {
    const d = JSON.parse(raw)
    if (!draftFields.every(k=>typeof d[k]==='string') || typeof d.starred!=='boolean' ||
        !db.validArt(d) ||
        !Array.isArray(d.files)) throw Error()
    db.checkFiles(d.files)
    if (d.chosen !== undefined) {
      if (!Array.isArray(d.chosen) || !d.chosen.length || !d.chosen.every(n=>typeof n==='string' && n.trim()===n && n) ||
          categoryProblem(d.chosen) || !d.category.startsWith(d.chosen.join(', ')+', ')) throw Error()
      chosen = [...new Set(d.chosen)]
      d.category = d.category.slice(d.chosen.join(', ').length+2)
    }
    for (const k of draftFields) $(k).value = d[k]
    paintCategories()
    starred = d.starred
    scene = artChoice(d)
    missing = d.files
    for (const k of ['category','note']) if (d[k] || (k==='category' && chosen.length)) {
      $(k+'-field').hidden = false
      $('toggle-'+k).setAttribute('aria-expanded','true')
    }
    panel = 'quick'
    restored = true
    paintDraft()
  } catch {
    forgetDraft()
    storageError ||= 'Could not recover this draft. Please start again.'
  }
  draftStatus()
}

$('capture').oninput = e=>{
  if (e.target.id!=='attachments') rememberDraft()
}
$('clear-draft').onclick = ()=>{
  if (busy || !confirm('Clear this draft and any selected files?')) return
  forgetDraft()
  reset()
  $('original').focus()
}
$('omit-files').onclick = ()=>{
  missing = []
  updateSave()
  rememberDraft()
}

function updateSave() {
  $('save').disabled = !loaded || missing.length>0 || !db.hasContent($('original').value,files)
}
function draftCover(choice) {
  return cover({...artFields(choice),id:editing?.id,files:files.slice(),source:editing})
}
function paintDraft() {
  $('draft-icon').replaceChildren(draftCover(scene))
  $('favorite').setAttribute('aria-pressed',starred)
  paintOriginal()
}
function paintOriginal() {
  updateSave()
  const url = webLink($('original').value)
  $('preview').hidden = !url
  $('host').textContent = url?.host || ''
}
let pendingScene = null
function chooseScene(index) {
  pendingScene = index
  $('art-preview').replaceChildren(draftCover(index))
  const [hue,symbol] = typeof index==='string' && index.includes(':') ? index.split(':') : []
  $('art-caption').textContent = 'Preview · ' + (symbol ? hue+' '+symbols[symbol] : scenes[index] ?? index ?? 'Automatic')
  for (const b of $('art-hues').children) b.setAttribute('aria-pressed',b.value===hue)
  for (const b of $('art-symbols').children) {
    b.dataset.hue = hue ?? hues[0]
    b.setAttribute('aria-pressed',b.value===symbol)
  }
  $('art-auto').setAttribute('aria-pressed',index===null)
  for (const b of $('art-gallery').children) b.setAttribute('aria-pressed',b.value===String(index))
}
$('apply-art').onclick = ()=>{
  scene = pendingScene
  rememberDraft()
  paintDraft()
  $('art-picker').close()
}
function expandGallery(expanded) {
  $('art-more').setAttribute('aria-expanded',expanded)
  $('art-more').textContent = expanded ? 'Show fewer landscapes' : 'Show 18 more landscapes'
  for (const button of $('art-gallery').children) button.hidden = !expanded && landscapes.includes(button.value)
}
$('art-more').onclick = ()=>expandGallery($('art-more').getAttribute('aria-expanded')!=='true')
for (const name of [...scenes,...landscapes]) {
  const index = scenes.includes(name) ? scenes.indexOf(name) : name
  const button = node('button')
  button.value = index
  button.setAttribute('aria-label',name)
  button.append(artwork(index))
  button.onclick = ()=>chooseScene(index)
  $('art-gallery').append(button)
}
for (const hue of hues) {
  const button = node('button')
  button.dataset.hue = button.value = hue
  button.setAttribute('aria-label',hue)
  button.append(icon('Check'))
  button.onclick = ()=>chooseScene(hue+':'+($('art-symbols').querySelector('[aria-pressed=true]')?.value ?? 'Star'))
  $('art-hues').append(button)
}
for (const [symbol,label] of Object.entries(symbols)) {
  const button = node('button')
  button.value = symbol
  button.setAttribute('aria-label',label)
  button.append(icon(symbol))
  button.onclick = ()=>chooseScene(button.dataset.hue+':'+symbol)
  $('art-symbols').append(button)
}
$('art-auto').onclick = ()=>chooseScene(null)
$('cancel-art').onclick = $('dismiss-art').onclick = ()=>$('art-picker').close()
$('art-picker').onclose = ()=>{
  if ($('art-picker').open) return
  pendingScene = null
  $('art-preview').replaceChildren()
}
$('draft-icon').onclick = ()=>{
  expandGallery(landscapes.includes(scene))
  chooseScene(scene)
  $('art-picker').querySelector('.art-options').scrollTop = 0
  $('draft-icon').focus()
  $('art-picker').showModal()
}
$('favorite').onclick = ()=>{ starred = !starred; paintDraft(); rememberDraft() }
$('original').oninput = paintOriginal

function layout() {
  const recent = !wide.matches && panel==='quick' && !editing
  $('browse').hidden = !wide.matches && panel!=='browse' && !recent
  $('library-head').hidden = recent
  $('move-feedback').hidden = !!editing || !$('move-status').textContent
  $('recent').hidden = !recent
  $('quick').hidden = panel!=='quick' && !(wide.matches && panel==='browse' && !current && !quickDismissed)
  $('detail').hidden = !current || panel==='quick' || (!wide.matches && panel!=='detail')
  const statusParent = recent ? $('recent') : $('ready-home')
  if ($('ready').parentElement!==statusParent) statusParent.append($('ready'))
  const fromRecent = panel==='detail' && origin?.panel==='quick'
  const dockView = panel==='quick' || fromRecent ? 'quick' : view==='starred' ? 'starred' : 'inbox'
  for (const a of document.querySelectorAll('[data-view],[data-scope]')) {
    const target = a.dataset.view || a.dataset.scope
    const selected = a.closest('.dock') ? dockView : view
    if (target===selected) a.setAttribute('aria-current','page')
    else a.removeAttribute('aria-current')
  }
  const names = {inbox:'Inbox',starred:'Starred',archive:'Archive',all:'Search'}
  $('back').lastChild.textContent = origin?.panel==='quick' ? 'Recent' : names[origin?.view || view]
  $('page-title').textContent = names[view]
  const toolbar = $('reader-toolbar')
  if (wide.matches) toolbar.prepend($('item-info'))
  else toolbar.after($('item-info'))
}
wide.onchange = ()=>{ appearance(); render() }
function inView(r,scope) {
  return scope==='all' || (scope==='archive' ? r.archived : scope==='starred' ? r.starred : !r.archived)
}
// Stored category names are trimmed and nonempty, including on import.
const uncategorized = ' '
const facets = ['type','category-choice','note-choice','date-choice']
function narrowed() {
  return $('search').value || facets.some(id=>$(id).value)
}
function filtered() {
  const notes = $('note-choice').value
  const days = Number($('date-choice').value)
  // Construct each midnight independently. DST can change the length of a day.
  const now = new Date()
  const midnight = offset=>new Date(now.getFullYear(),now.getMonth(),now.getDate()+offset).getTime()
  const start = midnight(1-days), end = midnight(1)
  const type = $('type').value
  const matches = db.search(rows,$('search').value).filter(r=>{
    if (!inView(r,view)) return false
    if (category===uncategorized) {
      if (r.categories?.length) return false
    } else if (category && !r.categories?.includes(category)) return false
    if (notes && !!r.note?.trim() !== (notes==='with')) return false
    if (days && !(r.created>=start && r.created<end)) return false
    if (type==='file') return r.files.length
    if (type==='text') return r.original.trim() && !webLink(r.original)
    if (type==='link') return webLink(r.original)
    return true
  })
  return $('sort-picker').value==='oldest' ? matches.reverse() : matches
}
// These controls change the visible list without pushing a history entry.
// Even clearing a control back to its default supersedes the saved snapshot.
const batchSize = 50
let limit = batchSize, results = []
function listChanged() {
  limit = batchSize
  pendingNavigation = null
  render()
}
function filterCategory(name) {
  category = name
  listChanged()
}
function categories() {
  const names = [...new Set(rows.flatMap(r=>r.categories || []))].sort((a,b)=>a.localeCompare(b))
  knownNames = names
  // Draft recovery can run before the saved labels are available.
  updateCategoryInput()
  $('known').replaceChildren(...names.map(n=>new Option(n,n)))
  $('categories').replaceChildren()
  $('suggestions').replaceChildren()
  $('category-choice').replaceChildren(new Option('All categories',''),new Option('Uncategorized',uncategorized))
  if (names.length) $('categories').append(node('div','Categories','category-heading'))
  // Retain the selected category when a batch edit removes its last capture.
  const categoryOption = name=>new Option('Category: '+name,name)
  if (category && category!==uncategorized && !names.includes(category)) $('category-choice').append(categoryOption(category))
  for (const name of names) {
    $('category-choice').append(categoryOption(name))
    const button = node('button')
    button.append(icon('Tag'),node('span',name,'truncate'))
    button.setAttribute('aria-pressed',category===name)
    button.onclick = ()=>filterCategory(category===name?'':name)
    $('categories').append(button)
  }
  $('category-choice').value = category
  if (!narrowed() && $('facets').hidden) {
    for (const name of names.slice(0,4)) {
      const hint = node('button',name,'hint truncate')
      hint.onclick = ()=>filterCategory(name)
      $('suggestions').append(hint)
    }
  }
  for (const id of facets) if ($(id).value) {
    const pick = node('button',$(id).selectedOptions[0].text,'applied')
    pick.setAttribute('aria-label','Remove '+pick.textContent+' filter')
    pick.append(icon('X'))
    pick.onclick = ()=>{
      $(id).value=''
      $(id).onchange()
      $($('facets').hidden ? 'expand-filters' : id).focus()
    }
    $('suggestions').append(pick)
  }
  if (narrowed()) {
    const clear = node('button','Clear all')
    clear.id = 'clear-all'
    clear.onclick = clearResults
    $('suggestions').append(clear)
  }
}
// Keep selection local to the rendered list, never in navigation or draft state.
let selectedIds = null, visible = []
function clearSelection() {
  selectedIds = null
  $('batch-category').value = ''
  $('batch-form').hidden = true
  $('categorize').setAttribute('aria-expanded','false')
  $('batch-error').textContent = ''
}
function updateSelection() {
  $('select-results').hidden = !!selectedIds || !visible.length
  $('select-results').disabled = !!editing
  $('batch').hidden = !selectedIds
  if (!selectedIds) return
  const archived = visible.filter(r=>selectedIds.has(r.id) && r.archived).length
  $('selected-count').textContent = selectedIds.size+' selected'
  $('select-visible').textContent = selectedIds.size===visible.length ? 'Clear selection' : 'Select visible'
  for (const [id,count,title] of [['batch-archive',selectedIds.size-archived,'Archive'],['batch-restore',archived,'Restore']]) {
    $(id).disabled = !count
    $(id).textContent = title+(count ? ' ('+count+')' : '')
  }
  $('categorize').disabled = !selectedIds.size
  const name = $('batch-category').value.trim()
  const has = r=>r.categories?.includes(name)
  $('batch-add').disabled = !name || name.includes(',') || !visible.some(r=>selectedIds.has(r.id) && !has(r))
  $('batch-remove').disabled = !name || !visible.some(r=>selectedIds.has(r.id) && has(r))
}
$('select-results').onclick = ()=>{
  selectedIds = new Set()
  render()
  $('select-visible').focus()
}
$('cancel-batch').onclick = ()=>{
  clearSelection()
  render()
  $('select-results').focus()
}
$('select-visible').onclick = ()=>{
  selectedIds = selectedIds.size===visible.length ? new Set() : new Set(visible.map(r=>r.id))
  for (const input of $('list').querySelectorAll('input')) input.checked = !!selectedIds.size
  updateSelection()
}
$('categorize').onclick = ()=>{
  const form = $('batch-form')
  form.hidden = !form.hidden
  $('categorize').setAttribute('aria-expanded',!form.hidden)
  if (!form.hidden) $('batch-category').focus()
}
$('batch-category').oninput = updateSelection
function applyChanges(changed) {
  rows = rows.map(r=>changed.get(r.id) || r)
  if (panel==='detail' && changed.has(current.id)) {
    current = changed.get(current.id)
    detail(current)
  }
}

// Only the latest committed move is reversible. Keep revision tokens, never
// snapshots of content or attachments. A mixed selection skips unchanged rows.
let lastMove
function offerUndo(moved) {
  lastMove = moved.map(({id,revision,archived})=>({id,revision,archived}))
  $('undo-error').textContent = ''
  $('undo').hidden = $('move-feedback').hidden = false
  const subject = moved.length===1 ? '1 capture' : moved.length+' captures'
  $('move-status').textContent = subject+(moved[0].archived?' archived':' moved to inbox')
  // Preserve the next Recent link when returning from its reader.
  if ($('recent').hidden || !document.activeElement.matches('a.result')) $('undo').focus()
}
function closeUndo(id) {
  lastMove = null
  $('move-status').textContent = ''
  $('undo-error').textContent = ''
  $('move-feedback').hidden = true
  const links = [...$('list').querySelectorAll('a.result')]
  const target = links.find(link=>link.rowId===id) || links[0] ||
    $('list').querySelector('input') || ($('quick').hidden ? $('search') : $('original'))
  target.focus()
}
$('dismiss-undo').onclick = ()=>{ if (!busy) closeUndo() }
$('undo').onclick = async()=>{
  if (busy || !lastMove || editing) return
  const [first] = lastMove
  busy = $('main').inert = $('backups').disabled = true
  $('undo-error').textContent = ''
  let changed
  try {
    changed = await db.organize(lastMove,first.archived?'restore':'archive')
  } catch (err) {
    if (err instanceof db.SelectionConflict) {
      lastMove = null
      $('undo').hidden = true
      $('undo-error').textContent = 'Cannot undo. A capture changed or was deleted. Nothing reversed.'
      try {
        rows = await db.list()
        current = rows.find(r=>r.id===current?.id)
        if (panel==='detail' && current) detail(current)
        if (panel==='detail' && !current) panel='browse'
        render()
      } catch { $('undo-error').textContent += ' Reload to refresh.' }
    } else {
      $('undo-error').textContent = 'Undo failed. '+message(err)+' Retry with Undo.'
    }
  } finally {
    busy = $('main').inert = $('backups').disabled = false
  }
  if (!changed) return $(lastMove?'undo':'dismiss-undo').focus()
  applyChanges(changed)
  if (panel==='browse' && changed.size===1) current = changed.get(first.id)
  render()
  closeUndo(first.id)
  notify(first.archived?'Archive undone':'Restore undone')
}

for (const action of ['archive','restore','add','remove']) {
  $('batch-'+action).onclick = async()=>{
    if (busy || !selectedIds?.size) return
    busy = $('main').inert = $('backups').disabled = true
    $('batch-error').textContent = ''
    let changed
    try {
      changed = await db.organize(visible.filter(r=>selectedIds.has(r.id)),action,$('batch-category').value.trim())
    } catch (err) {
      $('batch-error').textContent = 'Nothing saved. '+message(err)
    } finally {
      busy = $('main').inert = $('backups').disabled = false
    }
    if (!changed) return $('cancel-batch').focus()
    applyChanges(changed)
    clearSelection()
    render()
    if (changed.size && (action==='archive' || action==='restore')) return offerUndo([...changed.values()])
    notify(changed.size+(changed.size===1?' capture updated':' captures updated'))
    const target = $('select-results').hidden ? ($('recent').hidden?'search':'original') : 'select-results'
    $(target).focus()
  }
}

function render(restoreId) {
  if (!loaded) return layout()
  categories()
  const recent = !wide.matches && panel==='quick' && !editing
  const found = recent ? rows.filter(r=>!r.archived).slice(0,4) : filtered()
  // A changing list must never hide a draft started beside an empty result set.
  if (panel==='browse' && !$('quick').hidden && hasChanges()) panel='quick'
  if (wide.matches && panel==='detail' && !found.some(r=>r.id===current?.id)) panel='browse'
  if (panel==='browse') {
    origin = null
    current = wide.matches ? found.find(r=>r.id===current?.id) || found[0] : null
    if (current) detail(current)
  }
  layout()
  $('total').textContent = found.length + (found.length === 1 ? ' capture' : ' captures')
  for (const name of ['inbox','starred','archive']) $('count-'+name).textContent=rows.filter(r=>inView(r,name)).length
  const empty = $('empty')
  empty.hidden = !!found.length || recent
  $('load-state').hidden = !recent || !!found.length
  if (!$('load-state').hidden) $('load-status').textContent = 'No recent captures.'
  if (!empty.hidden) {
    const query = $('search').value
    const filters = facets.some(id=>$(id).value)
    const search = !!query.trim()
    const broaden = search && (view!=='all' || filters)
    const limited = search || filters
    const action = empty.querySelector('button')
    renderEmptyArt(empty, limited ? 'search' : view)
    if (limited) {
      empty.querySelector('strong').textContent = 'No matches'
      empty.querySelector('p').textContent = broaden ?
        (filters ? 'Try the same search across all captures without filters.' : 'Try the same search across all captures.') :
        search ? 'Try a shorter search or check the spelling.' : 'Try removing a filter to see more captures.'
      action.textContent = broaden ? 'Search all' : search ? 'Clear search' : 'Clear filters'
      action.onclick = broaden ? ()=>{
        clearFilters()
        $('search').value = query
        document.querySelector('[data-scope="all"]').click()
        $('search').focus()
      } : clearResults
    } else {
      const save = view==='inbox' || view==='all'
      empty.querySelector('strong').textContent = ({
        starred:'No starred captures yet',archive:'Your archive is empty',all:'No captures yet'
      })[view] || 'Your inbox is clear'
      empty.querySelector('p').textContent = view==='starred' ? 'Tap the star on a capture to find it here.' :
        view==='archive' ? 'Move finished captures here to keep them out of your inbox.' : 'Keep a link or a thought on this device.'
      action.textContent = save ? 'Quick Save' : 'View inbox'
      action.onclick = ()=>navigate(save?'quick':'browse',null,'inbox')
    }
  }
  // A newer capture in another tab can push the history target past the
  // saved batch. Only expand for a target still in the filtered results.
  if (restoreId) {
    const index = found.findIndex(r=>r.id===restoreId)
    if (index>=limit) limit = Math.ceil((index+1)/batchSize)*batchSize
  }
  results = found
  visible = found.slice(0,limit)
  if (selectedIds) {
    selectedIds = new Set(visible.filter(r=>selectedIds.has(r.id)).map(r=>r.id))
    if (!found.length || $('browse').hidden) clearSelection()
  }
  const start = $('select-results')
  const parent = recent ? $('recent') : $('total').parentElement
  if (start.parentElement!==parent) parent.append(start)
  updateSelection()
  thumbnails.disconnect()
  $('list').replaceChildren()
  appendResults(visible)
}
const moreResults = $('load-more')
moreResults.onclick = ()=>{
  if (moreResults.hidden) return
  const start = visible.length
  limit += batchSize
  visible = results.slice(0,limit)
  appendResults(visible.slice(start))
  updateSelection()
  $('list').children[start].querySelector(selectedIds?'input':'.result').focus()
}
function appendResults(batch) {
  moreResults.hidden = visible.length===results.length
  moreResults.textContent = 'Load more · '+visible.length+' of '+results.length+' shown'
  const recent = !$('recent').hidden
  const query = recent ? '' : $('search').value.trim().toLowerCase()
  for (const r of batch) {
    const row = node('div',null,'row')
    const result = node(selectedIds?'label':'a',null,'result')
    if (selectedIds) {
      const input = node('input')
      input.type = 'checkbox'
      input.setAttribute('aria-label','Select '+label(r))
      input.checked = selectedIds.has(r.id)
      input.onchange = ()=>{
        if (input.checked) selectedIds.add(r.id)
        else selectedIds.delete(r.id)
        updateSelection()
      }
      result.append(input)
    } else {
      result.rowId = r.id
      result.href = '#'
      result.onclick = e=>{e.preventDefault(); navigate('detail',r)}
      if ((editing ?? current)?.id === r.id) result.setAttribute('aria-current','true')
    }
    const url = webLink(r.original)
    const mark = node('span',null,'type-icon '+(url?'link':'text'))
    mark.append(cover(r,true))
    const copy = node('span',null,'row-copy')
    const snippet = node('span',null,'snippet')
    snippet.append(node('span',url ? url.host.replace(/^www\./,'') : r.original.trim() ? 'Note' : 'File','truncate'),stamp(r.created))
    if (r.archived) snippet.append(node('small','Archived'))
    if (r.files.length) snippet.append(icon('Paperclip'))
    if (r.categories?.length) {
      const match = !recent && category ? category : r.categories.find(n=>n.toLowerCase().includes(query))
      const badge = node('span',null,'badge')
      badge.append(node('bdi',match || r.categories[0],'truncate'))
      const more = r.categories.length-1
      if (more) {
        const count = node('span','+'+more)
        count.setAttribute('aria-hidden','true')
        badge.append(count,node('span',more+' additional '+(more===1?'category':'categories'),'sr-only'))
      }
      snippet.append(badge)
    }
    const title = label(r)
    copy.append(resultTitle(title,db.displayTitle(r) ? query : ''),snippet)
    if (query) {
      for (const {name} of db.matchingFiles(r,query)) {
        if (name !== title) copy.append(node('bdi',name,'filename'))
      }
    }
    const note = r.note?.trim() || ''
    const body = url ? '' : r.original.trim()
    const excerpt = query && (passage(note,query) || passage(body,query))
    const preview = note || (r.title ? body : '')
    if (excerpt) copy.append(excerpt)
    else if (preview) copy.append(passage(preview,''))
    result.append(mark,copy)
    row.append(result)
    $('list').append(row)
    if (selectedIds) continue
    const star = node('button',null,'icon star')
    star.rowId = r.id
    star.setAttribute('aria-label','Star '+label(r).slice(0,64))
    star.setAttribute('aria-pressed',!!r.starred)
    star.append(icon('Star'))
    star.disabled = editing?.id===r.id
    star.onclick=()=>toggle(r,'starred')
    row.append(star)
  }
}
async function toggle(r,field) {
  if (busy) return
  busy=true
  try {
    const changed = await db.toggle(r,field)
    rows=rows.map(row=>row.id===r.id?changed:row)
    // The write can finish after Tab has moved to a different row control.
    const active = document.activeElement
    const focusedId = field==='starred' && active.rowId
    const index = focusedId ? visible.findIndex(row=>row.id===focusedId) : -1
    if (field==='archived' || (current?.id===r.id && view==='starred' && origin?.panel!=='quick' && !changed.starred)) {
      returnToList(listDestination(focusedId ? undefined : r.id))
      if (field==='archived') offerUndo([changed])
    } else {
      if (current?.id===r.id) {
        current=changed
        detail(current)
      }
      render()
    }
    if (focusedId) {
      // Prefer the same capture, then the next or previous visible neighbour.
      const same = visible.findIndex(row=>row.id===focusedId)
      const slot = same>=0 ? same : Math.min(index,visible.length-1)
      const row = $('list').children[slot]
      // An adjacent capture being edited still has a link, but its star is disabled.
      const star = active.matches('.star') && row?.querySelector('.star:enabled')
      const target = star || row?.querySelector('.result') || $('empty').querySelector('button')
      target.focus()
    }
  } catch (err) { notify(message(err),true) }
  finally { busy=false }
}
$('move').onclick=()=>toggle(current,'archived')
$('item-star').onclick=()=>toggle(current,'starred')
$('copy').onclick=async()=>{
  try {await navigator.clipboard.writeText(current.original); notify('Copied')}
  catch {notify('Select the text to copy it manually.')}
}
$('note-choice').onchange = $('date-choice').onchange = $('type').onchange = $('sort-picker').onchange = listChanged
$('category-choice').onchange = ()=>filterCategory($('category-choice').value)
$('expand-filters').onclick = ()=>{
  $('facets').hidden=!$('facets').hidden
  $('expand-filters').setAttribute('aria-expanded',!$('facets').hidden)
  pendingNavigation = null
  render()
}
async function refresh() {
  rows = await db.list()
  render()
}
$('search').oninput = listChanged
function download(blob,name) {
  const link = node('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),60000)
}
function renderProse(container,text) {
  const content = document.createDocumentFragment()
  let offset = 0
  for (const {start,raw,url} of proseLinks(text)) {
    const link = node('a',raw)
    link.href = url.href
    link.target = '_blank'
    link.rel = 'noopener noreferrer'
    content.append(text.slice(offset,start),link)
    offset = start + raw.length
  }
  content.append(text.slice(offset))
  container.replaceChildren(content)
}

const body = $('item-original')
const disclosure = $('show-more')
function expandBody(expanded) {
  body.classList.toggle('collapsed',!expanded)
  disclosure.setAttribute('aria-expanded',String(expanded))
  disclosure.textContent = expanded ? 'Show less' : 'Show more'
}
disclosure.onclick = ()=>expandBody(body.classList.contains('collapsed'))
function revealLink(link) {
  if (body.classList.contains('collapsed') &&
      link.getBoundingClientRect().bottom > body.getBoundingClientRect().bottom) {
    expandBody(true)
    link.scrollIntoView({block:'center'})
  }
}
body.addEventListener('focusin',event=>revealLink(event.target))
function measureBody() {
  if (!body.clientHeight) return
  const style = getComputedStyle(body)
  const limit = parseFloat(style.lineHeight) * Number(style.getPropertyValue('--preview-lines'))
  disclosure.hidden = body.scrollHeight <= Math.ceil(limit)
  if (body.contains(document.activeElement)) revealLink(document.activeElement)
}
new ResizeObserver(measureBody).observe(body)

let readingId
function detail(r) {
  $('item-cover').replaceChildren(cover(r))
  $('item-category').replaceChildren(...(r.categories || []).map(name=>{
    const button = categoryButton(name,'Filter by category')
    button.onclick = ()=>navigate('browse',null,null,{filter:name})
    return button
  }))
  $('item-category').hidden=!r.categories?.length
  $('archived').hidden=!r.archived
  $('move').replaceChildren(icon(r.archived?'ArchiveRestore':'Archive'))
  $('move').title=r.archived?'Move to inbox':'Archive'
  $('move').setAttribute('aria-label',$('move').title)
  $('item-star').setAttribute('aria-pressed',!!r.starred)
  $('annotation').parentElement.hidden=!r.note?.trim()
  const url = readerLink(r.original.trim())
  $('item-original').classList.toggle('url',!!url)

  $('date').replaceChildren(stamp(r.created,true))
  $('item-title').textContent = db.displayTitle(r) || url?.hostname || 'Note'
  $('copy').hidden = !r.original.trim()
  $('copy-label').textContent = url ? 'Copy link' : 'Copy text'
  if (readingId !== r.id || body.textContent !== r.original) {
    readingId = r.id
    disclosure.hidden = true
    expandBody(false)
    if (url) body.textContent = r.original
    else renderProse(body,r.original)
    // A replacement can have the same clipped dimensions as its predecessor.
    measureBody()
  }
  renderProse($('annotation'),r.note || '')
  $('open-link').hidden = !url
  $('open-link').removeAttribute('href')
  if (url) $('open-link').href = url.href
  renderFiles(r,$('files'))
}
function renderFiles(r,container) {
  container.replaceChildren()
  r.files.forEach(f=>{
    const button = node('button',null,'secondary')
    button.append(icon('Download'),node('span',f.name,'truncate'))
    button.onclick = async ()=>{
      try { download((await attachment(r,f)).slice(0,f.size,'application/octet-stream'),f.name) }
      catch (error) { notify(message(error),true) }
    }
    container.append(button)
    if (/\.txt$/i.test(f.name) && f.size <= 256*1024) {
      const viewer = node('details')
      viewer.append(node('summary','Read text file'))
      viewer.ontoggle = async ()=>{
        if (!viewer.open || viewer.childElementCount>1) return
        const content = node('pre','Opening…')
        viewer.append(content)
        try { content.textContent = await (await attachment(r,f)).text() }
        catch { content.textContent = 'Unable to open file.' }
      }
      container.append(viewer)
    }
  })
}
function pending() {
  paintDraft()
  $('pending-files').replaceChildren()
  files.forEach((f,i)=>{
    const remove = node('button',null,'quiet')
    remove.type = 'button'
    remove.setAttribute('aria-label','Remove '+f.name)
    remove.append(icon('Paperclip'),node('span',f.name,'truncate'),icon('X'))
    remove.onclick = ()=>{files.splice(i,1); pending(); rememberDraft()}
    $('pending-files').append(remove)
  })
}
let editFiles = []
function reset(r) {
  missing = []
  editing = r
  $('capture').reset()
  for (const key of ['title','original','note']) $(key).value = r?.[key] || ''
  files = r ? r.files.slice() : []
  editFiles=files.slice()
  scene=artChoice(r)
  starred=!!r?.starred
  chosen = [...(r?.categories || [])]
  paintCategories()
  $('category-field').hidden=!r
  $('toggle-category').setAttribute('aria-expanded',!!r)
  $('quick').classList.toggle('editing',!!r)
  if (r) $('original').removeAttribute('aria-label')
  else $('original').setAttribute('aria-label','Link or text')
  $('edit-actions').hidden=!r
  $('close-composer').hidden=!!r
  if (r) $('edit-actions').append($('save'))
  else $('save-error').before($('save'))
  $('save').replaceChildren(r?'Save changes':'Save',icon(r?'Check':'ArrowRight'))
  pending()
  $('note-field').hidden = !r
  $('toggle-note').setAttribute('aria-expanded',String(!!r))
  draftStatus()
  $('quick').querySelector('h1').textContent = r ? 'Edit capture' : 'Quick Save'
  $('save-error').textContent = ''
}
function clearFilters() {
  $('search').value=''
  for (const id of facets) $(id).value=''
  category=''
}
function clearResults() {
  clearFilters()
  listChanged()
  $('search').focus()
}
function hasChanges() {
  const changedFields = ['title','original','note'].some(k=>$(k).value!==(editing?.[k] || ''))
  const changedFiles = editing ? files.length!==editing.files.length ||
    files.some((f,i)=>f!==editFiles[i]) : files.length>0
  return missing.length>0 || changedFields || changedFiles || starred!==!!editing?.starred || scene!==artChoice(editing)
      || !!categoryInput.value || chosen.length!==(editing?.categories?.length || 0)
      || chosen.some((name,i)=>name!==editing?.categories?.[i])
}
// Only opaque keys and relative positions go into browser history. Keep the
// list controls and row IDs in this tab, never the capture or editor contents.
const navigationKey = 'inbox-navigation-v1:' + new URL('.',import.meta.url).pathname
const entries = new Map()
let pendingNavigation
let entry = history.state || {key:crypto.randomUUID(),index:0}
let origin
history.scrollRestoration = 'manual'
history.replaceState(entry,'')

function snapshot(focus) {
  return {panel,view,limit,quickDismissed,category,query:$('search').value,type:$('type').value,
    notes:$('note-choice').value,days:$('date-choice').value,
    sort:$('sort-picker').value,collapsed:$('facets').hidden,
    selected:current?.id,edit:editing?.id,focus,
    y:scrollY,browse:$('browse').scrollTop,detail:$('detail').scrollTop,
    index:entry.index,origin}
}
// Desktop keeps the list interactive beside the reader and editor. On phones
// the hidden list has already lost its scroll position, so use its snapshot.
function listDestination(id) {
  if (!wide.matches) return origin || snapshot(id)
  return {...snapshot(id),panel:'browse',edit:null,origin:null}
}
function returnToList(destination) {
  restoreEntry(destination)
  rememberEntry(destination.focus)
}
function rememberEntry(focus) {
  // The loading layout is not a replacement for an unresolved reader or list.
  if (pendingNavigation) return
  const state = snapshot(focus)
  entries.delete(entry.key)
  entries.set(entry.key,state)
  // Bound retained searches and row identifiers even in long-lived tabs.
  if (entries.size>50) entries.delete(entries.keys().next().value)
}
function restoreEntry(state) {
  clearSelection()
  const find = id=>rows.find(row=>row.id===id)
  // An editor and its originating reader can both refer to a deleted row.
  while (loaded && (state.edit || state.panel==='detail') && !find(state.edit || state.selected))
    state = state.origin || {...state,panel:'browse',edit:null}
  origin = state.origin
  panel = state.panel
  quickDismissed = !!state.quickDismissed
  limit = state.limit || batchSize
  view = state.view
  category = state.category
  $('search').value = state.query
  $('type').value = state.type==='note' ? '' : state.type
  $('note-choice').value = state.type==='note' ? 'with' : state.notes || ''
  $('date-choice').value = state.days || ''
  $('sort-picker').value = state.sort
  $('facets').hidden = state.collapsed
  $('expand-filters').setAttribute('aria-expanded',!state.collapsed)
  // Traversal can precede the first read. Show the destination controls now,
  // but wait for rows before resolving IDs, restoring scroll or moving focus.
  if (!loaded) {
    pendingNavigation = state
    if (state.edit || panel==='detail') panel='browse'
    reset()
    return layout()
  }
  current = find(panel==='browse' && state.focus ? state.focus : state.selected)
  reset(find(state.edit))
  if (panel==='detail') detail(current)
  render(current?.id)
  $('browse').scrollTop = state.browse
  $('detail').scrollTop = state.detail
  window.scrollTo(0,state.y)
  if (state.focus && panel!=='detail' && !editing) {
    const links = $('list').querySelectorAll('.result')
    const link = [...links].find(a=>a.rowId===state.focus)
    const target = link || links[0] || (panel==='quick' ? $('original') : $('search'))
    target.focus({preventScroll:true})
    target.scrollIntoView({block:'nearest'})
  } else if (panel==='detail') $('edit').focus({preventScroll:true})
  else if (editing) $('title').focus()
}
function canLeave() {
  if (busy || $('duplicate').open) return false
  if (hasChanges()) {
    if (!confirm('Discard unsaved changes?')) return false
    if (!editing) forgetDraft()
  }
  return true
}
window.addEventListener('popstate',({state})=>{
  // popstate fires after traversal. Undo a denied jump without adding entries,
  // and ignore the compensating event when we arrive back at the editor.
  if (!state || state.key===entry.key) return
  if (!canLeave()) {
    history.go(entry.index-state.index)
    return
  }
  rememberEntry(entries.get(entry.key)?.focus)
  let target = entries.get(state.key)
  if (wide.matches && panel==='detail' && target?.panel==='browse' && origin?.index===state.index)
    target = listDestination(current.id)
  entry = state
  restoreEntry(target || {...snapshot(),panel:'browse',edit:null,origin:null})
})
window.addEventListener('pagehide',()=>{
  if (!entries.size) return
  rememberEntry(entries.get(entry.key)?.focus)
  try {
    sessionStorage.setItem(navigationKey,JSON.stringify([...entries]))
  } catch {} // Browsing still works in memory when storage is blocked.
})
function readNavigation() {
  // Back, Forward and pagehide need the whole tab history even if storage fails.
  try {
    const saved = new Map(JSON.parse(sessionStorage.getItem(navigationKey)))
    if (!saved.has(entry.key)) return
    for (const [key,value] of saved) entries.set(key,value)
    const state = entries.get(entry.key)
    // Reload discards edits. A recovered Quick Save draft takes priority.
    if (state && !restored) pendingNavigation = state.edit ? state.origin : state
  } catch {} // Ignore stale tab state.
}
function navigate(next,r,scope,{replace=false,dismissQuick=false,filter}={}) {
  if (busy) return
  if (next==='quick' && !r && !editing && !$('quick').hidden) {
    $('original').focus()
    return true
  }
  if (!canLeave()) return
  clearSelection()
  rememberEntry(r?.id)
  pendingNavigation = null
  const destination = r && listDestination(r.id)
  if (!replace) {
    for (const [key,state] of entries) if (state.index>entry.index) entries.delete(key)
    entry = {key:crypto.randomUUID(),index:entry.index+1}
    history.pushState(entry,'')
  }
  origin = destination
  $('notice').hidden = true
  panel = next
  quickDismissed = dismissQuick
  current = next === 'detail' ? r : null
  reset(next === 'quick' ? r : null)
  if (current) detail(r)
  if (scope || filter) limit = batchSize
  if (scope) {view=scope; clearFilters()}
  if (filter) category = filter
  render()
  $(next).scrollTop = 0
  if (!wide.matches) window.scrollTo(0,0)
  if (next === 'quick' && !editing) $('original').focus()
  if (next === 'detail') $('edit').focus({preventScroll:true})
  if (editing) $('title').focus({preventScroll:true})
  const first = filter && $('list').querySelector('.result')
  if (filter) (first || $('search')).focus()
  rememberEntry(first?.rowId)
  return true
}
for (const a of document.querySelectorAll('[data-view],.brand')) a.onclick = e=>{
  e.preventDefault()
  if (!navigate(a.dataset.view==='quick'?'quick':'browse',null,a.dataset.view==='quick'?null:a.dataset.view || 'inbox')) return
  if (a.id==='find') $('search').focus()
}
$('compose').onclick = ()=>navigate('quick')
$('back').onclick = ()=>origin ? history.go(origin.index-entry.index) : navigate('browse')
$('close-composer').onclick = ()=>navigate('browse',null,null,{dismissQuick:true})
$('cancel-edit').onclick = ()=>history.back()
for (const a of document.querySelectorAll('[data-scope]')) a.onclick=e=>{
  e.preventDefault()
  if (panel==='detail') panel='browse'
  view=a.dataset.scope
  listChanged()
}
$('toggle-category').onclick=()=>{
  $('category-field').hidden=!$('category-field').hidden
  $('toggle-category').setAttribute('aria-expanded',!$('category-field').hidden)
  if (!$('category-field').hidden) $('category').focus()
}
document.addEventListener('keydown',e=>{
  if (busy || e.defaultPrevented || composing(e) || e.altKey ||
      document.querySelector('dialog[open],:popover-open')) return
  const search = $('search')
  const canSearch = !$('browse').hidden && !$('library-head').hidden
  if (e.metaKey || e.ctrlKey) {
    if (!e.shiftKey && e.key.toLowerCase()==='k') {
      e.preventDefault()
      if (canSearch) search.focus()
      else $('find').click()
    }
    return
  }
  if (canSearch && !selectedIds && !e.shiftKey) {
    if (e.target===search && ['ArrowDown','ArrowUp','Enter'].includes(e.key)) {
      const links = $('list').querySelectorAll('a.result')
      if (!links.length) return
      e.preventDefault()
      if (e.key==='Enter') links[0].click()
      else links[e.key==='ArrowDown' ? 0 : links.length-1].focus()
      return
    }
    if (e.target===moreResults && ['ArrowUp','Escape'].includes(e.key)) {
      e.preventDefault()
      const target = e.key==='ArrowUp' ? $('list').lastElementChild.querySelector('a.result') : search
      target.focus()
      return
    }
    if (e.target.matches('#list a.result') && ['ArrowDown','ArrowUp','Escape'].includes(e.key)) {
      e.preventDefault()
      const row = e.target.parentElement
      const next = e.key==='ArrowDown' ? row.nextElementSibling :
        e.key==='ArrowUp' ? row.previousElementSibling : null
      const target = next?.querySelector('a.result') || (e.key==='ArrowDown' && !moreResults.hidden ? moreResults : search)
      target.focus()
      return
    }
  }
  if (e.key==='Escape' && selectedIds) {
    e.preventDefault()
    $('cancel-batch').click()
  } else if (e.key==='Escape' && (panel!=='browse' || !$('quick').hidden)) {
    e.preventDefault()
    $(editing?'cancel-edit':panel==='detail'?'back':'close-composer').click()
  } else if (!e.target.matches('input,textarea,select')) {
    if (e.key==='/') { e.preventDefault(); $('find').click() }
    if (e.key==='n') { e.preventDefault(); $('compose').click() }
  }
})
$('edit').onclick = ()=>navigate('quick',current)
$('attach').onclick = ()=>$('attachments').click()
$('attachments').onchange = e=>{
  try {
    const next = files.concat([...e.target.files])
    const remaining = missing.slice()
    for (const file of e.target.files) {
      const i = remaining.findIndex(f=>f.name===file.name && f.size===file.size)
      if (i>=0) remaining.splice(i,1)
    }
    db.checkFiles(next.concat(remaining))
    missing = remaining
    files = next
    rememberDraft()
    pending()
    $('save-error').textContent = ''
  } catch (err) {
    $('save-error').textContent = message(err)
    if (editing) {
      $('attach').focus()
      // The button can already be visible while the new alert sits under the dock.
      $('save-error').scrollIntoView({block:'nearest'})
    }
  }
  e.target.value = ''
}
$('toggle-note').onclick = ()=>{
  $('note-field').hidden = !$('note-field').hidden
  $('toggle-note').setAttribute('aria-expanded',String(!$('note-field').hidden))
  if (!$('note-field').hidden) $('note').focus()
}
// Native keyboard scrolling can leave a field behind the fixed phone dock.
$('capture').addEventListener('focusin',({target})=>{
  if (editing && target.matches(':focus-visible')) target.scrollIntoView({block:'nearest'})
})
$('capture').onkeydown = e=>{
  if (!composing(e) && e.key==='Enter' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault()
    $('capture').requestSubmit()
  }
}
// Keep Quick Save mounted, including any File objects that cannot be
// recovered from tab storage. Read the chosen capture again before opening.
const duplicate = $('duplicate')
$('duplicate-cancel').onclick = ()=>duplicate.close()
duplicate.onclose = ()=>{
  if (duplicate.open) return
  $('duplicate-open').onclick = $('duplicate-save').onclick = null
  $('duplicate-reader').replaceChildren()
  if (!busy && !$('quick').hidden) $('save').focus()
}
function showDuplicates(matches) {
  const link = matches[0].original.trim()
  const options = $('duplicate-options')
  const reader = $('duplicate-reader')
  const open = $('duplicate-open')
  const describe = r => (r.archived?'Archive':'Inbox')+' · '+label(r)
  $('duplicate-summary').textContent = matches.length===1 ? describe(matches[0]) :
    matches.length+' captures contain this link.'
  $('duplicate-link').textContent = link
  options.hidden = matches.length===1
  options.replaceChildren(...matches.map((r,i)=>new Option((i+1)+'. '+describe(r),r.id)))
  reader.hidden = true
  open.hidden = false
  $('duplicate-error').textContent = $('save-error').textContent = ''
  $('duplicate-save').onclick = ()=>{
    duplicate.close()
    submitCapture(link)
  }
  open.disabled = options.disabled = false
  open.onclick = async function showReader() {
    const selected = matches[options.selectedIndex]
    open.disabled = options.disabled = true
    try {
      const row = await db.readCapture(selected.id)
      if (!duplicate.open || open.onclick!==showReader) return
      if (!row || row.revision!==selected.revision || row.original.trim()!==link)
        throw Error('Capture changed or was deleted. Return to your draft and save again to check.')
      $('duplicate-error').textContent = ''
      $('duplicate-summary').textContent = describe(row)
      reader.replaceChildren(stamp(row.created,true))
      if (row.categories?.length) reader.append(node('p',row.categories.join(', ')))
      if (row.note) reader.append(node('p',row.note))
      const attachments = node('div')
      renderFiles(row,attachments)
      reader.append(attachments)
      reader.hidden = false
      options.hidden = open.hidden = true
      $('duplicate-summary').focus()
    } catch (err) {
      if (open.onclick===showReader) $('duplicate-error').textContent = message(err)
    } finally {
      if (open.onclick===showReader) open.disabled = options.disabled = false
    }
  }
  duplicate.showModal()
}

async function commit(operation,success,source) {
  if (busy) return
  busy = true
  $('main').inert = $('backups').disabled = true
  let committed = false
  try {
    const saved = await operation()
    committed = true
    const destination = source && listDestination(source.id)
    if (saved && !editing) forgetDraft()
    reset()
    rows = await db.list()
    busy = $('main').inert = false
    if (destination) returnToList(destination)
    else navigate('browse',null,saved?.archived?'archive':'inbox',{replace:true})
    notify(success)
  } catch (err) {
    if (err instanceof db.DuplicateLink) return showDuplicates(err.matches)
    if (committed) notify(success+'. Reload to refresh.',true)
    else if ($('quick').hidden) notify(message(err),true)
    else $('save-error').textContent = message(err)
  } finally {
    busy = $('main').inert = $('backups').disabled = false
    if (editing && !committed) $('save-error').focus()
  }
}
$('capture').onsubmit = e=>{
  e.preventDefault()
  submitCapture()
}
function submitCapture(confirmedLink) {
  if (duplicate.open) return
  const original = $('original').value.trim()
  if (!loaded || missing.length || !db.hasContent(original,files)) return
  const categories = mergedCategories()
  const problem = categoryProblem(categories)
  if (problem) {
    if ($('category-field').hidden) $('toggle-category').click()
    categoryStatus(problem,true)
    categoryInput.focus()
    return
  }
  const fields={original,title:$('title').value.trim(),note:$('note').value,categories,starred,...artFields(scene)}
  commit(async()=>{
    const savedFiles = await Promise.all(files.map(f=>attachment(editing,f)))
    return db.save(fields,savedFiles,editing,confirmedLink)
  },'Saved on this device',editing)
}
$('delete').onclick = ()=>{
  const selected = current
  if (confirm('Delete “'+label(selected).slice(0,100)+'” and its files?')) commit(()=>db.remove(selected),'Deleted',selected)
}
$('backups').onclick = async e=>{
  e.preventDefault()
  if (busy) return
  $('utilities').hidePopover()
  $('report').textContent=''
  $('backup').showModal()
  const persisted = await navigator.storage?.persisted?.().catch(()=>false)
  $('storage').textContent = persisted ? 'Persistent storage enabled.' : 'Storage may be cleared by your browser.'
}
$('backup').onclose = ()=>{
  $('conflicts').replaceChildren()
  $('parts').replaceChildren()
}
$('close').onclick = ()=>$('backup').close()
$('persist').onclick = async ()=>{
  const ok = await navigator.storage?.persist?.().catch(()=>false)
  $('storage').textContent = ok ? 'Persistent storage enabled.' : 'Persistence unavailable. Keep regular backups.'
}
async function transfer(action) {
  if (busy) return
  busy = true
  $('conflicts').replaceChildren()
  $('report').textContent = 'Working…'
  $('backup').oncancel = e=>e.preventDefault()
  for (const b of $('backup').querySelectorAll('button')) b.disabled = true
  try { $('report').textContent = await action() }
  catch (err) { $('report').textContent = err instanceof SyntaxError ? 'Invalid JSON backup.' : message(err) }
  finally {
    for (const b of $('backup').querySelectorAll('button')) b.disabled = false
    $('backup').oncancel = null
    busy = false
  }
}
$('json').onclick = ()=>transfer(async()=>{
  download(await db.backup(false),'knowledge-inbox.json')
  return 'Download requested. Check your downloads.'
})
$('tar').onclick = ()=>transfer(async()=>{
  const controls = $('parts')
  controls.replaceChildren()
  const {parts,excluded} = await db.planBackup()
  if (parts.length===1 && !excluded.length) {
    download(await db.backup(true,parts[0]),'knowledge-inbox.tar')
    return 'Download requested. Check your downloads.'
  }
  const count = parts.length+(parts.length===1?' part':' parts')
  if (excluded.length) {
    controls.append(node('p','Incomplete backup. These captures are too large for TAR. Save their text, notes and details separately, download each file from the capture and recreate it manually.'))
    for (const row of excluded) controls.append(node('p',label(row).slice(0,80)+' — '+row.id))
  }
  if (parts.length) {
    controls.append(node('p',count+'. Download every part. Restore each with Choose backup in any order.'))
    const set = crypto.randomUUID().slice(0,8)
    parts.forEach((rows,i)=>{
      const part = (i+1)+' of '+parts.length
      const button = node('button','Download part '+part,'secondary')
      button.onclick = ()=>transfer(async()=>{
        download(await db.backup(true,rows),'knowledge-inbox-'+set+'-part-'+(i+1)+'-of-'+parts.length+'.tar')
        return 'Part '+part+' requested. Check your downloads.'
      })
      controls.append(button,' ')
    })
  }
  return count+(excluded.length?' · Incomplete backup. See excluded captures above.':' ready to download.')
})
$('restore').onclick = ()=>$('import').click()
$('import').onchange = e=>{
  const file = e.target.files[0]
  e.target.value = ''
  if (!file || !confirm('Add missing captures and recover missing files? Existing edits and files will be kept.')) return
  transfer(async()=>{
    $('parts').replaceChildren()
    const {added,skipped,recovered,conflicts} = await db.restore(file)
    const result = added+' restored · '+skipped+' skipped · '+
      recovered+(recovered===1?' file':' files')+' recovered · '+
      conflicts.length+(conflicts.length===1?' conflict':' conflicts')
    for (const {local,name,blob,reason} of conflicts) {
      const choice = node('div')
      const keep = node('button','Keep local','secondary')
      const copy = node('button','Download backup copy','secondary')
      keep.onclick = ()=>choice.remove()
      copy.onclick = ()=>download(blob,name)
      choice.append(node('p',label(local).slice(0,90)+' — '+name+' · '+reason),keep,' ',copy)
      $('conflicts').append(choice)
    }
    try {
      await refresh()
      if (panel==='detail' && current) {
        current = rows.find(r=>r.id===current.id)
        if (current) detail(current)
      }
    } catch { return result+'. Reload to refresh.' }
    return result
  })
}
function watchUpdates(registration) {
  // A worker is ready to replace this shell only after installation succeeds.
  function sync() {
    const waiting = registration.waiting
    $('update').textContent = waiting && registration.active
      ? 'Update ready. Finish saving and let transfers complete. Close all Inbox tabs and installed windows, then reopen Inbox.'
      : ''
    waiting?.addEventListener('statechange',sync)
    registration.installing?.addEventListener('statechange',sync)
  }
  registration.addEventListener('updatefound',sync)
  sync()
}

async function readiness() {
  // A failed install can leave serviceWorker.ready pending indefinitely.
  const waiting = setTimeout(()=> {
    $('ready').textContent='Offline access unconfirmed. Reconnect and reload.'
  },15000)
  try {
    await navigator.serviceWorker.register('./sw.js')
    const registration = await navigator.serviceWorker.ready
    watchUpdates(registration)
    const channel = new MessageChannel()
    channel.port1.onmessage = e=>{
      clearTimeout(waiting)
      $('ready').textContent = e.data ? 'App cached offline' : 'Offline cache incomplete'
    }
    registration.active.postMessage('ready',[channel.port2])
  } catch {
    clearTimeout(waiting)
    $('ready').textContent='Offline launch unavailable'
  }
}

async function loadInbox(retry=false) {
  const button = $('retry')
  const status = $('load-status')
  if (button.getAttribute('aria-disabled')==='true') return
  button.setAttribute('aria-disabled','true')
  $('list').setAttribute('aria-busy','true')
  status.textContent = 'Loading local inbox…'
  try {
    if (retry) await db.reopen()
    rows = await db.list()
  } catch (error) {
    const blocked = ['BlockedError','TimeoutError'].includes(error.name)
    status.replaceChildren(node('strong','Can’t load your local inbox'),
      blocked ? 'Close other Inbox tabs, then retry here.' :
        'Check that your browser allows storage for this site, then retry.')
    button.hidden = false
    button.removeAttribute('aria-disabled')
    return
  } finally {
    $('list').setAttribute('aria-busy','false')
  }
  const focus = document.activeElement===button
  button.hidden = true
  loaded = true
  $('backups').disabled = false
  updateSave()
  const destination = pendingNavigation
  pendingNavigation = null
  if (destination && !hasChanges()) restoreEntry(destination)
  else render()
  if (focus && document.activeElement===document.body)
    ($('list').querySelector('.result') || ($('quick').hidden ? $('search') : $('original'))).focus()
}
appearance()
reset()
restoreDraft()
readNavigation()
layout()
readiness()
$('retry').onclick = ()=>loadInbox(true)
loadInbox()
