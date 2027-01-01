/* Shared top-level navigation for the local content workspace. */
(function initialize(managed) {
  if (managed && document.readyState === 'loading') {
    document.addEventListener('readystatechange', () => initialize(managed), {once: true});
    return;
  }
  const sections = [
    {id: 'tables', label: '表格'},
    {id: 'reports', label: '报表'},
    {id: 'rewrites', label: '视频制作'},
    {id: 'motions', label: 'AI资产'},
    {id: 'private-ops', label: '私域运营'},
    {id: 'docs', label: '文档'},
    {id: 'schedule', label: '排稿'},
    {id: 'tools', label: '工具'}
  ];
  const shell = document.querySelector('.app-shell');
  const sectionScripts = managed ? {
    rewrites: ['/rewrite-system.js'],
    motions: ['/motion-system.js', '/stcomp.js', '/asset-topics.js', '/ai-assets.js'],
  } : {};
  const scriptLoads = new Map();
  const readySections = new Set();
  let navigation = 0;

  function loadScript(url) {
    if (scriptLoads.has(url)) return scriptLoads.get(url);
    const script = document.createElement('script');
    script.src = url;
    script.dataset.stassSection = 'managed';
    const pending = new Promise((resolve, reject) => {
      const finish = error => {
        clearTimeout(timer);
        script.onload = script.onerror = null;
        if (!error) return resolve();
        script.remove();
        reject(error);
      };
      const timer = setTimeout(() => finish(new Error('模块加载超时')), 45000);
      script.onload = () => finish();
      script.onerror = () => finish(new Error('模块脚本加载失败'));
      document.head.append(script);
    });
    scriptLoads.set(url, pending);
    return pending;
  }


  document.title = 'Skillto-AI-Studio';
  const nav = document.createElement('nav');
  nav.className = 'workspace-nav';
  nav.setAttribute('aria-label', '工作区导航');
  const brand = document.createElement('span');
  brand.className = 'workspace-nav-brand';
  const logo = document.createElement('img');
  logo.src = '/studio-wordmark.png';
  logo.alt = 'Skillto.ai · 个人工作台';
  brand.append(logo);
  const links = document.createElement('div');
  links.className = 'workspace-nav-links';
  for (const section of sections) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.section = section.id;
    button.textContent = section.label;
    links.append(button);
  }
  nav.append(brand, links);
  const publicLink = (label, href) => {
    const link = document.createElement('a');
    link.className = 'workspace-link'; link.textContent = label; link.href = href;
    return link;
  };
  const todayLink = publicLink('今日', '/STASS/');
  const radarLink = publicLink('选题雷达', '/STASS/radar/');
  radarLink.dataset.workView = 'radar';
  links.prepend(todayLink, radarLink);
  const settingsLink = publicLink('设置', '/STASS/?section=settings');
  settingsLink.classList.add('workspace-settings-link');
  links.append(settingsLink);
  const breakdownLink = document.createElement('a');
  breakdownLink.href = '/breakdowns';
  breakdownLink.textContent = '拉片';
  breakdownLink.className = 'workspace-link';
  breakdownLink.dataset.workView = 'breakdowns';
  links.insertBefore(breakdownLink, links.querySelector('[data-section="reports"]'));
  function revealOperations() {
    const active = links.querySelector('[data-section="private-ops"].active');
    if (!active) return;
    const item = active.getBoundingClientRect(), rail = links.getBoundingClientRect();
    if (item.left < rail.left || item.right > rail.right) {
      links.scrollLeft += item.left - rail.left - (rail.width - item.width) / 2;
    }
  }
  new ResizeObserver(revealOperations).observe(links);

  let lastRevision;
  let pairingRequired = false;
  let refreshingWork = false;

  function showPairingRequired() {
    if (pairingRequired) return;
    pairingRequired = true;
    clearInterval(workRefreshTimer);
    const notice = document.createElement('aside');
    notice.className = 'workspace-pair-notice';
    notice.setAttribute('role', 'alert');
    const message = document.createElement('span');
    message.textContent = '网页配对已失效，请重新配对后继续。';
    const pairUrl = () => {
      const query = new URLSearchParams(location.search);
      if (/^\/STASS\/today\/(?:gantt|item\/[0-9a-f-]{36})$/.test(location.pathname)) query.set('returnTo', location.pathname);
      return '/STASS/pair' + (query.size ? '?' + query : '') + location.hash;
    };
    const pair = publicLink('重新配对', pairUrl());
    pair.addEventListener('click', () => {
      pair.href = pairUrl();
    });
    notice.append(message, pair);
    nav.after(notice);
  }

  async function applyWorkFilters() {
    const response = await fetch('/STASS/api/v1/work-navigation');
    if (response.status === 401) {
      showPairingRequired();
      return;
    }
    if (!response.ok) return;
    const prefs = await response.json();
    if (lastRevision === prefs.revision) return;
    const changed = lastRevision !== undefined;
    lastRevision = prefs.revision;
    if (prefs.groups !== null) document.querySelector('.profile-welcome')?.remove();
    if (changed) window.dispatchEvent(new Event('work-profile-updated'));
    for (const link of links.querySelectorAll('[data-work-view], [data-section]')) {
      const view = link.dataset.workView || link.dataset.section;
      const visible = view === 'private-ops' || prefs.groups === null || prefs.views.includes(view) || (view === 'motions' && prefs.views.includes('assetLibrary')) ||
        (view === 'browser' && prefs.groups.includes('social'));
      link.hidden = !visible;
    }
    revealOperations();
    if (prefs.groups === null && shell && location.search === '' &&
        !localStorage.getItem('studio.profileWelcome.dismissed') && !document.querySelector('.profile-welcome')) {
      const banner=document.createElement('aside'), close=document.createElement('button');
      banner.className='profile-welcome'; close.textContent='关闭';
      close.onclick=()=>{localStorage.setItem('studio.profileWelcome.dismissed','1');banner.remove();};
      banner.append(publicLink('按我的工作整理界面','/STASS/features.html'),close);nav.after(banner);
    }
  }
  async function refreshWork() {
    if (pairingRequired || refreshingWork) return;
    refreshingWork = true;
    try { await applyWorkFilters(); }
    catch (error) { console.warn(error); }
    finally { refreshingWork = false; }
  }
  const workRefreshTimer = setInterval(() => { if (!document.hidden) refreshWork(); }, 5000);
  window.addEventListener('pagehide', () => clearInterval(workRefreshTimer), {once: true});
  refreshWork();
  window.addEventListener('focus',refreshWork);
  window.addEventListener('storage',refreshWork);

  // Reports and breakdowns share a mobile directory. Their lists can be
  // replaced by module renderers, so resolve the current list when opening.
  const directory = document.createElement('button');
  directory.className = 'directory-toggle';
  directory.type = 'button';
  directory.textContent = '☰';
  directory.setAttribute('aria-label', '打开目录');
  directory.setAttribute('aria-expanded', 'false');
  nav.prepend(directory);
  const shade = document.createElement('button');
  shade.className = 'directory-shade';
  shade.type = 'button';
  shade.setAttribute('aria-label', '关闭目录');
  document.body.append(shade);
  function closeDirectory() {
    if (!document.body.classList.contains('directory-open')) return;
    document.body.classList.remove('directory-open');
    directory.setAttribute('aria-expanded', 'false');
    directory.focus();
  }
  directory.onclick = () => {
    const side = document.querySelector('.report-sidebar, .workspace > aside');
    if (!side) return;
    side.id ||= 'workspace-directory';
    directory.setAttribute('aria-controls', side.id);
    directory.setAttribute('aria-expanded', 'true');
    document.body.classList.add('directory-open');
    (side.querySelector('button, input, summary') || shade).focus();
  };
  shade.onclick = closeDirectory;
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || document.querySelector('dialog[open]')) return;
    closeDirectory();
    const rewriteShade = document.querySelector('.rewrite-directory-shade');
    if (rewriteShade?.getClientRects().length) rewriteShade.click();
    if (document.querySelector('#sidebar.open')) {
      document.querySelector('#closeSidebar').click();
      document.querySelector('#openSidebar').focus();
    }
  });
  document.addEventListener('click', event => {
    if (event.target.closest('.report-tree-items button, #records .record')) closeDirectory();
  }, true);
  matchMedia('(max-width: 760px)').addEventListener('change', closeDirectory);

  const panel = document.createElement('main');
  panel.className = 'workspace-section';
  panel.hidden = true;
  panel.setAttribute('aria-live', 'polite');
  if (shell || document.querySelector('body > .today, body > .workspace > #detail')) {
    document.body.classList.add('workspace-viewport');
  }
  if (shell) { document.body.insertBefore(nav, shell); shell.after(panel); }
  else {
    const oldHeader = document.querySelector('body > header');
    if (oldHeader && location.pathname === '/breakdowns') oldHeader.hidden = true;
    document.body.prepend(nav);
    for (const button of links.querySelectorAll('button[data-section]')) {
      const link = document.createElement('a');
      link.className = 'workspace-link';
      link.href = button.dataset.section === 'tables' ? '/?section=tables' : '/?section=' + button.dataset.section;
      link.dataset.workView = button.dataset.section; link.textContent = button.textContent; button.replaceWith(link);
    }
    const todayPage = document.querySelector('[data-today-root]');
    const settingsPage = new URLSearchParams(location.search).get('section') === 'settings';
    if (document.querySelector('[data-radar]')) {
      radarLink.classList.add('active');
      radarLink.setAttribute('aria-current', 'page');
      document.title = '选题雷达 · Skillto-AI-Studio';
      return;
    }
    const active = todayPage && !settingsPage ? todayLink :
      location.pathname === '/breakdowns' ? breakdownLink : settingsLink;
    if (active) { active.classList.add('active'); active.setAttribute('aria-current', 'page'); }
    if (todayPage) {
      document.title = (settingsPage ? '设置' : '今日') + ' · Skillto-AI-Studio';
      return;
    }
    if (document.getElementById('quick-actions')) {document.title = '我的工作台'; return;}
    document.title = (location.pathname === '/breakdowns' ? '拉片' : '浏览器用户') + ' · Skillto-AI-Studio';
    return;
  }

  function externalLink(label, href, primary = false) {
    const link = document.createElement('a');
    link.href = href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.className = primary ? 'workspace-link primary' : 'workspace-link';
    link.textContent = label;
    return link;
  }

  async function renderDocuments(inner, status) {
    const endpoint = '/STASS/api/v1/document-links';
    const list = document.createElement('div');
    list.className = 'document-list';
    const form = document.createElement('form');
    form.hidden = true;
    const fields = [
      ['文档名称', 'text', 120],
      ['HTTPS 文档链接', 'url', 2048]
    ].map(([labelText, type, maxLength]) => {
      const label = document.createElement('label');
      label.textContent = labelText + ' ';
      const input = document.createElement('input');
      Object.assign(input, {type, required: true, maxLength});
      label.append(input);
      form.append(label);
      return input;
    });
    const add = document.createElement('button');
    add.textContent = '添加文档';
    form.append(add);
    inner.append(list, form);

    async function request(change) {
      const response = await fetch(endpoint, change ? {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(change)
      } : undefined);
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || '文档链接暂不可用。');
      return result;
    }

    function show(items) {
      list.replaceChildren();
      status.textContent = items.length ? '' : '暂无文档。可以添加自己的飞书或其他 HTTPS 文档链接。';
      for (const item of items) {
        const row = document.createElement('article');
        row.dataset.serialCard = item.id;
        const remove = document.createElement('button');
        remove.textContent = '移除';
        remove.onclick = async () => {
          remove.disabled = true;
          try {
            show(await request({action: 'remove', id: item.id}));
          } catch (error) {
            status.textContent = error.message;
            remove.disabled = false;
          }
        };
        row.append(externalLink(item.title, item.url), remove);
        list.append(row);
      }
    }

    form.onsubmit = async event => {
      event.preventDefault();
      add.disabled = true;
      try {
        show(await request({action: 'add', title: fields[0].value, url: fields[1].value}));
        form.reset();
        window.StudioSerial?.refresh();
      } catch (error) {
        status.textContent = error.message;
      } finally {
        add.disabled = false;
      }
    };

    status.textContent = '正在读取文档链接…';
    try {
      show(await request());
      form.hidden = false;
    } catch (error) {
      status.textContent = error.message;
    }
  }

  let activeSop;
  window.addEventListener('beforeunload', event => {
    if (activeSop?.pending()) {
      event.preventDefault();
      event.returnValue = '';
    }
  });

  async function openSop(inner, topic) {
    const title = inner.querySelector('h1');
    title.textContent = topic[1];
    const paper = document.createElement('article');
    paper.className = 'sop-document';
    const toolbar = document.createElement('div');
    toolbar.className = 'sop-toolbar';
    const status = document.createElement('span');
    status.setAttribute('role', 'status');
    status.className = 'operations-status';
    status.textContent = '正在打开文档…';
    toolbar.append(status);
    const body = document.createElement('div');
    paper.append(title, toolbar, body);
    inner.append(paper);

    async function read(path) {
      const res = await fetch('/STASS/api/v1/' + path, {cache:'no-store'});
      if (!res.ok) throw Error('无法读取文档，请检查工作台连接及权限。');
      return res.json();
    }
    try {
      const catalog = await read('catalog');
      const sources = catalog.knowledgeBases.filter(k => k.name === '私域运营')
        .flatMap(k => k.projects).filter(p => p.name === '机器人知识库')
        .flatMap(p => p.tables).filter(t => t.name === 'SOP 文档正文');
      if (sources.length !== 1) throw Error(topic[1] + ' 的文档库缺失或重名。');
      const table = await read('table?id=' + encodeURIComponent(sources[0].id));
      const matches = table.rows.filter(r => r.fields.title === topic[1]);
      if (matches.length !== 1 || table.id !== sources[0].id) throw Error('文档缺失或重名，请核对知识库。');
      const row = matches[0];
      let saved = row.fields.body;
      const content = JSON.parse(saved);
      if (content?.type !== 'doc') throw Error('无法识别富文本正文。');
      const {Editor, StarterKit} = await import('/STASS/today/assets/today-editor-vendor.js');
      if (!paper.isConnected) return;
      window.StudioSerial?.place(title, row.serial);
      let timer, nextLink, busy = false, dirty = false, failed = false;
      const editor = new Editor({
        element:body, extensions:[StarterKit.configure({link:false})],
        content, enableContentCheck:true,
        onContentError: () => { throw Error('文档包含无法识别的格式，请检查正文。'); },
        editorProps:{attributes:{'aria-label':topic[1] + '正文',role:'textbox','aria-multiline':'true'},
          handleKeyDown: (_,event) => {
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
              save();
              return true;
            }
            return false;
          }},
        onUpdate: () => {
          dirty = true;
          if (!failed) {
            status.textContent = '待保存';
            clearTimeout(timer);
            timer = setTimeout(save, 1200);
          }
        }
      });
      function button(label, run) {
        const el = document.createElement('button');
        el.type = 'button';
        el.textContent = label;
        el.onmousedown = e => e.preventDefault();
        el.onclick = run;
        toolbar.insertBefore(el,status);
        return el;
      }
      for (const [label,command] of [
        ['正文','setParagraph'],['标题','toggleHeading'],['加粗','toggleBold'],
        ['斜体','toggleItalic'],['引用','toggleBlockquote'],['列表','toggleBulletList'],
        ['编号','toggleOrderedList'],['撤销','undo'],['重做','redo']
      ]) button(label, () => {
        const chain = editor.chain().focus();
        if (command === 'toggleHeading') chain.toggleHeading({level:2}).run();
        else chain[command]().run();
      });
      const submit = button('保存',save);
      submit.className = 'sop-save';
      status.textContent = '已保存';
      const discard = button('放弃修改', () => {
        if (!busy && confirm('放弃当前未保存的修改并重新加载文档？')) {
          dirty = false;
          showSection('private-ops');
        }
      });
      discard.hidden = true;
      async function save() {
        clearTimeout(timer);
        if (busy || !dirty) return;
        const value = JSON.stringify(editor.getJSON());
        busy = submit.disabled = true;
        discard.hidden = true;
        status.textContent = '保存中…';
        try {
          const result = await fetch('/STASS/api/v1/row', {
            method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({tableId:table.id,rowId:row.id,action:'update',
              fields:{body:value},expectedFields:{body:saved}})
          });
          const updated = await result.json();
          if (!result.ok || updated.id !== row.id || updated.fields?.body !== value)
            throw Error(updated.error || '未能确认保存结果');
          saved = value;
          failed = false;
          dirty = JSON.stringify(editor.getJSON()) !== saved;
          status.textContent = dirty ? '待保存' : '已保存';
          if (dirty) timer = setTimeout(save, 500);
          else if (nextLink) queueMicrotask(() => nextLink.click());
        } catch (e) {
          clearTimeout(timer);
          nextLink = null;
          failed = true;
          status.textContent = '未保存，' + e.message + '。请复制保留修改或重试。';
          discard.hidden = false;
        } finally {
          busy = submit.disabled = false;
        }
      }
      activeSop = {
        pending: () => busy || dirty,
        leave(link) {
          if (!busy && !dirty) return true;
          if (!failed) { nextLink = link; save(); }
          toolbar.scrollIntoView({block:'nearest'});
          return false;
        },
        destroy() { clearTimeout(timer); editor.destroy(); }
      };
    } catch (error) {
      status.textContent = error.message;
    }
  }

  function canLeaveOperations(link) {
    if (activeSop) return activeSop.leave(link);
    const frame = panel.querySelector('.operations-table');
    try {
      frame?.contentWindow?.rewriteTableReadyToLeave?.();
      return true;
    } catch (error) {
      const status = panel.querySelector('.operations-status');
      const previous = status.dataset.notice || '';
      status.textContent = error.message;
      frame.contentDocument.querySelector('#rowDialog[open]')?.addEventListener('close', () => {
        status.textContent = previous;
      }, {once:true});
      status.scrollIntoView({block:'nearest'});
      return false;
    }
  }

  const knowledgeTopics = [
    ['welcome', '欢迎话术'],
    ['collab', '客户联创合作诉求接洽SOP'],
    ['materials', '客户要资料SOP'],
    ['project', '项目承接SOP'],
    ['commercial', '商单接洽SOP']
  ];

  async function operationsTable(inner, view, topic) {
    const project = view === 'robot' ? '机器人知识库' : '私域运营';
    const [name, fields] = {
      products: ['AI资产商品', ['short_video_title','short_video_script','poster_url','promotion','short_video_publish_date','deliverables','product_url']],
      courses: ['课程知识库', ['course_title', 'knowledge_base_url', 'notes']],
      robot: [topic?.[1], ['style','welcome','feedback']],
      leads: ['客资沟通情况', ['conversation','channel','wechat_name','username','lead_types','request','first_contact','last_contact']]
    }[view];
    const box = document.createElement('div');
    const status = document.createElement('p');
    status.setAttribute('role','status');
    status.className = 'operations-status';
    status.textContent = '正在读取运营表…';
    box.append(status);
    inner.append(box);
    const read = async path => {
      const response = await fetch(path);
      if (!response.ok) throw Error([401,403].includes(response.status) ? '请检查工作台配对与访问权限。' : '读取运营表失败。');
      return response.json();
    };
    try {
      const catalog = await read('/STASS/api/v1/catalog');
      const matches = catalog.knowledgeBases.filter(k => k.name === '私域运营')
        .flatMap(k => k.projects).filter(p => p.name === project)
        .flatMap(p => p.tables).filter(t => t.name === name);
      if (matches.length !== 1) {
        status.textContent = matches.length ? '存在多张同名运营表，请在表格中核对。' :
          '当前工作台还没有「' + name + '」表，可让私域 AI 助手初始化。';
        return;
      }
      const id = encodeURIComponent(matches[0].id);
      const data = await read('/STASS/api/v1/table?id=' + id);
      const types = {lead_types:'multiple_choice', poster_url:'image', short_video_publish_date:'date'};
      const expected = view !== 'products' ? fields : fields.concat('wake_word','bargaining_response','order_pitch','limited_offer_pitch');
      if (data.id !== matches[0].id || data.fields.length < fields.length ||
          !data.fields.every((field, i) => expected[i] === field.name && field.type === (types[field.name] || 'text'))) {
        status.textContent = '运营表字段不匹配，请在表格中核对。';
        return;
      }
      if (!box.isConnected) return;
      const url = '/STASS/?table=' + id;
      const legacy = view === 'products' && data.fields.length < 9;
      const frame = document.createElement('iframe');
      frame.title = name + '运营表';
      frame.className = 'operations-table';
      frame.onload = () => {
        frame.contentDocument.documentElement.classList.add('operations-embed');
        status.textContent = status.dataset.notice = !frame.contentWindow?.rewriteTableReadyToLeave ? '运营表载入失败，请打开完整表格。' :
          legacy ? '旧表可继续使用。可让私域 AI 助手补齐唤醒词或还价话术。' : '';
      };
      frame.src = url + '&rewriteEmbed=1&opsTable=1';
      inner.querySelector('h1').hidden = true;
      (inner.querySelector('.operations-actions') || box).append(externalLink('打开完整表格 ↗', url));
      box.append(frame);
    } catch (error) {
      status.textContent = error.message;
    }
  }

  function operationsNav(kind, labelText, entries, active, prefix) {
    const tabs = document.createElement('nav');
    tabs.className = 'operations-nav';
    tabs.dataset.opsNav = kind;
    tabs.setAttribute('aria-label', labelText);
    for (const [id, label] of entries) {
      const link = publicLink(label, prefix + id);
      link.className = 'operations-link';
      if (id === active) {
        link.setAttribute('aria-current', 'page');

      }
      link.onclick = event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        if (!link.hasAttribute('aria-current')) {
          if (!canLeaveOperations(link)) return;
          history.pushState(null, '', link.href);
          showSection('private-ops');
          panel.querySelector('[data-ops-nav=' + kind + '] [aria-current]').focus();
        }
      };
      tabs.append(link);
    }
    tabs.onkeydown = event => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End', ' ', 'Escape'];
      if (!keys.includes(event.key)) return;
      event.preventDefault();
      if (event.key === 'Escape') return links.querySelector('[data-section="private-ops"]').focus();
      if (event.key === ' ') return event.target.click();
      const first = tabs.firstElementChild, last = tabs.lastElementChild;
      const next = event.key === 'Home' ? first : event.key === 'End' ? last :
        event.key === 'ArrowLeft' ? event.target.previousElementSibling || last :
        event.target.nextElementSibling || first;
      next.focus();
      next.click();
    };
    return tabs;
  }

  function renderOperations(inner, title, description) {
    const requested = new URL(location.href).searchParams.get('ops');
    const view = ['courses', 'robot', 'leads'].includes(requested) ? requested : 'products';
    const entries = [['products', 'AI资产商品'], ['courses', '课程知识库'], ['robot', '机器人知识库'], ['leads', '客资沟通情况']];
    title.textContent = entries.find(([id]) => id === view)[1];
    panel.append(operationsNav('main', '私域运营', entries, view, '/STASS/?section=private-ops&ops='));

    inner.querySelector('.workspace-eyebrow').remove();
    if (view === 'robot') {
      const key = new URL(location.href).searchParams.get('opsTopic');
      const topic = knowledgeTopics.find(([id]) => id === key) || knowledgeTopics[0];
      inner.insertBefore(operationsNav('topics', '机器人知识库主题', knowledgeTopics, topic[0],
        '/STASS/?section=private-ops&ops=robot&opsTopic='), description);
      if (topic[0] !== 'welcome') {
        description.remove();
        openSop(inner, topic);
        return;
      }
      description.textContent = '点击星星为话术评分，人工修改意见会自动保存。这里的内容不会自动发送。';
      operationsTable(inner, view, topic);
      return;
    }
    if (view === 'leads') {
      description.textContent = '每位客户一行，客资类型可多选。原始对话按时间追加，每条消息单独一行，如「14:30 客户：想了解直播课程」。首次和最新沟通时间请填写年-月-日 时:分。';
      operationsTable(inner, view);
      return;
    }
    if (view === 'courses') {
      operationsTable(inner, view);
      const note = document.createElement('p');
      note.className = 'workspace-section-description';
      note.textContent = '与「文档」共用当前工作台的链接。在这里添加或移除链接，两处都会更新。';
      inner.append(note, description);
      renderDocuments(inner, description);
      return;
    }
    description.textContent = '可授权私域 AI 上传海报到 skillto.ai，填入公网链接。交付物每行一项。';
    const libraries = document.createElement('div');
    libraries.className = 'workspace-card-actions operations-actions';
    libraries.append(externalLink('查看官网商品 ↗', 'https://www.skillto.ai/s/pdr9pg', true));
    inner.append(libraries);
    if (document.querySelector('script[data-stass-storefront]')) {
      for (const [id, label] of [['red-white', '红白模商品与已购资产'], ['stcomp', 'StComp 商品与已购资产']]) {
        libraries.append(publicLink(label, '/STASS/?section=motions&assetTopic=storefront&assetLibrary=' + id +
          '&assetTopicLibrary=' + id));
      }
    }
    operationsTable(inner, view);
  }

  function renderPanel(section) {
    panel.className = 'workspace-section';
    panel.replaceChildren();
    const inner = document.createElement('div');
    inner.className = 'workspace-section-inner';
    const eyebrow = document.createElement('p');
    eyebrow.className = 'workspace-eyebrow';
    eyebrow.textContent = 'Skillto-AI-Studio';
    const title = document.createElement('h1');
    const description = document.createElement('p');
    description.className = 'workspace-section-description';
    inner.append(eyebrow, title, description);
    if (section === 'reports') {
      title.textContent = '报表';
      description.textContent = '加载报表中…';
    } else if (section === 'rewrites') {
      title.textContent = '视频制作';
      description.textContent = '加载稿件中…';
    } else if (section === 'motions') {
      title.textContent = 'AI资产';
      description.textContent = '加载资产库中…';
    } else if (section === 'private-ops') {
      renderOperations(inner, title, description);
    } else if (section === 'docs') {
      title.textContent = '文档';
      renderDocuments(inner, description);
    } else {
      title.textContent = section === 'schedule' ? '排稿' : '工具';
      description.textContent = section === 'schedule' ? '排稿功能尚未接入。' : '工具功能尚未接入。';
    }
    panel.append(inner);
  }

  function showSection(section) {
    activeSop?.destroy();
    activeSop = null;
    const valid = sections.some(item => item.id === section) ? section : 'tables';
    const visit = ++navigation;
    closeDirectory();
    panel.dataset.view = valid;
    shell.hidden = valid !== 'tables';
    panel.hidden = valid === 'tables';
    for (const button of links.children) {
      const active = button.dataset.section === valid;
      button.classList.toggle('active', active);
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    }
    if (valid !== 'tables') renderPanel(valid);
    if (valid === 'private-ops') {
      for (const item of panel.querySelectorAll('.operations-link[aria-current]')) {
        item.parentElement.scrollLeft += item.getBoundingClientRect().left - item.parentElement.getBoundingClientRect().left - 24;
      }
      panel.dataset.operationsUrl = location.href;
      panel.scrollTop = 0;
      revealOperations();
    }
    const notify = loading => window.dispatchEvent(new CustomEvent('workspace-section-change', {detail: {section: valid, panel, loading}}));
    const scripts = sectionScripts[valid];
    if (!scripts || readySections.has(valid)) {
      notify(false);
      return;
    }
    notify(true);
    const prerequisites = !window.isSecureContext && !crypto.randomUUID
      ? loadScript('/browser-tools.js') : Promise.resolve();
    prerequisites.then(() => Promise.all(scripts.map(loadScript))).then(() => {
      readySections.add(valid);
      if (visit === navigation) notify(false);
    }, () => {
      if (visit !== navigation) return;
      const description = panel.querySelector('.workspace-section-description');
      if (!description) return;
      description.textContent = '模块加载失败，请重试。';
      description.setAttribute('role', 'alert');
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.textContent = '重试加载';
      retry.onclick = () => location.reload();
      description.after(retry);
    });
  }

  function sectionFromUrl() {
    return new URL(window.location.href).searchParams.get('section') || 'tables';
  }
  links.addEventListener('click', event => {
    const button = event.target.closest('button[data-section]');
    if (!button) return;
    const url = new URL(window.location.href);
    url.searchParams.set('section', button.dataset.section);
    url.searchParams.delete('opsTopic');
    if (button.dataset.section === 'private-ops') {
      if (panel.dataset.view === 'private-ops') {
        panel.querySelector('.operations-link[aria-current]').focus();
        return;
      }
      url.searchParams.set('ops', 'products');
    } else {
      if (!canLeaveOperations(button)) return;
      url.searchParams.delete('ops');
    }
    history.pushState(null, '', url);
    showSection(button.dataset.section);
    if (button.dataset.section === 'private-ops') panel.querySelector('.operations-link[aria-current]').focus();
  });
  window.addEventListener('popstate', () => {
    if (!canLeaveOperations()) {
      history.pushState(null, '', panel.dataset.operationsUrl);
      return;
    }
    showSection(sectionFromUrl());
  });
  showSection(sectionFromUrl());
})(document.currentScript?.hasAttribute('data-stass-section-loader'));
