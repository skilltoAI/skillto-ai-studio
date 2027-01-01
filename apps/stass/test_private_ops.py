import sys,json,asyncio,importlib.util,tempfile,socket
from pathlib import Path
from types import SimpleNamespace
import os
import unittest
base=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(base/'apps/stass'))
from runtime_control import start,stop,register_development
spec=importlib.util.spec_from_file_location('private_ai',base/'skills/skillto-ai-studio-private-ai/scripts/operations.py')
o=importlib.util.module_from_spec(spec)
spec.loader.exec_module(o)
async def check(profile,req):
    args=SimpleNamespace(int_skill=Path(os.environ['SKILLTO_INT_PRODUCT_SKILL']),client=base/'apps/stass/client.py',profile=profile,request=profile.parent/'request.json',write=True)
    args.request.write_text(json.dumps(req),encoding='utf8')
    return await o.main(args)
def run(profile,req):
    return asyncio.run(check(profile,req))


@unittest.skipUnless(os.getenv('SKILLTO_INT_PRODUCT_SKILL'), 'Requires authorized INT skill directory')
class PrivateOperations(unittest.TestCase):
    def test_isolated_tables(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0))
                port=sock.getsockname()[1]
            state=register_development(root,base/'apps/stass',sys.executable,port)
            start(root)
            home=state['url']
            profile=root/'qa.json'
            profile.write_text(json.dumps(dict(url=home,tokenFile=str(root/'config/admin.token'))))
            try:
                cleanup=[]
                for table,values in [('products',dict(short_video_title='示例',short_video_script='台词',deliverables=['教程','模板'],wake_word='词一\n词二',bargaining_response='回复一\n回复二',order_pitch='亮点\n购买',limited_offer_pitch='优惠\n领券')),('courses',dict(course_title='测试课程',knowledge_base_url='https://example.test/course'))]:
                    info=run(profile,dict(table=table,action='init'))
                    key=dict(table=table,tableId=info['tableId'])
                    row=run(profile,dict(**key,action='create',fields=values))
                    args=dict(**key,rowId=row['id'])
                    assert row['fields']==values
                    assert run(profile,dict(**args,action='get'))==row
                    updated=run(profile,dict(**args,action='update',fields={'promotion':'测试'} if table=='products' else {'notes':'测试'}))
                    assert updated['id']==row['id']
                    assert run(profile,dict(**key,action='list'))['rows'][0]==updated
                    cleanup.append(args)
                with sync_playwright() as pw:
                    b=pw.chromium.launch()
                    page=b.new_page(viewport=dict(width=1440,height=820))
                    page.set_default_timeout(11000)
                    for tab in ('products','courses'):
                        page.goto(home+'?section=private-ops&ops='+tab)
                        frame=page.frame_locator('.operations-table')
                        expect(frame.locator('#tableTitle')).to_contain_text(o.TABLES[tab])
                        if tab=='products':
                            expect(frame.locator('[data-media-field=poster_url]')).to_have_count(0)
                            frame.locator('#addRowButton').click()
                            frame.locator('[name=field2]').fill('/local.jpg')
                            frame.locator('#rowForm button[type=submit]').click()
                            expect(frame.locator('#notice')).to_contain_text('公网海报')
                            frame.locator('[name=field2]').fill('')
                            expect(frame.locator('textarea[name=field7]')).to_be_visible()
                            expect(frame.locator('textarea[name=field8]')).to_be_visible()
                            page.locator('.operations-link').last.click()
                            expect(page.locator('.operations-status')).to_contain_text('保存')
                            frame.locator('textarea[name=field7]').press('Escape')
                            page.set_viewport_size(dict(width=390,height=820))
                            expect(frame.locator('#tableTitle')).to_contain_text('AI资产商品')
                            self.assertEqual(page.evaluate('document.documentElement.scrollWidth'), 390)
                    b.close()
                for args in cleanup:
                    run(profile,dict(**args,action='delete'))
                    key=dict(table=args['table'],tableId=args['tableId'])
                    run(profile,dict(**key,action='rename',newName='测试表'))
                    run(profile,dict(**key,action='drop',name='测试表',cascade=True))
            finally:
                stop(root)
