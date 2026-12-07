from pathlib import Path
from playwright.sync_api import sync_playwright
p=Path(__file__).resolve().with_name('index.html')
fixture='''<script>
window.sim={state:'prepare-required',halted:true,requests:[],fail:false};
window.confirm=()=>true;
window.prompt=text=>text.includes('PRESERVE')?'PRESERVE INCIDENT BEFORE REBOOT':'VERIFY RECOVERY AFTER REBOOT';
window.fetch=async(path,opts={})=>{
  sim.requests.push({path,opts});
  let ok=true,v;
  if(path==='/models')v={models:{'qwen3.5:9b':'synthetic-digest'},default_model:'qwen3.5:9b'};
  else if(path==='/recovery-status'){ok=!sim.fail;v=ok?{state:sim.state,session_halted:sim.halted,fingerprint:'mockfingerprint123',message:'State '+sim.state}:{error:'synthetic refusal'}}
  else if(path==='/recovery-prepare'){sim.state='reboot-required';v={status:'HOLD retained',archive:'/private/synthetic'}}
  else if(path==='/recover'){sim.state='clear';sim.halted=true;v={status:'RECOVERY VERIFIED',archive:'/private/synthetic',decision_sha256:'synthetic'}}
  else {ok=false;v={error:'unexpected request'}}
  return {ok,json:async()=>v};
};
</script>'''
html=p.read_text().replace('<script>\n\'use strict\'',fixture+'<script>\n\'use strict\'')
with sync_playwright() as w:
    browser=w.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1200,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content(html)
    page.wait_for_function("!document.getElementById('prepareIncident').disabled")
    assert page.locator('#runH').is_disabled() and page.locator('#runS').is_disabled()
    assert page.locator('#verifyRecovery').is_disabled()
    page.click('#prepareIncident');page.wait_for_function("document.getElementById('recoveryState').textContent.includes('reboot-required')")
    assert page.locator('#prepareIncident').is_disabled() and page.locator('#verifyRecovery').is_disabled()
    page.evaluate("sim.state='ready'");page.click('#recoveryRefresh');page.wait_for_function("!document.getElementById('verifyRecovery').disabled")
    page.click('#verifyRecovery');page.wait_for_function("document.getElementById('recoveryResult').textContent.includes('RECOVERY VERIFIED')")
    page.wait_for_function("!document.getElementById('recoveryRefresh').disabled")
    assert page.locator('#runH').is_disabled() and page.locator('#runS').is_disabled()
    assert page.locator('#verifyRecovery').is_disabled()
    requests=page.evaluate('sim.requests');post=[q for q in requests if q['path'] in ['/recover','/recovery-prepare']]
    assert len(post)==2 and not any(q['path']=='/run' for q in requests)
    import json
    assert [json.loads(q['opts']['body'])['consent'] for q in post]==['PRESERVE INCIDENT BEFORE REBOOT','VERIFY RECOVERY AFTER REBOOT']
    assert all(json.loads(q['opts']['body'])['exclusive'] is True for q in post)
    assert all(json.loads(q['opts']['body'])['fingerprint']=='mockfingerprint123' for q in post)
    assert all(q['opts']['headers']['X-Workbench-Token']=='__CSRF__' for q in post)
    page.evaluate("sim.halted=false");page.click('#recoveryRefresh');page.wait_for_function("!document.getElementById('runH').disabled")
    page.evaluate("sim.fail=true");page.click('#recoveryRefresh');page.wait_for_function("document.getElementById('recoveryState').textContent.includes('unavailable')")
    assert page.locator('#runH').is_disabled() and page.locator('#runS').is_disabled()
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
    assert not errors,errors
    print('PASS: synthetic Chromium DOM recovery states, typed consent/fingerprint, no automatic run, recovery-only/cleared gating, failed status gating, mobile width, no uncaught JS errors.')
    browser.close()
