(() => {
  let disposable;
  const endpoint = '/STASS/api/v1/stcomp';
  async function fileDigest(file, buffer) {
    if (crypto.subtle) {
      const hash = await crypto.subtle.digest('SHA-256', buffer);
      return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
    }
    const worker = new Worker('/STASS/file-digest-worker.js');
    try {
      return await new Promise((resolve, reject) => {
        worker.onmessage = ({data}) => data.error ? reject(new Error(data.error)) : resolve(data.digest);
        worker.onerror = () => reject(new Error('无法计算文件摘要'));
        worker.postMessage(file);
      });
    } finally {
      worker.terminate();
    }
  }
  const node = (tag, text, klass) => {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (klass) el.className = klass;
    return el;
  };
  const button = (label, onClick, klass) => {
    const el = node('button', label, klass);
    el.type = 'button';
    el.addEventListener('click', onClick);
    return el;
  };
  const select = (label, options, value) => {
    const el = node('select');
    el.setAttribute('aria-label',label);
    for (const [key,title] of options) {
      const option = node('option',title);
      option.value=key;
      el.append(option);
    }
    el.value=value;
    return el;
  };
  const link = (label, url) => {
    const el = node('a',label);
    el.href=url;
    return el;
  };
  const field = (label,control) => {
    const el=node('label',label,'stcomp-field');
    el.append(control);
    return el;
  };
  function unmount() {
    disposable?.abort();
    disposable=null;
  }
  async function request(action,args,signal) {
    const response = await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action,...args}),signal});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || '请求失败');
    return data;
  }
  function video(url, poster) {
    const el=node('video');
    el.controls=true;
    el.playsInline=true;
    el.preload='metadata';
    if (poster) el.poster=poster;
    if (url) el.src=url;
    return el;
  }
  function releaseVideos(container) {
    for (const player of container.querySelectorAll('video')) {
      if (!player.hasAttribute('src')) continue;
      player.pause();
      player.removeAttribute('src');
      player.load();
    }
  }
  function setQuery(key,value) {
    const url = new URL(location.href);
    if (value) url.searchParams.set(key,value);
    else url.searchParams.delete(key);
    history.replaceState(history.state,'',url);
  }
  async function mount(content, selectedTopic) {
    unmount();
    const controller = new AbortController();
    disposable=controller;
    const {signal}=controller;
    const root = node('div',undefined,'stcomp');
    content.replaceChildren(root);
    const status=node('p');
    status.setAttribute('role','status');
    function announce(text,error=false) {
      status.textContent=text;
      status.dataset.error=String(error);
    }
    const call=(action,args={})=>request(action,args,signal);
    const guarded = work => async event => {
      const el = event?.currentTarget;
      if (el) el.disabled=true;
      try { await work(event); }
      catch (error) { if (!signal.aborted) announce(error.message,true); }
      finally { if (el) el.disabled=false; }
    };
    let library;
    const header=node('header',undefined,'stcomp-row stcomp-header');
    const heading=node('div',undefined,'stcomp-heading');
    const title=node('h2','StComp库');
    const subtitle=node('p','已验收的动效模板，可直接创建编辑工程或下载模板包。','stcomp-subtitle');
    heading.append(title,subtitle);
    const actions=node('div',undefined,'stcomp-row');
    header.append(heading,actions);
    const body=node('div');
    root.append(header,status,body);
    function showBody(...children) {
      releaseVideos(body);
      body.replaceChildren(...children);
    }

    async function chooseFile(file) {
      const buffer=await file.arrayBuffer();
      const digest=await fileDigest(file, buffer);
      const ext=file.name.split('.').at(-1).toLowerCase();
      const ticket=await call('begin_upload',{filename: digest.slice(0,24)+'.'+ext,sha256:digest,size:buffer.byteLength});
      let offset=ticket.offset;
      while (offset<buffer.byteLength) {
        const chunk=new Uint8Array(buffer,offset,Math.min(ticket.maxChunk,buffer.byteLength-offset));
        let raw='';
        for (let i=0;i<chunk.length;i+=8192) raw+=String.fromCharCode(...chunk.subarray(i,i+8192));
        const result=await call('upload_chunk',{uploadId:ticket.id,offset,base64:btoa(raw)});
        offset=result.offset;
      }
      if (!ticket.complete) await call('finish_upload',{uploadId:ticket.id});
      return {file:'media/'+digest+'.'+ext,kind:['mp4','webm','mov','mkv'].includes(ext)?'video':'image',
        sha256:digest,identity:ticket.id};
    }
    async function waitJob(id) {
      while (!signal.aborted) {
        const job=await call('job',{jobId:id});
        if (job.state==='ready') return job.result;
        if (job.state==='error') throw new Error(job.error);
        await new Promise(resolve=>setTimeout(resolve,1000));
      }
    }
    const ratings = new WeakMap();
    function ratingControl(item) {
      if (ratings.has(item)) return ratings.get(item);
      const row = node('div', undefined, 'stcomp-rating');
      const stars = node('div', undefined, 'stcomp-stars');
      const label = node('span', undefined, 'stcomp-meta');
      const readOnly = selectedTopic?.editable === false;
      let saving = false;
      stars.tabIndex = readOnly ? -1 : 0;
      stars.setAttribute('role', 'slider');
      stars.setAttribute('aria-label', item.title + ' 人工评分');
      stars.setAttribute('aria-valuemin', '0');
      stars.setAttribute('aria-valuemax', '5');
      stars.setAttribute('aria-readonly', String(readOnly));
      stars.title = readOnly ? '只读评分' : '左半颗为半星，右半颗为整星；再次点击当前分值可清除';
      for (let value = 1; value <= 5; value++) {
        const star = node('span', '★', 'stcomp-star');
        star.dataset.star = value;
        star.setAttribute('aria-hidden', 'true');
        stars.append(star);
      }
      function paint(value) {
        for (const star of stars.children) {
          const remaining = Number(star.dataset.star) - (value ?? 0);
          star.style.setProperty('--unfilled', Math.max(0, Math.min(1, remaining)) * 100 + '%');
        }
        label.textContent = value ? value + ' 星' : '未评分';
      }
      function showSaved() {
        paint(item.rating);
        stars.setAttribute('aria-valuenow', String(item.rating ?? 0));
        stars.setAttribute('aria-valuetext', label.textContent);
      }
      async function save(value) {
        if (readOnly || saving || value === item.rating) return;
        saving = true;
        stars.setAttribute('aria-busy', 'true');
        try {
          Object.assign(item, await call('update', {id:item.id, expectedRevision:item.revision, rating:value}));
          announce('评分已保存');
        } catch (error) {
          if (!signal.aborted) announce(error.message, true);
        } finally {
          saving = false;
          stars.removeAttribute('aria-busy');
          showSaved();
        }
      }
      function pointedValue(event) {
        const star = event.target.closest('[data-star]');
        if (!star) return null;
        const rect = star.getBoundingClientRect();
        return Number(star.dataset.star) - (event.clientX < rect.left + rect.width / 2 ? 0.5 : 0);
      }
      stars.addEventListener('pointermove', event => {
        const value = pointedValue(event);
        if (!readOnly && !saving && value !== null && event.pointerType === 'mouse') paint(value);
      });
      stars.addEventListener('pointerleave', showSaved);
      stars.addEventListener('click', event => {
        const value = pointedValue(event);
        if (value !== null) save(value === item.rating ? null : value);
      });
      stars.addEventListener('keydown', event => {
        const current = item.rating ?? 0;
        let value;
        switch (event.key) {
          case 'ArrowRight': case 'ArrowUp': value = Math.min(5, current + 0.5); break;
          case 'ArrowLeft': case 'ArrowDown': value = Math.max(0, current - 0.5); break;
          case 'Delete': case 'Home': value = 0; break;
          case 'End': value = 5; break;
          default: return;
        }
        event.preventDefault();
        save(value || null);
      });
      showSaved();
      row.append(stars, label);
      ratings.set(item, row);
      return row;
    }
    const icon = path => '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+path+'</svg>';
    const icons = {
      search: icon('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>'),
      download: icon('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
      details: icon('<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M15 4v16"/>'),
      close: icon('<path d="M18 6 6 18M6 6l12 12"/>'),
      external: icon('<path d="M14 4h6v6M10 14 20 4M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>'),
      folder: icon('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
    };
    const iconButton = (svg, label, onClick, klass='stcomp-icon') => {
      const el = button('', onClick, klass);
      el.innerHTML = svg;
      el.title = label;
      el.setAttribute('aria-label', label);
      return el;
    };
    const seconds = item => item.manifest.timing.nativeFrames / item.manifest.fps;
    const createProject = item => guarded(async ()=>{
      if (drawer.open) drawer.close();
      releaseVideos(body);
      announce('正在创建工程…');
      const project=await call('project_create',{templateId:item.id});
      await renderEditor(project,item);
    });
    function packageLink(item, label) {
      const download=link('',item.packageUrl);
      download.download=item.packagePath.split(/[\\/]/).at(-1);
      download.className='stcomp-icon';
      download.title=label;
      download.setAttribute('aria-label',label+' '+item.title);
      download.innerHTML=icons.download;
      return download;
    }
    function thumbnail(item) {
      const box=button('',()=>{
        releaseVideos(box);
        openDetails(item);
      },'stcomp-thumb');
      box.setAttribute('aria-label','预览模板 '+item.title);
      box.setAttribute('aria-haspopup','dialog');
      const poster=item.keyframes[0];
      if (item.demoVideo) {
        const player=node('video');
        player.muted=true;
        player.loop=true;
        player.playsInline=true;
        player.preload='none';
        if (poster) player.poster=poster;
        box.append(player);
        box.addEventListener('pointerenter',event=>{
          if (event.pointerType !== 'mouse' || drawer.open) return;
          player.src=item.demoVideo;
          player.play().catch(()=>{});
        });
        box.addEventListener('pointerleave',()=>releaseVideos(box));
      } else if (poster) {
        const img=node('img');
        img.src=poster;
        img.alt='';
        img.loading='lazy';
        box.append(img);
      }
      box.append(node('span',seconds(item).toFixed(1)+'s','stcomp-duration'));
      return box;
    }
    function renderCard(item) {
      const m=item.manifest;
      const card=node('article',undefined,'stcomp-card');
      card.dataset.serialCard = item.id;
      card.append(thumbnail(item));
      const main=node('div',undefined,'stcomp-card-content');
      const heading=node('h3');
      const name=node('span',item.title,'stcomp-title');
      name.title=item.title;
      heading.append(name);
      const tags=node('div',undefined,'stcomp-tags');
      for (const tag of m.semantics) tags.append(node('span',tag,'stcomp-tag'));
      const score=node('div',undefined,'stcomp-score');
      score.append(ratingControl(item),node('span','· '+seconds(item).toFixed(2)+' 秒','stcomp-meta'));
      const buttons=node('div',undefined,'stcomp-actions');
      buttons.append(button('创建编辑工程',createProject(item),'stcomp-primary'),
        packageLink(item,'下载模板包'),
        iconButton(icons.details,'模板详情与关键帧',()=>openDetails(item)));
      main.append(heading,tags,score,buttons);
      card.append(main);
      return card;
    }
    const drawer=node('dialog',undefined,'stcomp-drawer');
    drawer.setAttribute('aria-labelledby','stcompDrawerTitle');
    drawer.addEventListener('click',event=>{ if (event.target===drawer) drawer.close(); });
    drawer.addEventListener('close',()=>releaseVideos(drawer));
    root.append(drawer);
    signal.addEventListener('abort',()=>{
      if (drawer.open) drawer.close();
      releaseVideos(root);
    },{once:true});
    function openDetails(item) {
      const m=item.manifest;
      const head=node('header');
      const heading=node('h2','模板详情');
      heading.id='stcompDrawerTitle';
      head.append(heading,iconButton(icons.close,'关闭',()=>drawer.close()));
      const body=node('div',undefined,'stcomp-drawer-body');
      if (item.demoVideo) body.append(video(item.demoVideo,item.keyframes[0]));
      const name=node('h3',item.title);
      const serial=root.querySelector('[data-serial-card="'+CSS.escape(item.id)+'"] .object-serial');
      if (serial) name.append(serial.cloneNode(true));
      body.append(name);
      if (m.description) body.append(node('p',m.description,'stcomp-description'));
      const specs=node('dl');
      const spec=(label,value,code=false)=>{
        if (!value) return;
        const dd=node('dd');
        dd.append(code ? node('code',value) : value);
        specs.append(node('dt',label),dd);
      };
      spec('语义',m.semantics.join(' · '));
      spec('主题',m.themes.join(' · '));
      spec('时长',seconds(item).toFixed(2)+' 秒 · '+m.fps+' fps');
      if (m.width && m.height) spec('画幅',m.width+' × '+m.height);
      spec('媒体槽',Object.values(m.media).map(slot=>slot.label+' '+slot.min+'–'+slot.max+' 项 · '+slot.minWidth+'×'+slot.minHeight+' 起 · '+slot.aspectRatios.join('、')).join('\n'));
      spec('评分',item.rating ? item.rating+' 星' : '未评分');
      spec('来源',[m.source.templateId,m.source.groupId].filter(Boolean).join(' / '),true);
      spec('版本',m.version,true);
      spec('创建',item.createdAt ? new Date(item.createdAt).toLocaleString() : '');
      spec('模板包',item.packagePath,true);
      body.append(node('h4','规格'),specs);
      const colors=Object.values(m.palette);
      if (colors.length) {
        const list=node('div',undefined,'stcomp-swatches');
        for (const color of colors) {
          const row=node('div');
          const chip=node('i');
          chip.style.background=color.default;
          const text=node('span');
          text.append(node('b',color.label),node('small',color.usage));
          row.append(chip,text,node('code',color.default));
          list.append(row);
        }
        body.append(node('h4','配色'),list);
      }
      if (item.keyframes.length) {
        const frames=node('div',undefined,'stcomp-frames');
        for (const [index,url] of item.keyframes.entries()) {
          const anchor=link('',url);
          anchor.target='_blank';
          anchor.rel='noopener noreferrer';
          const img=node('img');
          img.loading='lazy';
          img.alt='关键帧 '+(index+1);
          img.src=url;
          anchor.append(img);
          frames.append(anchor);
        }
        body.append(node('h4','关键帧'),frames);
      }
      const foot=node('footer');
      const pack=link('模板包',item.packageUrl);
      pack.download=item.packagePath.split(/[\\/]/).at(-1);
      pack.className='stcomp-button';
      pack.insertAdjacentHTML('afterbegin',icons.download);
      foot.append(button('创建编辑工程',createProject(item),'stcomp-primary'),pack);
      if (m.source.url && /^https?:\/\//i.test(m.source.url)) {
        const original=link('',m.source.url);
        original.target='_blank';
        original.rel='noopener noreferrer';
        original.className='stcomp-icon stcomp-bordered';
        original.title='GitHub 来源';
        original.setAttribute('aria-label','GitHub 来源');
        original.innerHTML=icons.external;
        foot.append(original);
      }
      drawer.replaceChildren(head,body,foot);
      if (!drawer.open) drawer.showModal();
    }
    async function renderCatalog() {
      title.textContent='StComp库';
      subtitle.hidden=false;
      actions.replaceChildren(button('编辑工程',guarded(renderProjects)));
      actions.firstChild.insertAdjacentHTML('afterbegin',icons.folder);
      setQuery('stcompProject',null);
      library=await call('catalog', selectedTopic ? {topic: selectedTopic.id} : {});
      const pinpoint = new URL(location.href).searchParams.get('serialItem');
      if (pinpoint && !library.items.some(item => item.id === pinpoint)) {
        try {
          const item = await call('get', {id: pinpoint});
          if (item && (!selectedTopic || item.topic === selectedTopic.id)) library.items.unshift(item);
        } catch (_error) {}
      }
      window.StudioSerial?.refresh();
      if (signal.aborted) return;
      const controls=node('div',undefined,'stcomp-row stcomp-toolbar');
      const searchBox=node('label',undefined,'stcomp-search');
      searchBox.innerHTML=icons.search;
      const search=node('input');
      search.type='search';
      search.placeholder='搜索语义、风格或模板名';
      search.setAttribute('aria-label',search.placeholder);
      searchBox.append(search);
      const score=select('最低评分',[['','全部评分'],['3','3 星以上'],['4','4 星以上'],['5','5 星']],'');
      const count=node('span','','stcomp-count');
      count.setAttribute('aria-live','polite');
      const grid=node('div',undefined,'stcomp-grid');
      const refresh=()=>{
        const term=search.value.toLocaleLowerCase().trim();
        const rows=library.items.filter(item=>(!selectedTopic || item.topic===selectedTopic.id) &&
          (!score.value || item.rating>=Number(score.value)) &&
          [item.title,item.manifest.description,...item.manifest.semantics,...item.manifest.themes].join(' ').toLocaleLowerCase().includes(term));
        count.textContent=rows.length+' 个模板';
        releaseVideos(grid);
        grid.replaceChildren(...(rows.length ? rows.map(renderCard) : [node('p','当前专题没有匹配的模板。','stcomp-meta')]));
      };
      score.addEventListener('change',refresh);
      search.addEventListener('input',refresh);
      controls.append(searchBox,score,count);
      showBody(controls,grid);
      announce('');
      refresh();
    }
    async function renderProjects() {
      const result=await call('project_list');
      title.textContent='StComp 编辑工程';
      subtitle.hidden=true;
      actions.replaceChildren(button('返回模板库',guarded(renderCatalog)));
      const list=node('div',undefined,'stcomp-grid');
      result.projects.forEach(row=>{
        const item=node('article',undefined,'stcomp-panel');
        item.dataset.serialCard = row.id;
        item.append(node('h3',row.title),node('p','修订 '+row.revision+' · '+new Date(row.updatedAt).toLocaleString(),'stcomp-meta'));
        item.append(button('打开',guarded(async()=>renderEditor(await call('project_get',{projectId:row.id})))));
        list.append(item);
      });
      showBody(result.projects.length?list:node('p','从模板库选择一个 StComp 开始编辑。'));
      announce('');
    }
    async function renderEditor(project, initial) {
      library ||= await call('catalog');
      setQuery('stcompProject',project.id);
      title.textContent=project.title;
      subtitle.hidden=true;
      const timeline=structuredClone(project.timeline);
      const assets={};
      let changed=false;
      let current=0;
      let selected=timeline.instances[0]?.id;
      const records=new Map(library.items.map(item=>[item.template.digest,item]));
      for (const derivative of project.derivatives || []) records.set(derivative.template.digest,derivative);
      for (const clip of timeline.instances) {
        if (!records.has(clip.template.digest)) {
          const archived=await call('search',{includeArchived:true});
          archived.items.forEach(item=>records.set(item.template.digest,item));
          break;
        }
      }
      actions.replaceChildren(button('模板库',guarded(async()=>{
        if (changed) await save();
        await renderCatalog();
      })));
      const layout=node('div',undefined,'stcomp-editor-grid');
      const left=node('section',undefined,'stcomp-panel');
      const right=node('section',undefined,'stcomp-panel');
      const preview=node('div',undefined,'stcomp-preview');
      if (initial) preview.append(video(initial.demoVideo,initial.keyframes[0]));
      const toolbar=node('div',undefined,'stcomp-row');
      const tracks=node('div',undefined,'stcomp-tracks');
      const scrub=node('input',undefined,'stcomp-scrub');
      scrub.type='range';scrub.min=0;scrub.max=timeline.durationFrames-1;scrub.value=0;
      scrub.setAttribute('aria-label','定位帧');
      const clock=node('span','0.00 秒','stcomp-meta');
      scrub.addEventListener('input',()=>{
        current=Number(scrub.value);
        clock.textContent=(current/timeline.fps).toFixed(2)+' 秒 · 帧 '+current;
        const player=preview.querySelector('video');
        if (player && Number.isFinite(player.duration)) player.currentTime=Math.min(player.duration,current/timeline.fps);
      });
      async function save() {
        if (!changed) return;
        announce('正在检查并保存…');
        project=await call('project_save',{projectId:project.id,expectedRevision:project.revision,timeline,assets});
        changed=false;
        announce('已保存修订 '+project.revision);
      }
      async function render(mode) {
        await save();
        announce(mode==='frame'?'正在渲染关键帧…':'正在导出视频…');
        const ticket=await call('project_render',{projectId:project.id,expectedRevision:project.revision,mode,frame:mode==='frame'?current:0});
        const result=await waitJob(ticket.jobId);
        if (!result) return;
        if (mode==='frame') {
          const img=node('img');img.src=result.url;img.alt='修订 '+result.revision+' 的第 '+current+' 帧';
          preview.replaceChildren(img);
        } else {
          const player=video(result.url);
          player.addEventListener('timeupdate',()=>{scrub.value=Math.min(Number(scrub.max),Math.round(player.currentTime*timeline.fps));});
          preview.replaceChildren(player);
          const download=link('下载 MP4',result.url);
          download.download='stcomp.mp4';
          preview.append(download);
        }
        announce('修订 '+result.revision+' 已渲染');
      }
      toolbar.append(clock,button('查看当前帧',guarded(()=>render('frame'))),
        button('保存',guarded(save)),button('导出 MP4',guarded(()=>render('video')),'stcomp-primary'));
      const mark=()=>{changed=true;announce('有未保存的编辑');};
      function drawTracks() {
        const maxTrack=Math.max(0,...timeline.instances.map(item=>item.track));
        tracks.replaceChildren();
        for(let track=0;track<=Math.min(64,maxTrack+1);track++){
          const lane=node('div',undefined,'stcomp-track');
          lane.setAttribute('aria-label','画面轨 '+track);
          lane.addEventListener('dragover',event=>event.preventDefault());
          lane.addEventListener('drop',event=>{
            event.preventDefault();
            const clip=timeline.instances.find(item=>item.id===event.dataTransfer.getData('text/plain'));
            if (!clip) return;
            if (track>0 && !records.get(clip.template.digest)?.manifest.overlay) {announce('该模板用于主画面轨',true);return;}
            const rect=lane.getBoundingClientRect();
            clip.startFrame=Math.max(0,Math.min(timeline.durationFrames-clip.durationFrames,Math.round((event.clientX-rect.left)/rect.width*timeline.durationFrames)));
            clip.track=track;clip.zIndex=track;selected=clip.id;
            mark();drawTracks();drawInspector();
          });
          for (const clip of timeline.instances.filter(item=>item.track===track)) {
            const label=records.get(clip.template.digest)?.title || clip.template.id;
            const el=button(label,()=>{selected=clip.id;drawTracks();drawInspector();},'stcomp-clip');
            el.draggable=true;
            el.addEventListener('dragstart',event=>event.dataTransfer.setData('text/plain',clip.id));
            el.setAttribute('aria-pressed',String(clip.id===selected));
            el.title=label+' · '+(clip.startFrame/timeline.fps).toFixed(2)+' 秒';
            el.style.left=100*clip.startFrame/timeline.durationFrames+'%';
            el.style.width=100*clip.durationFrames/timeline.durationFrames+'%';
            lane.append(el);
          }
          tracks.append(node('small','画面轨 '+track,'stcomp-meta'),lane);
        }
      }
      const number=(value,action,min,max)=>{
        const input=node('input');input.type='number';input.min=min;input.max=max;input.value=value;
        input.addEventListener('change',()=>{action(Number(input.value));mark();drawTracks();});
        return input;
      };
      async function attach(replace) {
        await save();
        announce('正在检查模板绑定…');
        const updated=await call('project_edit_template',{projectId:project.id,expectedRevision:project.revision,
          templateId:replacement.value,instanceId:replace?selected:undefined});
        await renderEditor(updated);
      }
      const replacement=select('选择模板',library.items.map(item=>[item.id,item.title]),library.items[0]?.id || '');
      function drawInspector() {
        const clip=timeline.instances.find(item=>item.id===selected);
        right.replaceChildren(node('h3','场景与全片设置'));
        const duration=number(timeline.durationFrames,value=>{
          timeline.durationFrames=value;scrub.max=value-1;
        },1,10000000);
        const options=node('div',undefined,'stcomp-row');
        options.append(replacement,button('替换当前场景',guarded(()=>attach(true))),
          button('追加场景',guarded(()=>attach(false))));
        right.append(field('全片帧数',duration),options);
        if (!clip) return;
        const record=records.get(clip.template.digest);
        if (!record) return;
        const m=record.manifest;
        const fields=node('div',undefined,'stcomp-fields');
        fields.append(field('入点（帧）',number(clip.startFrame,value=>clip.startFrame=value,0,timeline.durationFrames-1)),
          field('长度（帧）',number(clip.durationFrames,value=>clip.durationFrames=value,1,timeline.durationFrames)),
          field('轨道',number(clip.track,value=>{clip.track=value;clip.zIndex=value;},0,64)));
        for (const [key,schema] of Object.entries(record.contentSchema.properties)) {
          const el=node(schema.type==='array'?'textarea':'input');
          if (schema.type==='boolean') el.type='checkbox';
          if (['integer','number'].includes(schema.type)) el.type='number';
          if (schema.type==='boolean') el.checked=!!clip.content[key];
          else el.value=schema.type==='array'?JSON.stringify(clip.content[key] ?? []):clip.content[key] ?? '';
          if (schema.maxLength) el.maxLength=schema.maxLength;
          el.addEventListener('change',()=>{
            try{
              clip.content[key]=schema.type==='boolean'?el.checked:
                ['integer','number','array'].includes(schema.type)?JSON.parse(el.value):el.value;
              mark();
            }catch(error){announce('请检查 '+key+' 的输入格式',true);}
          });
          fields.append(field(schema.title || key,el));
        }
        for (const [key,slot] of Object.entries(m.media)) {
          const el=node('input');el.type='file';el.accept='image/*,video/*';el.multiple=true;
          el.addEventListener('change',guarded(async ()=>{
            const files=[...el.files];
            if (files.length<slot.min || files.length>slot.max) throw new Error(slot.label+' 需要 '+slot.min+'–'+slot.max+' 项素材');
            const media=[];
            for (const file of files) {
              announce('正在上传 '+file.name);
              const {identity,...binding}=await chooseFile(file);
              assets[binding.file]=identity;
              media.push(binding);
            }
            clip.media[key]=media;mark();drawInspector();
          }));
          fields.append(field(slot.label+' · 已绑定 '+(clip.media[key]?.length || 0),el));
        }
        for (const [key,color] of Object.entries(m.palette)) {
          const input=node('input');input.type='color';input.value=timeline.palette?.[key] || color.default;
          input.addEventListener('change',()=>{(timeline.palette ||= {})[key]=input.value;mark();});
          fields.append(field('全片配色 · '+color.label,input));
        }
        for (const [key,font] of Object.entries(m.fonts)) {
          const choices=[...new Set([font.default,...(font.allowed || [])])];
          const input=select(font.label,choices.map(value=>[value,value]),timeline.fonts?.[key] || font.default);
          input.addEventListener('change',()=>{(timeline.fonts ||= {})[key]=input.value;mark();});
          fields.append(field('全片字体 · '+font.label,input));
        }
        right.append(fields);
      }
      left.append(preview,scrub,toolbar,tracks);
      layout.append(left,right);
      showBody(layout);
      drawTracks();drawInspector();announce('');
    }
    const projectId=new URL(location.href).searchParams.get('stcompProject');
    try {
      if (projectId) await renderEditor(await call('project_get',{projectId}));
      else await renderCatalog();
    } catch(error) {
      if (!signal.aborted) announce(error.message,true);
    }
  }
  window.StudioStComp={mount,unmount};
})();
