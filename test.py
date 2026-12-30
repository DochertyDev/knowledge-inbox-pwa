"""Run with Python, playwright and system Chromium. Uses temporary profiles only."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from tempfile import TemporaryDirectory
from itertools import product
import re, base64, os, shutil, subprocess, threading, json, hashlib
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright, expect

subprocess.run(['node','build.mjs'],check=True)
temp=TemporaryDirectory()
root=Path(temp.name)
app=root/'knowledge-inbox-pwa'
shutil.copytree('dist',app)
shots=Path('evidence')
shots.mkdir(exist_ok=True)
requests=[]
class Static(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(root),**kwargs)
    def log_message(self,*args): pass
    def translate_path(self,path):
        return str(app/path.removeprefix('/knowledge-inbox-pwa/').lstrip('/'))
    # Change only the worker's fetch, leaving the initial document's imports valid.
    worker_types={}
    def guess_type(self,path):
        if self.headers.get('Sec-Fetch-Dest')=='empty' and Path(path).name in self.worker_types:
            return self.worker_types[Path(path).name]
        return super().guess_type(path)
    def end_headers(self):
        # Keep worker MIME overrides separate from page imports in Chromium's HTTP cache.
        if self.path.endswith('/store.js'):
            self.send_header('Vary','Sec-Fetch-Dest')
        super().end_headers()
    def do_GET(self):
        requests.append((self.command,self.path,self.headers.get('Referer')))
        if self.path in ('/knowledge-inbox-pwa/index.html','/index.html'):
            self.send_response(301)
            self.send_header('Location',self.path.removesuffix('index.html'))
            self.end_headers()
            return
        if self.path not in allowed:
            return self.send_error(404)
        super().do_GET()

allowed={base+name for base in ('/', '/knowledge-inbox-pwa/') for name in ['',*[f.name for f in app.iterdir()]]}
server=ThreadingHTTPServer(('127.0.0.1',0),Static)
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/knowledge-inbox-pwa/'
errors=[]
def accept_dialog(dialog): dialog.accept()

def page(ctx,base=url):
    p=ctx.new_page()
    p.set_default_timeout(5000)
    p.on('dialog',accept_dialog)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
    p.on('requestfailed',lambda r:errors.append((r.url,r.failure)))
    p.goto(base)
    expect(p.locator('#ready')).to_have_text('App cached offline')
    return p

def shot(name):
    expect(p.locator('#notice')).to_be_hidden()
    expect(p.locator('#ready')).to_have_text('App cached offline')
    p.wait_for_timeout(550)
    assert p.evaluate('''[...document.querySelectorAll('use')].filter(u=>u.ownerSVGElement.getClientRects().length).every(u=>u.getBBox().width>0)''')
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.screenshot(path=shots/(name+'.png'),animations='disabled')

def add(title,original,filename=None):
    if not p.locator('#quick').is_visible(): p.click('[data-view=quick]' if mobile else '#compose')
    if title in ['Coastal paths','Sketchbook','A guide to tidal pools']:
        p.click('#draft-icon')
        art={'Coastal paths':'alpine','Sketchbook':'dunes','A guide to tidal pools':'forest'}[title]
        p.click(f'#art-gallery [aria-label="{art}"]')
        p.click('#apply-art')
    p.fill('#title',title)
    p.fill('#original',original)
    if filename:
        p.set_input_files('#attachments',{'name':filename,'mimeType':'text/plain','buffer':payload})
        p.click('#favorite')
        p.click('#toggle-category')
        p.fill('#category','Field notes, Coast')
        p.click('#draft-icon')
        p.click('[aria-label="isles"]')
        p.click('#apply-art')
        p.click('#toggle-note')
        p.fill('#note','Look for tidal pools')
        shot(device+'-quick')
    p.click('#save')
    expect(p.locator('.result').first).to_contain_text(title)
    expect(p.locator('#original')).to_have_value('')

def download(selector):
    with p.expect_download() as event: p.click(selector)
    return event.value.path().read_bytes()

def restore(data,ext,expected):
    p.set_input_files('#import',{'name':'backup.'+ext,'mimeType':'application/octet-stream','buffer':data})
    expect(p.locator('#report')).to_contain_text(expected)

def restore_transects():
    captures=[dict(id=f'transect-{i}',title=f'Transect {i}',original='Kittiwake observations',
                   starred=True,categories=['Seabirds'],created=1750000000000+i*86400000)
              for i in range(1,15)]
    p.click('#more')
    p.click('#backups')
    restore(json.dumps(dict(version=4,captures=captures)).encode(),'json','14 restored')
    p.click('#close')

def offline():
    ctx.set_offline(True)
    response=p.reload()
    assert response.from_service_worker
    expect(p.locator('#ready')).to_have_text('App cached offline')

payload=b'Field notes 17: low tide at noon.'
external=[]
def profile(mobile=False,base=url):
    c=b.new_context(viewport={'width':390,'height':844} if mobile else {'width':1366,'height':850},
                    is_mobile=mobile,has_touch=mobile)
    c.on('request',lambda r:external.append(r.url) if not r.url.startswith((base,'blob:')) else None)
    return c

with sync_playwright() as playwright:
    b=playwright.chromium.launch(executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    print('Chromium',b.version)
    # Use Chromium's native paste command with an isolated clipboard. Compare
    # against the File at paste time because the browser can re-encode PNGs.
    for mobile in [False,True]:
        ctx=profile(mobile)
        ctx.grant_permissions(['clipboard-write'],origin=url)
        p=page(ctx)
        offline()
        if not mobile: p.click('#compose')
        body=p.locator('#original')
        pending=p.locator('#pending-files button')
        for value in ['Notes from the shore','https://example.org/coast']:
            body.focus()
            body.select_text()
            p.evaluate('value=>navigator.clipboard.writeText(value)',value)
            body.press('Control+v')
            expect(body).to_have_value(value)
        expect(p.locator('#host')).to_contain_text('example.org')
        p.fill('#title','Coastal survey')
        screenshot=p.locator('.composer').screenshot()
        def paste_image(mixed=False):
            body.focus()
            body.select_text()
            p.evaluate("""async ([png,mixed])=>{
              const data={'image/png':new Blob([Uint8Array.from(atob(png),c=>c.charCodeAt(0))],{type:'image/png'})}
              if (mixed) data['text/plain']=new Blob(['Other text'],{type:'text/plain'})
              await navigator.clipboard.write([new ClipboardItem(data)])
              document.addEventListener('paste',e=>{
                window.pasted=e.isTrusted && (!mixed || e.clipboardData.types.includes('text/plain')) &&
                  e.clipboardData.files[0]?.arrayBuffer().then(buf=>Array.from(new Uint8Array(buf)))
              },{capture:true,once:true})
            }""",[base64.b64encode(screenshot).decode(),mixed])
            body.press('Control+v')
            expect(body).to_have_value(value)
            expect(pending).to_have_count(1)
            expect(p.locator('#draft-icon img')).to_be_visible()
            return bytes(p.evaluate('window.pasted'))
        assert paste_image(True)
        pending.click()
        expect(p.locator('#draft-icon img')).to_have_count(0)
        original=paste_image()
        shot(('mobile' if mobile else 'desktop')+'-image-paste')
        for count,size in [(5,1),(1,10*1024**2)]:
            assert body.evaluate("""(target,[count,size])=>{
              const data=new DataTransfer()
              data.setData('text/plain','Do not replace')
              for(let i=0;i<count;i++) data.items.add(new File([new Uint8Array(size)],i+'.png',{type:'image/png'}))
              return !target.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true,cancelable:true}))
            }""",[count,size])
            expect(p.locator('#save-error')).to_contain_text('10 MiB')
            expect(pending).to_have_count(1)
            expect(body).to_have_value(value)
        p.evaluate("""()=>{
          const add=IDBObjectStore.prototype.add
          IDBObjectStore.prototype.add=function(){
            IDBObjectStore.prototype.add=add
            throw new DOMException('Full','QuotaExceededError')
          }
        }""")
        p.click('#save')
        expect(p.locator('#save-error')).to_contain_text('Storage full')
        expect(pending).to_have_count(1)
        p.click('#save')
        expect(p.locator('.result')).to_have_count(1)
        offline()
        if mobile: p.click('.dock [data-view=inbox]')
        p.click('.result')
        expect(p.locator('#item-cover img')).to_be_visible()
        assert download('#files button')==original
        if not mobile:
            other=page(ctx)
            other.click('.result')
            other.click('#edit')
            other.click('#pending-files button')
            p.click('#edit')
            p.fill('#title','Survey at noon')
            p.click('#save')
            expect(p.locator('.result')).to_contain_text('Survey at noon')
            other.click('#save')
            expect(other.locator('#save-error')).to_contain_text('changed elsewhere')
            other.close()
            p.click('.result')
            assert download('#files button')==original
        p.go_back()
        p.click('.dock [data-view=quick]' if mobile else '#compose')
        body.fill(value)
        paste_image()
        offline()
        expect(p.locator('#omit-files')).to_be_visible()
        expect(p.locator('#save')).to_be_disabled()
        expect(body).to_have_value(value)
        ctx.close()
        print('Offline screenshot paste, retry, exact bytes and draft recovery OK',mobile)

    # Large backups use ordinary v5 archives, each restored via Choose backup.
    snapshot="""async () => {
      const db = await import('./store.js'), {digest} = await import('./archive.js')
      const result = {}
      for (const {revision,blobs,...row} of await db.list(true)) {
        row.note = await digest(new Blob([row.note]))
        result[row.id] = [row, await Promise.all(blobs.map(digest))]
      }
      return result
    }"""
    for large_files in [True,False]:
        ctx=profile(not large_files)
        p=page(ctx)
        p.evaluate("""async large => {
          const db = await import('./store.js')
          for (let i=0; i<(large ? 7 : 9); i++) {
            const bytes = new Uint8Array(large ? 10*1024*1024 : 513).fill(i+1)
            const files = [new File([bytes],i+'.bin')]
            if (!large) files.push(new File(['extra'],'extra.txt'))
            await db.save({original:'',note:'Note '+i+(large ? '' : 'é'.repeat(250000)),
              starred:i%2===0, archived:i%3===0, categories:['Group '+i], scene:i%6}, files)
          }
        }""",large_files)
        original=p.evaluate(snapshot)
        p.reload()
        p.click('#more')
        p.click('#backups')
        p.click('#tar')
        expect(p.locator('#report')).not_to_have_text('Working…')
        assert '2 parts' in p.inner_text('#report'),p.inner_text('#report')
        expect(p.locator('#parts button')).to_have_count(2)
        shot(('desktop' if large_files else 'mobile')+'-tar-parts')
        paths=[]
        for i in [1,2]:
            with p.expect_download() as event:
                p.get_by_role('button',name=f'Download part {i} of 2').click()
            path=root/event.value.suggested_filename
            assert path not in paths and path.suffix=='.tar'
            event.value.save_as(path)
            assert path.stat().st_size<=64*1024*1024
            paths.append(path)
        ctx.close()
        for order in [paths,paths[::-1]]:
            ctx=profile()
            p=page(ctx)
            p.click('#more')
            p.click('#backups')
            for index,path in enumerate(order+[order[0]]):
                with p.expect_file_chooser() as chooser: p.click('#restore')
                chooser.value.set_files(str(path))
                count=(6 if large_files else 8) if path==paths[0] else 1
                expected=f'{count} restored · 0 skipped' if index<2 else f"0 restored · {count} skipped"
                expect(p.locator('#report')).to_have_text(expected+' · 0 files recovered · 0 conflicts')
            assert p.evaluate(snapshot)==original
            ctx.close()
        print('Multipart restore in both orders OK',large_files)
    # JSON escaping can push a valid note past the file restore record limit.
    ctx=profile()
    p=page(ctx)
    oversized=p.evaluate("""async () => {
      const db=await import('./store.js')
      await db.save({original:'Keep this capture'},[])
      const row=await db.save({title:'Long note',original:'',note:String.fromCharCode(1).repeat(180000)},
        [new File(['data'],'notes.txt')])
      return row.id
    }""")
    p.click('#more')
    p.click('#backups')
    p.click('#tar')
    expect(p.locator('#parts')).to_contain_text('Long note — '+oversized)
    expect(p.locator('#parts')).to_contain_text('recreate it manually')
    remaining=download('#parts button')
    ctx.close()
    ctx=profile()
    p=page(ctx)
    p.click('#more')
    p.click('#backups')
    restore(remaining,'tar','1 restored')
    p.click('#close')
    expect(p.locator('.result')).to_contain_text('Keep this capture')
    ctx.close()
    print('Oversized capture identified and remaining capture restored OK')
    # Empty collection and search recovery use the cached app and local data.
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        nav='.dock' if mobile else '#views'
        device='mobile' if mobile else 'desktop'
        p.click(nav+' [data-view=inbox]')
        action=p.locator('#empty button')
        search=p.locator('#search')
        def empty_shots(state):
            for theme in ['light','dark']:
                p.emulate_media(color_scheme=theme)
                expect(p.locator('html')).to_have_attribute('data-theme',theme)
                art=p.locator('#empty .scene').bounding_box()
                heading=p.locator('#empty strong').bounding_box()
                assert art['width']>=180 and 0<=heading['y']-art['y']-art['height']<=11
                expect(action).to_be_in_viewport(ratio=1)
                shot(f'{device}-{state}-{theme}')
        expect(action).to_have_text('Quick Save')
        empty_shots('empty')
        sky=p.locator('#empty .drawing')
        badge=p.locator('#empty .emblem use')
        expect(badge).to_have_attribute('href','#Inbox')
        for kind,symbol in [('starred','Star'),('archive','Archive')]:
            p.emulate_media(reduced_motion='no-preference' if kind=='starred' else 'reduce',
                            color_scheme='light' if kind=='starred' else 'dark')
            p.click(f'[data-scope={kind}]' if mobile else f'#views [data-view={kind}]')
            expect(badge).to_have_attribute('href','#'+symbol)
            expect(sky).to_be_visible()
            stars=sky.locator('.skyStars')
            motion=p.locator('#empty .drawing, #empty .sun, #empty .emblem').evaluate_all(
                "els=>els.map(el=>getComputedStyle(el).animationName)")
            if kind=='starred':
                expect(stars).to_be_visible()
                assert motion==['sky-enter','sun-rise','badge-enter']
            else:
                expect(stars).to_be_hidden()
                assert motion==['none']*3
            expect(action).to_be_in_viewport(ratio=1)
            shot(f'{device}-empty-{kind}')
        p.emulate_media(reduced_motion='no-preference')
        p.click(nav+' [data-view=inbox]')
        p.click('[data-scope=all]' if mobile else '#find')
        expect(p.locator('#empty strong')).to_have_text('No captures yet')
        expect(badge).to_have_attribute('href','#Inbox')
        action.press('Enter')
        expect(p.locator('#original')).to_be_focused()
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.save({title:'Tide pools',original:'Coastal survey',categories:['Coast']},[])
        }""")
        offline()
        p.click(nav+' [data-view=starred]')
        expect(action).to_have_text('View inbox')
        search.fill('Tide')
        expect(action).to_have_text('Search all')
        expect(sky).to_have_count(0)
        expect(badge).to_have_count(0)
        empty_shots('miss')
        p.click('#expand-filters')
        p.select_option('#sort-picker','oldest')
        p.select_option('#category-choice','Coast')
        p.select_option('#type','link')
        p.select_option('#note-choice','with')
        p.select_option('#date-choice','7')
        expect(p.locator('.applied')).to_have_count(4)
        action.press('Enter')
        expect(search).to_be_focused()
        expect(search).to_have_value('Tide')
        expect(p.locator('[data-scope=all]')).to_have_attribute('aria-current','page')
        expect(p.locator('.applied')).to_have_count(0)
        expect(p.locator('.result strong')).to_have_text('Tide pools')
        search.press('Enter')
        expect(p.locator('#item-title')).to_have_text('Tide pools')
        p.go_back()
        expect(search).to_have_value('Tide')
        search.fill('Gull')
        expect(action).to_have_text('Clear search')
        action.press('Space')
        expect(search).to_be_focused()
        expect(search).to_have_value('')
        expect(p.locator('#sort-picker')).to_have_value('oldest')
        p.select_option('#type','file')
        expect(action).to_have_text('Clear filters')
        action.click()
        expect(search).to_be_focused()
        expect(p.locator('.result')).to_have_count(1)
        ctx.close()
    print('Offline empty panels and search recovery OK',flush=True)

    # Desktop keeps the same capture current across the reader and editor.
    mobile=False
    ctx=profile()
    p=page(ctx)
    for title in ['Harbour walk','Coastal paths','Cliff trail']:
        add(title,'Look for tidal pools at low tide.')
    links=p.locator('#list a.result')
    selected=p.locator('#list a.result[aria-current=true]')
    links.first.press('ArrowDown')
    expect(links.nth(1)).to_be_focused()
    p.keyboard.press('Enter')
    expect(p.locator('#item-title')).to_have_text('Coastal paths')
    expect(selected).to_contain_text('Coastal paths')
    shot('desktop-selection-reader')
    p.keyboard.press('Enter')
    expect(p.locator('#title')).to_be_focused()
    expect(selected).to_contain_text('Coastal paths')
    shot('desktop-selection-editor')
    p.click('#cancel-edit')
    expect(p.locator('#edit')).to_be_focused()
    expect(p.locator('#item-title')).to_have_text('Coastal paths')
    expect(selected).to_contain_text('Coastal paths')
    p.click('#edit')
    p.fill('#title','Coastal paths updated')
    expect(selected).to_contain_text('Coastal paths')
    p.keyboard.press('Control+Enter')
    expect(p.locator('#item-title')).to_have_text('Coastal paths updated')
    expect(selected).to_contain_text('Coastal paths updated')
    ctx.close()
    print('Desktop reader and editor selection OK')
    # Phone destinations group scopes, while the reader retains its entry point.
    ctx=profile(True)
    p=page(ctx)
    offline()
    restore_transects()
    def check_dock(destination):
        expect(p.locator('.dock [aria-current]')).to_have_attribute('data-view',destination)
        expect(p.locator('.dock [aria-current=page]')).to_be_visible()

    p.tap('.dock [data-view=inbox]')
    p.locator('.result').first.tap()
    p.tap('#move')
    expect(p.locator('#undo')).to_be_focused()
    for scope in ['archive','all','starred','inbox']:
        destination='starred' if scope=='starred' else 'inbox'
        p.press(f'[data-scope={scope}]','Enter')
        check_dock(destination)
        selected=p.locator('#scopes [aria-current=page]')
        expect(selected).to_have_attribute('data-scope',scope)
        expect(selected).to_be_visible()
        if scope!='inbox': shot('mobile-dock-'+scope)
        result=p.locator('.result').first
        result.press('Enter')
        expect(p.locator('#edit')).to_be_focused()
        check_dock(destination)
        if scope=='archive':
            p.set_viewport_size({'width':960,'height':844})
            expect(p.locator('.dock')).to_be_hidden()
            expect(p.locator('#views [aria-current=page]')).to_have_attribute('data-view',scope)
            p.set_viewport_size({'width':390,'height':844})
            check_dock(destination)
        p.tap('#back')
        expect(result).to_be_focused()
        expect(selected).to_have_attribute('data-scope',scope)
        check_dock(destination)

    p.tap('.dock [data-view=quick]')
    recent=p.locator('.result').last
    recent.tap()
    expect(p.locator('#back')).to_have_text('Recent')
    check_dock('quick')
    shot('mobile-dock-recent')
    p.set_viewport_size({'width':960,'height':844})
    expect(p.locator('.dock')).to_be_hidden()
    expect(p.locator('#views [aria-current=page]')).to_have_attribute('data-view','inbox')
    p.set_viewport_size({'width':959,'height':844})
    check_dock('quick')
    p.go_back()
    expect(recent).to_be_focused()
    check_dock('quick')
    p.go_forward()
    expect(p.locator('#edit')).to_be_focused()
    check_dock('quick')
    p.tap('#back')
    expect(recent).to_be_focused()
    check_dock('quick')
    ctx.close()
    print('Offline phone dock, scope and reader history OK')

    # Another tab can move a saved history target beyond the last loaded row.
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        other=page(ctx)
        other.evaluate("""async()=>{
          const db=await import('./store.js')
          const captures=Array.from({length:151},(_,i)=>{
            const id='r'+String(i).padStart(3,'0')
            return {id,original:id,created:1750000000000}
          })
          await db.restore(new File([JSON.stringify({version:4,captures})],'rows.json'))
        }""")
        offline()
        if mobile: p.click('.dock [data-view=inbox]')
        p.click('#load-more')
        results=p.locator('#list a.result')
        expect(results).to_have_count(100)
        expect(results.last).to_contain_text('r051')
        results.last.click()
        other.evaluate("async()=> (await import('./store.js')).save({original:'Newest'},[])")
        offline()
        expect(p.locator('#item-original')).to_have_text('r051')
        p.go_back()
        expect(p.locator('#total')).to_have_text('152 captures')
        expect(results.nth(100)).to_be_focused()
        expect(results.nth(100)).to_contain_text('r051')
        expect(results.nth(100)).to_be_in_viewport()
        expect(results).to_have_count(150)
        if not mobile: expect(results.nth(100)).to_have_attribute('aria-current','true')

        # If the target is no longer in Inbox, fall back to the first match.
        results.nth(100).click()
        other.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.toggle(await db.readCapture('r051'),'archived')
        }""")
        offline()
        expect(p.locator('#total')).to_have_text('151 captures')
        p.go_back()
        expect(results.first).to_be_focused()
        expect(results.first).to_contain_text('Newest')
        expect(results.filter(has_text='r051')).to_have_count(0)
        ctx.close()
        print('Offline history across a shifted batch and excluded target OK',mobile)

    # Upgrade a v2 inbox with timestamp ties across page boundaries. Count
    # attachment reads separately from the one-time migration.
    for mobile in [False,True]:
        ctx=profile(mobile)
        ctx.add_init_script("""{
          window.bodyReads=0
          for (const method of ['get','getAll','openCursor']) {
            const original=IDBObjectStore.prototype[method]
            IDBObjectStore.prototype[method]=function(...args){
              if (this.name==='attachments') window.bodyReads++
              return original.apply(this,args)
            }
          }
        }""")
        seed=ctx.new_page()
        seed.route(url,lambda route:route.fulfill(content_type='text/html',body='<link rel="icon" href="data:,">'))
        seed.goto(url)
        seed.evaluate("""()=>new Promise((resolve,reject)=>{
          const req=indexedDB.open('knowledge-inbox:/knowledge-inbox-pwa/',2)
          req.onerror=()=>reject(req.error)
          req.onsuccess=()=>{req.result.close(); resolve()}
          req.onupgradeneeded=()=>{
            const store=req.result.createObjectStore('captures',{keyPath:'id'})
            store.createIndex('created','created')
            for(let i=0;i<1003;i++) {
              const id=String(i).padStart(4,'0')
              const blobs=i%5 ? [] : [new Blob([id,'x'.repeat(65532)])]
              const files=blobs.map(blob=>({name:'log-'+id+'.txt',type:'text/plain',size:blob.size}))
              store.add({id,title:'Shore survey '+id,original:'Tide observations at station '+i,
                categories:[i%2?'North':'South'],archived:i%7===0,starred:i%3===0,
                created:1750000000000+(i%9)*86400000,revision:id,files,blobs})
            }
          }
        })""")
        seed.close()
        p=page(ctx)
        offline()
        if mobile: p.click('.dock [data-view=inbox]')
        ordered=sorted(range(1003),key=lambda i:(i%9,i))
        inbox=[i for i in reversed(ordered) if i%7]
        results=p.locator('.result')
        more=p.get_by_role('button',name=re.compile('^Load more'))
        def check_page(ids,count=50):
            expect(p.locator('#total')).to_have_text(f'{len(ids)} captures')
            assert results.evaluate_all('rows=>rows.map(a=>Number(a.rowId))')==ids[:count]
            assert more.is_visible()==(count<len(ids))
        check_page(inbox)
        results.last.press('ArrowDown')
        expect(more).to_be_focused()
        more.press('ArrowUp')
        expect(results.last).to_be_focused()
        results.last.press('ArrowDown')
        shot(('mobile' if mobile else 'desktop')+'-load-more')
        more.press('Enter')
        expect(results.nth(50)).to_be_focused()
        check_page(inbox,100)
        results.nth(67).click()
        expect(p.locator('#item-title')).to_have_text(f'Shore survey {inbox[67]:04}')
        p.go_back()
        expect(results.nth(67)).to_be_focused()
        check_page(inbox,100)
        p.go_forward()
        expect(p.locator('#edit')).to_be_focused()
        expect(p.locator('#item-title')).to_have_text(f'Shore survey {inbox[67]:04}')
        assert p.evaluate('bodyReads')==0
        offline()
        expect(p.locator('#item-title')).to_have_text(f'Shore survey {inbox[67]:04}')
        p.go_back()
        expect(results.nth(67)).to_be_focused()
        p.click('#select-results')
        p.click('#select-visible')
        more.click()
        expect(p.locator('#list input:checked')).to_have_count(100)
        expect(p.locator('#list input').nth(100)).to_be_focused()
        p.fill('#search','log-')
        expect(p.locator('#list input:checked')).to_have_count(sum(i%5==0 for i in inbox[:100]))
        p.click('#cancel-batch')
        check_page([i for i in inbox if i%5==0])
        p.click('#expand-filters')
        p.select_option('#category-choice','North')
        check_page([i for i in inbox if i%5==0 and i%2])
        more.click()
        p.fill('#search','')
        check_page([i for i in inbox if i%2])
        p.click('#clear-all')
        # Exercise every boundary in both directions, including the short tail.
        for order,expected in [('oldest',list(reversed(inbox))),('new',inbox)]:
            p.select_option('#sort-picker',order)
            check_page(expected)
            p.evaluate("""()=>{
              const more=document.querySelector('#load-more')
              for(let i=0;i<20 && !more.hidden;i++) more.click()
            }""")
            check_page(expected,len(expected))
        elapsed=p.evaluate("""()=>{
          const search=document.querySelector('#search'), start=performance.now()
          for(let i=0;i<24;i++){
            search.value=['log-','station 9','north',''][i%4]
            search.dispatchEvent(new Event('input'))
            if(document.querySelectorAll('.result').length>50) throw Error('Unbounded search')
          }
          return performance.now()-start
        }""")
        check_page(inbox)
        p.click("[data-scope=archive]" if mobile else "#views [data-view=archive]")
        check_page([i for i in reversed(ordered) if not i%7])
        p.fill('#search','log-0000')
        expect(results).to_have_count(1)
        assert p.evaluate('bodyReads')==0
        results.click()
        assert download('#files button')==b'0000'+b'x'*65532
        assert p.evaluate('bodyReads')==1
        ctx.close()
        print('Large offline inbox OK',mobile,'24 searches (ms)',round(elapsed))
    # A visible alert can still be covered by the fixed phone dock.
    for (width,height),keyboard in product([(390,844),(320,568)],[False,True]):
        mobile=True
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        p.set_viewport_size({'width':width,'height':height})
        add('Trail map','https://example.org/trail')
        p.click('.result')
        p.tap('#edit')
        p.fill('#title','Updated trail map')
        with p.expect_file_chooser() as chooser:
            if keyboard:
                for _ in range(5): p.keyboard.press('Tab')
                expect(p.locator('#attach')).to_be_focused()
                p.keyboard.press('Enter')
            else: p.tap('#attach')
        chooser.value.set_files([{'name':'map.txt','mimeType':'text/plain','buffer':payload}]*6)
        expect(p.locator('#attach')).to_be_focused()
        expect(p.locator('#save-error')).to_contain_text('up to 5')
        expect(p.locator('#title')).to_have_value('Updated trail map')
        expect(p.locator('#pending-files button')).to_have_count(0)
        top=p.locator('#edit-actions').bounding_box()
        dock=p.locator('.dock').bounding_box()
        for selector in ['#attach','#save-error']:
            box=p.locator(selector).bounding_box()
            assert top['y']+top['height']<=box['y'] and box['y']+box['height']<=dock['y'], (selector,box,top,dock)
        ctx.close()
        print('Offline attachment rejection visible',width,keyboard)
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        if mobile: p.set_viewport_size({'width':320,'height':568})
        add('Trail map','https://example.org/trail' if mobile else 'Take the ridge trail.')
        p.click('.result')
        if mobile: p.tap('#edit')
        else: p.locator('#edit').press('Enter')
        expect(p.locator('#title')).to_be_focused()
        fields={'title':'Display title','original':'Source URL or body','note':'Note (optional)','category':'Categories'}
        for key,name in fields.items():
            label=p.locator(f'label[for="{key}"]')
            expect(label).to_be_visible()
            expect(label).to_have_text(name)
            expect(p.locator('#'+key)).to_have_accessible_name(name)
        expect(p.locator('#toggle-note')).to_be_hidden()
        expect(p.locator('#toggle-category')).to_be_hidden()
        for key in ['original','note','category']:
            p.keyboard.press('Tab')
            field=p.locator('#'+key)
            expect(field).to_be_focused()
            if mobile:
                assert field.evaluate('''el=>el.getBoundingClientRect().bottom <=
                    document.querySelector('.dock').getBoundingClientRect().top''')
        p.fill('#title','Ridge map')
        p.fill('#note','Bring a compass')
        p.fill('#category','Trails')
        p.locator('#category').press('Enter')
        with p.expect_file_chooser() as chooser:
            if mobile: p.tap('#attach')
            else: p.locator('#attach').press('Enter')
        file={'name':'map.txt','mimeType':'text/plain','buffer':payload}
        chooser.value.set_files([file]*6)
        expect(p.locator('#attach')).to_be_focused()
        expect(p.locator('#save-error')).to_contain_text('up to 5')
        p.set_input_files('#attachments',file)
        if mobile:
            p.locator('#attach').scroll_into_view_if_needed()
            shot('mobile-editor-files')
        p.fill('#category','x'*101)
        values={key:p.input_value('#'+key) for key in fields}
        p.click('#save')
        expect(p.locator('#category')).to_be_focused()
        for key,value in values.items(): expect(p.locator('#'+key)).to_have_value(value)
        values['category']='Maps'
        p.fill('#category',values['category'])
        p.evaluate("""()=>{
          const transaction=IDBDatabase.prototype.transaction
          IDBDatabase.prototype.transaction=function(){
            IDBDatabase.prototype.transaction=transaction
            throw new DOMException('Full','QuotaExceededError')
          }
        }""")
        if mobile: p.tap('#save')
        else: p.locator('#note').press('Control+Enter')
        expect(p.locator('#save-error')).to_contain_text('Storage full')
        expect(p.locator('#save-error')).to_be_focused()
        for key,value in values.items(): expect(p.locator('#'+key)).to_have_value(value)
        expect(p.locator('#chosen')).to_have_text('Trails')
        expect(p.locator('#pending-files button')).to_have_accessible_name('Remove map.txt')
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        p.click('#save')
        expect(p.locator('.result')).to_be_focused()
        p.click('.result')
        assert download('#files button')==payload
        p.click('#edit')
        p.click('#cancel-edit')
        expect(p.locator('#edit')).to_be_focused()
        p.go_forward()
        expect(p.locator('#title')).to_be_focused()
        p.keyboard.press('Escape')
        expect(p.locator('#edit')).to_be_focused()
        ctx.close()
        print('Offline edit labels, focus and retry OK',mobile)
    # Intercept every non-local navigation, including the first request in a new tab.
    ctx=b.new_context()
    intercepted=[]
    def intercept(route):
        if route.request.url.startswith(url):
            route.continue_()
        else:
            intercepted.append(route.request.url)
            route.fulfill(status=200,content_type='text/plain',body='Local test response')
    ctx.route('**/*',intercept)
    p=page(ctx)
    mobile=False
    one='https://one.test/a'
    two='https://two.test/b'
    credentials='https://user:password@two.test/b'
    adjacent=(f'See ({one}),({credentials}). '
              f'({one}_(x(y))),({two}); [{credentials}][{one}] '
              f'{one},{two};https://bad..test/c '
              f'({one}),(https://bad.test:65536/path). '
              f'({one}),(ftp://user:password@two.test/b) '
              f'{one},https:/user:password@two.test/b '
              f'{one}?next={credentials} '
              f'({one})|({two}) '
              f'“{one},3”,“{two}”.')
    expected=[one,one+'_(x(y))',two,one,one,two,one,one,one,one,two,one+',3',two]
    p.click('#compose')
    p.click('#toggle-note')
    p.fill('#note',adjacent)
    add('Adjacent addresses',adjacent)
    p.locator('.result').first.click()
    expect(p.locator('#open-link')).to_be_hidden()
    for selector in ['#item-original','#annotation']:
        assert p.locator(selector).text_content()==adjacent
        links=p.locator(selector+' a')
        assert links.evaluate_all('as=>as.map(a=>a.href)')==expected
        expect(links).to_have_text(expected)
        assert not intercepted
        for index in [0,2]:
            with ctx.expect_page() as opened:
                links.nth(index).press('Enter')
            opened.value.wait_for_load_state()
            assert intercepted==[expected[index]],intercepted
            opened.value.close()
            intercepted.clear()
    # A whitespace-free list must not become a single standalone Open link.
    add('Bare addresses',f'{one},{credentials};{two}')
    p.locator('.result').first.click()
    expect(p.locator('#open-link')).to_be_hidden()
    expect(p.locator('#item-original a')).to_have_text([one,two])
    assert not intercepted and not errors,(intercepted,errors)
    ctx.close()
    print('Adjacent addresses and intercepted keyboard navigation OK')

    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        device='mobile' if mobile else 'desktop'
        ctx.grant_permissions(['clipboard-read','clipboard-write'])
        prose=('See (https://example.org/tides_(spring)), then check the tide tables.\n\n'
               + 'Allow an hour to follow the coastal path past the lighthouse. Look for the stone steps to the beach just beyond the last gate.\n\n'
               + 'At low tide, the old causeway leads out to a small island. From this side of the bay '
               + 'you can see the line of pale stones disappearing into the water.\n\n'
               + 'Beyond the headland the trail turns inland through a stand of wind-bent pines. '
               + 'Look for the remains of a stone wall just before the cattle gate. '
               + 'The wall marks the edge of the former lighthouse garden.\n\n'
               + 'There are two routes back. The shorter one cuts across the fields, '
               + 'while the longer route passes the ruins of the old signal station. '
               + 'Take the upper path for a view across the bay.\n\n'
               + 'From the lookout, follow the blue markers down to the wooden footbridge. '
               + 'Cross the stream and turn left at the fork.'
               + '\nMap at HTTP://example.net/route?q=a&day=2#north!\n'
               + 'Watch for nesting birds along the cliffs. The path narrows after the bridge, '
               + 'then opens into a meadow of sea thrift and wild thyme.\n\n'
               + 'Follow the waymarks back to the harbour. Stop at the stone bench above the pier '
               + 'to sketch the fishing boats before the afternoon light fades.\n\n'
               + 'The ferry landing is a good place to pause for lunch. A small path runs beside '
               + 'the boat sheds and leads back to the village green. The bakery is across the square.\n\n'
               + 'On the next visit, bring a wider lens and compare the view from the breakwater '
               + 'with the sketch from the bench. Look for the narrow inlet behind the harbour wall.\n\n'
               + 'Field reference: ' + 'x'*1500+'\n<img src="x">')
        if not mobile: p.click('#compose')
        p.click('#toggle-note')
        p.fill('#note','Pack binoculars and a paper map.')
        add('Walking the headland',prose)
        p.locator('.result').first.click()
        body=p.locator('#item-original')
        toggle=p.locator('#show-more')
        links=body.locator('a')
        expect(toggle).to_have_text('Show more')
        expect(toggle).to_be_visible()
        expect(toggle).to_have_attribute('aria-controls','item-original')
        expect(toggle).to_have_attribute('aria-expanded','false')
        expect(p.locator('#open-link')).to_be_hidden()
        expect(p.locator('#copy')).to_have_accessible_name('Copy text')
        expect(p.locator('#annotation')).to_be_in_viewport()
        assert body.text_content()==prose
        expect(body.locator('img')).to_have_count(0)
        expect(links).to_have_text(['https://example.org/tides_(spring)','HTTP://example.net/route?q=a&day=2#north'])
        expect(links.last).to_have_attribute('href','http://example.net/route?q=a&day=2#north')
        expect(links.last).to_have_attribute('target','_blank')
        expect(links.last).to_have_attribute('rel','noopener noreferrer')
        shot(device+'-reading')
        p.click('#copy')
        assert p.evaluate('navigator.clipboard.readText()')==prose
        toggle.press('Enter')
        expect(toggle).to_have_text('Show less')
        assert body.evaluate('e=>e.scrollHeight===e.clientHeight')
        toggle.press('Space')
        expect(toggle).to_have_attribute('aria-expanded','false')
        p.keyboard.press('Tab')
        expect(links.first).to_be_focused()
        expect(toggle).to_have_attribute('aria-expanded','false')
        p.keyboard.press('Tab')
        expect(links.last).to_be_focused()
        expect(links.last).to_be_in_viewport()
        expect(toggle).to_have_attribute('aria-expanded','true')
        shot(device+'-reading-expanded')
        ctx.close()

    ctx=profile()
    p=page(ctx)
    offline()
    mobile=False
    add('Boundaries', ' '.join([
        'javascript:https://bad.test', 'ftp://bad.test', 'data:text/plain,https://bad.test',
        'xhttps://bad.test', 'https://user:password@bad.test', 'https://@bad.test',
        'https://!!!.test', 'https://bad.test"@other.test', 'https://a,b',
        'https:///bad.test', 'https://bad..test', 'http://bad.test:65536',
        r'https://bad.test\\path', 'http://[broken', 'https://bad.test/%zz',
        '“https://example.org/a(b).”', '[http://[::1]:8080/path];',
        'https://example.org/a%20b?!', 'https://example.org/end'+')'*20000]))
    p.locator('.result').first.click()
    expect(p.locator('#item-original a')).to_have_text([
        'https://example.org/a(b)','http://[::1]:8080/path',
        'https://example.org/a%20b','https://example.org/end'])
    ctx.close()
    assert not external and not errors,(external,errors)
    print('Offline prose links, full copy and keyboard disclosure OK')

    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        device='mobile' if mobile else 'desktop'
        for trigger,name,initial,close in [
            ('#settings','Appearance','#theme','#appearance .primary'),
            ('#draft-icon','Capture artwork','#dismiss-art','#dismiss-art')
        ]:
            dialog=p.get_by_role('dialog',name=name,exact=True)
            p.locator(trigger).press('Enter')
            expect(dialog).to_be_visible()
            expect(p.locator(initial)).to_be_focused()
            p.keyboard.press('Control+k')
            expect(p.locator(initial)).to_be_focused()
            p.keyboard.press('Escape')
            expect(dialog).to_be_hidden()
            expect(p.locator(trigger)).to_be_focused()
            activate=p.tap if mobile else p.click
            activate(trigger)
            expect(p.locator(initial)).to_be_focused()
            activate(close)
            expect(p.locator(trigger)).to_be_focused()

        original=p.locator('#original')
        original.fill('Draft')
        for key in ['k','Enter']:
            original.dispatch_event('keydown',{'key':key,'ctrlKey':True,'isComposing':True})
            expect(original).to_be_focused()
            expect(original).to_have_value('Draft')
        original.fill('')
        more=p.get_by_role('button',name='More options',exact=True)
        for name in (['Backups'] if mobile else ['Backups','Keyboard shortcuts']):
            more.click()
            p.get_by_role('button',name=name,exact=True).click()
            dialog=p.get_by_role('dialog',name=name,exact=True)
            expect(dialog).to_be_visible()
            if name=='Keyboard shortcuts':
                expect(dialog).to_contain_text('Ctrl+K')
            p.keyboard.press('Escape')
            expect(dialog).to_be_hidden()
            expect(more).to_be_focused()
        for title in ['Bay west','Meadow','Bay north']:
            add(title,'Field notes')
        p.click(('.dock' if mobile else '#views')+' [data-view=inbox]')
        search=p.locator('#search')
        links=p.locator('#list a.result')
        p.keyboard.press('Control+k')
        expect(search).to_be_focused()
        search.fill('absent')
        search.press('Enter')
        expect(search).to_be_focused()
        search.fill('bay')
        expect(links).to_have_count(2)
        for key in ['ArrowDown','Enter','Escape']:
            search.dispatch_event('keydown',{'key':key,'isComposing':True})
            expect(search).to_be_focused()
        for key,target in [('ArrowUp',links.last),('ArrowDown',search),
                           ('ArrowDown',links.first),('ArrowUp',search),
                           ('ArrowDown',links.first),('ArrowDown',links.last)]:
            p.keyboard.press(key)
            expect(target).to_be_focused()
        shot(device+'-search-focus')
        p.keyboard.press('Escape')
        expect(search).to_be_focused()
        expect(search).to_have_value('bay')
        search.press('Enter')
        expect(p.locator('#edit')).to_be_focused()
        expect(p.locator('#detail')).to_contain_text('Bay north')
        p.keyboard.press('Escape')
        expect(links.first).to_be_focused()
        p.keyboard.press('Tab')
        p.keyboard.press('ArrowDown')
        expect(p.locator('#list .star').first).to_be_focused()
        p.keyboard.press('Meta+k')
        expect(search).to_be_focused()
        expect(search).to_have_value('bay')
        search.press('ArrowUp')
        p.keyboard.press('Enter')
        expect(p.locator('#detail')).to_contain_text('Bay west')
        p.keyboard.press('Escape')
        expect(links.last).to_be_focused()
        if mobile:
            p.keyboard.press('Enter')
            expect(p.locator('#edit')).to_be_focused()
            p.keyboard.press('Control+k')
            expect(search).to_be_focused()
            expect(search).to_have_value('')
        p.click('#select-results')
        search.press('ArrowDown')
        expect(search).to_be_focused()
        search.press('Escape')
        expect(p.locator('#select-results')).to_be_focused()
        ctx.close()
    print('Offline keyboard search and named dialogs OK')

    for mobile,height in [(True,844),(True,560),(False,850)]:
        ctx=profile(mobile)
        p=page(ctx)
        if mobile: p.set_viewport_size({'width':390,'height':height})
        offline()
        restore_transects()
        p.click(('.dock' if mobile else '#views')+' [data-view=starred]')
        for layout in ['reading','compact']:
            if layout=='compact':
                p.click('#settings')
                p.select_option('#layout',layout)
                p.click('#appearance .primary')
            p.keyboard.press('Control+k')
            search=p.locator('#search')
            expect(search).to_be_focused()
            search.fill('transect')
            links=p.locator('#list a.result')
            expect(links).to_have_count(14)
            for key,indices in [('ArrowDown',range(14)),('ArrowUp',range(12,-1,-1))]:
                for i in indices:
                    p.keyboard.press(key)
                    link=links.nth(i)
                    expect(link).to_be_focused()
                    if key=='ArrowDown' and i==6:
                        p.keyboard.press('Enter')
                        expect(p.locator('#item-title')).to_have_text('Transect 8')
                        p.go_back()
                        expect(link).to_be_focused()
                        expect(search).to_have_value('transect')
                    top,bottom,start,end=link.evaluate("""el=>{
                        const row=el.getBoundingClientRect()
                        const pane=document.querySelector('#browse').getBoundingClientRect()
                        const dock=document.querySelector('.dock').getBoundingClientRect()
                        return [row.top,row.bottom,Math.max(0,pane.top),dock.top || pane.bottom]
                    }""")
                    assert top>=start+4 and bottom<=end-4, (height,layout,key,i,top,bottom,start,end)
            p.keyboard.press('ArrowUp')
            expect(search).to_be_focused()
            expect(search).to_have_value('transect')
        ctx.close()
        print('Offline long-list keyboard visibility OK',height)

    # Before Retry the app cannot tell a saved label from a comma-separated list.
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.save({original:'Map',categories:['North, East']},[])
        }""")
        p.fill('#original','Trail')
        p.click('#toggle-category')
        field=p.locator('#category')
        field.fill('Coast')
        field.press('Enter')
        field.fill('North, East')
        p.add_init_script("""{
          const open=indexedDB.open.bind(indexedDB)
          indexedDB.open=()=>{
            indexedDB.open=open
            const req={error:new DOMException('Unavailable','UnknownError')}
            setTimeout(()=>req.onerror(),0)
            return req
          }
        }""")
        offline()
        expect(p.locator('#retry')).to_be_visible()
        for action in ['Enter','Add']:
            if action=='Enter': field.press('Enter')
            else: p.click('#add-category')
            expect(field).to_have_value('North, East')
            expect(field).to_be_focused()
            expect(p.locator('#chosen button')).to_have_text(['Coast'])
            expect(p.locator('#category-status')).to_contain_text('inbox')
        p.click('#retry')
        expect(p.locator('#save')).to_be_enabled()
        expect(p.locator('#category-status')).to_be_empty()
        expect(field).to_have_value('North, East')
        if mobile: p.tap('#add-category')
        else: field.press('Enter')
        expect(p.locator('#chosen button')).to_have_text(['Coast','North, East'])
        p.click('#save')
        expect(p.locator('#original')).to_have_value('')
        assert p.evaluate("""async()=>{
          const db=await import('./store.js')
          return (await db.list()).find(r=>r.original==='Trail').categories
        }""")==['Coast','North, East']
        ctx.close()
        print('Pending category survives failed open and Retry OK',mobile)
    # An exact saved name can sort behind a full page of substring matches.
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        exact='North, East'
        names=[f'{i} {exact}' for i in range(1,6)]+['north, east',exact]
        p.evaluate("""async categories=>{
          const db=await import('./store.js')
          await db.save({title:'Regions',original:'Map',categories},[])
        }""",names)
        offline()
        if not mobile: p.click('#compose')
        p.fill('#original','Compass')
        p.click('#toggle-category')
        field=p.locator('#category')
        chips=p.locator('#chosen button')
        options=p.locator('#category-options button')
        other=[f'Point {i}' for i in range(19)]
        # Different casing remains ordinary comma-separated input.
        field.fill('NORTH, EAST')
        field.press('Enter')
        expect(chips).to_have_text(['NORTH','EAST'])
        chips.last.click()
        chips.first.click()
        field.fill(', '.join(other))
        field.press('Enter')
        for edit in [False,True]:
            if edit:
                if mobile: p.click('.dock [data-view=inbox]')
                p.locator('.result',has_text='Compass').click()
                p.click('#edit')
                expect(chips).to_have_text(other+[exact])
                p.fill('#title','Updated compass')
                chips.last.click()
            expect(chips).to_have_text(other)
            field.fill(exact)
            if not edit:
                offline()
                expect(field).to_have_value(exact)
            expect(options).to_have_count(5)
            expect(options.first).to_have_text(exact)
            expect(field).to_have_attribute('aria-invalid','false')
            if mobile: options.first.tap()
            else:
                field.press('ArrowDown')
                expect(options.first).to_be_focused()
                options.first.press('Enter')
            expect(chips).to_have_text(other+[exact])
            chips.last.click()
            field.fill(' '+exact+' ')
            if mobile: p.tap('#add-category')
            else: field.press('Enter')
            expect(chips).to_have_text(other+[exact])
            chips.last.click()
            field.fill(exact)
            p.click('#save')
            expect(p.locator('#original')).to_have_value('')
            saved=p.evaluate("""async()=>{
              const db=await import('./store.js')
              return (await db.list()).find(r=>r.original==='Compass')
            }""")
            assert saved['categories']==other+[exact]
            if edit: assert saved['title']=='Updated compass'
        ctx.close()
        print('Exact category at the limit in Quick Save and Edit OK',mobile)
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.save({title:'Field guide',original:'Trail map',categories:['Forest','Coast','North, East','Wetlands']},[])
          await db.save({title:'Bird census',original:'Harbour survey',categories:['Coast']},[])
        }""")
        offline()
        if not mobile: p.click('#compose')
        p.fill('#title','Shore birds')
        p.fill('#original','Herons at low tide')
        p.click('#toggle-category')
        field=p.locator('#category')
        chips=p.locator('#chosen button')
        field.fill('   ')
        p.click('#add-category')
        expect(p.locator('#category-status')).to_contain_text('Enter a category')
        field.fill('oas')
        field.press('ArrowDown')
        coast=p.locator('#category-options button',has_text='Coast')
        expect(coast).to_be_focused()
        coast.press('Enter')
        expect(field).to_be_focused()
        field.fill(' Coast ')
        field.press('Enter')
        expect(chips).to_have_text(['Coast'])
        expect(p.locator('#category-status')).to_contain_text('already')
        field.fill('Birds')
        field.press('Enter')
        field.fill('Nor')
        offline()
        expect(chips).to_have_text(['Coast','Birds'])
        expect(field).to_have_value('Nor')
        if mobile: p.tap('#category-options button')
        else: p.click('#category-options button')
        expect(chips).to_have_text(['Coast','Birds','North, East'])
        shot('categories-'+('mobile' if mobile else 'desktop'))
        offline()
        expect(field).to_be_visible()
        expect(chips).to_have_text(['Coast','Birds','North, East'])
        chips.last.press('Space')
        expect(field).to_be_focused()
        field.fill('x'*101)
        p.click('#save')
        expect(field).to_have_attribute('aria-invalid','true')
        expect(p.locator('#category-status')).to_contain_text('100')
        field.fill(','.join(str(i) for i in range(19)))
        field.press('Enter')
        expect(p.locator('#category-status')).to_contain_text('20')
        expect(chips).to_have_count(2)
        field.fill('Birds, Marsh')
        p.click('#save')
        expect(p.locator('.result').first).to_contain_text('Shore birds')
        if mobile: p.click('.dock [data-view=inbox]')
        p.click('#settings')
        p.select_option('#layout','compact')
        p.click('#appearance .primary')
        p.fill('#search','marsh')
        expect(p.locator('.result .badge bdi')).to_have_text('Marsh')
        expect(p.locator('.result')).to_have_accessible_name(re.compile('2 additional categories'))
        p.fill('#search','guide')
        p.click('#expand-filters')
        p.select_option('#type','text')
        p.select_option('#category-choice','Forest')
        p.click('.result')
        p.locator('#item-category button',has_text='Coast').press('Enter')
        expect(p.locator('#category-choice')).to_have_value('Coast')
        expect(p.locator('#search')).to_have_value('guide')
        expect(p.locator('#type')).to_have_value('text')
        expect(p.locator('.result')).to_be_focused()
        expect(p.locator('.result .badge')).to_be_visible()
        expect(p.locator('.result .badge')).to_contain_text('Coast')
        expect(p.locator('.result')).to_have_accessible_name(re.compile('3 additional categories'))
        shot('filtered-'+('mobile' if mobile else 'desktop'))
        p.go_back()
        expect(p.locator('#edit')).to_be_focused()
        expect(p.locator('#category-choice')).to_have_value('Forest')
        p.go_forward()
        expect(p.locator('.result')).to_be_focused()
        expect(p.locator('#category-choice')).to_have_value('Coast')
        p.click('.result')
        p.click('#edit')
        expect(chips).to_have_text(['Forest','Coast','North, East','Wetlands'])
        chips.first.press('Enter')
        p.remove_listener('dialog',accept_dialog)
        editor=p.evaluate('history.state.key')
        prompts=[]
        def keep_edit(dialog):
            prompts.append(dialog.message)
            dialog.dismiss()
        p.once('dialog',keep_edit)
        p.go_back()
        p.wait_for_function('key=>history.state.key===key',arg=editor)
        assert prompts==['Discard unsaved changes?']
        p.on('dialog',accept_dialog)
        expect(chips).to_have_text(['Coast','North, East','Wetlands'])
        field.fill('Coast')
        field.press('Enter')
        expect(chips).to_have_count(3)
        field.fill('x'*101)
        p.click('#save')
        expect(field).to_be_focused()
        expect(p.locator('#category-status')).to_contain_text('100')
        field.fill('<img src=x>')
        field.press('Enter')
        expect(chips.last).to_have_text('<img src=x>')
        expect(p.locator('#chosen img')).to_have_count(0)
        field.fill('bir')
        p.click('#category-options button')
        p.click('#save')
        expect(p.locator('.result')).to_be_focused()
        p.click('.result')
        expect(p.locator('#item-category button')).to_have_text(['Coast','North, East','Wetlands','<img src=x>','Birds'])
        expect(p.locator('#item-category img')).to_have_count(0)
        ctx.close()
        print('Offline category entry, editing and navigation OK',mobile)
    # Category names can match built-in filters, even after the last use is removed.
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          for (const title of ['Uncategorized','Today'])
            await db.save({title,original:'Field guide',categories:[title]},[])
        }""")
        offline()
        p.click(('.dock' if mobile else '#views')+' [data-view=inbox]')
        p.click('#expand-filters')
        choice=p.locator('#category-choice')
        choice.select_option(label='Category: Uncategorized')
        expect(p.locator('.result strong')).to_have_text(['Uncategorized'])
        p.click('#select-results')
        p.click('#select-visible')
        expect(p.locator('#selected-count')).to_have_text('1 selected')
        p.click('#categorize')
        p.fill('#batch-category','Uncategorized')
        p.click('#batch-remove')
        expect(p.locator('#batch')).to_be_hidden()
        expect(p.locator('#total')).to_have_text('0 captures')
        p.reload()
        expect(choice).to_have_value('Uncategorized')
        expect(choice.locator('option:checked')).to_have_text('Category: Uncategorized')
        expect(choice.get_by_role('option',name='Uncategorized',exact=True)).to_have_count(1)
        expect(p.get_by_role('button',name='Remove Category: Uncategorized filter')).to_have_text('Category: Uncategorized')
        choice.select_option(label='Uncategorized')
        expect(p.locator('.result strong')).to_have_text(['Uncategorized'])
        p.get_by_role('button',name='Remove Uncategorized filter').press('Enter')
        expect(choice).to_be_focused()
        expect(p.locator('#total')).to_have_text('2 captures')

        choice.select_option(value='Today')
        p.select_option('#date-choice','1')
        expect(p.locator('.result strong')).to_have_text(['Today'])
        p.click('.result')
        p.go_back()
        expect(p.locator('.result')).to_be_focused()
        category_button=p.get_by_role('button',name='Remove Category: Today filter',exact=True)
        date_button=p.get_by_role('button',name='Remove Today filter',exact=True)
        expect(category_button).to_have_text('Category: Today')
        expect(date_button).to_have_text('Today')
        date_button.press('Enter')
        expect(p.locator('#date-choice')).to_be_focused()
        expect(choice).to_have_value('Today')
        expect(p.locator('#total')).to_have_text('1 capture')
        p.select_option('#date-choice','1')
        category_button.press('Space')
        expect(choice).to_be_focused()
        expect(p.locator('#date-choice')).to_have_value('1')
        expect(p.locator('#total')).to_have_text('2 captures')
        ctx.close()
        print('Distinct category and built-in filters OK',mobile)

    # Local midnight to midnight across both DST transitions, offline.
    for mobile,zone,day in [(False,'America/Halifax','2026-03-08'),
                            (True,'Europe/Berlin','2026-10-25')]:
        ctx=b.new_context(timezone_id=zone,is_mobile=mobile,has_touch=mobile,
                          viewport={'width':390,'height':844} if mobile else {'width':1366,'height':850})
        p=page(ctx)
        today=datetime.fromisoformat(day).replace(tzinfo=ZoneInfo(zone))
        p.clock.set_fixed_time(today+timedelta(hours=12))
        offline()
        def midnight(offset):
            return int((today+timedelta(days=offset)).timestamp()*1000)
        def capture(title,when,**extra):
            return dict(id=title.replace(' ','-'),title=title,original='Coastal trail survey',
                        created=when,starred=True,**extra)
        captures=[
            capture('Tomorrow',midnight(1)),
            capture('Tide pools',midnight(1)-1,note='  '),
            capture('Harbour walk',midnight(0)),
            capture('Salt marsh',midnight(0)-1,note='Bring binoculars'),
            capture('Cliff path',midnight(-6)),
            capture('Lighthouse',midnight(-6)-1),
            capture('Boardwalk',midnight(-29)),
            capture('Old pier',midnight(-29)-1),
            capture('Dunes',midnight(0)+1,categories=['Uncategorized']),
            dict(capture('Map',midnight(0)+2),original='https://example.org/trail'),
            capture('Jetty',midnight(0)+3,archived=True)]
        p.click('#more')
        p.click('#backups')
        restore(json.dumps(dict(version=4,captures=captures)).encode(),'json','11 restored')
        p.click('#close')
        p.click(('.dock' if mobile else '#views')+' [data-view=starred]')
        p.fill('#search','trail')
        p.get_by_role('button',name='Filters',exact=True).click()
        p.select_option('#type','text')
        p.select_option('#category-choice',label='Category: Uncategorized')
        expect(p.locator('.result strong')).to_have_text(['Dunes'])
        p.select_option('#category-choice',' ')
        p.select_option('#note-choice','without')
        titles=p.locator('.result strong')
        for days,count in [('1',3),('30',6),('7',4)]:
            p.select_option('#date-choice',days)
            expect(titles).to_have_text(['Tide pools','Jetty','Harbour walk','Cliff path','Lighthouse','Boardwalk'][:count])
        expect(p.locator('.applied')).to_have_count(4)
        shot(('mobile' if mobile else 'desktop')+'-combined-filters')
        p.select_option('#sort-picker','oldest')
        p.locator('.result').first.click()
        p.reload()
        expect(p.locator('#edit')).to_be_visible()
        p.go_back()
        expect(p.locator('.result').first).to_be_focused()
        expect(titles).to_have_text(['Cliff path','Harbour walk','Jetty','Tide pools'])
        p.go_forward()
        expect(p.locator('#edit')).to_be_visible()
        p.go_back()
        p.click('#select-results')
        p.click('#select-visible')
        p.select_option('#date-choice','1')
        expect(p.locator('#list input:checked')).to_have_count(3)
        p.click('#cancel-batch')
        p.get_by_role('button',name='Remove Today filter').press('Enter')
        expect(p.locator('#date-choice')).to_be_focused()
        expect(titles).to_have_count(8)
        p.select_option('#note-choice','with')
        expect(titles).to_have_text(['Salt marsh'])
        p.select_option('#date-choice','1')
        expect(p.locator('#empty strong')).to_have_text('No matches')
        p.click('#expand-filters')
        p.locator('#clear-all').press('Space')
        expect(p.locator('#search')).to_be_focused()
        expect(p.locator('#search')).to_have_value('')
        expect(p.locator('.applied')).to_have_count(0)
        expect(p.locator('#sort-picker')).to_have_value('oldest')
        expect(titles).to_have_count(11)
        for scope,expected in [('archive',['Jetty']),('inbox',['Harbour walk','Tide pools']),
                               ('all',['Harbour walk','Jetty','Tide pools'])]:
            p.click(f'#scopes [data-scope={scope}]' if mobile else f'#views [data-view={scope}]')
            if not p.is_visible('#facets'): p.click('#expand-filters')
            p.select_option('#date-choice','1')
            p.select_option('#category-choice',' ')
            p.select_option('#type','text')
            p.select_option('#sort-picker','oldest')
            expect(titles).to_have_text(expected)
            p.select_option('#sort-picker','new')
            expect(titles).to_have_text(expected[::-1])
        ctx.close()
        print('Combined filters and local dates OK',zone)

    # A second tab can add a link after Quick Save loaded. No fetch or
    # navigation is needed to inspect the local copy, even offline.
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        other=page(ctx)
        p.bring_to_front()
        offline()
        link='https://example.org/coast?route=west'
        other.evaluate("""async link=>{
          const db=await import('./store.js')
          await db.save({title:'Coastal walks',original:' '+link+' ',archived:true,note:'Start at the pier'},
            [new File(['Map'],'route.txt')])
        }""",link)
        if not p.locator('#quick').is_visible(): p.click('#compose')
        p.fill('#original',' '+link+' ')
        p.fill('#title','Weekend itinerary')
        attachment={'name':'walk.txt','mimeType':'text/plain','buffer':payload}
        p.set_input_files('#attachments',attachment)
        traffic=[]
        p.on('request',lambda r:traffic.append(r.url))
        p.press('#original','Control+Enter')
        warning=p.get_by_role('dialog',name='Link already saved')
        expect(warning).to_be_visible()
        expect(warning).to_contain_text('Archive')
        shot('duplicate-'+('mobile' if mobile else 'desktop'))
        p.keyboard.press('Escape')
        expect(warning).to_be_hidden()
        expect(p.locator('#original')).to_have_value(' '+link+' ')
        p.click('#save')
        p.get_by_role('button',name='Open existing').click()
        expect(warning).to_contain_text('Start at the pier')
        warning.locator('summary').click()
        expect(warning.locator('pre')).to_have_text('Map')
        p.click('#duplicate-cancel')
        assert not traffic,traffic
        expect(p.locator('#title')).to_have_value('Weekend itinerary')
        p.click('#save')
        expect(warning).to_be_visible()
        p.evaluate('''()=>{
          const add=IDBObjectStore.prototype.add
          IDBObjectStore.prototype.add=function(){
            IDBObjectStore.prototype.add=add
            throw new DOMException('Full','QuotaExceededError')
          }
        }''')
        p.click('#duplicate-save')
        expect(p.locator('#save-error')).to_contain_text('Storage full')
        expect(p.locator('#pending-files')).to_contain_text('walk.txt')
        p.click('#save')
        p.get_by_role('button',name='Save another').click()
        expect(p.locator('.result')).to_have_count(1)
        assert p.evaluate("""async()=>{
          const rows=await (await import('./store.js')).list(true)
          return rows.length===2 && await rows[0].blobs[0].text()
        }""")==payload.decode()
        if not p.locator('#quick').is_visible(): p.click('[data-view=quick]' if mobile else '#compose')
        p.fill('#original',link)
        p.click('#save')
        expect(warning).to_contain_text('2 captures')
        other.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.remove((await db.list())[0])
        }""")
        p.click('#duplicate-open')
        expect(warning).to_contain_text('changed')
        p.reload()
        expect(p.locator('#original')).to_have_value(link)
        expect(warning).to_be_hidden()
        p.click('#save')
        expect(warning).to_be_visible()
        p.click('#duplicate-cancel')
        add('East coast',link.replace('west','east'))
        assert p.evaluate('''async()=>{
          const db=await import('./store.js')
          const create=()=>db.save({original:'http://example.org/race'},[])
          const results=await Promise.allSettled([create(),create()])
          const row=results.find(r=>r.status==='fulfilled').value
          await db.save({title:'Edited'},[],row)
          return results.filter(r=>r.reason instanceof db.DuplicateLink).length
        }''')==1
        ctx.close()

    # Undo is local to the most recent move, even across views and filters.
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          for (const [i,title] of ['Rock pools','Lighthouse walks','Coastal birds'].entries()) {
            await db.save({title,original:'North Bay',archived:i===0,starred:true,scene:i,
              categories:['Field notes']},i===2?[new File(['shore'],'walk.txt')]:[])
            await new Promise(resolve=>setTimeout(resolve,10))
          }
        }""")
        offline()
        nav='.dock' if mobile else '#views'
        p.click(nav+' [data-view=inbox]')
        p.locator('.result').first.click()
        p.press('#move','Enter')
        undo=p.get_by_role('button',name='Undo',exact=True)
        expect(undo).to_be_focused()
        expect(undo).to_have_accessible_description('1 capture archived')
        p.keyboard.press('Tab')
        expect(p.get_by_role('button',name='Dismiss undo')).to_be_focused()
        p.keyboard.press('Shift+Tab')
        expect(p.locator('#count-inbox')).to_have_text('1')
        expect(p.locator('#count-archive')).to_have_text('2')
        expect(p.locator('.result')).to_have_count(1)
        if not mobile: expect(p.locator('#detail')).to_contain_text('Lighthouse walks')
        p.keyboard.press('Enter')
        expect(p.locator('.result').first).to_be_focused()
        expect(p.locator('.result')).to_have_count(2)
        expect(p.locator('#count-archive')).to_have_text('1')
        if not mobile: expect(p.locator('#detail')).to_contain_text('Coastal birds')
        p.click(nav+' [data-view=starred]')
        p.fill('#search','Bay')
        def move_all(action):
            p.click('#select-results')
            p.click('#select-visible')
            p.click('#batch-'+action)
            expect(undo).to_be_focused()
        def states():
            return p.evaluate("""async()=> (await (await import('./store.js')).list())
              .map(r=>[r.archived,r.revision,r.title])""")
        before=states()
        move_all('archive')
        expect(p.locator('#move-status')).to_contain_text('2 captures archived')
        shot(('mobile' if mobile else 'desktop')+'-undo')
        # The second put fails. Nothing should commit, and keyboard retry works.
        moved=states()
        p.evaluate("""()=>{
          const put=IDBObjectStore.prototype.put
          let writes=0
          IDBObjectStore.prototype.put=function(...args){
            if (++writes===2) {
              IDBObjectStore.prototype.put=put
              throw new DOMException('Full','QuotaExceededError')
            }
            return put.apply(this,args)
          }
        }""")
        undo.press('Space')
        expect(p.locator('#undo-error')).to_contain_text('Storage full')
        expect(undo).to_be_focused()
        assert states()==moved
        undo.press('Enter')
        expect(undo).to_be_hidden()
        after=states()
        assert after[2]==before[2] and not any(r[0] for r in after[:2])
        assert p.evaluate("""async()=>{
          const row=(await (await import('./store.js')).list(true))[0]
          return row.starred && row.categories[0]==='Field notes' && await row.blobs[0].text()==='shore'
        }""")
        expect(p.locator('#search')).to_have_value('Bay')
        move_all('archive')
        move_all('restore')
        undo.click()
        expect(p.locator('#count-archive')).to_have_text('3')
        expect(undo).to_be_hidden()
        for deleted in [False,True]:
            move_all('restore' if not deleted else 'archive')
            p.evaluate("""async deleted=>{
              const db=await import('./store.js'), r=(await db.list()).at(-1)
              if (deleted) await db.remove(r)
              else await db.save({title:'New title'},[],r)
            }""",deleted)
            latest=states()
            undo.click()
            expect(p.locator('#undo-error')).to_contain_text('changed')
            expect(undo).to_be_hidden()
            assert states()==latest
            expect(p.locator('.result')).to_have_count(len(latest))
            if not deleted: expect(p.locator('#list')).to_contain_text('New title')
            p.click('#dismiss-undo')
        p.locator('.result').first.click()
        p.click('#move')
        expect(undo).to_be_visible()
        if not mobile:
            p.click('#edit')
            expect(undo).to_be_hidden()
            p.click('#cancel-edit')
            expect(undo).to_be_visible()
        p.click('[data-view=quick]' if mobile else '#compose')
        p.fill('#original','Keep this draft')
        undo.click()
        expect(undo).to_be_hidden()
        expect(p.locator('#original')).to_have_value('Keep this draft')
        expect(p.locator('#count-archive')).to_have_text('2')
        offline()
        expect(undo).to_be_hidden()
        expect(p.locator('#count-archive')).to_have_text('2')
        ctx.close()
        print('Offline archive and restore Undo OK',mobile)
    # On desktop the list stays interactive beside an unsaved edit.
    ctx=profile()
    p=page(ctx)
    offline()
    p.evaluate("""async()=>{
      const db=await import('./store.js')
      for (const title of ['Bay south','Bay west','Bay north']) {
        await new Promise(resolve=>setTimeout(resolve,10))
        await db.save({title,original:'Field notes',starred:true},[])
      }
    }""")
    offline()
    p.click('#views [data-view=starred]')
    links=p.locator('#list .result')
    stars=p.locator('#list .star')
    links.nth(1).click()
    p.click('#edit')
    p.fill('#title','Unsaved west')
    expect(stars.nth(1)).to_be_disabled()
    links.first.focus()
    p.keyboard.press('Tab')
    p.keyboard.press('Space')
    expect(links).to_have_count(2)
    expect(p.locator('#list .result:focus-visible')).to_contain_text('Bay west')
    expect(stars.first).to_be_disabled()
    p.keyboard.press('Tab')
    expect(links.last).to_be_focused()
    p.keyboard.press('Shift+Tab')
    expect(links.first).to_be_focused()
    expect(p.locator('#title')).to_have_value('Unsaved west')

    # Filtering out the edited row can leave no neighbour at all.
    p.fill('#search','south')
    links.first.focus()
    p.keyboard.press('Tab')
    p.keyboard.press('Enter')
    expect(p.locator('#empty button')).to_be_focused()
    expect(p.locator('#empty button')).to_have_text('Search all')
    expect(p.locator('#title')).to_have_value('Unsaved west')
    p.fill('#search','')
    expect(stars.first).to_be_disabled()
    expect(links.first).to_contain_text('Bay west')
    expect(p.locator('#title')).to_have_value('Unsaved west')
    ctx.close()
    print('Offline Starred focus beside an unsaved edit OK')

    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          for (const title of ['Bay south','Meadow','Bay west','Bay north']) {
            await new Promise(resolve=>setTimeout(resolve,10))
            await db.save({title,original:'Field notes',starred:title!=='Bay north'},[])
          }
        }""")
        offline()
        nav='.dock' if mobile else '#views'
        p.click(nav+' [data-view=inbox]')
        links=p.locator('#list .result')
        stars=p.locator('#list .star')
        links.first.focus()
        p.keyboard.press('Tab')
        for key,pressed in [('Space','true'),('Space','false'),('Enter','true'),('Enter','false'),('Space','true')]:
            p.keyboard.press(key)
            expect(stars.first).to_have_attribute('aria-pressed',pressed)
            expect(p.locator('#list .star:focus-visible')).to_have_accessible_name('Star Bay north')
        shot(('mobile' if mobile else 'desktop')+'-star-focus')
        p.keyboard.press('Tab')
        expect(links.nth(1)).to_be_focused()
        p.keyboard.press('Shift+Tab')
        expect(stars.first).to_be_focused()
        p.keyboard.press('Shift+Tab')
        expect(links.first).to_be_focused()

        p.click(nav+' [data-view=starred]')
        p.fill('#search','Bay')
        links.nth(1).focus()
        p.keyboard.press('Tab')
        for name in ['Bay south','Bay north']:
            p.keyboard.press('Space')
            expect(p.locator('#list .star:focus-visible')).to_have_accessible_name('Star '+name)
        p.keyboard.press('Enter')
        expect(p.locator('#empty button')).to_be_focused()
        expect(p.locator('#empty button')).to_have_text('Search all')
        p.locator('#clear-all').press('Enter')
        links.first.focus()
        p.keyboard.press('Tab')
        p.keyboard.press('Space')
        expect(p.locator('#empty button')).to_be_focused()
        expect(p.locator('#empty button')).to_have_text('View inbox')

        # A conflicting write must leave the focused control and its state intact.
        p.keyboard.press('Enter')
        links.first.focus()
        p.keyboard.press('Tab')
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.toggle((await db.list())[0],'starred')
        }""")
        p.keyboard.press('Space')
        expect(p.locator('#notice')).to_contain_text('Capture changed elsewhere')
        expect(stars.first).to_be_focused()
        expect(stars.first).to_have_attribute('aria-pressed','false')
        ctx.close()
        print('Offline row star focus, filtered removal and conflict OK',mobile)

    for mobile in [False,True]:
        device='mobile' if mobile else 'desktop'
        ctx=profile(mobile)
        p=page(ctx)
        if mobile: p.emulate_media(color_scheme='dark')
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          const items=[
            ['Low tide','Follow the path to the eastern cove.','Look for tide pools near the headland.',0],
            ['Shorebirds','Beyond the dunes, the tide leaves a ribbon of shells.','',5],
            ['Field records','Survey sheets for the north beach.','',1],
            ['Marsh trail','Cross the footbridge at sunrise.','Check the tide before setting out.',2],
            ['Tide tables','The morning crossing is best just after dawn.','',3],
          ]
          await db.save({title:'<img> [a.*] [A.*]',original:'İ'+ '水'.repeat(90000)+'🦀東京 [A.*] <svg> '+ 'x'.repeat(9000),categories:['Estuary']},[])
          await db.save({title:'Link',original:'https://example.org/Estuary'},[])
          for (const [title,original,note,scene] of items) {
            await new Promise(resolve=>setTimeout(resolve,10))
            await db.save({title,original,note,scene},title==='Field records'?[new File(['data'],'tide-log.txt')]:[])
          }
        }""")
        offline()
        if mobile: p.click('.dock [data-view=inbox]')
        def set_layout(layout):
            p.click('#settings')
            p.select_option('#layout',layout)
            p.click('#appearance .primary')
        p.fill('#search','  tIDe ')
        expect(p.locator('.result strong mark')).to_have_text(['Tide','tide'])
        expect(p.locator('.result .excerpt mark')).to_have_text(['tide','tide','tide'])
        expect(p.locator('.result .filename')).to_have_text('tide-log.txt')
        p.fill('#search','tide')
        if mobile: set_layout('gallery')
        shot(device+'-passages')
        set_layout('compact')
        excerpt=p.locator('.result .excerpt').first
        assert excerpt.bounding_box()['height']<=18
        p.fill('#search','[a.*]')
        expect(p.locator('.result strong mark')).to_have_text(['[a.*]','[A.*]'])
        expect(excerpt.locator('mark')).to_have_text('[A.*]')
        expect(excerpt).to_contain_text('🦀東京 [A.*] <svg>')
        expect(p.locator('.row-copy img,.row-copy svg')).to_have_count(0)
        assert len(excerpt.text_content())<=142
        p.fill('#search','東京')
        expect(excerpt.locator('mark')).to_have_text('東京')
        p.fill('#search','Estuary')
        expect(p.locator('.result')).to_have_count(2)
        expect(p.locator('.result mark,.result .excerpt')).to_have_count(0)
        p.fill('#search','')
        expect(p.locator('.result .quote').first).to_be_hidden()
        set_layout('gallery')
        expect(p.locator('.result .quote').first).to_be_visible()
        expect(p.locator('.result .quote').nth(1)).to_have_text('Check the tide before setting out.')
        assert len(p.locator('.result .quote').last.text_content())<=142
        if mobile: p.set_viewport_size({'width':320,'height':640})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        ctx.close()
        print(device,'offline matching passages and Gallery fallback OK')

    for mobile in [False,True]:
        device='mobile' if mobile else 'desktop'
        ctx=profile(mobile)
        p=page(ctx)
        if mobile: p.set_viewport_size({'width':360,'height':560})
        name='SKYDIVE TEST 2026-12-24 attachment.txt'
        other='Notes <img src=x>.txt'
        p.set_input_files('#attachments',[
            {'name':f,'mimeType':'text/plain','buffer':payload} for f in [other,name]])
        add('Recovery checklist','Synthetic backup recovery test.')
        offline()
        if mobile: p.click('.dock [data-view=inbox]')
        for term in ['backup',name,'ATTACHment.tXt','  yDiVe  ']:
            p.fill('#search',term)
            expect(p.locator('.result')).to_contain_text('Recovery checklist')
        expect(p.locator('.result')).to_contain_text(name)
        p.fill('#search','attachment.txt')
        shot(device+'-filename-search')
        p.fill('#search','.txt')
        expect(p.locator('.result')).to_have_count(1)
        expect(p.locator('.result')).to_contain_text(other)
        expect(p.locator('.result')).to_contain_text(name)
        expect(p.locator('.result img')).to_have_count(0)
        p.fill('#search','low tide at noon')
        expect(p.locator('.result')).to_have_count(0)
        p.fill('#search','skydive')
        p.click('.result')
        p.go_back()
        expect(p.locator('#search')).to_have_value('skydive')
        p.click('.result')
        p.click('#edit')
        p.click(f'[aria-label="Remove {name}"]')
        p.click('#save')
        expect(p.locator('#original')).to_have_value('')
        expect(p.locator('.result')).to_have_count(0)
        p.fill('#search','Notes <')
        expect(p.locator('.result')).to_contain_text(other)
        p.click('.dock [data-view=starred]' if mobile else '#views [data-view=starred]')
        p.fill('#search','Notes <')
        expect(p.locator('.result')).to_have_count(0)
        ctx.close()
        print(device,'offline filename search, history, removal and scope OK')
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        add('North Bay','Sketch of a coastal path')
        compose='.dock [data-view=quick]' if mobile else '#compose'
        for view in ['starred','archive']*2:
            if mobile:
                p.click('.dock [data-view=starred]' if view=='starred' else '[data-scope=archive]')
                p.click(compose)
            else:
                p.click('#views [data-view='+view+']')
            p.click('#close-composer')
            expect(p.locator('#quick')).to_be_hidden()
            expect(p.locator('#empty')).to_contain_text(
                'No starred captures yet' if view=='starred' else 'Your archive is empty')
            if view==('archive' if mobile else 'starred'):
                shot(('mobile' if mobile else 'desktop')+'-quick-dismissed')
            p.click(compose)
            expect(p.locator('#original')).to_be_focused()
            p.go_back()
            expect(p.locator('#quick')).to_be_hidden()
            p.go_forward()
            expect(p.locator('#original')).to_be_visible()
            p.fill('#original','Keep this draft')
            p.remove_listener('dialog',accept_dialog)
            p.click('#close-composer')
            expect(p.locator('#original')).to_have_value('Keep this draft')
            expect(p.locator('#quick')).to_be_visible()
            p.on('dialog',accept_dialog)
            p.click('#close-composer')
            p.click('#empty button')
            expect(p.locator('.result')).to_contain_text('North Bay')
        ctx.close()
        print('Empty collection dismissal, history and draft guard OK',mobile)

    # An older tab can keep a real upgrade blocked even after onblocked fires.
    ctx=profile()
    holder=ctx.new_page()
    holder.route(url,lambda route:route.fulfill(content_type='text/html',body='<link rel="icon" href="data:,">'))
    holder.goto(url)
    holder.evaluate("""()=>new Promise((resolve,reject)=>{
      const req=indexedDB.open('knowledge-inbox:/knowledge-inbox-pwa/',1)
      req.onupgradeneeded=()=>req.result.createObjectStore('captures',{keyPath:'id'}).add({
        id:'legacy',title:'Tide chart',original:'North Bay',note:'',created:123,files:[],blobs:[]
      })
      req.onerror=()=>reject(req.error)
      req.onsuccess=()=>{window.held=req.result; resolve()}
    })""")
    p=page(ctx)
    retry=p.get_by_role('button',name='Retry',exact=True)
    expect(retry).to_be_visible()
    expect(p.locator('#load-status')).to_contain_text('other Inbox tabs')
    p.fill('#original','Field notes')
    retry.click()
    expect(p.locator('#list')).to_have_attribute('aria-busy','true')
    holder.close()
    expect(p.locator('.result')).to_contain_text('Tide chart')
    expect(p.locator('#original')).to_have_value('Field notes')
    expect(p.locator('#save')).to_be_enabled()
    ctx.close()
    print('Blocked upgrade, queued retry and legacy record recovery OK')

    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        expect(p.locator('#empty' if not mobile else '#load-status')).to_contain_text(
            'Your inbox is clear' if not mobile else 'No recent captures')
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.save({title:'North Bay',original:'Shoreline'},[new File(['sand'],'beach.txt')])
        }""")
        if mobile:
            p.fill('#title','Morning walk')
        else:
            # Leave a history entry whose saved view must not reset a new draft.
            p.click('#views [data-view=starred]')
        p.add_init_script("""{
          const open=indexedDB.open.bind(indexedDB)
          window.attempts=0
          indexedDB.open=(...args)=>{
            if (++attempts>2) return open(...args)
            const req={error:new DOMException('Unavailable','UnknownError')}
            window.failOpen=()=>req.onerror()
            return req
          }
          const getAll=IDBIndex.prototype.getAll
          IDBIndex.prototype.getAll=function(){
            IDBIndex.prototype.getAll=getAll
            this.objectStore.transaction.abort()
          }
        }""")
        offline()
        status=p.locator('#load-status[role=status]')
        expect(status).to_have_text('Loading local inbox…')
        expect(p.locator('#list')).to_have_attribute('aria-busy','true')
        p.evaluate('failOpen()')
        retry=p.get_by_role('button',name='Retry',exact=True)
        expect(retry).to_be_visible()
        if not mobile: p.fill('#search','Bay')
        p.fill('#original','Check the tide before the morning walk.')
        p.set_input_files('#attachments',{'name':'beach.txt','mimeType':'text/plain','buffer':payload})
        p.press('#original','Control+Enter')
        expect(p.locator('#save')).to_be_disabled()
        expect(p.locator('#backups')).to_be_disabled()
        expect(p.locator('#empty')).to_be_hidden()
        expect(p.locator('#total')).to_have_text('')
        expect(p.locator('#select-results')).to_be_hidden()
        shot(('mobile' if mobile else 'desktop')+'-load-error')
        retry.press('Enter')
        expect(status).to_have_text('Loading local inbox…')
        retry.press('Enter')
        assert p.evaluate('attempts')==2
        p.evaluate('failOpen()')
        expect(retry).to_be_focused()
        retry.click() # Open succeeds, read aborts
        expect(retry).to_be_visible()
        retry.click()
        expect(p.locator('.result')).to_contain_text('North Bay')
        assert p.evaluate('attempts')==4
        if mobile: expect(p.locator('#title')).to_have_value('Morning walk')
        else: expect(p.locator('#search')).to_have_value('Bay')
        expect(p.locator('#original')).to_have_value('Check the tide before the morning walk.')
        expect(p.locator('#pending-files')).to_contain_text('beach.txt')
        p.click('#save')
        expect(p.locator('.result')).to_have_count(2)
        p.click('#select-results')
        p.click('#select-visible')
        expect(p.locator('#selected-count')).to_have_text('2 selected')
        p.click('#cancel-batch')
        p.locator('.result').last.click()
        assert download('#files button')==b'sand'
        p.go_back()
        expect(p.locator('.result')).to_have_count(2)
        p.click('#more'); p.click('#backups')
        archive=download('#tar')
        assert payload in archive and b'sand' in archive
        restore(archive,'tar','0 restored · 2 skipped')
        ctx.close()
    print('Offline open/read failures, drafts, same-name files, selection, history and backups OK')

    # List edits do not push history entries. A blank draft must not let the
    # pre-reload snapshot replace a newer query, filter or sort during recovery.
    for failure,control in [('open','back'),('read','forward'),('open','edit'),('read','edit'),
                            ('open','search'),('read','search'),('read','type'),('open','sort')]:
        ctx=profile()
        p=page(ctx)
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.save({title:'North',original:'Shoreline'},[])
          await new Promise(resolve=>setTimeout(resolve,10))
          await db.save({title:'South',original:'https://example.org/'},[])
        }""")
        p.click('#find')
        p.fill('#search','North')
        p.click('#views [data-view=inbox]')
        p.fill('#search','South')
        # One normal reload loads the fixtures and confirms saved navigation.
        offline()
        expect(p.locator('#search')).to_have_value('South')
        expect(p.locator('.result')).to_have_count(1)
        p.add_init_script("""{
          const open=indexedDB.open.bind(indexedDB)
          const failure='%s'
          let first=true
          indexedDB.open=(...args)=>{
            if (first) {
              first=false
              if (failure==='open') throw new DOMException('Denied','SecurityError')
              const getAll=IDBIndex.prototype.getAll
              IDBIndex.prototype.getAll=function(){
                IDBIndex.prototype.getAll=getAll
                this.objectStore.transaction.abort()
              }
              return open(...args)
            }
            // Keep Retry pending until the last control edit has landed.
            const pending={}
            window.finishRetry=()=>{
              const request=open(...args)
              request.onsuccess=()=>{pending.result=request.result; pending.onsuccess()}
            }
            return pending
          }
        }""" % failure)
        offline()
        expect(p.locator('#retry')).to_be_visible()
        expect(p.locator('#original')).to_have_value('')
        def traverse(direction,query):
            direction()
            expect(p.locator('#search')).to_have_value(query)
        if control in ('back','forward','edit'):
            traverse(p.go_back,'North')
        if control=='edit':
            p.fill('#search','Shore')
            traverse(p.go_forward,'South')
        if control=='search': p.fill('#search','North')
        p.click('#retry')
        if control=='forward': traverse(p.go_forward,'South')
        if control=='edit':
            traverse(p.go_back,'Shore')
            traverse(p.go_forward,'South')
            traverse(p.go_back,'Shore')
            p.fill('#search','Shoreline')
        if control=='type':
            p.click('#expand-filters')
            p.select_option('#date-choice','7')
            p.select_option('#note-choice','without')
            p.select_option('#type','text')
        if control=='sort': p.select_option('#sort-picker','oldest')
        p.evaluate('finishRetry()')
        expect(p.locator('#list')).to_have_attribute('aria-busy','false')
        def check_targets(query,targets):
            scope='all' if control in ('back','forward','edit') and query!='South' else 'inbox'
            expect(p.locator(f'#views [data-view={scope}]')).to_have_attribute('aria-current','page')
            expect(p.locator('#search')).to_have_value(query)
            expect(p.locator('.result strong')).to_have_text(targets)
            p.click('#select-results')
            p.click('#select-visible')
            assert p.locator('#list input:checked').evaluate_all(
                "boxes=>boxes.map(box=>box.getAttribute('aria-label'))")==['Select '+name for name in targets]
            p.click('#cancel-batch')
        if control=='type':
            expect(p.locator('#facets')).to_be_visible()
            expect(p.locator('#date-choice')).to_have_value('7')
            expect(p.locator('#note-choice')).to_have_value('without')
            expect(p.locator('#type')).to_have_value('text')
        if control=='sort': expect(p.locator('#sort-picker')).to_have_value('oldest')
        if control=='forward':
            check_targets('South',['South'])
            p.go_back()
            check_targets('North',['North'])
        elif control in ('back','edit'):
            query='Shoreline' if control=='edit' else 'North'
            check_targets(query,['North'])
            p.go_forward()
            check_targets('South',['South'])
            p.go_back()
            check_targets(query,['North'])
        else:
            check_targets('North' if control=='search' else '',['North','South'] if control=='sort' else ['North'])
        ctx.close()
        print('Offline retry preserves list and selection',failure,control)

    # Selection is scoped to visible results and never persisted in history.
    for mobile in [False,True]:
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          const titles=['Wildflower calendar','Salt marshes','The lighthouse trail','Low tide at North Bay','A field guide to shorebirds']
          for (const [i,title] of titles.entries()) {
            await new Promise(resolve=>setTimeout(resolve,10))
            await db.save({title,original:i?'Coastal walks':'Meadow',categories:['Nature',i?'Coast':'Garden'],
              note:i===4?'Look for sandpipers at the water’s edge.':'',scene:i,archived:i===2,starred:true},
              i===4?[new File(['shore'],'walk.txt',{type:'text/plain'})]:[])
          }
        }""")
        offline()
        p.click(('.dock' if mobile else '#views')+' [data-view=starred]')
        p.fill('#search','Coast')
        boxes=p.locator('#list input')
        for layout in ['compact','gallery','reading']:
            p.click('#settings')
            p.select_option('#layout',layout)
            p.click('#appearance .primary')
            p.press('#select-results','Enter')
            expect(p.locator('#select-visible')).to_be_focused()
            expect(boxes).to_have_count(4)
            expect(p.locator('.result .type-icon').first).to_be_visible()
            boxes.first.press('Space')
            expect(boxes.first).to_be_checked()
            expect(p.locator('#batch-restore')).to_be_disabled()
            p.locator('.result').nth(2).click()
            expect(p.locator('#selected-count')).to_have_text('2 selected')
            expect(p.locator('#batch-archive')).to_have_text('Archive (1)')
            expect(p.locator('#batch-restore')).to_have_text('Restore (1)')
            if layout==('gallery' if mobile else 'reading'):
                if not mobile:
                    p.click('#categorize')
                    p.fill('#batch-category','Field trip')
                shot(('mobile' if mobile else 'desktop')+'-selection')
            p.press('#cancel-batch','Enter')
            expect(p.locator('#select-results')).to_be_focused()
        p.click('#select-results')
        p.click('#select-visible')
        expect(p.locator('#selected-count')).to_have_text('4 selected')
        p.fill('#search','shorebirds')
        p.fill('#search','Coast')
        expect(p.locator('#selected-count')).to_have_text('1 selected')
        p.click('#categorize')
        p.fill('#batch-category','Field trip')
        p.click('#batch-add')
        expect(p.locator('#batch')).to_be_hidden()
        def records():
            return p.evaluate("""async()=>{
              const db=await import('./store.js')
              return (await db.list()).map(r=>[r.categories,r.archived,r.revision])
            }""")
        saved=records()
        assert saved[0][0]==['Nature','Coast','Field trip']
        assert all('Field trip' not in row[0] for row in saved[1:])
        for action in ['archive','restore','remove']:
            p.click('#select-results')
            p.click('#select-visible')
            if action=='remove':
                p.click('#categorize')
                p.fill('#batch-category','Coast')
            p.click('#batch-'+action)
            expect(p.locator('#batch')).to_be_hidden()
            after=records()
            assert after[-1]==saved[-1]
            assert all(row[1]==(action=='archive') for row in after[:4])
            if action=='archive': assert after[2]==saved[2]
        assert after[0][0]==['Nature','Field trip'] and after[1][0]==['Nature']
        assert p.evaluate("""async()=>{
          const db=await import('./store.js')
          const tar=await db.backup(true)
          return tar.size>0 && await (await db.list(true))[0].blobs[0].text()==='shore'
        }""")
        p.fill('#search','')
        p.click('#select-results')
        p.click('#select-visible')
        # A synchronous failure on a later write must also undo the first.
        p.evaluate('''()=>{
          const put=IDBObjectStore.prototype.put
          let writes=0
          IDBObjectStore.prototype.put=function(...args) {
            if (++writes===2) {
              IDBObjectStore.prototype.put=put
              throw new DOMException('Full','QuotaExceededError')
            }
            return put.apply(this,args)
          }
        }''')
        p.click('#batch-archive')
        expect(p.locator('#batch-error')).to_contain_text('Storage full')
        assert records()==after
        # Simulate another tab changing the last record after selection.
        p.evaluate("""async()=>{
          const db=await import('./store.js')
          await db.toggle((await db.list()).at(-1),'starred')
        }""")
        before=records()
        p.click('#batch-archive')
        expect(p.locator('#batch-error')).to_contain_text('changed elsewhere')
        assert records()==before
        expect(p.locator('#selected-count')).to_have_text('5 selected')
        p.keyboard.press('Escape')
        expect(p.locator('#batch')).to_be_hidden()
        p.click('#select-results')
        p.click('#select-visible')
        p.go_back()
        expect(p.locator('#batch')).to_be_hidden()
        p.go_forward()
        expect(p.locator('#batch')).to_be_hidden()
        p.click('.dock [data-view=quick]' if mobile else '#compose')
        p.fill('#original','Unsaved walk')
        p.click('#select-results')
        boxes.first.check()
        p.click('#batch-archive')
        expect(p.locator('#batch')).to_be_hidden()
        expect(p.locator('#original')).to_have_value('Unsaved walk')
        offline()
        expect(p.locator('#original')).to_have_value('Unsaved walk')
        assert records()[0][1]
        ctx.close()
        print('Offline selection, category preservation, backup and atomic rollback OK',mobile)

    # Reader actions must use the visible list, including refinements made
    # while the desktop reader is open and the separate Recent list on phones.
    for mobile,action in [(False,'edit'),(True,'delete'),(True,'recent')]:
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        captures=[dict(id=f'field-{i}',title=f'Title {i}',original='Field notes',
                       starred=True,categories=['Coast'],created=1750000000000+i)
                  for i in range(1,6)]
        p.click('#more')
        p.click('#backups')
        restore(json.dumps(dict(version=4,captures=captures)).encode(),'json','5 restored')
        p.click('#close')
        p.click(('.dock' if mobile else '#views')+' [data-view=starred]')
        if action=='recent':
            p.tap('.dock [data-view=quick]')
            p.locator('.result').first.tap()
            p.tap('#move')
            expect(p.locator('#recent')).to_be_visible()
            expect(p.locator('.result').first).to_be_focused()
            expect(p.locator('.result').first).to_contain_text('Title 4')
        else:
            p.fill('#search','Title')
            if mobile:
                p.click('#expand-filters')
                p.select_option('#category-choice','Coast')
                p.select_option('#sort-picker','oldest')
            p.locator('.result').filter(has_text='Title 4').click()
            if action=='edit':
                p.fill('#search','Title 4')
                p.select_option('#sort-picker','oldest')
                p.go_back()
                expect(p.locator('.result').first).to_be_focused()
                expect(p.locator('#search')).to_have_value('Title 4')
                expect(p.locator('#sort-picker')).to_have_value('oldest')
                p.go_forward()
                p.click('#edit')
                p.fill('#note','Check nesting sites')
                p.click('#save')
                expect(p.locator('#edit-actions')).to_be_hidden()
                expect(p.locator('#search')).to_have_value('Title 4')
                expect(p.locator('.result')).to_have_count(1)
                expect(p.locator('#annotation')).to_have_text('Check nesting sites')
            else:
                p.tap('#delete')
                expect(p.locator('#search')).to_be_visible()
                expect(p.locator('#search')).to_have_value('Title')
                expect(p.locator('#category-choice')).to_have_value('Coast')
                expect(p.locator('.result')).to_have_count(4)
            expect(p.locator('#sort-picker')).to_have_value('oldest')
            expect(p.locator('#page-title')).to_have_text('Starred')
            expect(p.locator('.result').first).to_be_focused()
        print('Offline reader action OK',action)
        ctx.close()

    for base,mobile in product([url.removesuffix('knowledge-inbox-pwa/'),url],[False,True]):
        ctx=profile(mobile,base)
        p=page(ctx,base)
        offline()
        restore_transects()
        if mobile:
            p.tap('.dock [data-view=quick]')
            recent=p.locator('.result').last
            recent.tap()
            expect(p.locator('#back')).to_have_text('Recent')
            p.tap('#back')
            expect(recent).to_be_focused()
        p.click(('.dock' if mobile else '#views')+' [data-view=starred]')
        p.fill('#search','Kittiwake')
        p.click('#expand-filters')
        p.select_option('#category-choice','Seabirds')
        p.select_option('#type','text')
        p.select_option('#sort-picker','oldest')
        target=p.locator('.result').nth(11)
        target.evaluate("el=>el.scrollIntoView({block:'center'})")
        position="scrollY + document.querySelector('#browse').scrollTop"
        top=p.evaluate(position)
        assert top>0
        def check_history():
            state=p.evaluate('history.state')
            assert p.url==base and set(state)=={'key','index'}
            assert len(state['key'])==36 and type(state['index'])==int
            assert not any(term in str(state) for term in ('transect','Kittiwake','Seabirds'))
        if mobile: target.tap()
        else: target.press('Enter')
        expect(p.locator('#item-title')).to_have_text('Transect 12')
        check_history()
        if mobile:
            expect(p.locator('#back')).to_have_text('Starred')
            shot('mobile-history')
        def check_return():
            expect(target).to_be_focused()
            expect(p.locator('#search')).to_have_value('Kittiwake')
            expect(p.locator('#category-choice')).to_have_value('Seabirds')
            expect(p.locator('#type')).to_have_value('text')
            expect(p.locator('#sort-picker')).to_have_value('oldest')
            expect(p.locator('[data-view=starred][aria-current=page]').first).to_be_attached()
            assert abs(p.evaluate(position)-top)<=1
        p.go_back()
        check_return()
        if not mobile: shot('desktop-history')
        p.go_forward()
        expect(p.locator('#item-title')).to_have_text('Transect 12')
        p.click('#edit')
        p.fill('#note','Keep this unsaved edit')
        p.remove_listener('dialog',accept_dialog)
        prompts=[]
        def decline(dialog):
            prompts.append(dialog.message)
            dialog.dismiss()
        p.on('dialog',decline)
        check_history()
        editor=p.evaluate('history.state')
        p.go_back()
        p.wait_for_function('key=>history.state.key===key',arg=editor['key'])
        assert prompts==['Discard unsaved changes?']
        expect(p.locator('#note')).to_have_value('Keep this unsaved edit')
        p.remove_listener('dialog',decline)
        p.on('dialog',accept_dialog)
        p.go_back()
        expect(p.locator('#detail')).to_be_visible()
        p.go_forward()
        expect(p.locator('#note')).to_have_value('')
        p.fill('#note','Review on Friday')
        p.click('#save')
        check_return()
        offline()
        check_return()
        check_history()
        print('Offline browsing history OK',base,mobile)
        ctx.close()

    # A symbol draft survives offline reload and editing back to a landscape.
    ctx=profile()
    p=page(ctx)
    offline()
    p.fill('#original','Evening observation')
    p.click('#draft-icon')
    p.press('#art-symbols [aria-label="Moon"]','Space')
    p.press('#art-hues [aria-label="Teal"]','Enter')
    expect(p.locator('#art-caption')).to_contain_text('Teal Moon')
    expect(p.locator('#draft-icon .scene')).to_be_visible()
    p.click('#apply-art')
    offline()
    expect(p.locator('#draft-icon [data-hue=Teal] use')).to_have_attribute('href','#Moon')
    p.click('#save')
    expect(p.locator('.result [data-hue=Teal] use')).to_have_attribute('href','#Moon')
    p.click('.result')
    expect(p.locator('#item-cover [data-hue=Teal] use')).to_have_attribute('href','#Moon')
    p.click('#edit')
    p.click('#draft-icon')
    expect(p.locator('#art-symbols [aria-pressed=true]')).to_have_attribute('aria-label','Moon')
    p.click('#art-gallery [aria-label=coast]')
    p.click('#apply-art')
    p.click('#save')
    expect(p.locator('.result .scene use')).to_have_attribute('href','#coast')
    ctx.close()

    # Named landscapes keep the same identity through collapsing, draft reload and save.
    for mobile in [False,True]:
        device='mobile' if mobile else 'desktop'
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        p.fill('#original','Northern lights over the ridge')
        p.click('#draft-icon')
        expect(p.locator('#art-gallery button:visible')).to_have_count(6)
        p.press('#art-more','Enter')
        expect(p.locator('#art-gallery button:visible')).to_have_count(24)
        p.press('#art-gallery [aria-label=Aurora]','Space')
        expect(p.locator('#art-preview use')).to_have_attribute('href','#gallery-Aurora')
        shot(device+'-landscapes')
        p.click('#art-more')
        expect(p.locator('#art-caption')).to_contain_text('Aurora')
        p.click('#apply-art')
        offline()
        expect(p.locator('#draft-icon use')).to_have_attribute('href','#gallery-Aurora')
        p.click('#draft-icon')
        expect(p.locator('#art-gallery [aria-pressed=true]')).to_be_visible()
        p.click('#art-gallery [aria-label=Sail]')
        p.keyboard.press('Escape')
        expect(p.locator('#draft-icon use')).to_have_attribute('href','#gallery-Aurora')
        p.click('#save')
        expect(p.locator('.result .scene use')).to_have_attribute('href','#gallery-Aurora')
        ctx.close()

    # Restore the original numeric choices and Automatic into an empty library.
    ctx=profile()
    p=page(ctx)
    offline()
    p.evaluate("""async () => {
      const db = await import('./store.js')
      const choices = [null,0,1,2,3,4,5]
      if (db.scenes.join(',')!=='coast,alpine,forest,dunes,moon,isles') throw Error('Legacy covers changed')
      for (const scene of choices) await db.save({original:'Scene '+scene,scene},[])
      await db.save({original:'Symbol',scene:null,symbolArt:'Rose:Tag'},[])
      for (const landscapeArt of db.landscapes)
        await db.save({original:landscapeArt,scene:null,landscapeArt},[])
      for (const bad of [{landscapeArt:'Auro'}, {landscapeArt:'Aurora',scene:0},
                         {landscapeArt:'Sail',symbolArt:'Rose:Tag'}, {scene:6}]) {
        const row = {id:'invalid',original:'Invalid',created:1,scene:null,...bad}
        const file = new File([JSON.stringify({version:4,captures:[row]})],'bad.json')
        let rejected = false
        try { await db.restore(file) } catch { rejected = true }
        if (!rejected) throw Error('Invalid artwork imported')
      }
      for (const invalid of ['Blue:Unknown','Green:Star','Rose:Tag:extra',42])
        if (db.validArt({scene:null,symbolArt:invalid})) throw Error('Invalid symbol accepted')
      for (const ext of ['json','tar']) {
        const backup = new File([await db.backup(ext==='tar')],'art.'+ext)
        for (const row of await db.list()) await db.remove(row)
        await db.restore(backup)
        const rows = await db.list()
        for (const name of db.landscapes) {
          const row = rows.find(row=>row.original===name)
          if (row?.landscapeArt!==name || row.scene!==null) throw Error('Lost '+name+' in '+ext)
        }
        const symbol = rows.find(row=>row.original==='Symbol')
        if (symbol?.symbolArt!=='Rose:Tag' || symbol.scene!==null) throw Error('Lost symbol in '+ext)
        for (const scene of choices)
          if (rows.find(row=>row.original==='Scene '+scene)?.scene!==scene)
            throw Error('Changed artwork in '+ext)
      }
    }""")
    ctx.close()

    for base,mobile in product([url.removesuffix('knowledge-inbox-pwa/'),url],[False,True]):
        ctx=profile(mobile,base)
        ctx.add_init_script("""{
          const create = URL.createObjectURL, revoke = URL.revokeObjectURL
          const previews = new Set()
          Object.defineProperty(HTMLHtmlElement.prototype,'previewCount',{get:()=>previews.size})
          URL.createObjectURL = blob => {
            const url = create(blob)
            if (blob.type.startsWith('image/')) previews.add(url)
            return url
          }
          URL.revokeObjectURL = url => { previews.delete(url); revoke(url) }
        }""")
        p=page(ctx,base)
        offline()
        def check_image(parent,width):
            img=p.locator(parent+' img')
            expect(img).to_be_visible()
            expect(img).to_have_js_property('naturalWidth',width)
            assert img.get_attribute('src').startswith('blob:')
            expect(p.locator('html')).to_have_js_property('previewCount',0)
        def image_file(name,width):
            data=p.evaluate("""width=>{
              const canvas=document.createElement('canvas')
              canvas.width=width
              canvas.height=360
              const c=canvas.getContext('2d')
              const sky=c.createLinearGradient(0,0,0,290)
              sky.addColorStop(0,'#624d88')
              sky.addColorStop(1,'#ffa171')
              c.fillStyle=sky
              c.fillRect(0,0,width,360)
              c.fillStyle='#ffdb83'
              c.beginPath()
              c.arc(width/2,172,80,0,2*Math.PI)
              c.fill()
              for (const [i,color] of ['#955776','#573960','#222847'].entries()) {
                c.fillStyle=color
                c.beginPath()
                c.moveTo(0,360)
                for(let x=0;x<=width;x++)
                  c.lineTo(x,195+50*i+36*Math.sin(x/75+i*2)+6*Math.sin(x/15+i))
                c.lineTo(width,360)
                c.fill()
              }
              return canvas.toDataURL().split(',')[1]
            }""",width)
            return {'name':name,'mimeType':'image/png','buffer':base64.b64decode(data)}
        first=image_file('sunset.png',640)
        second=image_file('ridge.png',360)
        bad={'name':'broken.png','mimeType':'image/png','buffer':b'bad png'}
        svg={'name':'link.svg','mimeType':'image/svg+xml','buffer':b'<svg xmlns="http://www.w3.org/2000/svg"/>'}
        p.set_input_files('#attachments',[svg,bad,second,first])
        check_image('#draft-icon',360)
        p.click('[aria-label="Remove ridge.png"]')
        check_image('#draft-icon',640)
        p.click('[aria-label="Remove sunset.png"]')
        expect(p.locator('html')).to_have_js_property('previewCount',0)
        expect(p.locator('#draft-icon .scene')).to_be_visible()
        p.click('#clear-draft')
        p.fill('#title','Sunset over the ridge')
        p.fill('#original','Color study for the trail guide.')
        p.set_input_files('#attachments',first)
        check_image('#draft-icon',640)
        offline()
        expect(p.locator('#draft-icon .scene')).to_be_visible()
        expect(p.locator('#save')).to_be_disabled()
        p.set_input_files('#attachments',first)
        check_image('#draft-icon',640)
        if base==url: shot(('mobile' if mobile else 'desktop')+'-image-draft')
        p.click('#save')
        check_image('.result',640)
        p.click('.result')
        check_image('#item-cover',640)
        if base==url: shot(('mobile' if mobile else 'desktop')+'-image-reader')
        assert download('#files button')==first['buffer']
        p.click('#edit')
        p.click('#pending-files button')
        p.set_input_files('#attachments',second)
        check_image('#draft-icon',360)
        p.click('#draft-icon')
        check_image('#art-preview',360)
        p.press('#art-gallery [aria-label="coast"]','Space')
        expect(p.locator('#art-preview use')).to_have_attribute('href','#coast')
        check_image('#draft-icon',360)
        p.press('#apply-art','Enter')
        expect(p.locator('#draft-icon')).to_be_focused()
        expect(p.locator('#draft-icon use')).to_have_attribute('href','#coast')
        def saved_scene():
            return p.evaluate("async () => (await (await import('./store.js')).list())[0].scene")
        assert saved_scene() is None
        p.click('#save')
        expect(p.locator('.result .scene')).to_be_visible()
        p.click('.result')
        expect(p.locator('#item-cover .scene')).to_be_visible()
        p.click('#edit')
        p.click('#draft-icon')
        expect(p.locator('#art-preview use')).to_have_attribute('href','#coast')
        p.click('#art-auto')
        check_image('#art-preview',360)
        expect(p.locator('#draft-icon use')).to_have_attribute('href','#coast')
        p.click('#apply-art')
        assert saved_scene()==0
        check_image('#draft-icon',360)
        p.click('#save')
        check_image('.result',360)
        p.click('.result')
        check_image('#item-cover',360)
        assert saved_scene() is None
        ctx.close()
        print('Offline image previews OK',base,mobile)
    for mobile in [False,True]:
        for action in ['save','discard']:
            ctx=profile(mobile)
            p=page(ctx)
            if not mobile: p.set_viewport_size({'width':1280,'height':850})
            offline()
            add('Coastal paths','Walk the ridge before sunset.')
            if not p.locator('#quick').is_visible():
                p.click('.dock [data-view=quick]' if mobile else '#compose')
            p.fill('#original','Check the tide chart')
            offline()
            expect(p.locator('#original')).to_have_value('Check the tide chart')
            p.evaluate("Object.defineProperty(window,'sessionStorage',{get(){throw new Error()}})")
            if action=='save':
                p.click('#save')
                expect(p.locator('.result')).to_have_count(2)
            else:
                p.click('.dock [data-view=inbox]' if mobile else '#views [data-view=inbox]')
                expect(p.locator('.result')).to_have_count(1)
            expect(p.locator('#quick')).to_be_hidden()
            expect(p.locator('#notice')).to_be_hidden()
            warning=p.get_by_role('alert').filter(has_text='may return on reload')
            expect(warning).to_be_in_viewport()
            if mobile==(action=='save'):
                shot(('mobile' if mobile else 'desktop')+'-draft-warning')
            offline()
            expect(p.locator('#original')).to_have_value('Check the tide chart')
            expect(p.locator('.result')).to_have_count(2 if action=='save' else 1)
            p.click('#clear-draft')
            offline()
            expect(p.locator('#original')).to_have_value('')
            expect(warning).to_have_count(0)
            ctx.close()
            print('Draft cleanup warning and retry OK',mobile,action)

    # Appearance is scoped to this install. Legacy artwork applied at both widths.
    ctx=profile()
    p=page(ctx)
    restore_transects()
    snapshot="async()=> (await (await import('./store.js')).backup(false)).text()"
    before=p.evaluate(snapshot)
    p.evaluate("""()=>localStorage.setItem('inbox-ui:'+location.pathname,JSON.stringify({
      theme:'dark',accent:'iris',layout:'gallery',art:'orbit'
    }))""")
    offline()
    html=p.locator('html')
    def viewport(width,art):
        p.set_viewport_size(dict(width=width,height=844))
        expect(html).to_have_attribute('data-art',art)
        expect(p.locator('header .ornament svg')).to_have_count(0 if art=='off' else 1)
    viewport(959,'orbit')
    viewport(960,'orbit')
    p.click('#settings')
    p.select_option('#desktopArt','contour')
    p.select_option('#mobileArt','coast')
    p.select_option('#intensity','expressive')
    p.select_option('#pill','twilight')
    viewport(1366,'contour')
    expect(p.locator('header .ornament .panorama')).to_be_visible()
    expect(p.locator('header .ornament')).to_have_css('opacity','1')
    shot('appearance-desktop')
    viewport(390,'coast')
    expect(p.locator('.dock [aria-current]')).to_have_css('color','rgb(255, 255, 255)')
    p.click('#appearance .primary')
    offline()
    viewport(390,'coast')
    expect(html).to_have_attribute('data-pill','twilight')
    expect(html).to_have_attribute('data-detail','expressive')
    shot('appearance-mobile')
    viewport(960,'contour')
    p.click('#settings')
    p.select_option('#desktopArt','off')
    viewport(960,'off')
    viewport(959,'coast')
    expect(p.locator('header .ornament')).to_have_css('opacity','1')
    p.select_option('#mobileArt','contour')
    p.select_option('#intensity','muted')
    viewport(390,'contour')
    expect(p.locator('header .ornament')).to_have_css('opacity','0.38')
    p.click('#defaults')
    viewport(390,'coast')
    p.click('#appearance .primary')
    offline()
    viewport(960,'orbit')
    expect(html).to_have_attribute('data-pill','rose')
    expect(html).to_have_attribute('data-detail','subtle')
    expect(html).to_have_attribute('data-theme','dark')
    expect(html).to_have_attribute('data-accent','iris')
    expect(p.locator('#list')).to_have_attribute('data-layout','gallery')
    assert p.evaluate(snapshot)==before
    ctx.close()
    print('Offline appearance migration, preview, resize and reset OK')

    # Serve the identical files at both scopes, redirecting explicit index requests.
    for base in [url.removesuffix('knowledge-inbox-pwa/'),url]:
        ctx=playwright.chromium.launch_persistent_context('',executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
        p=ctx.new_page()
        p.goto(base+'index.html')
        assert p.url==base
        session=ctx.new_cdp_session(p)
        session.send('Page.enable')
        manifest=session.send('Page.getAppManifest')
        assert not manifest['errors'] and manifest['url']==base+'manifest.webmanifest',manifest
        diagnostics=session.send('Page.getInstallabilityErrors')
        print(base,'installability diagnostics',diagnostics)
        assert not diagnostics['installabilityErrors'],diagnostics
        expect(p.locator('#ready')).to_have_text('App cached offline')
        offline()
        assert p.goto(base+'index.html').from_service_worker
        expect(p.locator('#ready')).to_have_text('App cached offline')
        metadata=json.loads(manifest['data'])
        assert metadata['display']=='standalone'
        assert p.evaluate("path=>new URL(path,document.baseURI).href",metadata['start_url'])==base
        touch=p.locator('link[rel="apple-touch-icon"][sizes="180x180"]')
        assert touch.evaluate('link=>link.href')==base+'apple-touch-icon.png'
        icons={(icon.get('purpose','any'),icon['sizes']):icon['src'] for icon in metadata['icons']}
        for purpose,size in [('any',192),('any',512),('maskable',512),('touch',180)]:
            src=touch.get_attribute('href') if purpose=='touch' else icons[purpose,f'{size}x{size}']
            p.evaluate("""async ([src,size,purpose])=>{
              const image=new Image()
              image.src=src
              await image.decode()
              if (!image.src.startsWith(new URL(".",document.baseURI).href) || image.naturalWidth!==size || image.naturalHeight!==size)
                throw Error('Unexpected install icon '+image.src)
              if (purpose!=='maskable') return
              const ctx=new OffscreenCanvas(size,size).getContext('2d')
              ctx.drawImage(image,0,0)
              const pixels=ctx.getImageData(0,0,size,size).data
              // Only the solid corner color may extend outside the central safe circle.
              for (let y=0;y<size;y++) for (let x=0;x<size;x++) {
                const i=(y*size+x)*4
                if (pixels[i+3]!==255) throw Error('Transparent maskable icon')
                if (Math.hypot(x+.5-size/2,y+.5-size/2)>size*.4 &&
                    [0,1,2].some(c=>pixels[i+c]!==pixels[c])) throw Error('Artwork outside safe zone')
              }
            }""",[src,size,purpose])
        p.fill('#original','Scope check')
        offline()
        expect(p.locator('#original')).to_have_value('Scope check')
        p.click('#clear-draft')  # Default dialog dismissal keeps the draft.
        expect(p.locator('#original')).to_have_value('Scope check')
        p.once('dialog',lambda d:d.accept())
        p.click('#clear-draft')
        expect(p.locator('#original')).to_have_value('')
        # Round-trip a matching capture with a local edit and a name collision.
        p.evaluate("""async () => {
          const db = await import('./store.js')
          const file = (text,name) => new File([text],name,{type:'text/plain'})
          const row = await db.save({original:'Field journal'},[
            file('old','map.txt'),file('sea','shore.txt'),file('sand','beach.txt')])
          const tar = new File([await db.backup(true)],'notes.tar')
          const json = new File([await db.backup(false)],'notes.json')
          await db.remove(row)
          await db.restore(json)
          const [seed] = await db.list()
          const edited = await db.save({title:'Local journal',note:'Keep this edit',starred:true},
            [file('new','map.txt'),file('sand','beach.txt'),file('here','local.txt')],seed)
          const bytes = new Uint8Array(await tar.arrayBuffer())
          bytes[bytes.length-1] = 1
          try {await db.restore(new File([bytes],'broken.tar')); throw Error('Accepted bad TAR')}
          catch(e) {if (!e.message.includes('damaged')) throw e}
          if ((await db.list())[0].revision !== edited.revision) throw Error('Modified on failure')
          const result = await db.restore(tar)
          const [updated] = await db.list(true)
          if (result.recovered!==1 || result.conflicts.length!==1 ||
              await result.conflicts[0].blob.text()!=='old' ||
              updated.title!=='Local journal' || updated.note!=='Keep this edit' || !updated.starred ||
              (await Promise.all(updated.blobs.map(b=>b.text()))).join()!=='new,sand,here,sea')
            throw Error('Unsafe recovery')
          try {await db.remove(edited); throw Error('Allowed stale delete')}
          catch(e) {if(!e.message.includes('elsewhere')) throw e}
          const repeat = await db.restore(tar)
          if (repeat.recovered || repeat.conflicts.length!==1 ||
              (await db.list())[0].revision!==updated.revision) throw Error('Repeat changed capture')
        }""")
        ctx.close()
    print('Root and project canonical redirect, offline directory and index aliases OK')
    for mobile in [False,True]:
        device='mobile' if mobile else 'desktop'
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        save=p.locator('#save')
        expect(save).to_be_disabled()
        p.fill('#original','  ')
        p.fill('#title','Title only')
        expect(save).to_be_disabled()
        p.fill('#title','')
        p.fill('#original','')
        name='coast.png' if mobile else 'field-notes.txt'
        content=Path('src/icon192.png').read_bytes() if mobile else payload
        attachment={'name':name,'mimeType':'image/png' if mobile else 'text/plain','buffer':content}
        p.fill('#original','https://example.org/tide-chart')
        p.fill('#title','Spring tides')
        p.click('#toggle-note')
        p.fill('#note','Check the north beach before noon.')
        p.click('#toggle-category')
        p.fill('#category','Coast, Field notes')
        p.click('#favorite')
        p.click('#draft-icon')
        p.click('#art-gallery [aria-label="isles"]')
        p.click('#apply-art')
        p.click('#draft-icon')
        p.click('[aria-label="forest"]')
        expect(p.locator('#art-preview use')).to_have_attribute('href','#forest')
        expect(p.locator('#draft-icon use')).to_have_attribute('href','#isles')
        shot(device+'-art-picker')
        p.click('#art-hues [aria-label=Teal]')
        p.click('#art-symbols [aria-label=Moon]')
        expect(p.locator('#art-preview [data-hue=Teal] use')).to_have_attribute('href','#Moon')
        shot(device+'-symbol-picker')
        p.click('#cancel-art')
        expect(p.locator('#draft-icon')).to_be_focused()
        chart={'name':'tides.txt','mimeType':'text/plain','buffer':payload}
        if mobile: p.set_input_files('#attachments',[chart,attachment])
        offline()
        expect(p.locator('#draft-message')).to_contain_text('Draft restored')
        expect(p.locator('#original')).to_have_value('https://example.org/tide-chart')
        expect(p.locator('#title')).to_have_value('Spring tides')
        expect(p.locator('#note')).to_have_value('Check the north beach before noon.')
        expect(p.locator('#category')).to_have_value('Coast, Field notes')
        expect(p.locator('#favorite')).to_have_attribute('aria-pressed','true')
        expect(p.locator('#draft-icon use')).to_have_attribute('href','#isles')
        draft = "sessionStorage.getItem('inbox-draft-v1:'+location.pathname)"
        recovered=p.evaluate(draft)
        assert json.loads(recovered)['scene']==5
        for action in ['Escape','#dismiss-art']:
            p.click('#draft-icon')
            expect(p.locator('#art-preview use')).to_have_attribute('href','#isles')
            p.click('[aria-label="moon"]')
            expect(p.locator('#art-gallery [aria-pressed=true]')).to_have_attribute('aria-label','moon')
            if action=='Escape': p.keyboard.press(action)
            else: p.click(action)
            expect(p.locator('#draft-icon')).to_be_focused()
            expect(p.locator('#draft-icon use')).to_have_attribute('href','#isles')
            assert p.evaluate(draft)==recovered
        assert p.url==url
        shot(device+'-draft')
        if mobile:
            expect(save).to_be_disabled()
            p.set_input_files('#attachments',chart)
            expect(save).to_be_disabled()
            p.press('#original','Control+Enter')
            expect(p.locator('.result')).to_have_count(0)
            offline()
            expect(p.locator('#draft-message')).to_contain_text(name)
            expect(p.locator('#draft-message')).to_contain_text('tides.txt')
            p.click('#omit-files')
            expect(save).to_be_enabled()
        p.click('#clear-draft')
        offline()
        expect(p.locator('#draft-status')).to_be_hidden()
        expect(p.locator('#original')).to_have_value('')
        p.fill('#title','Discard me')
        p.click('.dock [data-view=inbox]' if mobile else '#views [data-view=inbox]')
        offline()
        expect(p.locator('#title')).to_have_value('')
        p.set_input_files('#attachments',attachment)
        offline()
        expect(p.locator('#draft-message')).to_contain_text(name)
        expect(save).to_be_disabled()
        p.set_input_files('#attachments',attachment)
        expect(save).to_be_enabled()
        p.click('#pending-files button')
        expect(save).to_be_disabled()
        p.press('#original','Control+Enter')
        expect(p.locator('.result')).to_have_count(0)
        p.set_input_files('#attachments',attachment)
        shot(device+'-attachment')
        save.click()
        expect(p.locator('.result')).to_contain_text(name)
        p.fill('#search',name)
        expect(p.locator('.result')).to_have_count(1)
        offline()
        expect(p.locator('#draft-status')).to_be_hidden()
        p.click('.result')
        expect(p.locator('#item-title')).to_have_text(name)
        expect(p.locator('#item-original')).to_be_empty()
        if mobile: expect(p.locator('#item-cover img')).to_have_js_property('naturalWidth',192)
        assert download('#files button')==content
        p.click('#edit')
        p.fill('#original','Unfinished edit')
        offline()
        expect(p.locator('#original')).to_have_value('')
        p.click('.result')
        p.click('#edit')
        p.click('#pending-files button')
        expect(save).to_be_disabled()
        p.set_input_files('#attachments',attachment)
        p.fill('#title','Shoreline survey')
        save.click()
        # A custom title keeps the attached filename searchable.
        expect(p.locator('#search')).to_have_value(name)
        expect(p.locator('.result')).to_contain_text(name)
        expect(p.locator('.result')).to_contain_text('Shoreline survey')
        p.fill('#search','')
        p.click('#more'); p.click('#backups')
        full=download('#tar')
        meta=download('#json')
        assert json.loads(meta)['captures'][0]['original']==''
        ctx.close()
        ctx=profile(mobile)
        p=page(ctx)
        offline()
        p.click('#more'); p.click('#backups')
        empty=json.loads(meta)
        empty['captures'][0]['files']=[]
        restore(json.dumps(empty).encode(),'json','Invalid')
        restore(meta,'json','0 restored · 1 skipped')
        restore(full,'tar','1 restored')
        p.click('#close')
        offline()
        expect(p.locator('.result')).to_contain_text('Shoreline survey')
        p.click('.result')
        expect(p.locator('#item-original')).to_be_empty()
        if mobile: expect(p.locator('#item-cover img')).to_have_js_property('naturalWidth',192)
        assert download('#files button')==content
        ctx.close()
        print(device,'offline attachment-only capture, edit and restore OK')
    for mobile in [False,True]:
        device='mobile' if mobile else 'desktop'
        ctx=profile(mobile)
        p=page(ctx)
        session=ctx.new_cdp_session(p)
        session.send('Page.enable')
        manifest=session.send('Page.getAppManifest')
        assert not manifest['errors'],manifest
        assert manifest['url']==url+'manifest.webmanifest'
        print(device,'installability diagnostics',session.send('Page.getInstallabilityErrors'))
        if not p.locator('#quick').is_visible(): p.click('[data-view=quick]' if mobile else '#compose')
        p.click('#draft-icon')
        p.click('[aria-label="coast"]')
        p.click('#apply-art')
        p.click('#toggle-category')
        p.fill('#category','Nature')
        p.set_input_files('#attachments',{'name':'tides.txt','mimeType':'text/plain','buffer':b'High tide at six.'})
        if mobile:
            p.fill('#title','Birds of the estuary')
            p.fill('#original','https://example.org/shorebirds')
            p.click('#save')
            expect(p.locator('.result')).to_have_count(1)
        else: add('Birds of the estuary','https://example.org/shorebirds')
        p.fill('#search','shorebirds')
        p.click('.result')
        assert download('#files button')==b'High tide at six.'
        expect(p.locator('#copy')).to_have_accessible_name('Copy link')
        expect(p.locator('#show-more')).to_be_hidden()
        expect(p.locator('#open-link')).to_have_attribute('href','https://example.org/shorebirds')
        p.click('.dock [data-view=inbox]' if mobile else '#views [data-view=inbox]')
        expect(p.locator('.result')).to_have_count(1)
        offline()
        add('A guide to tidal pools','https://example.org/low-tide')
        add('Coastal paths','https://example.org/footpaths')
        p.click('.result')
        p.click('#edit')
        p.fill('#original','https://example.org/trails')
        p.click('#save')
        # An edit leaves the count unchanged. Wait for reset and refresh.
        expect(p.locator('#original')).to_have_value('')
        expect(p.locator('#backups')).to_be_enabled()
        expect(p.locator('.result')).to_have_count(3)
        p.fill('#search','trails')
        expect(p.locator('.result')).to_have_count(1)
        p.fill('#search','')
        add('Sketchbook','Try a warmer shade of indigo.')
        add('Sunday field trip','Bring binoculars and a waterproof notebook.','survey.txt')
        for term,n in [('binoculars',1),('pools',2),('ESTUARY',1),('low-tide',1),('absent',0),('',5)]:
            p.fill('#search',term)
            expect(p.locator('.result')).to_have_count(n)
        p.reload()
        if mobile: p.click('.dock [data-view=inbox]')
        expect(p.locator('.result')).to_have_count(5)
        assert p.evaluate('''async()=>{
            const cache=await caches.open((await caches.keys())[0])
            return (await cache.keys()).every(r=>!r.url.includes('?') && r.url.startsWith(location.href))
        }''')
        if not mobile:
            p.fill('#search','no results')
            p.fill('#original','Draft survives a filter change')
            p.fill('#search','')
            expect(p.locator('#original')).to_be_visible()
            expect(p.locator('#original')).to_have_value('Draft survives a filter change')
            p.click('#close-composer')
        shot(device+'-inbox')
        if mobile:
            for width in (320,360,412,768):
                p.set_viewport_size({'width':width,'height':800})
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            p.set_viewport_size({'width':390,'height':844})
        p.click('.dock [data-view=starred]' if mobile else '#views [data-view=starred]')
        expect(p.locator('.result')).to_have_count(1)
        p.click('.result')
        p.click('#move')
        p.click('[data-scope=archive]' if mobile else '#views [data-view=archive]')
        expect(p.locator('.result')).to_have_count(1)
        p.click('.result')
        p.click('#move')
        p.click('.dock [data-view=inbox]' if mobile else '#views [data-view=inbox]')
        p.click('#expand-filters')
        p.select_option('#category-choice','Coast')
        expect(p.locator('.result')).to_have_count(1)
        p.select_option('#category-choice','')
        p.select_option('#type','link')
        expect(p.locator('.result')).to_have_count(3)
        p.select_option('#type','')
        p.click('#expand-filters')
        p.select_option('#sort-picker','oldest')
        expect(p.locator('.result').first).to_contain_text('Birds')
        p.select_option('#sort-picker','new')
        p.click('#settings')
        p.select_option('#layout','gallery')
        p.select_option('#theme','dark')
        p.click('#appearance .primary')
        shot(device+'-gallery')
        p.reload()
        if mobile: p.click('.dock [data-view=inbox]')
        expect(p.locator('#list')).to_have_attribute('data-layout','gallery')
        expect(p.locator('html')).to_have_attribute('data-theme','dark')
        p.click('#settings')
        p.click('#defaults')
        p.click('#appearance .primary')
        p.click('.result')
        p.click('#files summary')
        expect(p.locator('#files pre')).to_have_text(payload.decode())
        shot(device+'-detail')
        assert download('#files button')==payload
        p.click('#edit')
        shot(device+'-editor')
        p.click('#cancel-edit')
        expect(p.locator('#detail')).to_be_visible()
        p.click('#edit')
        p.fill('#title','Sunday at the estuary')
        p.click('#save')
        expect(p.locator('.result').first).to_contain_text('Sunday at')
        p.click('.result')
        assert download('#files button')==payload
        p.click('#more'); p.click('#backups')
        p.evaluate("navigator.storage.persist=async()=>false")
        p.click('#persist')
        expect(p.locator('#storage')).to_contain_text('unavailable')
        if mobile: shot('mobile-backup')
        tar=download('#tar')
        metadata=download('#json')
        assert len(json.loads(metadata)['captures'])==5
        p.click('#close')
        p.click('#delete')
        expect(p.locator('.result')).to_have_count(4)
        p.close()
        p=page(ctx)
        expect(p.locator('.result')).to_have_count(4)
        p.locator('.result').last.click()
        p.click('#delete')
        expect(p.locator('.result')).to_have_count(3)
        ctx.close()
        print(device,'offline CRUD, search, download and reopen OK')
    for ext,data in [('tar',tar),('json',metadata)]:
        ctx=profile()
        p=page(ctx)
        offline()
        p.click('#more'); p.click('#backups')
        if ext=='tar':
            damaged=bytearray(tar)
            damaged[tar.index(payload)]^=1
            restore(bytes(damaged),ext,'damaged')
            restore(tar[:-1],ext,'damaged')
            p.evaluate("""() => {
              const add=IDBObjectStore.prototype.add
              let count=0
              IDBObjectStore.prototype.add=function(...args){
                if (++count===2) {
                  IDBObjectStore.prototype.add=add
                  throw new DOMException('Full','QuotaExceededError')
                }
                return add.apply(this,args)
              }
            }""")
            restore(data,ext,'Storage full')
        else:
            restore(b'{',ext,'Invalid')
            bad=json.loads(data)
            bad['captures'][-1]['original']=None
            restore(json.dumps(bad).encode(),ext,'Invalid')
        assert p.evaluate("import('./store.js').then(async db=>(await db.list()).length)") == 0
        if ext=='tar':
            p.evaluate('''() => {
              const add=IDBObjectStore.prototype.add
              IDBObjectStore.prototype.add=function(...args){
                IDBObjectStore.prototype.add=add
                const result=add.apply(this,args)
                result.onsuccess=()=>this.transaction.abort()
                return result
              }
            }''')
            restore(data,ext,'interrupted')
            assert p.evaluate("import('./store.js').then(async db=>(await db.list()).length)") == 0
        restore(data,ext,'5 restored')
        restore(data,ext,'5 skipped')
        if ext=='tar': shot('desktop-restore')
        p.click('#close')
        p.reload()
        expect(p.locator('.result')).to_have_count(5)
        p.fill('#search','survey.txt')
        expect(p.locator('.result')).to_have_count(1 if ext=='tar' else 0)
        p.fill('#search','')
        p.click('.result')
        expect(p.locator('#item-title')).to_have_text('Sunday at the estuary')
        expect(p.locator('#item-star')).to_have_attribute('aria-pressed','true')
        expect(p.locator('#item-category')).to_contain_text('Coast')
        expect(p.locator('#item-cover use')).to_have_attribute('href','#isles')
        if ext=='tar':
            assert download('#files button')==payload
            p.locator('.result').last.click()
            assert download('#files button')==b'High tide at six.'
            p.click('#more'); p.click('#backups')
            assert json.loads(download('#json'))==json.loads(metadata)
        else:
            expect(p.locator('#files button')).to_have_count(0)
            p.click('#more'); p.click('#backups')
            p.evaluate("""() => {
              const put = IDBObjectStore.prototype.put
              let writes = 0
              IDBObjectStore.prototype.put = function(...args) {
                if (++writes===2) {
                  IDBObjectStore.prototype.put = put
                  throw new DOMException('Full','QuotaExceededError')
                }
                return put.apply(this,args)
              }
            }""")
            restore(tar,'tar','Storage full')
            assert p.evaluate("import('./store.js').then(async db=>(await db.list()).every(r=>!r.files.length))")
            restore(tar,'tar','3 skipped · 2 files recovered · 0 conflicts')
            expect(p.locator('#files button')).to_have_count(1)
            shot('desktop-recovery')
            p.set_viewport_size({'width':390,'height':844})
            shot('mobile-recovery')
            restore(tar,'tar','5 skipped · 0 files recovered')
            p.click('#close')
            p.reload()
            p.set_viewport_size({'width':1366,'height':850})
            p.locator('.result').first.click()
            assert download('#files button')==payload
            p.click('#more'); p.click('#backups')
            assert json.loads(download('#json'))==json.loads(metadata)
            p.evaluate("""async () => {
              const db = await import('./store.js')
              const [row] = await db.list()
              await db.save({title:'Edited journal'},[new File(['local'],row.files[0].name)],row)
            }""")
            restore(tar,'tar','4 skipped · 0 files recovered · 1 conflict')
            shot('desktop-conflict')
            assert download('#conflicts button:last-child')==payload
            p.click('#conflicts button:first-of-type')
            expect(p.locator('#conflicts')).to_be_empty()
            p.click('#close')
            expect(p.locator('#item-title')).to_have_text('Edited journal')
            assert download('#files button')==b'local'
        ctx.close()
        print(ext,'restore, corruption and repeat OK')
    # Upgrade a synthetic v1 database before the entry point opens.
    ctx=profile()
    ctx.add_init_script("""if (location.pathname==='/knowledge-inbox-pwa/') {
      const req=indexedDB.open('knowledge-inbox:/knowledge-inbox-pwa/',1)
      req.onupgradeneeded=()=>req.result.createObjectStore('captures',{keyPath:'id'}).add({
        id:'fixture',title:'Legacy capture',original:'Seed',note:'',created:123,files:[],blobs:[]
      })
      req.onsuccess=()=>req.result.close()
    }""")
    p=page(ctx)
    expect(p.locator('.result')).to_contain_text('Legacy capture')
    assert p.evaluate("""async()=>{
      const db=await import('./store.js')
      const a=await db.save({original:'first'},[new File(['one'],'same.txt')])
      const b=await db.save({original:'second'},[new File(['two'],'same.txt')])
      await db.remove(a)
      const [remaining,legacy]=await db.list(true)
      if(legacy.id!=='fixture'||remaining.id!==b.id||await remaining.blobs[0].text()!=='two') return false
      await db.save({original:'updated'},[],b)
      try {await db.remove(b); return false} catch(e) {if(!e.message.includes('elsewhere'))throw e}
      return (await db.list(true))[0].blobs.length===0
    }""")
    fixture={'version':4,'captures':[{'id':'legacy-42','created':'2024-01-02T10:00:00Z',
              'title':None,'original':'Fixture text','note':None,'archived':False}]*2}
    p.click('#more'); p.click('#backups')
    restore(json.dumps(fixture).encode(),'json','1 restored · 1 skipped')
    shot('desktop-compatibility')
    ctx.close()
    print('v1 migration, same-name attachment isolation, stale edit and cleanup OK')

    ctx=profile()
    p=page(ctx)
    p.fill('#original','Old version')
    other=page(ctx)
    expect(other.locator('#original')).to_have_value('')
    other.close()
    with p.expect_popup() as popup:
        p.evaluate("void window.open(location.href)")
    expect(popup.value.locator('#original')).to_have_value('')
    popup.value.close()
    expect(p.locator('#original')).to_have_value('Old version')
    p.evaluate("() => { Storage.prototype.setItem=()=>{throw new DOMException('Full','QuotaExceededError')} }")
    p.fill('#original','Latest version')
    expect(p.locator('#draft-message')).to_contain_text('unavailable')
    offline()
    expect(p.locator('#original')).to_have_value('')
    p.fill('#original','Temporary')
    p.evaluate("sessionStorage.setItem(sessionStorage.key(0),'{')")
    offline()
    expect(p.locator('#draft-message')).to_contain_text('Could not recover')
    expect(p.locator('#original')).to_have_value('')
    p.add_init_script("Object.defineProperty(window,'sessionStorage',{get(){throw new Error()}})")
    offline()
    expect(p.locator('#draft-message')).to_contain_text('unavailable')
    p.fill('#original','Still savable')
    p.click('#save')
    expect(p.locator('.result')).to_contain_text('Still savable')
    ctx.close()
    # Keep the profile on disk, replace a shell, shut down Chromium and launch offline.
    def persistent(name='profile'):
        return playwright.chromium.launch_persistent_context(str(root/name),
            executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    # The initial page loads, but a module with matching bytes and unusable
    # headers must fail installation. A normal reload can then retry.
    Static.worker_types={'store.js':'text/plain'}
    ctx=profile()
    first=ctx.new_page()
    first.goto(url)
    expect(first.locator('#backups')).to_be_enabled()
    expect(first.locator('#repair')).to_contain_text('Offline cache incomplete',timeout=18000)
    assert not first.evaluate("async()=>!!(await navigator.serviceWorker.getRegistration())?.active")
    assert not first.evaluate("async()=>!!await caches.match('./store.js')")
    Static.worker_types={}
    first.reload()
    expect(first.locator('#ready')).to_have_text('App cached offline')
    ctx.close()
    print('Wrong MIME rejected on first install and corrected on retry OK')

    # Simulate partial eviction in an isolated profile at the project path.
    ctx=persistent('repair')
    p=page(ctx)
    mobile=False
    add('Repair check','Field notes saved before cache loss.')
    p.click('#compose')
    p.fill('#original','Draft before repair')
    active=p.evaluate("""async()=>{
      const [key]=await caches.keys()
      await (await caches.open('unrelated')).put('./other',new Response('untouched'))
      if (!await (await caches.open(key)).delete('./store.js')) throw Error('Expected module')
      return key
    }""")
    def preserved():
        return p.evaluate("""async key=>{
          const cache=await caches.open(key)
          return [!!await cache.match('./store.js'),await (await cache.match('./app.js')).text(),
            await (await caches.match('./other',{cacheName:'unrelated'})).text()]
        }""",active)
    expected=[False,(app/'app.js').read_text(),'untouched']
    module=app/'store.js'
    original=module.read_bytes()
    # A truncated response must leave every working entry intact.
    module.write_bytes(original[:100])
    failed=ctx.new_page()
    failed.goto(url)
    expect(failed.locator('#repair')).to_contain_text('Reconnect and reload')
    expect(failed.locator('#ready')).to_have_text('Offline access unconfirmed')
    assert preserved()==expected
    expect(p.locator('#original')).to_have_value('Draft before repair')
    for device,width in [('desktop',1366),('mobile',390)]:
        failed.set_viewport_size({'width':width,'height':844})
        assert failed.evaluate('document.documentElement.scrollWidth<=innerWidth')
        failed.screenshot(path=shots/(device+'-repair.png'),animations='disabled')
    failed.close()
    module.write_bytes(original)
    Static.worker_types={'store.js':'text/plain; charset=utf-8'}
    failed=ctx.new_page()
    failed.goto(url)
    expect(failed.locator('#repair')).to_contain_text('Inbox couldn’t start')
    assert preserved()==expected
    failed.close()
    Static.worker_types={'store.js':'Application/JavaScript; charset=UTF-8'}
    assert p.reload().from_service_worker
    expect(p.locator('#ready')).to_have_text('App cached offline')
    expect(p.locator('#original')).to_have_value('Draft before repair')
    assert preserved()==[True,*expected[1:]]
    Static.worker_types={}
    # An already cached bad response must not prevent a fresh request.
    p.evaluate('''async key=>{
      const cache=await caches.open(key)
      for (const path of ['./store.js','./local.css','./icon512.png','./']) {
        const hit=await cache.match(path)
        await cache.put(path,new Response(await hit.arrayBuffer(),{headers:{'Content-Type':'text/plain'}}))
      }
    }''',active)
    start=len(requests)
    p.reload()
    expect(p.locator('#ready')).to_have_text('App cached offline')
    expect(p.locator('#backups')).to_be_enabled()
    expect(p.locator('#original')).to_have_value('Draft before repair')
    assert {'store.js','local.css','icon512.png',''} <= {path.split('/')[-1] for _,path,_ in requests[start:]}
    start=len(requests)
    p.reload()
    expect(p.locator('#ready')).to_have_text('App cached offline')
    assert all(path.endswith('/sw.js') for _,path,_ in requests[start:]),requests[start:]
    # Readiness must also cover shell files absent from the page's imports.
    assert p.evaluate("async key=>(await caches.open(key)).delete('./icon512.png')",active)
    ctx.set_offline(True)
    p.reload()
    expect(p.locator('#repair')).to_contain_text('Offline cache incomplete')
    expect(p.locator('#ready')).to_have_text('Offline access unconfirmed')
    expect(p.locator('#original')).to_have_value('Draft before repair')
    ctx.set_offline(False)
    p.reload()
    expect(p.locator('#ready')).to_have_text('App cached offline')
    assert p.evaluate("async key=>!!await (await caches.open(key)).match('./icon512.png')",active)
    ctx.new_cdp_session(p).send('Network.clearBrowserCache')
    ctx.close()
    ctx=persistent('repair')
    ctx.set_offline(True)
    p=page(ctx)
    p.locator('.result',has_text='Repair check').click()
    expect(p.locator('#item-original')).to_have_text('Field notes saved before cache loss.')
    p.click('#more')
    p.click('#backups')
    assert json.loads(download('#json'))['captures'][0]['original']=='Field notes saved before cache loss.'
    ctx.close()
    print('Interrupted module repair, draft, cold offline reader and unrelated cache OK')

    ctx=persistent()
    p=page(ctx)
    mobile=False
    expect(p.locator('#update')).to_be_empty()
    session=ctx.new_cdp_session(p)
    session.send('Page.enable')
    diagnostics=session.send('Page.getInstallabilityErrors')
    print('Persistent browser diagnostics',diagnostics)
    assert not diagnostics['installabilityErrors']
    p.fill('#original','Draft under quota pressure')
    p.evaluate('''() => {
      const add=IDBObjectStore.prototype.add
      IDBObjectStore.prototype.add=function(){
        IDBObjectStore.prototype.add=add
        throw new DOMException('Full','QuotaExceededError')
      }
    }''')
    p.click('#save')
    expect(p.locator('#save-error')).to_contain_text('Storage full')
    expect(p.locator('#original')).to_have_value('Draft under quota pressure')
    expect(p.locator('.result')).to_have_count(0)
    p.reload()
    expect(p.locator('#original')).to_have_value('Draft under quota pressure')
    add('Update check','A record survives a shell replacement.')
    sw=app/'sw.js'
    worker=sw.read_text()
    # Reject an installation while the original shell is active.
    sw.write_text(worker.replace("prefix + '","prefix + 'failed-")+"\nself.addEventListener('install',e=>e.waitUntil(Promise.reject(Error('test'))))")
    p.evaluate("""async()=>{
      const reg=await navigator.serviceWorker.ready
      const failed=new Promise(resolve=>reg.addEventListener('updatefound',()=>{
        const worker=reg.installing
        worker.addEventListener('statechange',()=>resolve(worker.state),{once:true})
      },{once:true}))
      await reg.update()
      if (await failed !== 'redundant') throw Error('Expected failed install')
    }""")
    expect(p.locator('#update')).to_be_empty()

    phone=page(ctx)
    phone.set_viewport_size({'width':390,'height':844})
    p.click('#compose')
    p.fill('#original','Saved while waiting')
    p.set_input_files('#attachments',{'name':'tide.txt','mimeType':'text/plain','buffer':payload})
    index=app/'index.html'
    def integrity(path):
        return base64.b64encode(hashlib.sha256(path.read_bytes()).digest()).decode()
    status=app/'offline.js'
    previous_status=integrity(status)
    status.write_text(status.read_text()+'\n// updated readiness module')
    previous=integrity(index)
    index.write_text(index.read_text().replace('<title>Knowledge Inbox','<title>Updated Inbox'))
    # The new shell also has an incompatible module. Its bytes belong only
    # in the waiting cache, even when the old worker gets a cache miss.
    module.write_bytes(original+b'\nwindow.wrongRelease=true')
    sw.write_text(worker.replace("prefix + '","prefix + 'second-").replace(previous,integrity(index))
                  .replace(previous_status,integrity(status))
                  .replace(base64.b64encode(hashlib.sha256(original).digest()).decode(),integrity(module)))
    p.evaluate("async()=>{await (await navigator.serviceWorker.ready).update()}")
    for client,device in [(p,'desktop'),(phone,'mobile')]:
        expect(client.locator('#update')).to_contain_text('Close all Inbox tabs and installed windows')
        assert client.evaluate('document.documentElement.scrollWidth<=innerWidth')
        client.screenshot(path=shots/(device+'-update.png'),animations='disabled')
    expect(p.locator('#original')).to_have_value('Saved while waiting')
    ctx.set_offline(True)
    assert phone.reload().from_service_worker
    expect(phone).to_have_title('Knowledge Inbox')
    expect(phone.locator('#update')).to_contain_text('Update ready')
    p.click('#save')
    expect(p.locator('.result')).to_have_count(2)
    ctx.set_offline(False)
    p.evaluate('''async()=>{
      const key=(await caches.keys()).find(key=>!key.includes('second-')&&!key.includes('failed-'))
      window.oldShell=await caches.open(key)
      window.savedModule=await oldShell.match('./store.js')
      if (!await oldShell.delete('./store.js')) throw Error('Expected active module')
    }''')
    failed=ctx.new_page()
    failed.goto(url)
    expect(failed.locator('#update')).to_contain_text('Close all Inbox tabs and installed windows')
    expect(failed.locator('#repair')).to_contain_text('Inbox couldn’t start')
    assert not failed.evaluate('window.wrongRelease')
    assert not p.evaluate("async()=>!!await oldShell.match('./store.js')")
    failed.close()
    # Isolate loss of the very script that normally displays update guidance.
    p.evaluate('''async()=>{
      await oldShell.put('./store.js',savedModule)
      if (!await oldShell.delete('./offline.js')) throw Error('Expected readiness module')
    }''')
    fallback=ctx.new_page()
    fallback.goto(url)
    expect(fallback.locator('#backups')).to_be_enabled()
    expect(fallback.locator('#repair')).to_contain_text('finish saving and let transfers complete')
    expect(fallback.locator('#repair')).to_contain_text('Close all Inbox tabs and installed windows, then reopen Inbox online')
    assert not p.evaluate("async()=>!!await oldShell.match('./offline.js')")
    for device,width in [('desktop',1366),('mobile',390)]:
        fallback.set_viewport_size({'width':width,'height':844})
        assert fallback.evaluate('document.documentElement.scrollWidth<=innerWidth')
        fallback.screenshot(path=shots/(device+'-fallback.png'),animations='disabled')
    # Observe from outside /knowledge-inbox-pwa/ so reopening cannot keep the old worker alive.
    observer=ctx.new_page()
    observer_url=url.removesuffix('knowledge-inbox-pwa/')+'observer'
    observer.route(observer_url,lambda route:route.fulfill(content_type='text/html',body='<title>Observer</title>'))
    observer.goto(observer_url)
    observer.evaluate("""async scope=>{
      const reg=await navigator.serviceWorker.getRegistration(scope)
      window.replacement=reg.waiting
      if (!window.replacement) throw Error('Missing waiting worker')
    }""",url)
    p.close()
    assert observer.evaluate("window.replacement.state")=='installed'
    phone.close()
    fallback.reload()
    expect(fallback.locator('#repair')).to_be_visible()
    assert observer.evaluate("window.replacement.state")=='installed'
    fallback.close()
    observer.wait_for_function("() => window.replacement.state === 'activated'")
    observer.close()
    p=page(ctx)
    expect(p).to_have_title('Updated Inbox')
    expect(p.locator('#update')).to_be_empty()
    expect(p.locator('#list')).to_contain_text('Update check')
    p.locator('.result',has_text='Saved while waiting').click()
    p.click('#files summary')
    assert download('#files button')==payload
    assert p.evaluate('caches.keys().then(keys=>keys.length)')==1
    ctx.close()
    ctx=persistent()
    ctx.set_offline(True)
    p=page(ctx)
    expect(p.locator('#update')).to_be_empty()
    expect(p.locator('#list')).to_contain_text('Update check')
    p.locator('.result',has_text='Saved while waiting').click()
    p.click('#files summary')
    assert download('#files button')==payload
    expect(p).to_have_title('Updated Inbox')
    ctx.close()
    print('Worker update, cache retirement and offline browser process restart OK')
    assert not errors,errors
    assert not external,external

    assert all(path in allowed and (not ref or (path in ('/sw.js','/knowledge-inbox-pwa/sw.js') and ref==url.removesuffix('knowledge-inbox-pwa/')+path[1:])) and method=='GET' for method,path,ref in requests),set((method,path,ref) for method,path,ref in requests if ref or path not in allowed)
    print('Static GETs only, at most worker self-referrer. File SHA256',hashlib.sha256(payload).hexdigest())
    b.close()
server.shutdown()
