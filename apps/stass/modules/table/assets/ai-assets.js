/* AI asset navigation. Motion keeps its existing store, controls and production boundaries. */
(() => {
  const libraries = [['motion','Motion 模版'],['red-white','AI红白模库'],['jianying','剪映AI模版库'],['stcomp','StComp库'],['character','角色库']];
  const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const embedOrigin = 'https://www.skillto.ai';
  const allowedParentOrigin = 'http://127.0.0.1:8080';
  const challengeIdPattern = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
  let panel, catalog, dialog, mediaObserver, epoch=0;
  const mediaUrl = (item,download=false) => '/api/ai-assets/media/'+item.id+(download?'?download=1':'');
  function videoCard(item) {
    if (!playable(item)) return item.playback === 'none' ? '' : '<p>视频访问待验证</p>';
    const src = esc(mediaUrl(item));
    const poster = item.hasCover ? ' poster="' + src + '?cover=1"' : '';
    return '<video class="asset-video" src="' + src + '"' + poster
      + ' controls playsinline preload="none" aria-label="' + esc(item.title) + '视频"></video>';
  }
  const playable = item => ['local-file', 'source-page'].includes(item.playback);
  const accessLabel = item => ({'local-file':'本机视频', 'source-page':'飞书视频 · 免登录播放'})[item.playback] || (item.playback === 'none' ? '' : '访问待验证');
  const copyIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v11a1 1 0 0 0 1 1h4"/></svg>';
  const downloadIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/></svg>';
  function releaseMedia(root) {root?.querySelectorAll('video').forEach(video=>{video.pause();video.removeAttribute('src');video.load();});}
  const library = () => {
    const id = new URL(location.href).searchParams.get('assetLibrary');
    return libraries.some(([key])=>key===id) ? id : 'motion';
  };
  let topicMount;
  function unmount() {
    topicMount?.abort();
    epoch++;
    mediaObserver?.disconnect();
    releaseMedia(panel);
    window.StudioMotion?.unmount();
    window.StudioStComp?.unmount();
    if (dialog) {const previous=dialog;dialog=null;previous.close();previous.remove();}
  }
  function details(item, opener) {
    dialog=document.createElement('dialog');
    dialog.className='asset-details';
    dialog.setAttribute('aria-labelledby','assetDetailTitle');
    dialog.innerHTML=`<header><h2 id="assetDetailTitle">${esc(item.title)}</h2><button type="button" data-close aria-label="关闭资产详情">×</button></header><p>${esc(item.description)}</p><div class="asset-detail-actions">${item.references.map(ref=>`<a href="${esc(ref.url)}" target="_blank" rel="noopener noreferrer">${esc(ref.title)} ↗</a>`).join('')}<button type="button" data-copy aria-label="复制提示词" title="复制提示词">${copyIcon}</button></div><p class="asset-access">${accessLabel(item)}</p><h3>提示词</h3><pre>${esc(item.prompt||'来源尚未提供提示词')}</pre><p role="status"></p>`;
    dialog.querySelector('[data-close]').onclick=()=>dialog.close();
    dialog.querySelector('[data-copy]').onclick=async()=>{
      try {await navigator.clipboard.writeText(item.prompt);dialog.querySelector('[role=status]').textContent='提示词已复制';}
      catch {dialog.querySelector('[role=status]').textContent='复制失败，请选择正文手动复制';}
    };
    const opened=dialog;
    dialog.addEventListener('close',()=>{opened.remove();if(dialog===opened)dialog=null;if(opener.isConnected)opener.focus();},{once:true});
    document.body.append(dialog);dialog.showModal();
  }
  function renderLibrary(content, id, selected, controls) {
    const sources = catalog.sources.filter(source => catalog.items.some(item =>
      item.library === id && item.references.some(ref => ref.url.split('#')[0] === source.url)));
    const entries = catalog.items.filter(item => item.library === id && (
      !selected || (selected.editable ? item.topicId === selected.id :
        item.references.some(ref => ref.url.split('#')[0] === selected.url))));
    content.innerHTML=`<section class="asset-library"><header class="asset-heading"><h1>${esc(selected?.title || libraries.find(([key])=>key===id)[1])}</h1><input type="search" aria-label="搜索AI资产" placeholder="搜索名称、动作或提示词"></header><div class="asset-count" role="status"></div><div class="asset-grid"></div>${!selected?.editable&&sources.length?`<details class="asset-sources"><summary>资料来源与访问状态</summary>${sources.map(source=>`<div><a href="${esc(source.url)}" target="_blank" rel="noopener noreferrer">${esc(source.title)}</a><span>${source.access==='anonymous'?'免登录可读':source.access==='login-required'?'需要公开分享权限':'尚未验证'}</span><p>${esc(source.note)}</p></div>`).join('')}</details>`:''}</section>`;
    const search=content.querySelector('input');
    if (selected?.editable) content.querySelector('.asset-heading').append(controls());
    const grid=content.querySelector('.asset-grid');
    function draw() {
      const q=search.value.trim().toLocaleLowerCase();
      const list = entries.filter(item =>
        [item.title, item.description, item.prompt].join(' ').toLocaleLowerCase().includes(q)
      );
      content.querySelector('.asset-count').textContent=`${list.length} 组资产`;
      mediaObserver?.disconnect();
      releaseMedia(grid);
      grid.innerHTML=list.length?list.map(item=>`<article class="asset-card" data-asset="${esc(item.id)}"><div class="asset-card-title"><h2>${esc(item.title)}</h2><div class="asset-card-icons"><button type="button" data-copy="${esc(item.id)}" aria-label="复制${esc(item.title)}提示词" title="复制提示词">${copyIcon}</button>${playable(item)?`<a class="asset-download" href="${mediaUrl(item,true)}" download="${esc(item.filename)}" aria-label="下载${esc(item.title)}视频" title="下载视频">${downloadIcon}</a>`:''}</div></div>${videoCard(item)}<p class="asset-media-error" hidden>视频暂不可用，请检查文件或打开来源。</p><p class="asset-description">${esc(item.description)}</p><div class="asset-prompt-label">提示词<button type="button" data-detail="${esc(item.id)}">展开</button></div><pre class="asset-prompt" tabindex="0" aria-label="${esc(item.title)}提示词">${esc(item.prompt||'来源尚未提供提示词')}</pre><footer><span class="asset-access">${accessLabel(item)}</span>${item.sourceUrl ? `<a href="${esc(item.sourceUrl)}" target="_blank" rel="noopener noreferrer">来源 ↗</a>` : ''}</footer><span class="asset-card-status" role="status"></span></article>`).join(''):`<div class="asset-empty"><h2>${q?'没有匹配的资产':'暂时为空'}</h2><p>${q?'试试其他名称或动作关键词。':id==='jianying'?'这里将收纳剪映AI模版。':'本机上传或公开来源导入完成后，资产会显示在这里。'}</p></div>`;
      if (selected?.editable) grid.querySelectorAll('[data-asset]').forEach(card => {
        const item = entries.find(row => row.id === card.dataset.asset);
        card.append(controls(item));
      });
      grid.querySelectorAll('video').forEach(video=>{
        video.onerror=()=>{video.closest('article').querySelector('.asset-media-error').hidden=false;};
        video.onplay=()=>grid.querySelectorAll('video').forEach(other=>{if(other!==video)other.pause();});
      });
      mediaObserver=new IntersectionObserver(entries=>entries.forEach(entry=>{
        if(entry.isIntersecting){entry.target.preload='metadata';entry.target.load();mediaObserver.unobserve(entry.target);}
      }),{rootMargin:'100px'});
      grid.querySelectorAll('video:not([poster])').forEach(video=>mediaObserver.observe(video));
    }
    search.oninput=draw;
    grid.onclick=async event=>{
      const detail=event.target.closest('[data-detail]');if(detail)details(entries.find(item=>item.id===detail.dataset.detail),detail);
      const copy=event.target.closest('[data-copy]');if(!copy)return;
      const item=entries.find(item=>item.id===copy.dataset.copy);
      const status=copy.closest('article').querySelector('[role=status]');
      try {await navigator.clipboard.writeText(item.prompt);status.textContent='提示词已复制';}
      catch {status.textContent='复制失败，请选择正文手动复制';}
    };
    draw();
  }
  async function storefront(main, library, signal) {
    main.classList.add('asset-library','asset-storefront');
    main.innerHTML = '<form class="asset-heading"><h1>官网资产</h1><input type="search" maxlength="200" aria-label="搜索官网资产" placeholder="搜索名称或关键词"><button>搜索</button><label><input type="checkbox"> 仅看已购或可用</label></form><p role="status" class="asset-count"></p><div class="asset-grid"></div>';
    const form = main.querySelector('form');
    const [query, available] = form.querySelectorAll('input');
    const status = main.querySelector('[role=status]');
    const grid = main.querySelector('.asset-grid');
    query.maxLength = 120;
    let rows = [], request = 0, products = false, more = false;
    function show() {
      releaseMedia(grid);
      grid.replaceChildren();
      available.parentElement.hidden = products;
      const visible = rows.filter(row => products || !available.checked || !row.locked);
      status.textContent = products ? (visible.length ? '请先选择商品，再查看库内资产和当前权益' : '没有匹配的商品') :
        visible.length ? '当前结果 · ' + visible.length + ' 项' : '没有匹配的官网资产';
      if (more) status.textContent += ' · 还有更多结果，请缩小搜索范围';
      for (const row of visible) {
        const card = document.createElement('article');
        card.className = 'asset-card';
        const title = document.createElement('h2');
        title.textContent = row.title;
        card.append(title);
        if (products) {
          const pick = document.createElement('button');
          pick.textContent = '查看商品资产';
          pick.onclick = () => search(null, row.slug);
          card.append(pick);
          grid.append(card);
          continue;
        }
        window.StudioSerial?.placeTitle(title, row.serial);
        const label = document.createElement('p');
        label.className = 'asset-description';
        label.textContent = (library === 'stcomp' ? 'StComp' : '红白模') + (row.locked ? ' · 未解锁' : ' · 可用');
        card.append(label);
        if (!row.locked && row.preview) {
          const video = document.createElement('video');
          Object.assign(video, {src:row.preview, controls:true, preload:'none', poster:row.cover || '', className:'asset-video'});
          card.append(video);
        } else if (row.cover) {
          const image = document.createElement('img');
          Object.assign(image, {src:row.cover, alt:'', loading:'lazy', className:'asset-video', referrerPolicy:'no-referrer'});
          card.append(image);
        }
        for (const text of [row.summary, row.specifications?.join(' · ')]) {
          if (!text) continue;
          const detail = document.createElement('p');
          detail.className = 'asset-description';
          detail.textContent = text;
          card.append(detail);
        }
        if (row.locked && row.product) {
          const link = document.createElement('a');
          Object.assign(link, {href:row.product, rel:'noopener noreferrer', target:'_blank', textContent:'查看官网商品'});
          card.append(link);
        } else if (!row.locked) {
          if (row.prompt) {
            const prompt = document.createElement('pre');
            prompt.className = 'asset-prompt';
            prompt.textContent = row.prompt;
            card.append(prompt);
          }
          const copy = document.createElement('button');
          copy.textContent = '复制给 Studio 助手导入';
          const uid = document.createElement('code');
          uid.textContent = row.asset_uuid;
          copy.onclick = async () => {
            try {
              await navigator.clipboard.writeText('请核验官网' + (row.slug ? '商品 ' + row.slug + ' 的' : '') +
                '资产 ' + row.asset_uuid + ' 的权益并导入个人' +
                (library === 'stcomp' ? ' StComp 库，执行前先审阅模板包并确认授权。' : '红白模库。'));
              copy.textContent = '已复制，请粘贴到助手会话';
            } catch { copy.textContent = '请手动复制资产 UUID'; }
          };
          card.append(uid, copy);
        }
        grid.append(card);
      }
    }
    async function search(event, slug) {
      event?.preventDefault();
      const id = ++request;
      rows = [];
      show();
      status.textContent = '正在查询官网权益…';
      try {
        const res = await fetch('/api/ai-assets/storefront', {signal, method:'POST',
          headers:{'Content-Type':'application/json'}, body:JSON.stringify({library,query:query.value.trim(),slug})});
        const data = await res.json();
        if (signal.aborted || id !== request) return;
        if (!res.ok) { status.textContent = data.error || '官网资产暂不可用'; return; }
        products = data.kind === 'products';
        more = data.has_more === true;
        rows = data.items;
        show();
      } catch {
        if (!signal.aborted && id === request) status.textContent = '官网资产暂不可用，请重新搜索。';
      }
    }
    form.onsubmit = search;
    available.onchange = show;
    await search();
  }

  async function openOfficial(online, entry, signal) {
    online.className = 'asset-official-page';
    const heading = document.createElement('h1');
    heading.textContent = entry.title;
    if (entry.serial) heading.dataset.cloudSerial = entry.serial;
    online.append(heading);
    window.StudioSerial?.placeTitle(heading, entry.serial);
    const link=document.createElement('a');
    const dest='https://www.skillto.ai/red-white/topics/'+entry.id;
    link.href=dest;link.target='_blank';link.rel='noopener noreferrer';link.textContent='在浏览器打开';
    const status=document.createElement('p');status.setAttribute('role','status');status.textContent='正在打开官方专题…';
    online.append(link,status);
    try {
      const res=await fetch('/api/ai-assets/official?topic='+encodeURIComponent(entry.id),{signal});
      if (!res.ok) throw Error();
      const descriptor=await res.json();
      if (descriptor.protocolVersion!==1 || descriptor.externalUrl!==dest || descriptor.url!==`https://www.skillto.ai/red-white/embed/topics/${entry.id}`) throw Error();
      if (location.origin!==allowedParentOrigin) {
        status.textContent='此工作台地址可通过浏览器打开官方专题。';
        return;
      }
      const frame=document.createElement('iframe');
      frame.title='红白模专题 · '+entry.title;frame.referrerPolicy='no-referrer';
      frame.setAttribute('sandbox','allow-scripts allow-same-origin allow-downloads allow-popups allow-popups-to-escape-sandbox');frame.allow='fullscreen; clipboard-write';
      frame.src=descriptor.url;
      const mountId=crypto.randomUUID();
      const init=()=>frame.contentWindow?.postMessage({type:'skillto.redWhite.init',version:1,topicId:entry.id,mountId},embedOrigin);
      frame.addEventListener('load',init,{signal});
      const timer=setInterval(init,500);
      const timeout=setTimeout(()=>{clearInterval(timer);status.textContent='嵌入超时，可在浏览器打开或重新选择专题。';},12000);
      const stop=()=>{clearInterval(timer);clearTimeout(timeout);};
      signal.addEventListener('abort',stop,{once:true});
      window.addEventListener('message',e=>{
        const m=e.data;
        if(e.source!==frame.contentWindow || e.origin!==embedOrigin || m?.version!==1 || m.topicId!==entry.id || m.mountId!==mountId)return;
        if(m.type==='skillto.redWhite.ready'){
          stop();
          status.textContent='';
          online.dataset.ready='true';
        }
        if(m.type==='skillto.redWhite.resize' && Number.isSafeInteger(m.height) && m.height>0 && m.height<=250000){
          frame.style.height=m.height+'px';
        }
        if(m.type==='skillto.redWhite.openOnline' && m.intent==='purchase'){
          link.dataset.purchase='true';
          link.href=dest+'?buy=1';link.textContent='在 Skillto.ai 购买专题';
        }
        if(m.type==='skillto.redWhite.openOnline' && typeof m.challengeId==='string' && challengeIdPattern.test(m.challengeId)){
          link.dataset.purchase='true';
          link.href=dest+'?challenge='+encodeURIComponent(m.challengeId);link.textContent='在浏览器购买或关联已购专题';
        }
      },{signal});
      online.append(frame);
    } catch(error){if(!signal.aborted)status.textContent='嵌入失败，可在浏览器打开。';}
  }
  function renderCharacters(main, entry, rows) {
    const heading = document.createElement('h1');
    heading.textContent = entry?.title || '角色库';
    main.append(heading);
    window.StudioSerial?.placeTitle(heading, entry?.serial);
    const cells = (item, field, label) => {
      if (!item.media?.[field]) return field === 'voice' ? '待补声音参考' : '—';
      const url = '/STASS/api/v1/ai-assets/media/' + encodeURIComponent(item.id) + '?character=' + field;
      return field === 'voice'
        ? `<audio controls preload="none" src="${url}" aria-label="${esc(item.title)}声音参考"></audio>`
        : `<a href="${url}" target="_blank" rel="noopener"><img loading="lazy" src="${url}" alt="${esc(item.title+label)}"></a>`;
    };
    const wrapper = document.createElement('div');
    wrapper.className = 'asset-character-table-wrap';
    wrapper.innerHTML = `<table class="asset-character-table">
      <thead><tr><th scope="col">序列号</th><th scope="col">角色名</th><th scope="col">角色特征名</th>
      <th scope="col">角色的三视图</th><th scope="col">角色的表情图</th><th scope="col">角色的声音参考文件</th></tr></thead>
      <tbody>${rows.length ? rows.map(item => `<tr data-asset="${esc(item.id)}">
        <td>${window.StudioSerial?.markup(item.serial) || ''}</td><th scope="row">${esc(item.title)}</th>
        <td>${esc(item.featureName)}</td><td>${cells(item, 'turnaround', '三视图')}</td>
        <td>${cells(item, 'expressions', '表情图')}</td><td>${cells(item, 'voice', '声音参考')}</td>
      </tr>`).join('') : '<tr><td colspan="6">此 Topic 暂无角色</td></tr>'}</tbody></table>`;
    main.append(wrapper);
  }

  async function mount(target) {
    unmount();panel=target;
    const current=epoch,id=library();
    panel.className='workspace-section ai-assets-shell';
    panel.innerHTML=`<div class="asset-tabs" role="tablist" aria-label="AI资产分类">${libraries.map(([key,label])=>`<button role="tab" type="button" data-library="${key}" aria-selected="${key===id}" tabindex="${key===id?'0':'-1'}" aria-controls="assetContent">${label}</button>`).join('')}</div><div id="assetContent" role="tabpanel"></div>`;
    const content=panel.querySelector('#assetContent');
    const tabs=panel.querySelector('.asset-tabs');
    const switchTo=key=>{
      const url=new URL(location.href);url.searchParams.set('section','motions');url.searchParams.set('assetLibrary',key);
      if (key === 'character') {
        url.searchParams.delete('assetTopic');
        url.searchParams.set('assetTopicLibrary', key);
      }
      history.pushState(null,'',url);mount(panel);panel.querySelector(`[data-library="${key}"]`).focus();
    };
    tabs.onclick=event=>{const button=event.target.closest('[data-library]');if(button&&button.dataset.library!==id)switchTo(button.dataset.library);};
    tabs.onkeydown=event=>{
      if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
      event.preventDefault();const index=libraries.findIndex(([key])=>key===id);
      const last=libraries.length-1;
      const next=event.key==='Home'?0:event.key==='End'?last:(index+(event.key==='ArrowRight'?1:last))%libraries.length;
      switchTo(libraries[next][0]);
    };
    const lifecycle = topicMount = new AbortController();
    let selection;
    const clearSelection = () => {
      selection?.abort();
      mediaObserver?.disconnect();
      releaseMedia(content);
      window.StudioMotion?.unmount();
      window.StudioStComp?.unmount();
      if (dialog) dialog.close();
    };
    lifecycle.signal.addEventListener('abort', clearSelection, {once:true});
    await window.StudioAssetTopics.mount(content, id, lifecycle.signal, async (main, entry, controls) => {
      clearSelection();
      selection = new AbortController();
      const {signal} = selection;
      main.className = 'asset-topic-content';
      window.StudioSerial?.refresh();
      main.replaceChildren();
      if (entry?.storefront) return storefront(main, id, signal);
      if (entry?.origin === 'official') return openOfficial(main, entry, signal);
      if (!entry?.editable && id === 'motion') return window.StudioMotion.mount(main, entry);
      if (!entry?.editable && id === 'stcomp') return window.StudioStComp.mount(main, entry);
      try {
        const response = await fetch('/api/ai-assets/catalog', {signal});
        if (!response.ok) throw Error('资产库读取失败');
        const result = await response.json();
        if (signal.aborted || current !== epoch) return;
        catalog = result;
        if (id === 'character') {
          return renderCharacters(main, entry, result.items.filter(item =>
            item.library === id && (!entry || item.topicId === entry.id)));
        }
        renderLibrary(main, id, entry, controls);
      } catch (error) {
        if (!signal.aborted) main.innerHTML = `<p class="asset-empty" role="alert">${esc(error.message)}</p>`;
      }
    });

  }
  window.addEventListener('workspace-section-change', event => {
    if (event.detail.section !== 'motions') unmount();
    else if (!event.detail.loading) mount(event.detail.panel);
  });
  if (document.currentScript?.dataset.stassSection !== 'managed' &&
      new URL(location.href).searchParams.get('section') === 'motions') {
    const target = document.querySelector('.workspace-section');
    if (target) mount(target);
  }
})();
