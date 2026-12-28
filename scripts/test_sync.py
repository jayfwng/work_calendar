"""Run with python scripts/test_sync.py (Playwright and Chromium). No network."""
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
origin = 'http://localhost:3000'
html = (root/'index.html').read_text().replace("'use strict';", """'use strict';
window.testSync = {
  get state(){return state}, get config(){return syncCfg},
  create:syncCreate, join:key=>{cfgDraft.joinkey=key;return syncJoin()},
  run:()=>{clearTimeout(syncTimer);return sync(false)}, save, setAudit,
  add:id=>{state.events.push(normalize({events:[{id,title:id,date:'2027-01-02'}]}).events[0]);save()}
};""", 1)
vaults = {}
offline = conflict = False

def route(r):
    global conflict
    url = r.request.url
    if not url.startswith(origin+'/'):
        return r.abort()
    path = url[len(origin)+1:]
    if not path:
        return r.fulfill(body=html,content_type='text/html')
    if path == 'config.js':
        return r.fulfill(body=f'window.WORKCAL_CONFIG={{supabaseUrl:"{origin}",supabaseKey:"sb_test"}}',content_type='application/javascript')
    if path.startswith('rest/v1/rpc/'):
        if offline:
            return r.abort()
        body = r.request.post_data_json
        key = body['p_vid']
        old = vaults.get(key)
        if path.endswith('/get_vault'):
            return r.fulfill(body='null') if old is None else r.fulfill(json=old)
        assert path.endswith('/put_vault')
        rev = old['rev'] if old else 0
        if conflict or body['p_rev'] != rev:
            conflict = False
            return r.fulfill(json={'ok':False})
        vaults[key] = dict(rev=rev+1,data=body['p_data'])
        return r.fulfill(json={'ok':True})
    file = (root/path).resolve()
    return r.fulfill(path=file) if file.is_relative_to(root) and file.is_file() else r.abort()

def sync(page):
    page.evaluate('testSync.run()')
    assert not page.evaluate('testSync.config.lastError')

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which('chromium'))
    def device(width):
        page = browser.new_page(viewport=dict(width=width,height=800),service_workers='block')
        page.route('**/*',route)
        page.goto(origin)
        return page
    pc, phone = device(1280), device(375)
    pc.evaluate("""testSync.add('pc-event');testSync.setAudit('A1 test',{last:'2026.12'});
        testSync.state.checks.push({id:'inspection-2027-1-A1-test-paid',checked:true});
        testSync.save();testSync.create()""")
    phone.evaluate('key=>testSync.join(key)',pc.evaluate('testSync.config.key'))
    assert phone.evaluate("testSync.state.events.some(e=>e.id==='pc-event')")
    assert phone.evaluate("testSync.state.checks.some(x=>x.checked)&&testSync.state.checks.some(x=>x.data?.last==='2026.12')")
    assert len(vaults)==1 and 'pc-event' not in str(vaults)
    offline = True
    phone.evaluate("testSync.add('phone-event');testSync.run()")
    assert phone.evaluate('testSync.config.lastError')
    offline = False
    pc.evaluate("testSync.add('other-event')")
    sync(pc)
    conflict = True
    sync(phone)
    assert not conflict
    sync(pc)
    for p in (pc,phone):
        assert {'phone-event','other-event','pc-event'} <= set(p.evaluate('testSync.state.events.map(e=>e.id)'))
    phone.evaluate("testSync.state.events=testSync.state.events.filter(e=>e.id!=='pc-event');testSync.save()")
    sync(phone)
    sync(pc)
    pc.reload()
    assert set(pc.evaluate('testSync.state.events.map(e=>e.id)')) & {'pc-event','phone-event'} == {'phone-event'}
    print('PASS: join, inspection, offline recovery, conflict retry, merge, delete, reload')
    phone.evaluate("testSync.add('remote-update')")
    sync(phone)
    # Simulate a local save while the downloaded snapshot is being decoded.
    pc.evaluate("""() => {
        const original = crypto.subtle.decrypt.bind(crypto.subtle);
        crypto.subtle.decrypt = async (...args) => {
            const result = await original(...args);
            crypto.subtle.decrypt = original;
            testSync.add('during-download');
            return result;
        };
    }""")
    sync(pc)
    sync(phone)
    for p in (pc,phone):
        assert {'remote-update','during-download'} <= set(p.evaluate('testSync.state.events.map(e=>e.id)'))
    print('PASS: save during download')
    browser.close()
