import re
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
import urllib.request

from runtime_control import register_development,start,stop


class WebTests(unittest.TestCase):
    def test_private_ops_navigation(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix='STASS private ops ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(viewport={'width': 1440, 'height': 850})
                    errors = []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.set_default_timeout(10000)
                    home = state['url']
                    products = home + '?section=private-ops&ops=products'
                    courses = home + '?section=private-ops&ops=courses'
                    top = page.get_by_role('navigation', name='工作区导航')
                    ops = top.get_by_text('私域运营', exact=True)
                    tabs = page.get_by_role('navigation', name='私域运营')
                    product = tabs.get_by_text('AI资产商品', exact=True)
                    course = tabs.get_by_text('课程知识库', exact=True)
                    page.goto(home)
                    ops.press('Enter')
                    expect(ops).to_have_attribute('aria-current', 'page')
                    expect(product).to_have_attribute('aria-current', 'page')
                    expect(page.get_by_role('link', name='查看官网商品')).to_have_attribute(
                        'href', 'https://www.skillto.ai/s/pdr9pg')
                    product.press('ArrowRight')
                    expect(course).to_be_focused()
                    expect(page).to_have_url(courses)
                    page.reload()
                    expect(course).to_have_attribute('aria-current', 'page')
                    page.get_by_label('文档名称').fill('课程示例')
                    page.get_by_label('HTTPS 文档链接').fill('https://example.test/course')
                    page.get_by_role('button', name='添加文档').click()
                    expect(page.get_by_role('link', name='课程示例')).to_be_visible()
                    top.get_by_text('文档', exact=True).click()
                    expect(page.get_by_role('heading', name='文档', exact=True)).to_be_visible()
                    expect(page.get_by_role('link', name='课程示例')).to_be_visible()
                    page.go_back()
                    expect(course).to_have_attribute('aria-current', 'page')
                    page.go_back()
                    expect(product).to_have_attribute('aria-current', 'page')
                    page.go_forward()
                    course.press('Escape')
                    expect(ops).to_be_focused()
                    for width in (390, 320, 720):
                        page.set_viewport_size({'width': width, 'height': 680})
                        page.goto(courses)
                        expect(ops).to_be_in_viewport()
                        expect(page.get_by_role('link', name='课程示例')).to_be_visible()
                        self.assertEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                        course.press('ArrowRight')
                        robot = tabs.get_by_text('机器人知识库', exact=True)
                        expect(robot).to_be_focused()
                        topics = page.get_by_role('navigation', name='机器人知识库主题')
                        topics.get_by_text('欢迎话术').press('ArrowRight')
                        expect(page).to_have_url(home + '?section=private-ops&ops=robot&opsTopic=collab')
                        page.reload()
                        expect(page.locator('.operations-status')).to_contain_text('客户联创合作诉求接洽SOP')
                        topics.get_by_text('客户要资料SOP').click()
                        expect(page.locator('.operations-status')).to_contain_text('客户要资料SOP')
                        for key, label in [('project', '项目承接SOP'), ('commercial', '商单接洽SOP')]:
                            topics.get_by_text(label, exact=True).click()
                            expect(page).to_have_url(home + '?section=private-ops&ops=robot&opsTopic=' + key)
                            expect(page.locator('.operations-status')).to_contain_text(label)
                        robot.press('ArrowRight')
                        expect(page).to_have_url(home + '?section=private-ops&ops=leads')
                        expect(page.locator('.operations-status')).to_contain_text('客资沟通情况')
                        tabs.get_by_text('客资沟通情况').press('Home')
                        expect(page).to_have_url(products)
                        expect(product).to_be_focused()
                        self.assertTrue(page.locator('.workspace-section').evaluate(
                            'el => el.scrollWidth <= el.clientWidth'))
                    page.route('**/api/v1/ai-assets/topics', lambda r: r.fulfill(json={'topics': []}))
                    page.route('**/api/v1/ai-assets/storefront', lambda r: r.fulfill(json={'items': []}))
                    for label, key in [('红白模', 'red-white'), ('StComp', 'stcomp')]:
                        page.goto(products)
                        page.get_by_role('link', name=re.compile(label)).click()
                        expect(page.locator('.asset-storefront')).to_be_visible()
                        self.assertIn('assetLibrary=' + key, page.url)
                        expect(top.get_by_text('AI资产', exact=True)).to_have_attribute('aria-current', 'page')
                    page.route('**/api/v1/document-links', lambda r: r.fulfill(status=403, json={'error': '仅限本机'}))
                    page.goto(courses)
                    expect(page.get_by_text('仅限本机')).to_be_visible()
                    expect(page.get_by_role('button', name='添加文档')).to_have_count(0)
                    top.get_by_text('表格', exact=True).click()
                    expect(page.locator('.app-shell')).to_be_visible()
                    self.assertEqual(errors, [])
                    browser.close()
            finally:
                stop(root)

    def test_account_preview_target_and_table_layouts(self):
        from playwright.sync_api import expect, sync_playwright

        with tempfile.TemporaryDirectory(prefix='STASS account views ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(viewport={'width': 1440, 'height': 900})
                    page.context.route('https://example.test/**', lambda route: route.fulfill(body='OK'))
                    page.goto(state['url'])
                    account_table, video_table = page.evaluate("""async () => {
                      const post = async (path, data) => {
                        const response = await fetch('/STASS/api/v1/' + path, {
                          method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(data)
                        });
                        if (!response.ok) throw Error(await response.text());
                        return response.json();
                      };
                      const kb = await post('workspace', {action:'create',level:'knowledge_base',name:'Views'});
                      const project = await post('workspace', {action:'create',level:'project',knowledgeBaseId:kb.id,name:'Views'});
                      const ids = [];
                      for (const accountTable of [true, false]) {
                        const table = await post('workspace', {action:'create',level:'table',
                          knowledgeBaseId:kb.id,projectId:project.id,name:accountTable?'Accounts':'Videos'});
                        const previews = {name:'recentVideos',label:'近期视频',type:'short_video_info'};
                        if (accountTable) previews.accountLinkField = 'profileUrl';
                        await post('define', {tableId:table.id,fields:[
                          {name:'accountName',label:'账号',type:'text'}, previews, {name:'profileUrl',label:'账号主页',type:'text'}
                        ]});
                        const sample = [{id:'sample',title:'示例视频',videoUrl:'https://example.test/video/1'}];
                        for (const i of Array.from({length:accountTable?21:1},(_,i)=>i)) {
                          await post('row', {tableId:table.id,action:'create',fields:{
                            accountName:'示例账号 '+i, recentVideos:sample,
                            profileUrl:i===1?'javascript:void(0)':'https://example.test/user/1'
                          }});
                        }
                        ids.push(table.id);
                      }
                      return ids;
                    }""")
                    page.goto(state['url'] + '?table=' + account_table)
                    rows = page.locator('#rows tr[data-id]')
                    account_link = rows.first.get_by_role('link', name='打开账号主页')
                    expect(account_link).to_have_attribute('href', 'https://example.test/user/1')
                    expect(rows.nth(1).locator('.play-link')).to_have_count(0)
                    with page.expect_popup() as opened:
                        account_link.click()
                    opened.value.wait_for_url('https://example.test/user/1')
                    opened.value.close()
                    rows.first.get_by_role('button', name='查看全部 1 条').click()
                    expect(page.locator('#videosList .play-link')).to_have_attribute('href', 'https://example.test/video/1')
                    page.locator('#videosDialog').press('Escape')
                    view = page.get_by_label('视图', exact=True)
                    table = page.locator('#dataTable')
                    expect(table).to_have_attribute('data-layout', 'medium')
                    medium = rows.first.bounding_box()['height']
                    view.select_option('large')
                    self.assertGreater(rows.first.bounding_box()['height'], medium)
                    view.select_option('small')
                    self.assertLess(rows.first.bounding_box()['height'], medium)
                    page.locator('#tablePageSize').select_option('20')
                    page.locator('#tablePageNext').click()
                    view.select_option('cards')
                    expect(table).to_have_attribute('data-layout', 'cards')
                    expect(page.locator('#rows')).to_have_css('display', 'grid')
                    expect(page.locator('#tablePageStatus')).to_have_text('第 2 / 2 页')
                    expect(rows).to_have_count(1)
                    expect(rows.first.get_by_role('link', name='打开账号主页')).to_be_visible()
                    page.reload()
                    expect(view).to_have_value('cards')
                    page.goto(state['url'] + '?table=' + video_table)
                    expect(view).to_have_value('medium')
                    expect(rows.first.locator('.play-link')).to_have_attribute('href', 'https://example.test/video/1')
                    browser.close()
            finally:
                stop(root)

    def test_human_feedback_cells_resize_and_save(self):
        from playwright.sync_api import expect, sync_playwright

        with tempfile.TemporaryDirectory(prefix='STASS human feedback ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(viewport={'width': 1440, 'height': 900})
                    page.goto(state['url'])
                    table_id = page.evaluate("""async () => {
                      const post = async (path, args) => {
                        const response = await fetch('/STASS/api/v1/' + path, {
                          method: 'POST', headers: {'Content-Type': 'application/json'},
                          body: JSON.stringify(args)
                        });
                        if (!response.ok) throw new Error(await response.text());
                        return response.json();
                      };
                      const kb = await post('workspace', {action:'create',level:'knowledge_base',name:'Review'});
                      const project = await post('workspace', {action:'create',level:'project',knowledgeBaseId:kb.id,name:'Project'});
                      const table = await post('workspace', {action:'create',level:'table',knowledgeBaseId:kb.id,projectId:project.id,name:'Review Table'});
                      const fields = [
                        ...Array.from({length: 8}, (_, i) => ({name:'field'+i,label:'字段'+i,type:'text'})),
                        {name:'普通意见',label:'普通意见',type:'text'},
                        {name:'feedback',label:'人工修改意见',type:'text'},
                        {name:'suggestion',label:'人工优化建议',type:'text'}
                      ];
                      await post('define', {tableId:table.id,fields});
                      await post('row', {tableId:table.id,action:'create',fields:{'普通意见':'普通文本'}});
                      return table.id;
                    }""")
                    page.goto(state['url'] + '?table=' + table_id)
                    row = page.locator('#rows tr[data-id]')
                    feedback = row.get_by_role('textbox', name='人工修改意见')
                    expect(feedback).to_have_value('')
                    expect(row.get_by_role('textbox', name='人工优化建议')).to_have_value('')
                    expect(row.get_by_role('textbox', name='普通意见')).to_have_count(0)
                    feedback.evaluate("(el) => el.scrollIntoView({inline:'center',block:'nearest'})")
                    box = feedback.bounding_box()
                    cell = feedback.locator('xpath=ancestor::td')
                    cell_width = cell.bounding_box()['width']
                    page.mouse.move(box['x'] + box['width'] - 4, box['y'] + box['height'] - 4)
                    page.mouse.down()
                    page.mouse.move(box['x'] + box['width'] + 200, box['y'] + box['height'] + 80, steps=10)
                    page.mouse.up()
                    resized = feedback.bounding_box()
                    self.assertGreater(resized['width'], box['width'] + 150)
                    self.assertGreater(resized['height'], box['height'] + 50)
                    self.assertGreater(cell.bounding_box()['width'], cell_width + 150)
                    feedback.fill('第一行\n第二行')
                    expect(page.locator('#notice')).to_have_text('已保存人工修改意见')
                    page.reload()
                    expect(feedback).to_have_value('第一行\n第二行')
                    expect(row.get_by_text('普通文本')).to_have_count(1)
                    columns = page.locator('.schema-column-panel')
                    columns.locator('summary').click()
                    columns.locator('[data-column=feedback]').uncheck()
                    page.reload()
                    expect(feedback).to_have_count(0)
                    columns.locator('summary').click()
                    columns.locator('[data-columns=reset]').click()
                    expect(feedback).to_have_value('第一行\n第二行')
                    browser.close()
            finally:
                stop(root)

    def test_stcomp_manual_half_star_rating(self):
        from playwright.sync_api import sync_playwright, expect
        from stcomp_service import StCompService

        with tempfile.TemporaryDirectory(prefix='STASS stars ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            service = StCompService(Path(state['dataRoot']))
            library = service.data()
            item_id = 'a' * 32
            library['items'][item_id] = {
                'id': item_id, 'title': '测试模板', 'topic': 'test', 'archived': False,
                'rating': 3, 'revision': 0, 'demoVideo': '', 'keyframes': [],
                'packagePath': 'template.zip', 'packageUrl': '', 'createdAt': '2026-01-01',
                'manifest': {'description': '', 'semantics': [], 'themes': [], 'media': {}, 'palette': {},
                             'source': {}, 'timing': {'nativeFrames': 30}, 'fps': 30},
            }
            service.save(library)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(has_touch=True, permissions=['clipboard-read', 'clipboard-write'])
                    page.goto(state['url'] + '?section=motions&assetLibrary=stcomp&assetTopic=all&assetTopicLibrary=stcomp')
                    count = page.locator('.stcomp-count')
                    expect(count).to_have_text('1 个模板')
                    search = page.get_by_role('searchbox', name='搜索语义、风格或模板名')
                    expect(search).to_have_css('border-top-width', '0px')
                    search.fill('不存在的模板')
                    expect(count).to_have_text('0 个模板')
                    search.fill('')
                    page.get_by_label('最低评分').select_option('4')
                    expect(count).to_have_text('0 个模板')
                    page.get_by_label('最低评分').select_option('')
                    expect(count).to_have_text('1 个模板')
                    card = page.locator('.stcomp-card')
                    serial = card.locator('[data-copy-serial]')
                    expect(serial).to_be_visible()
                    preview = card.get_by_role('button', name='预览模板 测试模板')
                    preview.press('Enter')
                    drawer = page.get_by_role('dialog', name='模板详情')
                    expect(drawer).to_be_visible()
                    expect(drawer.get_by_text('测试模板')).to_be_visible()
                    dialog_serial = drawer.locator('[data-copy-serial]')
                    expect(dialog_serial).to_have_attribute('data-copy-serial', serial.get_attribute('data-copy-serial'))
                    dialog_serial.click()
                    toast = drawer.get_by_role('status')
                    expect(toast).to_contain_text('已复制 STASR')
                    expect(toast).to_be_visible()
                    self.assertAlmostEqual(toast.bounding_box()['x'] + toast.bounding_box()['width'] / 2,
                                           page.viewport_size['width'] / 2, delta=2)
                    page.keyboard.press('Escape')
                    expect(drawer).to_be_hidden()
                    page.set_viewport_size({'width':390, 'height':844})
                    card.get_by_role('button', name='模板详情与关键帧').click()
                    expect(drawer).to_be_visible()
                    self.assertAlmostEqual(drawer.bounding_box()['width'], 390, delta=1)
                    drawer.get_by_role('button', name='关闭', exact=True).click()
                    page.set_viewport_size({'width':1280, 'height':720})
                    control = page.get_by_role('slider', name='测试模板 人工评分')
                    expect(control).to_have_attribute('aria-valuenow', '3')
                    for half in range(1, 11):
                        star = control.locator('[data-star]').nth((half - 1) // 2)
                        size = star.bounding_box()
                        star.click(position={'x': size['width'] * (.25 if half % 2 else .75),
                                             'y': size['height'] / 2})
                        expect(control).to_have_attribute('aria-valuenow', f'{half / 2:g}')
                    control.press('ArrowLeft')
                    expect(control).to_have_attribute('aria-valuenow', '4.5')
                    page.reload()
                    expect(control).to_have_attribute('aria-valuetext', '4.5 星')
                    last = control.locator('[data-star]').last
                    self.assertEqual(last.evaluate("el => getComputedStyle(el, '::after').clipPath"),
                                     'inset(0px 50% 0px 0px)')
                    last.tap(position={'x': 5, 'y': 12})
                    expect(control).to_have_attribute('aria-valuetext', '未评分')
                    self.assertIsNone(service.get({'id': item_id})['rating'])
                    # A stale browser must retain its displayed value and surface the conflict.
                    saved = service.get({'id': item_id})
                    service.update({'id': item_id, 'expectedRevision': saved['revision'], 'rating': 2.5})
                    control.press('End')
                    expect(page.locator('.stcomp [role=status]')).to_contain_text('请刷新后重试')
                    expect(control).to_have_attribute('aria-valuetext', '未评分')
                    page.get_by_role('navigation', name='资产 Topic').get_by_role('button', name='测试', exact=True).click()
                    expect(control).to_have_attribute('aria-readonly', 'true')
                    expect(control).to_have_attribute('aria-valuetext', '2.5 星')
                    browser.close()
            finally:
                stop(root)

    def test_ai_asset_topics_navigation_and_local_editing(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix='STASS Topics ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page(viewport={'width': 1120, 'height': 760})
                    page.goto(state['url'] + '?section=motions&assetLibrary=jianying')
                    nav = page.get_by_role('navigation', name='资产 Topic')
                    for title in ('动画参考', '角色'):
                        nav.get_by_role('button', name='新建 Topic').click()
                        form = page.get_by_role('dialog')
                        form.get_by_label('名称').fill(title)
                        if title == '角色':
                            form.get_by_label('上级 Topic').select_option(label='动画参考')
                        form.get_by_role('button', name='保存').click()
                        expect(page.get_by_role('heading', name=title, exact=True)).to_be_visible()
                    expect(nav.locator('.asset-topic-child')).to_contain_text('角色')
                    page.get_by_role('button', name='添加条目').click()
                    form = page.get_by_role('dialog')
                    form.get_by_label('名称').fill('动画 A')
                    form.get_by_label('提示词').fill('完整提示词')
                    form.get_by_role('button', name='保存').click()
                    card = page.locator('.asset-card')
                    expect(card).to_contain_text('完整提示词')
                    card.get_by_role('button', name='5 星', exact=True).click()
                    expect(card).to_contain_text('5 / 5')
                    page.reload()
                    expect(card).to_contain_text('5 / 5')
                    nav.get_by_label('筛选 Topic').click()
                    nav.get_by_role('searchbox', name='搜索 Topic').fill('角色')
                    expect(nav.get_by_role('button', name='动画参考', exact=True)).to_be_visible()
                    nav.get_by_label('来源').select_option('official')
                    expect(nav.get_by_role('button', name='角色', exact=True)).to_have_count(0)
                    page.get_by_role('tab', name='StComp库').click()
                    expect(nav.get_by_role('button', name='测试', exact=True)).to_be_visible()
                    expect(nav.get_by_role('button', name='管理 Topic 测试')).to_have_count(0)
                    page.get_by_role('tab', name='Motion 模版').click()
                    expect(nav.get_by_role('button', name='全部资产')).to_be_visible()
                    expect(page.get_by_role('heading', name='Motion 模版')).to_be_visible()
                    browser.close()
            finally:
                stop(root)

    def test_browser_platform_shortcuts_use_the_selected_profile(self):
        from playwright.sync_api import sync_playwright, expect

        platforms = {
            '抖音': 'https://www.douyin.com/',
            '小红书': 'https://www.xiaohongshu.com/explore',
            '视频号创作者中心': 'https://channels.weixin.qq.com/platform/',
            'TikTok': 'https://www.tiktok.com/',
            'X': 'https://x.com/',
            'Instagram': 'https://www.instagram.com/',
            'B站': 'https://www.bilibili.com/',
        }
        profiles = [
            {'id': 'profile-a', 'name': '浏览器甲', 'running': False},
            {'id': 'profile-b', 'name': '浏览器乙', 'running': True},
        ]
        requests = []

        def browser_api(route):
            args = route.request.post_data_json
            if args['action'] == 'list':
                route.fulfill(json={'result': {'users': profiles}})
                return
            requests.append(args)
            route.fulfill(json={'result': {}})

        with tempfile.TemporaryDirectory(prefix='STASS shortcuts ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page(viewport={'width': 320, 'height': 720})
                    page.route(state['url'] + 'api/v1/browser', browser_api)
                    page.goto(state['url'] + 'browser-users')
                    for profile in profiles:
                        group = page.get_by_role('group', name=profile['name'] + '的平台入口')
                        expect(group.get_by_role('button')).to_have_count(len(platforms))
                        for label, url in platforms.items():
                            button = group.get_by_role('button', name='打开' + label, exact=True)
                            icon = button.locator('svg use')
                            symbol_id = icon.get_attribute('href')
                            expect(page.locator(symbol_id)).to_have_count(1)
                            button.press('Enter')
                            expect(page.get_by_role('status').filter(has_text='已在')).to_contain_text(label)
                            self.assertEqual(requests[-2:], [
                                {'action': 'launch', 'userId': profile['id']},
                                {'action': 'new_page', 'userId': profile['id'], 'url': url},
                            ])
                    self.assertEqual(page.evaluate('document.documentElement.scrollWidth'), 320)
                    browser.close()
            finally:
                stop(root)

    def test_pairing_real_browser_navigation_and_shared_table(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='STASS 网页 ') as temporary:
            root=Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            state=register_development(root,Path(__file__).parent,sys.executable,port)
            start(root)
            try:
                token=(root/'config/admin.token').read_text()
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    page=browser.new_page()
                    errors=[]
                    failed_assets=[]
                    page.on('pageerror',lambda error: errors.append(str(error)))
                    page.on('response',lambda response: failed_assets.append(response.url) if response.status>=400 and any(response.url.split('?')[0].endswith(ext) for ext in ('.js','.css','.png')) else None)
                    page.goto(state['url'])
                    self.assertEqual(page.url,state['url'])
                    page.goto(state['url']+'pair')
                    self.assertEqual(page.url,state['url'])
                    page.wait_for_selector('.workspace-nav')
                    expect(page.get_by_role('link', name='今日', exact=True)).to_have_attribute('aria-current', 'page')
                    page.get_by_role('link', name='表格', exact=True).click()
                    for name in ('表格','报表','视频制作','AI资产','文档','排稿','工具'):
                        page.get_by_role('button',name=name,exact=True).click()
                        if name == '文档':
                            expect(page.get_by_text('暂无文档。可以添加自己的飞书或其他 HTTPS 文档链接。')).to_be_visible()
                            page.get_by_label('文档名称').fill('本机测试文档')
                            page.get_by_label('HTTPS 文档链接').fill('https://example.test/document')
                            page.get_by_role('button', name='添加文档').click()
                            expect(page.get_by_role('link', name='本机测试文档')).to_have_attribute('href', 'https://example.test/document')
                    page.get_by_role('button',name='表格',exact=True).click()
                    result=page.evaluate('''async () => {
                      const response=await fetch('/STASS/api/v1/workspace',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'create',level:'knowledge_base',name:'Browser shared'})});
                      return {status:response.status,body:await response.json()};
                    }''')
                    self.assertEqual(result['status'],200,result)
                    request=urllib.request.Request(state['url']+'api/v1/tools/table_workspace',data=b'{}',headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
                    with urllib.request.urlopen(request) as response:
                        self.assertEqual(json.load(response)['result']['knowledgeBases'][0]['id'],result['body']['id'])
                    item=page.evaluate('''async ({id}) => {
                      async function post(path, body) {
                        const response=await fetch('/STASS/api/v1/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
                        const result=await response.json();
                        if(!response.ok) throw Error(JSON.stringify(result));
                        return result;
                      }
                      const project=await post('workspace',{action:'create',level:'project',knowledgeBaseId:id,name:'Tables'});
                      const kb=await post('rewrites',{action:'create_kb',name:'Fixture'});
                      const drafts=await post('rewrites',{action:'create_project',knowledgeBaseId:kb.id,name:'Drafts'});
                      const sections=Object.fromEntries('claims scenario counterintuitive value similar traffic audience cases'.split(' ').map(key=>[key,{text:'',score:null,scoreNote:''}]));
                      const similar={douyin:[],xiaohongshu:[],youtube:[],x:[]};
                      const draft=await post('rewrites',{action:'create',knowledgeBaseId:kb.id,projectId:drafts.id,manuscript:{title:'Embedded fixture',sourceUrl:'https://example.com/original-video',transcript:'[00:00] Source',sections,similar}});
                      const board=await post('rewrites',{action:'create_material_storyboard_version',id:draft.id,expectedRevision:0,blank:true,knowledgeBaseId:id,projectId:project.id});
                      const table={id:board.versions[0].tableId};
                      await post('define',{tableId:table.id,fields:[{name:'name',label:'社区名称',type:'text'},{name:'manualProcessing',label:'人工处理备注',type:'text'},{name:'userFeedback',label:'用户修改意见',type:'text'}]});
                      await post('row',{action:'create',tableId:table.id,fields:{name:'Fixture community'}});
                      return {draftId:draft.id,tableId:table.id};
                    }''',result['body'])
                    page.goto(state['url']+'?table='+item['tableId'])
                    row=page.locator('tbody tr[data-id]').first
                    field_headers = page.locator('#tableHead th:not(.object-serial-column)')
                    expect(page.locator('#tableHead th').first).to_have_text('序列号')
                    page.get_by_role('button',name='字段排序',exact=True).click()
                    order = page.get_by_role('dialog',name='字段排序')
                    order.get_by_role('listbox',name='字段顺序').select_option('manualProcessing')
                    order.get_by_role('button',name='移到首列').click()
                    order.get_by_role('button',name='保存顺序').click()
                    order.wait_for(state='detached')
                    self.assertIn('人工处理备注',field_headers.first.inner_text())
                    page.get_by_role('button',name='字段排序',exact=True).click()
                    order.get_by_role('listbox',name='字段顺序').select_option('__rating__')
                    order.get_by_role('button',name='移到首列').click()
                    order.get_by_role('button',name='保存顺序').click()
                    order.wait_for(state='detached')
                    self.assertIn('评分',field_headers.first.inner_text())
                    self.assertEqual(row.locator('td:not(.object-serial-column)').first.locator('[data-action=review]').count(), 1)
                    page.reload()
                    field_headers.first.get_by_role('button',name='评分排序').wait_for()
                    # Hiding the anchor field must not move rating back to the end.
                    page.locator('.schema-column-panel summary').click()
                    page.locator('[data-column="manualProcessing"]').uncheck()
                    self.assertIn('评分',field_headers.first.inner_text())
                    page.locator('[data-column="manualProcessing"]').check()
                    page.locator('.schema-column-panel summary').click()
                    page.get_by_role('button',name='字段排序',exact=True).click()
                    order.get_by_role('listbox',name='字段顺序').select_option('__rating__')
                    order.get_by_role('button',name='↓ 下移').click()
                    order.get_by_role('button',name='保存顺序').click()
                    order.wait_for(state='detached')
                    self.assertIn('评分',field_headers.nth(1).inner_text())
                    rating = row.get_by_role('slider', name='评分', exact=True)
                    self.assertEqual(rating.locator('.table-rate-star').count(), 5)
                    self.assertLessEqual(rating.bounding_box()['width'], 80)
                    rating.hover(position={'x':34,'y':12})
                    self.assertEqual(rating.get_attribute('aria-valuenow'), '0')
                    self.assertEqual(rating.locator('.table-rate-fill').nth(2).get_attribute('style'), 'width: 50%;')
                    rating.click(position={'x':34,'y':12})
                    expect(rating).to_have_attribute('aria-valuenow','2.5')
                    expect(rating).to_have_attribute('aria-busy','false')
                    page.reload()
                    expect(rating).to_have_attribute('aria-valuenow','2.5')
                    row.get_by_role('button', name='评分说明').click()
                    self.assertEqual(page.locator('#scoreInput').input_value(), '2.5')
                    page.locator('#scoreNote').fill('保留人工说明')
                    page.locator('#saveReview').click()
                    page.locator('#reviewDialog').wait_for(state='hidden')
                    expect(rating).to_have_attribute('aria-valuenow','2.5')
                    rating.press('ArrowRight')
                    expect(rating).to_have_attribute('aria-valuenow','3')
                    rating.click(position={'x':4,'y':12})
                    expect(rating).to_have_attribute('aria-valuenow','0.5')
                    # Failure restores the persisted score and keeps the control usable.
                    page.route('**/api/v1/review', lambda route: route.fulfill(status=500,content_type='application/json',body='{"error":"fixture failure"}'))
                    rating.click(position={'x':73,'y':12})
                    expect(page.locator('#notice')).to_contain_text('评分保存失败')
                    expect(rating).to_have_attribute('aria-busy','false')
                    expect(rating).to_have_attribute('aria-valuenow','0.5')
                    page.unroute('**/api/v1/review')
                    rating.click(position={'x':73,'y':12})
                    expect(rating).to_have_attribute('aria-valuenow','5')
                    # Clicking the current score clears it without clearing its rationale.
                    rating.click(position={'x':73,'y':12})
                    expect(rating).to_have_attribute('aria-valuenow','0')
                    stored = page.request.get(state['url']+'api/v1/table?id='+item['tableId']).json()['rows'][0]
                    self.assertEqual(stored['rating'], {'score':None,'note':'保留人工说明'})
                    touch = browser.new_context(has_touch=True, viewport={'width':390,'height':844})
                    touch_page = touch.new_page()
                    touch_page.goto(state['url']+'?table='+item['tableId'])
                    touch_rating = touch_page.get_by_role('slider',name='评分',exact=True)
                    touch_rating.scroll_into_view_if_needed()
                    box = touch_rating.bounding_box()
                    touch_page.touchscreen.tap(box['x']+34,box['y']+12)
                    expect(touch_rating).to_have_attribute('aria-valuenow','2.5')
                    touch.close()
                    filters = page.locator('.schema-filter-panel')
                    filters.locator('summary').click()
                    filters.get_by_role('searchbox', name='社区名称').fill('不存在')
                    self.assertEqual(row.count(), 0)
                    filters.locator('summary').click()
                    page.get_by_role('button', name='清除筛选 社区名称：不存在').click()
                    row.wait_for()
                    row.get_by_role('button',name='编辑人工处理备注').click()
                    inline_note=row.get_by_role('textbox',name='人工处理备注')
                    inline_note.fill('单元格内填写\n已核对')
                    row.get_by_role('button',name='保存备注').click()
                    row.get_by_text('已核对',exact=False).wait_for()
                    page.reload()
                    row.get_by_text('已核对',exact=False).wait_for()
                    self.assertIn('人工处理备注',field_headers.first.inner_text())
                    origin = {'Origin':state['url'].removesuffix('/STASS/')}
                    stale_order = page.request.post(state['url']+'api/v1/define',headers=origin,
                        data={'tableId':item['tableId'],'fieldOrder':['name','manualProcessing'],
                              'expectedFieldOrder':['name','manualProcessing']})
                    self.assertEqual(stale_order.status,400)
                    stale_note = page.request.post(state['url']+'api/v1/row',headers=origin,
                        data={'tableId':item['tableId'],'rowId':row.get_attribute('data-id'),'action':'update',
                              'fields':{'manualProcessing':'旧页面覆盖'},'expectedFields':{'manualProcessing':None}})
                    self.assertEqual(stale_note.status,400)
                    row.locator('[data-action=edit]').click()
                    note=page.get_by_role('textbox',name='人工处理备注')
                    self.assertEqual(note.input_value(),'单元格内填写\n已核对')
                    note.fill('已联系运营方\n等待回复')
                    page.locator('#rowForm').get_by_role('button',name='保存',exact=True).click()
                    row.get_by_text('等待回复',exact=False).wait_for()
                    page.reload()
                    row.get_by_text('等待回复',exact=False).wait_for()
                    row.locator('[data-action=edit]').click()
                    self.assertEqual(note.input_value(),'已联系运营方\n等待回复')
                    self.assertEqual(page.get_by_role('textbox',name='社区名称').input_value(),'Fixture community')
                    page.locator('#rowDialog .close-modal').click()
                    fields=page.request.get(state['url']+'api/v1/table?id='+item['tableId']).json()['fields']
                    fields.append({'name':'renderedVideo','label':'完整成片','type':'video'})
                    self.assertTrue(page.request.post(state['url']+'api/v1/define',headers=origin,
                        data={'tableId':item['tableId'],'fields':fields}).ok)
                    for index in range(1, 16):
                        result = page.request.post(state['url']+'api/v1/row', headers=origin,
                            data={'tableId':item['tableId'],'action':'create','fields':{'name':f'Shot {index:02}',
                                'renderedVideo':f'/STASS/fixture.mp4#t={index}'}})
                        self.assertTrue(result.ok)
                    page.goto(state['url']+'?section=rewrites&manuscript='+item['draftId']+'&rewriteTab=motionStoryboard')
                    steps = page.get_by_role('tablist', name='视频制作步骤')
                    self.assertEqual(steps.get_by_role('tab').all_text_contents(),
                        ['1文案迭代', '2原文亮度', '3原视效亮点', '4参考视频亮度', '5分镜&素材迭代', '6视频迭代'])
                    expect(page.get_by_role('link', name='https://example.com/original-video')).to_have_attribute(
                        'href', 'https://example.com/original-video')
                    expect(steps.get_by_role('tab', name='分镜&素材迭代')).to_have_attribute('aria-selected', 'true')
                    expect(page.get_by_role('tablist', name='分镜类型')).to_have_count(0)
                    for label in ('参考视频亮度', '视频迭代'):
                        steps.get_by_role('tab', name=label).click()
                        expect(page.get_by_role('tabpanel', name=label)).to_be_empty()
                        expect(page.locator('[data-rewrite-supplemental]')).to_be_hidden()
                    steps.get_by_role('tab', name='视频迭代').press('Home')
                    expect(steps.get_by_role('tab', name='文案迭代')).to_have_attribute('aria-selected', 'true')
                    steps.get_by_role('tab', name='分镜&素材迭代').click()
                    frame=page.frame_locator('iframe.rewrite-motion-table')
                    frame.locator('#tableTitle').wait_for()
                    expect(page.locator('iframe.rewrite-motion-table')).to_have_attribute('data-table-loaded','1')
                    first_shot = frame.locator('#rows tr[data-id]').first
                    feedback = first_shot.get_by_role('textbox', name='用户修改意见')
                    expect(feedback).to_have_value('')
                    table_scroll = frame.locator('.rewrite-table-embed .table-scroll')
                    iframe = page.locator('iframe.rewrite-motion-table')
                    page.wait_for_function('''() => {
                        const frame = document.querySelector('iframe.rewrite-motion-table');
                        const table = frame.contentDocument.querySelector('.table-scroll');
                        return frame.clientHeight > 1000 && frame.contentDocument.scrollingElement.scrollHeight === frame.clientHeight
                            && table.scrollHeight === table.clientHeight;
                    }''')
                    full_height = iframe.bounding_box()['height']
                    search = frame.locator('#searchInput')
                    search.fill('Fixture community')
                    expect(frame.locator('#rows tr[data-id]')).to_have_count(1)
                    page.wait_for_function('(height) => document.querySelector("iframe.rewrite-motion-table").offsetHeight < height', arg=full_height)
                    search.fill('')
                    expect(frame.locator('#rows tr[data-id]')).to_have_count(16)
                    last_shot = frame.locator('#rows tr[data-id]').last
                    last_shot.locator('[data-action=edit]').click()
                    dialog = frame.locator('#rowDialog')
                    dialog_box = dialog.bounding_box()
                    self.assertGreaterEqual(dialog_box['y'], 0)
                    self.assertLessEqual(dialog_box['y'] + dialog_box['height'], page.viewport_size['height'])
                    dialog.locator('.close-modal').click()
                    expect(first_shot.locator('[data-note-direct] button')).to_have_count(0)
                    feedback.fill('\n换一个构图\n\n保留字幕')
                    expect(frame.locator('#notice')).to_have_text('已保存用户修改意见')
                    expect(feedback).to_be_focused()
                    page.reload()
                    expect(feedback).to_have_value('\n换一个构图\n\n保留字幕')
                    page.route('**/api/v1/row', lambda route: route.fulfill(status=500, content_type='application/json', body='{"error":"fixture save failure"}'))
                    feedback.fill('保留字幕\n换一个构图')
                    expect(frame.get_by_text('fixture save failure',exact=False)).to_be_visible()
                    expect(feedback).to_have_value('保留字幕\n换一个构图')
                    page.unroute('**/api/v1/row')
                    feedback.blur()
                    expect(frame.locator('#notice')).to_have_text('已保存用户修改意见')
                    feedback.fill('切换前保存')
                    page.get_by_role('tab',name='文案迭代').click()
                    page.locator('iframe.rewrite-motion-table').wait_for(state='detached')
                    page.get_by_role('tab',name='分镜&素材迭代').click()
                    expect(feedback).to_have_value('切换前保存')
                    page.set_viewport_size({'width':390, 'height':844})
                    self.assertEqual(page.evaluate('document.documentElement.scrollWidth'),390)
                    self.assertGreaterEqual(table_scroll.bounding_box()['width'],250)
                    self.assertTrue(table_scroll.evaluate('(el) => el.scrollWidth > el.clientWidth'))
                    page.set_viewport_size({'width':1280, 'height':720})
                    page.get_by_role('tab',name='文案迭代').click()
                    page.locator('iframe.rewrite-motion-table').wait_for(state='detached')
                    editor = page.locator('.rewrite-version-text')
                    editor.wait_for()
                    self.assertLess(editor.bounding_box()['y'], 330)
                    self.assertEqual(page.locator('.rewrite-step-marker').all_text_contents(), ['1','2','3','4','5','6'])
                    page.get_by_role('button', name='新增版本').click()
                    page.locator('[data-version-choice="v1"][aria-pressed="true"]').wait_for()
                    page.locator('[data-version-choice="v0"]').click()
                    page.locator('[data-version-choice="v0"][aria-pressed="true"]').wait_for()
                    self.assertTrue(editor.evaluate('(input) => input.readOnly'))
                    page.get_by_role('button', name='双版本编辑').click()
                    page.get_by_role('textbox', name='左侧版本正文').wait_for()
                    page.get_by_role('button', name='单版本编辑').click()
                    page.set_viewport_size({'width':390, 'height':844})
                    self.assertFalse(page.locator('#rewrite-sidebar').is_visible())
                    page.get_by_role('button', name='稿件目录', exact=True).click()
                    self.assertTrue(page.locator('#rewrite-sidebar').is_visible())
                    page.get_by_role('button', name='稿件目录', exact=True).click()
                    self.assertEqual(page.evaluate('document.documentElement.scrollWidth'),390)
                    page.set_viewport_size({'width':1280, 'height':720})
                    self.assertEqual(errors,[])
                    self.assertEqual(failed_assets,[])
                    logo=page.locator('.workspace-nav-brand img')
                    self.assertTrue(logo.evaluate('(img) => img.complete && img.naturalWidth > 0'))
                    page.get_by_role('link',name='拉片',exact=True).click()
                    page.wait_for_load_state('networkidle')
                    self.assertTrue(page.url.startswith(state['url']))
                    page.set_viewport_size({'width':320, 'height':720})
                    directory = page.get_by_role('button', name='打开目录', exact=True)
                    directory.click()
                    self.assertTrue(page.locator('#search').is_visible())
                    page.keyboard.press('Escape')
                    self.assertFalse(page.locator('#search').is_visible())
                    page.goto(state['url']+'browser-users')
                    navigation = page.locator('.workspace-nav-links')
                    expect(navigation.locator(':scope > *')).to_have_count(12)
                    self.assertEqual(navigation.locator(':scope > *').all_text_contents()[:5], ['今日', '选题雷达', '表格', '拉片', '报表'])
                    expect(navigation.get_by_role('link', name='设置', exact=True)).to_have_attribute('aria-current', 'page')
                    self.assertEqual(page.evaluate('document.documentElement.scrollWidth'), 320)
                    page.get_by_text('暂无浏览器用户，请先创建。',exact=True).wait_for()
                    navigation.get_by_role('link', name='设置', exact=True).click()
                    settings = page.get_by_role('navigation', name='模块目录')
                    for label in ('组件与技能', '浏览器用户', '关于'):
                        expect(settings.get_by_role('link', name=label, exact=True)).to_be_visible()
                    self.assertEqual(failed_assets,[])
                    self.assertEqual(errors,[])
                    browser.close()
            finally: stop(root)



    def test_material_storyboard_versions_and_media(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix='STASS storyboard ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page()
                    url = state['url']
                    def post(path, **args):
                        response = page.request.post(url+'api/v1/'+path,
                                                     headers={'Origin':url.split('/STASS/')[0]}, data=args)
                        self.assertTrue(response.ok, response.text())
                        return response.json()

                    kb = post('rewrites', action='create_kb', name='稿件库')
                    project = post('rewrites', action='create_project', knowledgeBaseId=kb['id'], name='项目')
                    sections = {key: {'text':'', 'score':None} for key in
                                'claims scenario counterintuitive value similar traffic audience cases'.split()}
                    draft = post('rewrites', action='create', knowledgeBaseId=kb['id'], projectId=project['id'],
                                 manuscript={'title':'IP test', 'transcript':'原稿', 'sections':sections,
                                             'similar':{p:[] for p in ('douyin','xiaohongshu','youtube','x')}})
                    kb_table = post('workspace', action='create', level='knowledge_base', name='表格库')
                    table_project = post('workspace', action='create', level='project', name='素材',
                                         knowledgeBaseId=kb_table['id'])
                    args = dict(id=draft['id'])
                    table = post('workspace', action='create', level='table', name='旧素材表',
                                 knowledgeBaseId=kb_table['id'], projectId=table_project['id'])
                    # Arrange a legacy catalog entry before the browser first adopts it.
                    catalog_path = Path(state['dataRoot'])/'catalog.json'
                    catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
                    catalog['knowledgeBases'][0]['projects'][0]['tables'][0]['materialSource'] = {
                        'manuscriptId':draft['id'], 'versionId':'v0'}
                    from runtime_state import atomic_json
                    atomic_json(catalog_path, catalog)
                    post('row', tableId=table['id'], action='create', fields={'legacyField':'原有资料'})
                    page.goto(url+'?section=rewrites&manuscript='+draft['id']+'&rewriteTab=materialStoryboard')
                    expect(page.frame_locator('iframe.rewrite-motion-table').locator('[data-action=edit]')).to_have_count(1)
                    from base64 import b64decode
                    import subprocess
                    from imageio_ffmpeg import get_ffmpeg_exe

                    image = b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jgO0AAAAASUVORK5CYII=')
                    clip = root/'preview.mp4'
                    subprocess.run([get_ffmpeg_exe(), '-v', 'error', '-f', 'lavfi', '-i',
                                    'color=c=green:s=32x32:d=1', '-pix_fmt', 'yuv420p', str(clip)], check=True)
                    page.route('**/storyboard-image.png', lambda route: route.fulfill(content_type='image/png', body=image))
                    page.route('**/storyboard-clip.mp4', lambda route: route.fulfill(content_type='video/mp4', body=clip.read_bytes()))
                    mode = '多B-roll视频+motion'
                    row = post('row', tableId=table['id'], action='create',
                               fields={'shot':'S01','startTime':0.25,'endTime':0.8,'visualMode':mode,'bRollTypes':['05','07'],'bRollMedia':['img','clip']},
                               media=[{'id':'img','type':'image','src':'/STASS/storyboard-image.png'},
                                      {'id':'clip','type':'video','src':'/STASS/storyboard-clip.mp4'}])
                    page.goto(url+'?section=rewrites&manuscript='+draft['id']+'&rewriteTab=materialStoryboard')
                    expect(page.get_by_role('tablist', name='分镜类型')).to_have_count(0)
                    dock = page.locator('.rewrite-final-film')
                    expect(dock).to_have_attribute('data-mode', 'icon')
                    dock.get_by_role('button', name='打开最终完整视频').click()
                    dock.get_by_label('上传最终完整视频').set_input_files(clip)
                    expect(dock.locator('video')).to_have_attribute('src', re.compile(r'/STASS/api/v1/media/'))
                    expect(dock).to_have_attribute('data-mode', 'small')
                    dock.get_by_role('button', name='半屏').click()
                    expect(dock).to_have_attribute('data-mode', 'half')
                    dock.get_by_role('button', name='全屏').click()
                    expect(dock).to_have_attribute('data-mode', 'full')
                    dock.get_by_role('button', name='折叠').click()
                    expect(dock).to_have_attribute('data-mode', 'icon')
                    frame = page.frame_locator('iframe.rewrite-motion-table')
                    frame.get_by_text('S01', exact=True).click()
                    expect(dock).to_have_attribute('data-mode', 'small')
                    page.wait_for_function("document.querySelector('.rewrite-final-film video').currentTime >= .25")
                    self.assertFalse(dock.locator('video').evaluate('video => video.paused'))
                    expect(frame.locator('.schema-image-trigger')).to_have_count(1)
                    expect(frame.locator('.schema-video-trigger')).to_have_count(1)
                    expect(frame.get_by_text('截图与证据 / 对比展示')).to_be_visible()
                    frame.locator('.schema-image-trigger img').click()
                    expect(frame.locator('#imageDialog')).to_be_visible()
                    self.assertGreater(frame.locator('#largeImage').evaluate('(image) => image.naturalWidth'), 0)
                    frame.locator('#imageDialog').get_by_role('button').click()
                    frame.locator('.schema-video-trigger').click()
                    expect(frame.locator('#schemaVideoDialog')).to_be_visible()
                    self.assertEqual(frame.locator('#schemaVideoDialog video').evaluate('''video => {
                        if (video.readyState >= 1) return video.videoWidth;
                        return new Promise(resolve => video.addEventListener('loadedmetadata',
                            () => resolve(video.videoWidth), {once:true}));
                    }'''), 32)
                    frame.locator('#schemaVideoDialog').get_by_role('button', name='关闭视频').click()
                    frame.locator('tr').filter(has=frame.locator('.schema-video-trigger')).locator('[data-action=edit]').click()
                    expect(frame.locator('.schema-media-editor li')).to_have_count(2)
                    frame.locator('.schema-media-editor li').last.get_by_role('button', name='上移').click()
                    frame.locator('#rowForm').get_by_role('button', name='保存', exact=True).click()
                    expect(frame.locator('#rowDialog')).to_be_hidden()
                    page.get_by_role('button', name='＋ 新增版本').click()
                    expect(page.get_by_role('button', name='V2', exact=True)).to_be_visible()
                    expect(dock).to_have_attribute('data-mode', 'icon')
                    page.get_by_role('button', name='V1', exact=True).click()
                    expect(dock.locator('video')).to_have_attribute('src', re.compile(r'/STASS/api/v1/media/'))
                    page.get_by_role('button', name='V2', exact=True).click()
                    expect(dock).to_have_attribute('data-mode', 'icon')
                    token = (root/'config'/'admin.token').read_text().strip()
                    headers = {'Authorization':'Bearer '+token, 'Accept':'application/json, text/event-stream'}

                    def rpc(method, payload):
                        reply = page.request.post(url+'mcp', headers=headers,
                                                  data={'jsonrpc':'2.0','id':1,'method':method,'params':payload})
                        self.assertTrue(reply.ok, reply.text())
                        return reply.json()['result']

                    rpc('initialize', {'protocolVersion':'2025-03-26','capabilities':{},
                                       'clientInfo':{'name':'storyboard-test','version':'1'}})

                    def mcp_business(tool, body):
                        result = rpc('tools/call', {'name':tool,'arguments':body})
                        self.assertFalse(result.get('isError'), result)
                        return json.loads(result['content'][0]['text'])

                    board = mcp_business('rewrite_action', {'arguments':{'action':'get_material_storyboard', **args}})
                    self.assertEqual(board['activeVersionId'], 'v2')
                    self.assertNotEqual(board['versions'][1]['tableId'], table['id'])
                    self.assertEqual(board['versions'][0]['sourceTranscriptVersionId'], 'v0')
                    new = post('row', action='update', tableId=board['versions'][1]['tableId'], rowId=row['id'],
                               fields={'speech':'V2 changed'})
                    self.assertEqual(new['fields']['bRollMedia'], ['clip','img'])
                    queried = mcp_business('table_query', {'tableId':table['id'], 'filters':[
                        {'field':'bRollTypes','operator':'has','value':'07'}]})
                    self.assertEqual(queried['rows'][0]['fields']['bRollMedia'], ['clip','img'])
                    original = mcp_business('table_query', {'tableId':table['id']})
                    self.assertEqual(original['rows'][0]['fields']['legacyField'], '原有资料')
                    page.get_by_role('button', name='V1', exact=True).click()
                    expect(page.get_by_role('button', name='V1', exact=True)).to_have_attribute('aria-pressed', 'true')
                    expect(frame.get_by_text('V2 changed')).to_have_count(0)
                    browser.close()
            finally:
                stop(root)

    def test_dual_version_editors_scroll_independently(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix='STASS Scroll ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            from rewrite_storage import FILENAME, RewriteStore
            from runtime_state import RuntimeState, atomic_json

            state = register_development(root, Path(__file__).parent, sys.executable, port)
            RewriteStore(Path(state['dataRoot']) / FILENAME).initialize(
                {'version': 1, 'knowledgeBases': [], 'manuscripts': []})
            atomic_json(RuntimeState(root).path, {**state, 'dataSchema': 2})
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page()
                    def rewrite(**body):
                        response = page.request.post(state['url'] + 'api/v1/rewrites',
                                                     headers={'Origin': state['url'].split('/STASS/')[0]},
                                                     data=body)
                        self.assertTrue(response.ok, response.text())
                        return response.json()

                    kb = rewrite(action='create_kb', name='Scroll fixture')
                    project = rewrite(action='create_project', knowledgeBaseId=kb['id'], name='Drafts')
                    transcript = '\n'.join(f'Source line {line}' for line in range(100))
                    sections = {key: {'text': '', 'score': None, 'scoreNote': ''}
                                for key in 'claims scenario counterintuitive value similar traffic audience cases'.split()}
                    similar = {platform: [] for platform in ('douyin', 'xiaohongshu', 'youtube', 'x')}
                    draft = rewrite(action='create', knowledgeBaseId=kb['id'], projectId=project['id'],
                                    manuscript={'title': 'Long draft', 'transcript': transcript,
                                                'sections': sections, 'similar': similar})
                    rewrite(action='create_version', id=draft['id'])
                    page.goto(state['url'] + '?section=rewrites&manuscript=' + draft['id'])
                    page.get_by_role('button', name='双版本编辑').click()
                    left = page.get_by_role('textbox', name='左侧版本正文')
                    right = page.get_by_role('textbox', name='右侧版本正文')
                    scroll_to = """(pane, top) => new Promise(resolve => {
                        pane.addEventListener('scroll', () => requestAnimationFrame(resolve), {once: true});
                        pane.scrollTop = top;
                    })"""
                    for pane, other, top, previous in ((left, right, 160, 0), (right, left, 320, 160)):
                        self.assertGreaterEqual(pane.evaluate('p => p.scrollHeight - p.clientHeight'), top)
                        pane.evaluate(scroll_to, top)
                        expect(pane).to_have_js_property('scrollTop', top)
                        self.assertEqual(other.evaluate('p => p.scrollTop'), previous)

                    # History is fetched only by the history viewer. Keep the legacy API useful for existing callers.
                    endpoint = state['url'] + 'api/v1/rewrites'
                    for index in range(21):
                        rewrite(action='save_version', id=draft['id'], versionId='v1', text=f'Revision {index}')
                    self.assertEqual(len(page.request.get(endpoint).json()['manuscripts'][0]['history']), 21)
                    history_requests = []
                    page.on('request', lambda req: history_requests.append(req.url) if '/rewrites/history?' in req.url else None)
                    with page.expect_response(endpoint + '?view=editor') as listing:
                        page.reload()
                    manuscript = listing.value.json()['manuscripts'][0]
                    self.assertNotIn('history', manuscript)
                    self.assertEqual(manuscript['transcriptVersions'][-1]['text'], 'Revision 20')
                    with page.expect_response(endpoint + '?view=editor') as switched:
                        page.get_by_label('右侧版本', exact=True).select_option('v0')
                    self.assertNotIn('history', switched.value.json())
                    expect(right).to_have_value(transcript)
                    page.get_by_label('右侧版本', exact=True).select_option('v1')
                    expect(right).to_have_value('Revision 20')
                    with page.expect_response(endpoint + '?view=editor') as saved:
                        right.fill('Latest draft')
                    self.assertNotIn('history', saved.value.json())
                    self.assertEqual(history_requests, [])

                    history_button = page.get_by_role('button', name='历史记录')
                    page.route('**/api/v1/rewrites/history?*',
                               lambda route: route.fulfill(status=503, json={'error': 'fixture failure'}), times=1)
                    history_button.click()
                    dialog = page.get_by_role('dialog', name='稿件历史')
                    expect(dialog.get_by_role('status')).to_contain_text('fixture failure')
                    dialog.get_by_role('button', name='重试').click()
                    entries = dialog.locator('li')
                    expect(entries).to_have_count(20)
                    entries.first.locator('summary').click()
                    expect(entries.first.locator('pre')).to_contain_text('Revision 20')
                    dialog.get_by_role('button', name='较早一页').click()
                    expect(entries).to_have_count(2)
                    expect(dialog.get_by_role('button', name='较早一页')).to_be_disabled()
                    dialog.get_by_role('button', name='较新一页').click()
                    expect(entries).to_have_count(20)
                    dialog.get_by_role('button', name='关闭').click()
                    expect(history_button).to_be_focused()
                    browser.close()
            finally:
                stop(root)

    def test_rating_filter_and_sort_browser(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='STASS score ') as temporary:
            root=Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
            state=register_development(root,Path(__file__).parent,sys.executable,port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    page=browser.new_page()
                    errors=[]
                    page.on('pageerror',lambda error: errors.append(str(error)))
                    page.goto(state['url'])
                    origin={'Origin':state['url'].removesuffix('/STASS/')}
                    def post(path,body):
                        response=page.request.post(state['url']+'api/v1/'+path,headers=origin,data=body)
                        self.assertEqual(response.status,200,response.text())
                        return response.json()
                    base=post('workspace',{'action':'create','level':'knowledge_base','name':'Rating test'})
                    project=post('workspace',{'action':'create','level':'project','knowledgeBaseId':base['id'],'name':'Ratings'})
                    table=post('workspace',{'action':'create','level':'table','knowledgeBaseId':base['id'],'projectId':project['id'],'name':'Rating table'})
                    tid=table['id']
                    post('define',{'tableId':tid,'fields':[{'name':'name','type':'text','label':'名称'}]})
                    for name,score in [('A',None),('B',0.5),('C',4.5),('D',4.5),('E',5)]:
                        row=post('row',{'tableId':tid,'action':'create','fields':{'name':name}})
                        if score is not None: post('review',{'tableId':tid,'rowId':row['id'],'score':score})
                    page.goto(state['url']+'?table='+tid)
                    rows=page.locator('#rows tr[data-id]')
                    expect(rows).to_have_count(5)
                    scores=lambda: rows.locator('.table-rating').evaluate_all('(els)=>els.map(e=>Number(e.getAttribute("aria-valuenow")))')
                    sort=page.get_by_role('button',name='评分排序',exact=True)
                    sort.click(); self.assertEqual(scores(),[5,4.5,4.5,0.5,0])
                    expect(sort.locator('..')).to_have_attribute('aria-sort','descending')
                    sort.press('Enter'); self.assertEqual(scores(),[0.5,4.5,4.5,5,0])
                    page.locator('.schema-filter-panel summary').click()
                    status=page.get_by_role('combobox',name='评分状态',exact=True)
                    minimum=page.get_by_role('spinbutton',name='评分最低分')
                    maximum=page.get_by_role('spinbutton',name='评分最高分')
                    status.select_option('unscored'); expect(rows).to_have_count(1)
                    status.select_option('scored'); expect(rows).to_have_count(4)
                    minimum.fill('4.5'); maximum.fill('4.5'); expect(rows).to_have_count(2)
                    page.locator('#searchInput').fill('C'); expect(rows).to_have_count(1)
                    page.locator('#searchInput').fill('')
                    minimum.fill('5'); expect(rows).to_have_count(0)
                    expect(page.locator('#schemaFilterError')).to_contain_text('最低分不能大于最高分')
                    minimum.fill('4.5')
                    # Saving a score outside the active range immediately removes the row.
                    rows.first.get_by_role('slider',name='评分',exact=True).press('Home')
                    expect(rows).to_have_count(1)
                    page.locator('[data-clear-rating]').click(); expect(rows).to_have_count(5)
                    status.select_option('unscored'); expect(rows).to_have_count(2)
                    page.locator('#clearFilters').click(); expect(rows).to_have_count(5)
                    expect(status).to_have_value('')
                    minimum.fill('0.5'); maximum.fill('0.5'); expect(rows).to_have_count(1)
                    page.reload(); expect(rows).to_have_count(5)
                    page.set_viewport_size({'width':390,'height':844})
                    page.locator('.schema-filter-panel summary').click()
                    expect(page.get_by_role('spinbutton',name='评分最低分')).to_be_visible()
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),390)
                    self.assertEqual(errors,[])
                    browser.close()
            finally: stop(root)

    def test_table_pagination_expands_rows_in_the_page(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix='STASS pagination ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page(viewport={'width': 390, 'height': 600})
                    origin = {'Origin': state['url'].removesuffix('/STASS/')}

                    def post(path, body):
                        response = page.request.post(state['url'] + 'api/v1/' + path, headers=origin, data=body)
                        self.assertEqual(response.status, 200, response.text())
                        return response.json()

                    base = post('workspace', {'action': 'create', 'level': 'knowledge_base', 'name': 'Pagination'})
                    project = post('workspace', {'action': 'create', 'level': 'project',
                                                 'knowledgeBaseId': base['id'], 'name': 'Fixtures'})
                    table = post('workspace', {'action': 'create', 'level': 'table',
                                               'knowledgeBaseId': base['id'], 'projectId': project['id'], 'name': '105 rows'})
                    table_id = table['id']
                    post('define', {'tableId': table_id, 'fields': [{'name': 'sequence', 'type': 'number', 'label': '镜号'},
                                                                   {'name': 'name', 'type': 'text', 'label': '名称'}]})
                    records = [post('row', {'tableId': table_id, 'action': 'create',
                                            'fields': {'sequence': i, 'name': f'Record {i:03}'}})
                               for i in range(1, 106)]
                    deep_link = state['url'] + '?table=' + table_id + '&serialRow=' + records[-1]['id']
                    page.goto(deep_link)
                    expect(page.locator('#rows .object-serial-target')).to_contain_text('Record 105')
                    expect(page.locator('#tableHead th').first).to_have_text('序列号')
                    expect(page.locator('#tableTitle + .object-serial-heading code')).to_have_text(table['serial'])
                    expect(page.locator('#rows .object-serial-target > td').first.locator('code')).to_have_text(records[-1]['serial'])
                    page.goto(state['url'] + '?table=' + table_id)
                    rows = page.locator('#rows tr[data-id]')
                    size = page.get_by_role('combobox', name='每页', exact=True)
                    next_page = page.get_by_role('button', name='下一页', exact=True)
                    back = page.get_by_role('button', name='上一页', exact=True)
                    status = page.locator('#tablePageStatus')
                    expect(size).to_have_value('50')
                    self.assertEqual(size.locator('option').all_text_contents(), ['20 行', '50 行', '100 行'])
                    expect(rows).to_have_count(50)
                    expect(rows.last).to_contain_text('Record 050')
                    expect(back).to_be_disabled()
                    layout = page.locator('.table-scroll').evaluate('''el => ({
                        tall: el.clientHeight > innerHeight,
                        full: el.clientHeight === el.scrollHeight,
                        scrollbar: getComputedStyle(el).scrollbarWidth,
                        width: document.documentElement.scrollWidth,
                    })''')
                    self.assertEqual(layout, {'tall': True, 'full': True, 'scrollbar': 'none', 'width': 390})
                    main = page.locator('.app-shell > .main')
                    header_top = page.locator('.workspace-nav').bounding_box()['y']
                    main.evaluate('el => el.scrollTop = el.scrollHeight')
                    self.assertGreater(main.evaluate('el => el.scrollTop'), 0)
                    self.assertEqual(page.evaluate('window.scrollY'), 0)
                    self.assertEqual(page.locator('.workspace-nav').bounding_box()['y'], header_top)
                    main.evaluate('el => el.scrollTop = 0')
                    right = page.get_by_role('button', name='向右浏览列')
                    right.click()
                    self.assertGreater(page.locator('.table-scroll').evaluate('el => el.scrollLeft'), 0)

                    next_page.click()
                    expect(rows.first).to_contain_text('Record 051')
                    next_page.click()
                    expect(rows).to_have_count(5)
                    expect(next_page).to_be_disabled()
                    expect(status).to_have_text('第 3 / 3 页')
                    back.click()
                    expect(rows).to_have_count(50)
                    size.select_option('20')
                    expect(rows).to_have_count(20)
                    expect(status).to_have_text('第 1 / 6 页')
                    self.assertTrue(page.evaluate('id => window.tableRowPage(id, true)', records[104]['id']))
                    expect(status).to_have_text('第 6 / 6 页')
                    expect(rows.last).to_contain_text('Record 105')
                    page.locator('#searchInput').fill('Record 0')
                    expect(status).to_have_text('第 1 / 5 页')
                    next_page.click()
                    page.get_by_role('button', name='评分排序', exact=True).press('Enter')
                    expect(status).to_have_text('第 1 / 5 页')
                    page.locator('#searchInput').fill('没有匹配的记录')
                    expect(rows).to_have_count(0)
                    expect(next_page).to_be_disabled()
                    page.locator('#clearFilters').click()
                    size.select_option('100')
                    expect(rows).to_have_count(100)
                    next_page.click()
                    expect(rows).to_have_count(5)
                    page.reload()
                    expect(size).to_have_value('50')
                    expect(rows).to_have_count(50)
                    browser.close()
            finally:
                stop(root)


    def test_sidebar_search_date_ranges_and_order(self):
        import os
        import time
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix='STASS directory ') as temporary:
            root = Path(temporary)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            state = register_development(root, Path(__file__).parent, sys.executable, port)
            start(root)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page(viewport={'width': 1100, 'height': 650})
                    page.set_default_timeout(5000)
                    origin = {'Origin': state['url'].removesuffix('/STASS/')}

                    def post(path, body):
                        response = page.request.post(state['url'] + 'api/v1/' + path, headers=origin, data=body)
                        self.assertEqual(response.status, 200, response.text())
                        return response.json()

                    tables = {}
                    for base_name, project_name, records in [
                        ('工作台 A', '视频研究', [('精选近况', 4), ('精选历史', 800), ('培训记录', 140)]),
                        ('工作台 B', '课程策划', [('最新草稿', .5), ('当天记录', 15), ('归档甲', 50), ('归档乙', 400)]),
                    ]:
                        base = post('workspace', {'action': 'create', 'level': 'knowledge_base', 'name': base_name})
                        project = post('workspace', {'action': 'create', 'level': 'project',
                                                     'knowledgeBaseId': base['id'], 'name': project_name})
                        for name, hours in records:
                            table = post('workspace', {'action': 'create', 'level': 'table', 'name': name,
                                                       'description': 'Storyboard' if name == '精选近况' else '',
                                                       'knowledgeBaseId': base['id'], 'projectId': project['id']})
                            tables[name] = table['id']
                            stamp = time.time() - hours * 3600
                            os.utime(Path(state['dataRoot']) / 'tables' / (table['id'] + '.json'), (stamp, stamp))

                    page.goto(state['url'] + '?table=' + tables['精选历史'])
                    nav = page.locator('#tree')
                    search = page.get_by_role('searchbox', name='搜索表格')
                    age = page.get_by_role('combobox', name='最近修改范围')
                    order = page.get_by_role('combobox', name='目录排序')
                    count = page.locator('#tableTreeCount')
                    current = page.locator('#tableTitle')
                    expect(current).to_have_text('精选历史')
                    base_a = nav.get_by_role('button', name='工作台 A', exact=True)
                    base_a.click()
                    expect(base_a).to_have_attribute('aria-expanded', 'false')
                    filter_button = page.get_by_role('button', name='筛选表格目录', exact=True)
                    expect(search).to_be_hidden()
                    tree_top = nav.bounding_box()['y']
                    filter_button.hover()
                    search.hover()
                    expect(filter_button).to_have_attribute('aria-expanded', 'true')
                    self.assertEqual(nav.bounding_box()['y'], tree_top)
                    base_a.hover()
                    expect(search).to_be_hidden()
                    filter_button.press('Enter')
                    expect(search).to_be_focused()

                    for hours, matches in [('1', 1), ('8', 2), ('24', 3), ('72', 4), ('168', 5), ('720', 6)]:
                        age.select_option(hours)
                        expect(count).to_have_text(f'{matches} 张表')
                    expect(order).to_have_value('newest')
                    expect(nav.locator('.tree-select').first).to_have_text('工作台 B')
                    expect(current).to_have_text('精选历史')
                    expect(nav.get_by_role('button', name='精选历史', exact=True)).to_have_count(0)

                    search.fill('视频 STORYBOARD')
                    expect(count).to_have_text('1 张表')
                    expect(base_a).to_have_attribute('aria-expanded', 'true')
                    result = nav.get_by_role('button', name='精选近况', exact=True)
                    self.assertIn('修改于', result.get_attribute('title'))
                    result.click()
                    expect(current).to_have_text('精选近况')
                    expect(result).to_have_attribute('aria-current', 'page')
                    expect(search).to_be_hidden()
                    expect(filter_button).to_have_attribute('data-active', '')
                    filter_button.click()
                    search.fill('没有命中的关键词')
                    expect(nav.get_by_text('没有符合条件的表格')).to_be_visible()
                    page.locator('#tableTreeReset').click()
                    expect(search).to_be_focused()
                    expect(base_a).to_have_attribute('aria-expanded', 'false')
                    order.select_option('oldest')
                    expect(nav.locator('.tree-select').first).to_have_text('工作台 A')
                    base_a.click()
                    expect(nav.locator('.tree-select').nth(2)).to_have_text('精选历史')

                    filter_button.click()
                    age.select_option('1')
                    expect(count).to_have_text('1 张表')
                    page.evaluate("""tableId => api('/STASS/api/v1/row',
                        {tableId, action: 'create', fields: {title: 'Recent update'}})""", tables['精选历史'])
                    expect(count).to_have_text('2 张表')
                    expect(nav.get_by_role('button', name='精选历史', exact=True)).to_be_visible()
                    search.press('Escape')
                    expect(search).to_be_hidden()
                    expect(filter_button).to_be_focused()
                    expect(nav.get_by_role('button', name='精选历史', exact=True)).to_be_visible()
                    phone = browser.new_page(viewport={'width': 390, 'height': 700}, has_touch=True)
                    phone.goto(state['url'] + '?table=' + tables['精选历史'])
                    phone.locator('#openSidebar').tap()
                    phone_filter = phone.get_by_role('button', name='筛选表格目录', exact=True)
                    phone_filter.tap()
                    expect(phone.get_by_role('searchbox', name='搜索表格')).to_be_visible()
                    self.assertEqual(phone.evaluate('document.documentElement.scrollWidth'), 390)
                    phone_filter.tap()
                    expect(phone.get_by_role('searchbox', name='搜索表格')).to_be_hidden()
                    browser.close()
            finally:
                stop(root)


if __name__=='__main__':unittest.main()
