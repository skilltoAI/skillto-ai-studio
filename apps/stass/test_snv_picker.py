"""Exercise the actual Windows launcher HTML in an isolated Chromium session."""
import os
from pathlib import Path
import unittest
from urllib.parse import urlsplit


class Chooser(unittest.TestCase):
    def test_bottom_selector(self):
        from playwright.sync_api import sync_playwright, expect
        assets = Path(__file__).parent / 'modules/table/scripts/windows/ui'
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width':820, 'height':540})
            page.set_default_timeout(5000)
            page.add_init_script("""window.actions=[];window.active='';window.peers=[];
              window.runtime={EventsOn:()=>{}};
              window.go={main:{Launcher:{
                WorkPreferences:async()=>JSON.stringify({groups:null,views:[]}),
                State:async()=>({phase:'running',running:true,url:'http://127.0.0.1:8080/STASS/'}),
                Workspace:async raw=>{
                  const {action,key}=JSON.parse(raw);
                  if(action==='probe') return JSON.stringify({status:key==='C'?'offline':'online'});
                  if(action==='select') window.active=key;
                  if(action==='open') window.actions.push(key);
                  return JSON.stringify({active:window.active,local:'http://127.0.0.1:8080/STASS/',
                    machineName:'Studio A',items:window.peers.map((name,i)=>({
                      key:name,alias:'Studio '+name,url:'http://127.0.0.1:'+(50101+i)+'/STASS/',
                      snv:{port:8080,localPort:50101+i}}))});
                }
              }}};""")
            page.route('http://launcher.test/**',lambda route: route.fulfill(
                path=str(assets/(urlsplit(route.request.url).path.strip('/') or 'index.html'))))
            page.goto('http://launcher.test/')
            pick = page.locator('#pick')
            expect(pick).to_contain_text('已挂载 0 台')
            page.locator('#open').click()
            page.wait_for_function("window.actions.length===1")
            expect(page.locator('#workspaceChooser')).not_to_be_visible()
            page.evaluate("window.peers=['B','C']")
            pick.click()
            expect(page.locator('#mountSummary')).to_contain_text('已挂载 2 台 · 1 在线 · 1 离线')
            rows = page.locator('#workspaceChoices .entry')
            expect(rows.nth(2)).to_be_disabled()
            expect(rows.nth(1)).to_be_enabled()
            if os.getenv('STASS_QA_SCREENSHOTS'):
                page.screenshot(path=str(Path(os.environ['STASS_QA_SCREENSHOTS'])/'chooser.png'))
            rows.nth(1).press('Enter')
            expect(pick).to_contain_text('Studio B')
            expect(pick).to_contain_text('127.0.0.1:50101')
            expect(pick).to_contain_text('已挂载 2 台')
            self.assertEqual(page.evaluate('window.actions'),[''])
            page.locator('#open').click()
            expect(rows.nth(1)).to_have_attribute('aria-pressed','true')
            page.keyboard.press('Escape')
            expect(page.locator('#workspaceChooser')).not_to_be_visible()
            page.locator('#open').click()
            rows.nth(1).click()
            page.wait_for_function("window.actions.length===2")
            self.assertEqual(page.evaluate('window.actions'),['','B'])
            pick.click()
            rows.first.click()
            expect(pick).to_contain_text('Studio A')
            browser.close()
