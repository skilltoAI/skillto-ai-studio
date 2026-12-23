/* Local manuscript analysis and second-creation workspace. */
(() => {
  // Reuse the full table renderer in a manuscript, without a second app shell.
  if (new URL(location.href).searchParams.get('rewriteEmbed') === '1' && window.self !== window.top) {
    const root = document.documentElement;
    const frame = window.frameElement;
    root.classList.add('rewrite-table-embed');

    // Measure the content rather than the iframe viewport so filtering can shrink it too.
    const shell = document.querySelector('body > .app-shell');
    new ResizeObserver(([entry]) => {
      const height = Math.ceil(entry.borderBoxSize[0].blockSize);
      if (height !== frame.clientHeight) {
        frame.style.height = (height + frame.offsetHeight - frame.clientHeight) + 'px';
      }
    }).observe(shell, {box:'border-box'});

    document.addEventListener('beforetoggle', event => {
      if (event.target.tagName !== 'DIALOG' || event.newState !== 'open') return;
      const frameTop = frame.getBoundingClientRect().top + frame.clientTop;
      const navigationBottom = window.parent.document.querySelector('.workspace-nav')?.getBoundingClientRect().bottom ?? 0;
      const top = Math.max(0, navigationBottom - frameTop);
      const bottom = Math.min(frame.clientHeight, window.parent.innerHeight - frameTop);
      const height = Math.max(0, bottom - top);
      root.style.setProperty('--rewrite-dialog-top', top + 'px');
      root.style.setProperty('--rewrite-dialog-height', height + 'px');
    }, true);

    let pending=0, failed=false;
    const originalFetch=window.fetch.bind(window);
    window.fetch=async (...args)=>{
      const write=String(args[1]?.method||args[0]?.method||'GET').toUpperCase()!=='GET';
      if(write)pending++;
      try{const response=await originalFetch(...args);if(write){await response.clone().text();failed=!response.ok;}return response;}
      catch(e){if(write)failed=true;throw e;}finally{if(write)pending--;}
    };
    window.rewriteTableReadyToLeave=()=>{
      if(document.querySelector('#rowDialog[open],#tagsDialog[open],#assignDialog[open],#reviewDialog[open],#entityDialog[open]'))throw Error('请先保存或关闭表格中的编辑窗口');
      if(pending)throw Error('表格正在保存，请完成后切换');
      if(window.hasInlineNoteDraft?.())throw Error('表格意见尚未保存，请检查输入框下方的提示');
      if(failed || /保存失败|仅浏览器/.test(document.querySelector('#saveStatus')?.textContent||''))throw Error('表格保存尚未成功，请重试后切换');
    };
    window.addEventListener('beforeunload',event=>{try{window.rewriteTableReadyToLeave();}catch(_){event.preventDefault();event.returnValue='';}});
    return;
  }
  const names = {claims:'核心观点与主张', scenario:'领域与场景', counterintuitive:'反常识／反认知', value:'观众价值与门槛', traffic:'原视频为什么有流量', audience:'目标人群／痛点／利益点／低门槛话术', cases:'案例／Scene／截图', similar:'跨平台相似素材'};
  const platforms = {douyin:'抖音', xiaohongshu:'小红书', youtube:'YouTube', x:'X'};
  const keys = Object.keys(names);
  const manuscriptStatuses = {research:'研究中', draft:'二创草稿', reviewed:'已复核'};
  const directory = {open:false, query:'', hours:0, status:'', order:'newest'};
  let panel, data, selected, editing = false, versionTimer = null, versionDirty = false, versionSaving = Promise.resolve(), voicePollTimer = null, lineAnnotationsDraft = [], draftLines = [];
  const lineTags = {ip_voice:'IP口播', case:'案例', remotion:'Remotion'};
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const api = async body => {
    const response = await fetch('/api/rewrites?view=editor', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const value = await response.json();
    if (!response.ok) throw new Error(value.error || '保存失败');
    return value;
  };
  function notice(message, error = false) {
    const node = panel?.querySelector('.rewrite-notice');
    if (node) { node.textContent = message; node.classList.toggle('error', error); }
  }
  function selectedId() { return new URL(location.href).searchParams.get('manuscript'); }
  function adopt(item) {
    const index = data?.manuscripts?.findIndex(x => x.id === item.id) ?? -1;
    const previous = data?.manuscripts?.[index];
    if (index >= 0) data.manuscripts[index] = item;
    selected = item;
    if (previous?.updatedAt !== item.updatedAt) {
      panel?.querySelector('.rewrite-sidebar')?.dispatchEvent(new Event('rewrite-directory-change'));
    }
  }
  function setSelected(id) {
    const url = new URL(location.href);
    url.searchParams.delete('rewriteTab');
    if (id) url.searchParams.set('manuscript', id); else url.searchParams.delete('manuscript');
    history.pushState(null, '', url);
  }
  const blank = () => ({title:'', status:'research', sourceUrl:'', transcriptUrl:'', transcript:'', videoDurationSeconds:null, sourceAuthor:'', sourcePublishedAt:'', sourceNotes:'',
    sections:Object.fromEntries(keys.map(k => [k,{text:'',score:null,scoreNote:''}])), assets:[],
    similar:Object.fromEntries(Object.keys(platforms).map(k => [k,[]])), secondCreation:''});
  async function load() {
    const response = await fetch('/api/rewrites?view=editor');
    const value = await response.json();
    if (!response.ok) throw new Error(value.error || '载入失败');
    if (panel?.dataset.view !== 'rewrites') return;
    data = value;
    selected = data.manuscripts.find(x => x.id === selectedId()) ||
      [...data.manuscripts].sort((a, b) => compareDirectoryTimes(manuscriptTime(a), manuscriptTime(b), 'newest'))[0] || null;
    render();
  }
  function manuscriptTime(item) {
    const modified = Date.parse(item.updatedAt);
    return Number.isFinite(modified) ? modified : Date.parse(item.createdAt);
  }
  function compareDirectoryTimes(a, b, order) {
    if (!Number.isFinite(a)) return Number.isFinite(b) ? 1 : 0;
    if (!Number.isFinite(b)) return -1;
    return order === 'oldest' ? a - b : b - a;
  }
  function directoryResults() {
    const words = directory.query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const filtering = Boolean(words.length || directory.hours || directory.status);
    const cutoff = Date.now() - directory.hours * 3_600_000;
    const sort = entries => directory.order === 'directory' ? entries :
      entries.sort((a, b) => compareDirectoryTimes(a.time, b.time, directory.order));
    const byProject = new Map();
    for (const item of data.manuscripts) {
      if (!byProject.has(item.projectId)) byProject.set(item.projectId, []);
      byProject.get(item.projectId).push({item, time:manuscriptTime(item)});
    }
    let count = 0;
    const bases = data.knowledgeBases.map(kb => {
      const projects = sort(kb.projects.map(project => {
        const items = sort((byProject.get(project.id) || []).filter(({item, time}) => {
          if (directory.hours && !(time >= cutoff)) return false;
          if (directory.status && item.status !== directory.status) return false;
          const searchable = [kb.name, project.name, item.title, item.sourceAuthor, item.serial].join(' ').toLocaleLowerCase();
          return words.every(word => searchable.includes(word));
        }));
        count += items.length;
        return {project, items, time:items[0]?.time};
      }).filter(({items}) => !filtering || items.length));
      return {kb, projects, time:projects[0]?.time};
    }).filter(({projects}) => !filtering || projects.length);
    return {bases:sort(bases), count, filtering};
  }
  const directoryDate = new Intl.DateTimeFormat('zh-CN', {year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', hour12:false});
  function tree(bases) {
    return bases.map(({kb, projects}) => '<details open><summary><span>'+esc(kb.name)+'</span><button data-kind="kb" data-op="rename" data-id="'+esc(kb.id)+'" aria-label="重命名知识库">✎</button><button data-kind="kb" data-op="delete" data-id="'+esc(kb.id)+'" aria-label="删除知识库">×</button></summary>'+
      projects.map(({project, items}) => '<details open><summary><span>'+esc(project.name)+'</span><button data-kind="project" data-op="rename" data-kb="'+esc(kb.id)+'" data-id="'+esc(project.id)+'" aria-label="重命名项目">✎</button><button data-kind="project" data-op="delete" data-kb="'+esc(kb.id)+'" data-id="'+esc(project.id)+'" aria-label="删除项目">×</button></summary><div class="rewrite-tree-items">'+
        items.map(({item, time}) => '<button type="button"'+(item.id === selected?.id?' class="active" aria-current="true"':'')+' data-manuscript="'+esc(item.id)+'">'+esc(item.title)+(Number.isFinite(time)?'<small>'+esc(directoryDate.format(time))+'</small>':'')+'</button>').join('')+
        '</div><button class="rewrite-tree-add" data-add="manuscript" data-kb="'+esc(kb.id)+'" data-project="'+esc(project.id)+'">＋ 新建稿件</button></details>').join('')+
      '<button class="rewrite-tree-add" data-add="project" data-kb="'+esc(kb.id)+'">＋ 新建项目</button></details>').join('');
  }
  function directoryControls() {
    return `<div class="rewrite-directory-heading"><h1>稿件目录</h1><button type="button" class="rewrite-directory-filter" aria-label="筛选稿件目录" aria-expanded="false" aria-controls="rewrite-directory-controls" title="筛选稿件目录">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16l-6 7v5l-4 2v-7z"/></svg>筛选</button></div>
      <div id="rewrite-directory-controls" class="rewrite-directory-controls" role="group" aria-label="筛选稿件目录" hidden>
        <input type="search" data-directory="query" placeholder="搜索标题、作者或编号" aria-label="搜索稿件" aria-controls="rewrite-directory-tree">
        <div class="rewrite-directory-options">
          <select data-directory="hours" aria-label="最近修改范围" aria-controls="rewrite-directory-tree"><option value="0">修改不限</option><option value="1">近 1 小时</option><option value="8">近 8 小时</option><option value="24">近 1 天</option><option value="72">近 3 天</option><option value="168">近 7 天</option><option value="720">近 30 天</option></select>
          <select data-directory="status" aria-label="稿件状态" aria-controls="rewrite-directory-tree"><option value="">全部状态</option>${Object.entries(manuscriptStatuses).map(([value,label])=>`<option value="${value}">${label}</option>`).join('')}</select>
        </div>
        <select data-directory="order" aria-label="目录排序" aria-controls="rewrite-directory-tree"><option value="newest">最近修改 ↓</option><option value="oldest">最早修改 ↑</option><option value="directory">目录顺序</option></select>
        <div class="rewrite-directory-summary"><span role="status"></span><button type="button" data-directory-reset>清除</button></div>
      </div>`;
  }
  function bindDirectory(sidebar) {
    const toggle = sidebar.querySelector('.rewrite-directory-filter');
    const controls = sidebar.querySelector('.rewrite-directory-controls');
    const nav = sidebar.querySelector('nav');
    const search = controls.querySelector('[type="search"]');
    const fields = [...controls.querySelectorAll('[data-directory]')];
    function setFilterOpen(open) {
      directory.open = open;
      controls.hidden = !open;
      toggle.setAttribute('aria-expanded', String(open));
    }
    function drawTree() {
      const {bases, count, filtering} = directoryResults();
      const closed = new Set([...nav.querySelectorAll('details:not([open])')].map(node => node.querySelector('[data-id]')?.dataset.id));
      nav.innerHTML = filtering && !count ? '<p class="rewrite-muted">没有符合条件的稿件</p>' : tree(bases);
      if (!filtering) {
        for (const node of nav.querySelectorAll('details')) {
          if (closed.has(node.querySelector('[data-id]')?.dataset.id)) node.open = false;
        }
      }
      controls.querySelector('[role="status"]').textContent = count+' 篇稿件';
      toggle.classList.toggle('has-filter', filtering || directory.order !== 'newest');
    }
    sidebar.addEventListener('rewrite-directory-change', () => {
      if (!nav.contains(document.activeElement)) drawTree();
    });
    function updateFields() {
      for (const field of fields) field.value = directory[field.dataset.directory];
    }
    toggle.onclick = () => {
      setFilterOpen(!directory.open);
      if (directory.open) search.focus();
    };
    controls.addEventListener('keydown', event => {
      if (event.key !== 'Escape' || event.isComposing) return;
      event.preventDefault();
      setFilterOpen(false);
      toggle.focus();
    });
    for (const field of fields) {
      field.addEventListener(field === search ? 'input' : 'change', () => {
        const key = field.dataset.directory;
        directory[key] = key === 'hours' ? Number(field.value) : field.value;
        drawTree();
      });
    }
    controls.querySelector('[data-directory-reset]').onclick = () => {
      Object.assign(directory, {query:'', hours:0, status:'', order:'newest'});
      updateFields();
      drawTree();
      search.focus();
    };
    sidebar.onclick = async event => {
      const button = event.target.closest('button');
      if (button?.dataset.manuscript) {
        try {
          await flushVersion();
          selected = data.manuscripts.find(x => x.id === button.dataset.manuscript);
          editing = false;
          setSelected(selected.id);
          render();
        } catch (error) {notice(error.message, true);}
      } else if (button?.dataset.op) {
        event.preventDefault();
        hierarchy(button.dataset);
      } else if (button?.dataset.add) {
        add(button.dataset);
      }
    };
    updateFields();
    setFilterOpen(directory.open);
    drawTree();
  }
  function hearts(key, section) {
    return '<div class="rewrite-rating" role="group" aria-label="'+esc(names[key])+'人工评分">'+
      [1,2,3,4,5].map(n => '<button type="button" data-rate="'+key+'" data-score="'+n+'" class="'+(n <= (section.score || 0) ? 'filled':'')+'" title="'+n+' 颗心" aria-label="'+n+' 颗心" aria-pressed="'+(section.score === n)+'">♥</button>').join('')+
      '<button type="button" class="rewrite-clear-rate" data-rate="'+key+'" data-score="" title="清除评分">清除</button>'+
      '<span>'+(section.score ? section.score+'/5 · 人工评分':'未评分')+'</span></div>';
  }
  function lines(text) {
    return (text || '').split('\n').filter(x => x.trim()).map(x => '<li>'+esc(x.replace(/^[-•\d.、 ]+/,''))+'</li>').join('') || '<li class="rewrite-muted">待补充</li>';
  }
  function assetCards() {
    return (selected.assets || []).map(item => '<a class="rewrite-asset" href="'+esc(item.url)+'" target="_blank" rel="noopener noreferrer">'+
      (item.url.match(/\.(png|jpe?g|webp)(\?|$)/i) ? '<img src="'+esc(item.url)+'" alt="'+esc(item.label)+'" loading="lazy">' : '')+
      '<span>'+esc(item.label)+'</span><small>'+esc(item.note)+'</small></a>').join('');
  }
  function similarCards() {
    return Object.entries(platforms).map(([key,label]) => '<div class="rewrite-platform"><h4>'+label+'</h4>'+
      ((selected.similar?.[key] || []).length ? selected.similar[key].map(item => '<article><a href="'+esc(item.url)+'" target="_blank" rel="noopener noreferrer">'+esc(item.title || item.url)+'</a><p>'+esc(item.point)+'</p><small>'+esc(item.evidence)+'</small></article>').join('') : '<p class="rewrite-muted">暂无可核实的原帖；爆款数据待核实。</p>')+'</div>').join('');
  }
  function activeVersion() {
    return selected?.transcriptVersions?.find(item => item.id === selected.activeTranscriptVersionId) || selected?.transcriptVersions?.[0];
  }
  function renderPlot(root, raw) {
    root.className = 'rewrite-plot';
    if (!raw) {
      root.textContent = '当前稿件暂无剧情分场数据。完成原片剧情分析后，可在这里查看分场评分、视频和高光。';
      return;
    }
    const dims = ['悬念','反常识','快节奏','舒缓节奏','冲突','利害','共情','推进','兑现','视效'];
    const validId = id => typeof id === 'string' && /^[a-f0-9]{32}$/.test(id);
    let rows, highlights;
    try {
      ({rows, highlights} = JSON.parse(raw));
      if (!Array.isArray(rows) || !rows.length || !rows.every(r =>
        Number.isFinite(r.a) && Number.isFinite(r.b) && r.a >= 0 && r.b > r.a &&
        validId(r.image) && validId(r.video) && Array.isArray(r.sc) && r.sc.length === dims.length &&
        r.sc.every(x => Number.isInteger(x) && x >= 1 && x <= 5)) ||
        !Array.isArray(highlights) || !highlights.every(h => Array.isArray(h) && Number.isInteger(h[0]) && rows[h[0]]))
        throw Error();
    } catch {
      root.textContent = '剧情分场数据格式不完整，请检查时间、媒体编号和十项评分。';
      return;
    }
    const media = id => '/STASS/api/v1/media/' + id;
    const time = t => [Math.floor(t/60), Math.floor(t%60)].map(x => String(x).padStart(2,'0')).join(':');
    const total = r => ((r.sc.reduce((a,b)=>a+b) - Math.min(r.sc[2],r.sc[3])) * 100 / 45).toFixed(1);
    const names = ['总分', ...dims];
    const values = rows.map(r => [total(r), ...r.sc]);
    const duration = Math.max(...rows.map(r => r.b));
    const x = t => 104 + t / duration * 760;
    const center = r => x((r.a+r.b)/2);
    const find = selector => root.querySelector(selector);
    root.innerHTML = `
      <div class="plot-tools"><div role="tablist" aria-label="分场评分">
        <button role="tab" aria-selected="true">同轴折线图</button>
        <button role="tab" aria-selected="false">评分矩阵</button>
      </div><small>${rows.length} 场 · ${time(duration)}　悬停看剧情亮点，点击固定，拖动标题栏移位</small></div>
      <div class="plot-layout">
        <div class="plot-scene">
          <div class="plot-tools"><strong></strong><div><button>上一场</button> <button>下一场</button></div></div>
          <h3></h3><video muted controls playsinline preload="metadata"></video>
          <details><summary>查看关键帧</summary><img alt="本场关键帧"></details>
          <blockquote></blockquote><b>剧情与台词</b><p></p><b>画面设计</b><p></p>
        </div>
        <div class="plot-scores"><div role="tabpanel" class="plot-lines"></div>
          <div role="tabpanel" class="plot-grid" hidden></div>
          <small>各项 1–5 分，快节奏和舒缓节奏取较高项计入总分，九项合计折算为百分制。AI 内容评分不能推算实际完播率。视频为无声片段。</small>
        </div>
      </div>
      <h3>AI 高光分析</h3><div class="plot-high"></div>
      <aside hidden popover="manual" class="plot-preview" role="dialog" aria-label="分场预览">
        <div class="plot-handle" title="拖动标题栏，自动记住位置"><strong></strong>
          <button data-reset>重置位置</button><button data-close aria-label="关闭预览">✕</button></div>
        <div class="plot-scroll">
          <div class="plot-pair"><img alt="分场截图"><video muted playsinline controls preload="none"></video></div>
          <blockquote></blockquote><b>剧情完备亮点</b><small class="plot-disclaimer">AI 内容分析 · 对完播率和互动率的影响为推断，未经后台数据验证</small><div class="plot-reasons"></div>
          <details><summary>剧情与画面分析</summary><p></p><p></p></details>
        </div>
      </aside>`;
    const grid = find('.plot-grid'), lines = find('.plot-lines'), scene = find('.plot-scene'), pop = find('aside');
    const tabs = [...root.querySelectorAll('[role=tab]')];
    const tracks = ['综合评分', ...dims];
    const palette = ['#17634f','#4266ae','#7255ab','#bf6441','#30877e','#ae5366','#ac7132','#a15581','#4176a0','#367a61','#6462ac'];
    const axis = Array.from({length:5}, (_,i) => '<span>'+time(duration*i/4)+'</span>').join('');
    lines.innerHTML = '<div class="plot-axis"><b>时间轴</b><div>'+axis+'</div></div>' +
      tracks.map((name,k)=>{
        const points = rows.map((r,i)=>[center(r)-104, k ? 44-(values[i][k]-1)*10 : 96-values[i][k]*.92]);
        const height = k ? 48 : 100;
        const area = k ? '' : `<defs><linearGradient id="plot-wash" x1="0" x2="0" y1="0" y2="1">
          <stop stop-color="currentColor" stop-opacity=".18"/><stop offset="1" stop-color="currentColor" stop-opacity=".015"/>
          </linearGradient></defs><polygon fill="url(#plot-wash)" points="${points[0][0]},100 ${points.join(' ')} ${points.at(-1)[0]},100"/>`;
        return `<div class="plot-track" data-track="${k}" style="--ink:${palette[k]}">
          <div><span>${name}</span><b data-score></b><small>/ ${k?5:100}</small></div>
          <div class="plot-spark"><svg viewBox="0 0 760 ${height}" preserveAspectRatio="none" aria-hidden="true">
          ${area}<polyline points="${points.join(' ')}" fill="none" stroke="currentColor" vector-effect="non-scaling-stroke"
          stroke-linejoin="round" stroke-linecap="round" stroke-width="${k?1.65:2.3}"/></svg>
          <i></i></div></div>`;
      }).join('');
    const lanes = [...lines.querySelectorAll('.plot-track')];
    const marks = lanes.map(lane=>[lane.querySelector('b'),lane.querySelector('i')]);

    grid.innerHTML = '<table><thead><tr><th>场次</th>'+ names.map(n=>'<th>'+n+'</th>').join('')+
      '</tr></thead><tbody>'+rows.map((r,i)=>`<tr tabindex="0"><td>${time(r.a)}　${esc(r.name)}</td>`+
        values[i].map((v,k)=>`<td style="background:rgba(32,115,78,${k?v*.09:.06})">${v}</td>`).join('')+'</tr>').join('')+'</tbody></table>';
    const trs = [...grid.querySelectorAll('tbody tr')];
    let current = 0, pinned = false, timer, previewIndex = -1;
    function mark(i,k=-1) {
      lines.style.setProperty('--x', (center(rows[i])-104)/7.6+'%');
      marks.forEach(([score,dot],n)=>{
        const v=values[i][n];
        score.textContent=v;
        dot.style.top=(16+68*(n?(44-(v-1)*10)/48:(96-v*.92)/100))+'%';
        lanes[n].classList.toggle('is-focus',n===k);
      });
    }
    function close() {
      clearTimeout(timer);
      pinned = false;
      pending='';
      observer.disconnect();
      window.removeEventListener('resize',fit);
      if (!pop.hidden) pop.hidePopover?.();
      pop.hidden = true;
      pop.querySelector('video').pause();
      mark(current);
    }
    function fill(box,i) {
      const r = rows[i], video = box.querySelector('video');
      box.querySelector('strong').textContent = time(r.a)+' – '+time(r.b)+' · '+total(r)+' 分'+(box===pop?'　'+r.name:'');
      box.querySelector('img').src = video.poster = media(r.image);
      video.src = media(r.video);
      box.querySelector('blockquote').textContent = r.quote || '本场无台词摘录';
      const ps = box.querySelectorAll('p');
      ps[0].textContent = r.why;
      ps[1].textContent = [r.vis,r.idea].filter(Boolean).join('。');
    }
    function align() {
      if (!grid.hidden) grid.scrollTop += trs[current].getBoundingClientRect().top-grid.getBoundingClientRect().top-grid.clientHeight*.4;
    }
    function select(i) {
      if (!rows[i]) return;
      current = i;
      close();
      fill(scene,i);
      scene.querySelector('h3').textContent = '第 '+(i+1)+' 场　'+rows[i].name;
      scene.querySelectorAll('button').forEach((b,k)=>b.disabled=!rows[i+(k?1:-1)]);
      trs.forEach((tr,k)=>tr.classList.toggle('is-current',k===i));
      align();
    }
    const positionKey = 'studio.rewrites.plot.preview.position';
    const handle = pop.querySelector('.plot-handle');
    const notes = pop.querySelector('.plot-reasons');
    let stored, drag, active = -1, pending = '';
    try { stored = JSON.parse(localStorage.getItem(positionKey)); } catch {}
    function place(left=stored?.left, top=stored?.top) {
      const size = pop.getBoundingClientRect();
      const clamp = (n,max)=>Math.max(8,Math.min(n,max-8));
      pop.style.left = clamp(Number.isFinite(left)?left:18,innerWidth-size.width)+'px';
      pop.style.top = clamp(Number.isFinite(top)?top:80,innerHeight-size.height)+'px';
    }
    handle.onpointerdown = e=>{
      if (e.button!==0 || e.target.closest('button')) return;
      const box = pop.getBoundingClientRect();
      drag = [e.clientX-box.left,e.clientY-box.top];
      pinned = true;
      handle.setPointerCapture(e.pointerId);
    };
    handle.onpointermove = e=>{
      if (drag) place(e.clientX-drag[0],e.clientY-drag[1]);
    };
    handle.onlostpointercapture = ()=>{
      if (!drag) return;
      drag=null;
      stored={left:parseFloat(pop.style.left),top:parseFloat(pop.style.top)};
      try { localStorage.setItem(positionKey,JSON.stringify(stored)); } catch {}
    };
    handle.querySelector('[data-reset]').onclick=()=>{
      stored=null;
      try { localStorage.removeItem(positionKey); } catch {}
      place();
    };
    function fit() { if (!drag && !pop.hidden) place(); }
    const observer = new ResizeObserver(fit);
    function explain(r,k) {
      const grade = r.sc[k];
      const reason = r.reasons?.[k];
      if (typeof reason==='string' && reason.trim()) return reason;
      const focus = ['后续答案仍有多少留白','预期与结果之间的落差','短时间内的行动与转折','停顿和情绪铺垫','两种目标的对抗','选择带来的损失','人物感受的传递','关系或目标的变化','前文伏笔的回应','画面对剧情的补充'][k];
      const evidence = k===9 || k===2 || k===3 ? r.idea : r.why;
      return focus+(grade<3?'较弱':grade===3?'有一定体现':'突出')+'。'+(evidence||r.name);
    }
    function preview(i,lock,k) {
      clearTimeout(timer);
      pending='';
      if (pinned && !lock) return;
      if (lock) { select(i); pinned = true; }
      mark(i,k);
      const r=rows[i];
      if (previewIndex!==i) fill(pop,i);
      if (previewIndex!==i || active!==k) {
        const order=dims.map((_,n)=>n).filter(n=>r.sc[n]>=4 || n===k-1)
          .sort((a,b)=>a===k-1?-1:b===k-1?1:r.sc[b]-r.sc[a]);
        notes.innerHTML=order.map(n=>`<div class="${n===k-1?'is-focus':''}" style="--ink:${palette[n+1]}">
          <b>${dims[n]}　${r.sc[n]}/5</b><span>${esc(explain(r,n)).split('\n').join('<br>')}</span></div>`).join('') ||
          '<small>这一场没有达到 4 分的维度，悬停单项可查看剧情分析。</small>';
        pop.querySelector('.plot-scroll').scrollTop=0;
        previewIndex=i;
        active=k;
      }
      if (pop.hidden) {
        pop.hidden=false;
        pop.showPopover?.();
        place();
        window.addEventListener('resize',fit);
        observer.observe(pop);
      }
    }
    function leave() {
      clearTimeout(timer);
      pending='';
      if (!pinned) timer=setTimeout(close,480);
    }
    function bind(el,locate) {
      el.onpointermove = e => {
        if (pinned || e.pointerType==='touch') return;
        const [i,k]=locate(e);
        const key=i+':'+k;
        if (pending===key) return;
        pending=key;
        mark(i,k);
        clearTimeout(timer);
        timer=setTimeout(()=>preview(i,false,k),100);
      };
      el.onpointerleave = leave;
      el.onclick = e => {
        const [i,k]=locate(e);
        preview(i,true,k);
      };
    }
    lanes.forEach((lane,k)=>bind(lane,e=>{
      const box = lane.lastElementChild.getBoundingClientRect();
      if (e.clientX<box.left) return [current,k];
      const px = 104+(e.clientX-box.left)*760/box.width;
      return [rows.reduce((best,r,i)=>Math.abs(center(r)-px)<Math.abs(center(rows[best])-px)?i:best,0),k];
    }));
    trs.forEach((tr,i)=>{
      bind(tr,e=>[i,Math.max(0,(e.target.closest('td')?.cellIndex||0)-1)]);
      tr.onkeydown=e=>{if(e.key==='Enter') preview(i,true,0);};
    });
    pop.onpointerenter=()=>clearTimeout(timer);
    pop.onpointerleave=leave;
    pop.querySelector('[data-close]').onclick=close;

    pop.querySelector('video').onplay=()=>{pinned=true;scene.querySelector('video').pause();};
    root.onkeydown=e=>{if(e.key==='Escape')close();};
    root.onpointerdown=e=>{if(!pop.contains(e.target))close();};
    scene.querySelectorAll('button').forEach((b,k)=>b.onclick=()=>select(current+(k?1:-1)));
    tabs.forEach((b,k)=>{
      b.onclick=()=>{
        close();
        lines.hidden=!!k;
        grid.hidden=!k;
        tabs.forEach(t=>t.setAttribute('aria-selected',String(t===b)));
        align();
      };
      b.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){tabs[1-k].focus();tabs[1-k].click();}};
    });
    for (const [i,title,reason] of highlights) {
      const b = document.createElement('button');
      b.innerHTML = `<img loading="lazy" alt="" src="${media(rows[i].image)}"><small>${time(rows[i].a)} · ${total(rows[i])} 分</small><b>${esc(title)}</b><span>${esc(reason)}</span>`;
      b.onclick=()=>{select(i);scene.scrollIntoView({block:'nearest'});};
      find('.plot-high').append(b);
    }
    select(0);
    return ()=>{close();scene.querySelector('video').pause();};
  }


  const analysisLabels = {manuscriptAnalysis:'原文亮度', keyframeAnalysis:'原视效亮点'};
  const analysisDrafts = new Map();
  let analysisSaving = Promise.resolve();
  const safeAnalysisUrl = value => /^(https?:\/\/[^\s]+|\/assets\/rewrite-case\/[^\s]+)$/.test(value) ? value : '';
  function analysisInline(value) {
    // Escape every source fragment; only explicit HTTP(S)/case-asset links survive.
    const source=String(value), pattern=/\[([^\]\n]+)\]\(([^\s)]+)\)/g;
    let html='',start=0,match;
    while((match=pattern.exec(source))) {
      html+=esc(source.slice(start,match.index));
      const url=safeAnalysisUrl(match[2]);
      html+=url?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(match[1])+'</a>':esc(match[0]);
      start=pattern.lastIndex;
    }
    return (html+esc(source.slice(start))).replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>');
  }
  function analysisMarkdown(text, ratings) {
    const source=(text||'').split(/\r?\n/), out=[];
    const cells=line=>line.trim().replace(/^\||\|$/g,'').split('|').map(x=>x.trim());
    const separator=line=>/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line||'');
    for(let i=0;i<source.length;i++) {
      const line=source[i].trim();if(!line)continue;
      if(line.includes('|') && separator(source[i+1])) {
        const head=cells(line);i+=2;const rows=[];
        while(i<source.length && source[i].trim().startsWith('|')){rows.push(cells(source[i]));i++;}i--;
        const rateable=ratings && head[0]==='亮点编号' && head[1]==='口播原句';
        const headings=head.map(x=>'<th scope="col">'+analysisInline(x)+'</th>').join('');
        const ratingHeading=rateable?'<th scope="col" class="rewrite-highlight-rating">人工评分</th>':'';
        const body=rows.map(row=>{
          const content=head.map((_,j)=>'<td>'+analysisInline(row[j]||'')+'</td>').join('');
          let ratingCell='';
          if(rateable) {
            ratingCell='<td class="rewrite-highlight-rating">';
            if(/^H[0-9]{2,6}$/.test(row[0]) && row[1]) {
              const stars=[1,2,3,4,5].map(n=>'<button type="button" data-star="'+n+'"></button>').join('');
              ratingCell+='<div role="group" aria-label="亮点 '+row[0]+' 的人工评分" data-highlight="'+row[0]+'">'+stars+'</div>';
            }
            ratingCell+='</td>';
          }
          return '<tr>'+content+ratingCell+'</tr>';
        }).join('');
        out.push('<div class="rewrite-analysis-table-scroll" tabindex="0" aria-label="分析表格，可横向滚动"><table><thead><tr>'+headings+ratingHeading+'</tr></thead><tbody>'+body+'</tbody></table></div>');
      } else if(/^#{1,4}\s/.test(line)) {
        const level=Math.min(4,line.match(/^#+/)[0].length+1);
        out.push('<h'+level+'>'+analysisInline(line.replace(/^#+\s+/,''))+'</h'+level+'>');
      } else if(/^[-*]\s/.test(line)) {
        const items=[line.slice(2)];while(/^\s*[-*]\s/.test(source[i+1]||''))items.push(source[++i].trim().slice(2));
        out.push('<ul>'+items.map(x=>'<li>'+analysisInline(x)+'</li>').join('')+'</ul>');
      } else out.push('<p>'+analysisInline(line)+'</p>');
    }
    return out.join('')||'<p class="rewrite-muted">尚未填写。点击“编辑分析”补充原文证据、分析表格与结论。</p>';
  }
  function analysisDraft(key) {
    const id=selected.id+':'+key;
    const existing=analysisDrafts.get(id);
    if(!existing || (!existing.dirty && existing.revision!==(selected[key]?.revision||0))) {
      const saved=selected[key]||{};
      analysisDrafts.set(id,{manuscriptId:selected.id,key,text:saved.text||'',revision:saved.revision||0,dirty:false,editing:existing?.editing||false});
    }
    return analysisDrafts.get(id);
  }
  function analysisStatus(key,message) {
    const node=panel?.querySelector('[data-analysis-status="'+key+'"]');if(node)node.textContent=message;
  }
  function showAnalysis(body, key, text) {
    const ratings=key==='manuscriptAnalysis' ? selected[key]?.highlightRatings||{} : null;
    body.innerHTML=analysisMarkdown(text,ratings);
    for(const group of body.querySelectorAll('[data-highlight]')) {
      const id=selected.id, highlightId=group.dataset.highlight, draft=analysisDraft(key);
      const buttons=[...group.querySelectorAll('button')];
      let rating=ratings[highlightId]||null, saving=false;
      function paint() {
        for(const button of buttons) {
          const stars=Number(button.dataset.star), pressed=rating===stars;
          button.textContent=stars<=rating?'★':'☆';
          button.setAttribute('aria-pressed',String(pressed));
          button.setAttribute('aria-label',pressed?stars+' 星（再次点击清除）':'评 '+stars+' 星');
          button.title=button.getAttribute('aria-label');
        }
      }
      paint();
      group.onclick=event=>{
        const button=event.target.closest('button[data-star]');
        if(!button || saving)return;
        const stars=Number(button.dataset.star);
        const next=stars===rating?null:stars;
        saving=true;
        group.setAttribute('aria-busy','true');
        analysisSaving=analysisSaving.catch(()=>{}).then(async()=>{
          if(!body.isConnected || !group.isConnected || selected?.id!==id)return;
          analysisStatus(key,'正在保存评分…');
          const item=await api({action:'rate_analysis_highlight',id,highlightId,rating:next,expectedRevision:draft.revision});
          draft.revision=item[key].revision;
          if(selected?.id!==id)return;
          adopt(item);
          rating=item[key].highlightRatings?.[highlightId]||null;
          paint();
          analysisStatus(key,draft.dirty?'评分已保存 · 有未保存的分析修改':rating?'已保存 '+rating+' 星':'已清除评分');
        }).catch(error=>{
          if(selected?.id===id)analysisStatus(key,'评分保存失败：'+error.message);
        }).finally(()=>{
          saving=false;
          group.removeAttribute('aria-busy');
        });
      };
    }
  }
  async function flushAnalysis() {
    const manuscriptId=selected?.id;if(!manuscriptId)return;
    analysisSaving=analysisSaving.catch(()=>{}).then(async()=>{
      for(const key of Object.keys(analysisLabels)) {
        const draft=analysisDrafts.get(manuscriptId+':'+key);if(!draft?.dirty)continue;
        const text=draft.text;
        analysisStatus(key,'保存中…');
        try {
          const item=await api({action:'save_analysis',id:manuscriptId,analysisKey:key,text,expectedRevision:draft.revision});
          draft.revision=item[key].revision;draft.dirty=draft.text!==text;
          if(selected?.id===manuscriptId) {
            adopt(item);analysisStatus(key,draft.dirty?'有未保存修改':'已保存到磁盘');
            const body=panel.querySelector('[data-analysis-body="'+key+'"]');if(body)showAnalysis(body,key,item[key].text);
          }
        } catch(error) {analysisStatus(key,'保存失败，草稿已保留：'+error.message);throw error;}
      }
    });
    return analysisSaving;
  }

  const storyboardDrafts=new Map();
  function versionButtons(board,label) {
    return '<div class="rewrite-version-tabs rewrite-board-version-tabs" role="group" aria-label="'+esc(label)+'版本">'+board.versions.map(v=>'<button type="button" data-board-version="'+esc(v.id)+'" class="'+(v.id===board.activeVersionId?'active':'')+'" aria-pressed="'+(v.id===board.activeVersionId)+'" title="'+esc(v.label)+'">'+esc(v.id.toUpperCase())+'</button>').join('')+'</div>';
  }
  function bindVersionButtons(section,choose) {
    const buttons=[...section.querySelectorAll('[data-board-version]')];
    buttons.forEach((button,index)=>{
      button.onclick=()=>choose(button.dataset.boardVersion);
      button.onkeydown=event=>{
        let next;if(event.key==='ArrowRight')next=(index+1)%buttons.length;if(event.key==='ArrowLeft')next=(index+buttons.length-1)%buttons.length;if(event.key==='Home')next=0;if(event.key==='End')next=buttons.length-1;
        if(next!==undefined){event.preventDefault();buttons[next].focus();buttons[next].click();}
      };
    });
  }
  function checkMotionTable(flush = false) {
    if (panel?.querySelector('.rewrite-final-film[data-uploading]')) {
      throw Error('最终完整视频正在上传，请等待上传完成');
    }
    const frame=panel?.querySelector('.rewrite-motion-table');
    if (!frame) return;
    let readyToLeave;
    try { readyToLeave = frame.contentWindow?.rewriteTableReadyToLeave; }
    catch (error) {
      if (error.name !== 'SecurityError') throw error;
      if (frame.dataset.tableLoaded) throw new Error('分镜表连接已中断，请检查未保存内容');
      return;
    }
    if (typeof readyToLeave === 'function') {
      frame.dataset.tableLoaded = '1';
      if (flush && frame.contentWindow.flushDirectNotes) return frame.contentWindow.flushDirectNotes().then(readyToLeave);
      readyToLeave();
    }
  }
  function storyboardStart(table, rowId) {
    const time = value => {
      const text = String(value ?? '').trim();
      return /^\d+(?::\d+){0,2}(?:\.\d+)?$/.test(text)
        ? text.split(':').reduce((total, part) => total * 60 + Number(part), 0) : NaN;
    };
    const range = value => String(value ?? '').match(/([\d:.]+)\s*[–—~至-]\s*([\d:.]+)/);
    const timelineFields = table.fields.filter(field =>
      /^(globalTime|timelineTime)$/i.test(field.name) || /新时间|成片时间|全片时间/.test(field.label));
    let elapsed = 0;
    for (const row of table.rows) {
      const fields = row.fields;
      const filmRange = timelineFields.map(field => range(fields[field.name])).find(Boolean)
        || (/^\s*\d/.test(fields.time ?? '') ? range(fields.time) : null);
      const explicit = time(filmRange?.[1] ?? fields.startTime);
      const local = [fields.aRollTimecode, fields.bRollTimecode].flatMap(value =>
        String(value ?? '').split('\n').filter(line => line.startsWith('镜内'))
          .map(range).filter(Boolean).map(m => time(m[2])));
      const material = range(fields.time);
      if (material) local.push(time(material[2]) - time(material[1]));
      const duration = Math.max(0, ...local.filter(Number.isFinite));
      const end = time(filmRange?.[2] ?? fields.endTime);
      const start = Number.isFinite(explicit) ? explicit : duration > 0 ? elapsed : NaN;
      if (row.id === rowId) return start;
      elapsed = Number.isFinite(end) && end > start ? end : start + (duration > 0 ? duration : NaN);
    }
    return NaN;
  }

  function mountMaterialFilm(host, frame, version, save) {
    const dock = document.createElement('aside');
    dock.className = 'rewrite-final-film';
    dock.setAttribute('aria-label', '最终完整视频');
    dock.innerHTML = `
      <button type="button" class="film-icon" aria-label="打开最终完整视频" title="最终完整视频">▶</button>
      <div class="film-panel">
        <header><strong data-film-title></strong><div class="film-modes" role="group" aria-label="视频窗口大小">
          <button type="button" data-mode="icon" title="折叠成图标">折叠</button>
          <button type="button" data-mode="small">小窗</button>
          <button type="button" data-mode="half">半屏</button>
          <button type="button" data-mode="full">全屏</button>
        </div></header>
        <video controls playsinline preload="metadata" aria-label="最终完整视频"></video>
        <footer><label>上传成片 <input type="file" accept="video/*" aria-label="上传最终完整视频"></label>
          <button type="button" data-film-remove>清除视频</button>
          <span role="status"></span></footer>
      </div>`;
    const video = dock.querySelector('video');
    const status = dock.querySelector('[role=status]');
    const input = dock.querySelector('input');
    const remove = dock.querySelector('[data-film-remove]');
    const film = version.finalVideoUrl;
    const setMode = mode => {
      dock.dataset.mode = mode;
      dock.querySelectorAll('[data-mode]').forEach(button => {
        button.setAttribute('aria-pressed', String(button.dataset.mode === mode));
      });
      if (mode === 'icon') video.pause();
    };
    setMode(film ? 'small' : 'icon');
    dock.querySelector('[data-film-title]').textContent = version.label + ' · 最终完整视频';
    dock.querySelector('.film-icon').onclick = () => {
      setMode('small');
      dock.querySelector('[data-mode=icon]').focus();
    };
    dock.querySelectorAll('[data-mode]').forEach(button => {
      button.onclick = async () => {
        const mode = button.dataset.mode;
        if (mode !== 'full' && document.fullscreenElement === dock) await document.exitFullscreen();
        setMode(mode);
        if (mode === 'full' && dock.requestFullscreen && !document.fullscreenElement) {
          await dock.requestFullscreen().catch(() => {});
        }
        if (mode === 'icon') dock.querySelector('.film-icon').focus();
      };
    });
    dock.addEventListener('fullscreenchange', () => {
      if (!document.fullscreenElement && dock.dataset.mode === 'full') setMode('small');
    });
    dock.addEventListener('keydown', event => {
      if (event.key === 'Escape' && dock.dataset.mode === 'full' && !document.fullscreenElement) {
        setMode('small');
      }
    });
    video.hidden = !film;
    remove.hidden = !film;
    if (film) video.src = film;
    else status.textContent = '此版本尚未上传成片';
    video.onerror = () => { status.textContent = '成片无法播放，请检查文件或重新上传'; };
    input.onchange = async () => {
      const file = input.files[0];
      if (!file) return;
      input.disabled = remove.disabled = true;
      dock.dataset.uploading = '';
      status.textContent = '正在上传到 ' + version.label;
      try {
        const media = await window.stassMedia.upload(file);
        delete dock.dataset.uploading;
        if (dock.isConnected) await save(media.mediaId);
      } catch (error) {
        status.textContent = error.message;
      } finally {
        delete dock.dataset.uploading;
        input.disabled = remove.disabled = false;
        input.value = '';
        if (status.textContent.startsWith('正在上传')) status.textContent = '';
      }
    };
    remove.onclick = () => save('');
    function playRow(event) {
      if (!dock.isConnected || !film || event.defaultPrevented || event.target.closest(
        'button, a, input, textarea, select, label, summary, video, audio, [role=button], [contenteditable=true]')) return;
      const row = event.target.closest('#rows tr[data-id]');
      const table = frame.contentWindow.rewriteStoryboardTable?.();
      if (!row || !table) return;
      if (dock.dataset.mode === 'icon') setMode('small');
      const start = storyboardStart(table, row.dataset.id);
      if (!Number.isFinite(start) || (Number.isFinite(video.duration) && start >= video.duration)) {
        video.pause();
        status.textContent = '无法定位此分镜，请检查成片时码';
        return;
      }
      status.textContent = '';
      video.currentTime = start;
      video.play().catch(error => {
        if (error.name !== 'AbortError' && dock.isConnected) status.textContent = '请点击播放器开始播放';
      });
    }
    frame.addEventListener('load', () => {
      const frameDocument = frame.contentDocument;
      if (!frameDocument) return;
      dock.hidden = false;
      frameDocument.addEventListener('click', playRow);
      frameDocument.addEventListener('toggle', event => {
        if (event.target.tagName !== 'DIALOG') return;
        dock.hidden = Boolean(frameDocument.querySelector('dialog[open]'));
        if (dock.hidden) video.pause();
      }, true);
    });
    host.prepend(dock);
    return () => {
      if (document.fullscreenElement === dock) document.exitFullscreen().catch(() => {});
      video.pause();
      video.removeAttribute('src');
      video.load();
    };
  }

  function materialStoryboardPane() {
    const pane = document.createElement('section');
    const manuscript = selected;
    const id = manuscript.id;
    pane.id = 'rewrite-pane-materialStoryboard';
    pane.dataset.manuscriptPane = 'materialStoryboard';
    let stopPlayback;

    pane.mount = async () => {
      if (pane.firstChild) return;
      const box = document.createElement('div');
      pane.append(box);
      box.textContent = '正在载入分镜&素材表…';
      try {
        let board = await api({action:'get_material_storyboard', id});
        if (!box.isConnected) return;
        if (!board.revision && board.versions.length) {
          board = await api({action:'prepare_material_storyboard', id, expectedRevision:board.revision});
        }
        if (!box.isConnected) return;
        draw(box, board);
      } catch (error) {
        if (box.isConnected) box.textContent = error.message;
      }
    };

    function draw(box, board) {
      stopPlayback?.();
      stopPlayback = undefined;
      const active = board.versions.find(v => v.id === board.activeVersionId);
      const source = manuscript.transcriptVersions.find(v => v.id === active?.sourceTranscriptVersionId);
      box.innerHTML = '<div class="rewrite-board-versions">'+versionButtons(board,'分镜&素材表')+
        '<button type="button" data-material-create>＋ 新增版本</button>'+
        (active ? '<button type="button" data-material-blank>新建空白版本</button>'+
          '<button type="button" data-material-rename>重命名版本</button>'+
          '<button type="button" data-material-delete>移除版本</button>' : '')+
        '</div><div class="rewrite-board-versions" data-material-info></div><div data-material-table></div>';
      const info = box.querySelector('[data-material-info]');
      const host = box.querySelector('[data-material-table]');
      let busy = false;
      async function change(action, fields = {}) {
        if (busy) return;
        busy = true;
        try {
          await flushVersion();
          const next = await api({action, id, expectedRevision:board.revision, ...fields});
          if (box.isConnected) draw(box, next);
        } catch (error) {
          notice(error.message, true);
        } finally {
          busy = false;
        }
      }
      bindVersionButtons(box, versionId => {
        if (versionId !== board.activeVersionId) change('select_material_storyboard_version', {versionId});
      });
      async function blank() {
        if (busy || info.querySelector('form')) return;
        busy = true;
        try {
          const response = await fetch('/api/catalog');
          if (!response.ok) throw Error('表格目录载入失败');
          const catalog = await response.json();
          if (!box.isConnected) return;
          const projects = catalog.knowledgeBases.flatMap(kb => kb.projects.map(project => ({kb, project})));
          if (!projects.length) throw Error('请先在表格模块创建项目');
          const form = document.createElement('form');
          form.className = 'rewrite-board-versions';
          form.innerHTML = '<label>来源文案 <select name="source" required></select></label>'+
            '<label>所属表格项目 <select name="project" required></select></label>'+
            '<button type="submit">创建</button><button type="button">取消</button>';
          for (const v of manuscript.transcriptVersions) form.elements.source.add(new Option(v.label, v.id));
          form.elements.source.value = manuscript.activeTranscriptVersionId;
          projects.forEach(({kb, project}, index) => form.elements.project.add(new Option(kb.name+' / '+project.name, index)));
          const anchor = new URL(location.href).searchParams.get('table');
          const preferred = projects.findIndex(({project}) => project.tables.some(t => t.id === (active?.tableId || anchor)));
          if (preferred >= 0) form.elements.project.value = preferred;
          form.querySelector('[type=button]').onclick = () => form.remove();
          form.onsubmit = event => {
            event.preventDefault();
            const {kb, project} = projects[Number(form.elements.project.value)];
            change('create_material_storyboard_version', {blank:true, sourceTranscriptVersionId:form.elements.source.value,
              knowledgeBaseId:kb.id, projectId:project.id});
          };
          info.append(form);
          form.elements.source.focus();
        } catch (error) {
          notice(error.message, true);
        } finally {
          busy = false;
        }
      }
      box.querySelector('[data-material-create]').onclick = active
        ? () => change('create_material_storyboard_version', {baseVersionId:active.id})
        : blank;
      if (!active) {
        info.textContent = '尚无分镜版本';
        return;
      }
      box.querySelector('[data-material-blank]').onclick = blank;
      box.querySelector('[data-material-rename]').onclick = () => {
        const label = window.prompt('分镜版本名称', active.label);
        if (label?.trim()) change('rename_material_storyboard_version', {versionId:active.id, label});
      };
      box.querySelector('[data-material-delete]').onclick = () => {
        if (window.confirm('从稿件移除 '+active.label+'？原表仍可在表格模块打开。')) {
          change('delete_material_storyboard_version', {versionId:active.id, confirm:true});
        }
      };
      info.textContent = active.label+' · 来源文案 '+(source?.label || active.sourceTranscriptVersionId);
      const link = document.createElement('a');
      link.href = '/?table='+encodeURIComponent(active.tableId);
      link.textContent = '打开完整表格 ↗';
      link.target = '_blank';
      link.rel = 'noopener';
      info.append(link);
      const frame = document.createElement('iframe');
      frame.className = 'rewrite-motion-table';
      frame.title = '分镜&素材表 '+active.label;
      frame.allowFullscreen = true;
      frame.onload = () => {
        if (frame.contentWindow?.rewriteTableReadyToLeave) frame.dataset.tableLoaded = '1';
        else notice('分镜表载入失败，请刷新重试', true);
      };
      frame.src = '/?table='+encodeURIComponent(active.tableId)+'&rewriteEmbed=1';
      const route = new URLSearchParams(location.search);
      if (route.get('table') === active.tableId && route.has('serialRow')) {
        frame.src += '&serialRow=' + encodeURIComponent(route.get('serialRow'));
      }
      stopPlayback = mountMaterialFilm(host, frame, active,
        mediaId => change('set_material_storyboard_video', {versionId:active.id, mediaId}));
      host.append(frame);
    }
    pane.unmount = () => {
      stopPlayback?.();
      stopPlayback = undefined;
      pane.replaceChildren();
    };
    return pane;
  }

  function storyboardDraft(key) {
    const id=selected.id+':'+key,saved=selected[key]||{rows:[],revision:0};
    if(!storyboardDrafts.has(id)||(!storyboardDrafts.get(id).dirty&&storyboardDrafts.get(id).revision!==saved.revision))storyboardDrafts.set(id,{rows:structuredClone(saved.rows),revision:saved.revision,versionId:saved.activeVersionId,dirty:false});
    return storyboardDrafts.get(id);
  }
  let storyboardSaving=Promise.resolve();
  function flushStoryboards(){storyboardSaving=storyboardSaving.catch(()=>{}).then(saveStoryboards);return storyboardSaving;}
  async function saveStoryboards() {
    const id=selected?.id;if(!id)return;
    const invalid=panel.querySelector('[data-board-frames]:invalid');if(invalid){invalid.reportValidity();throw Error('请先修正关键帧地址');}
    for(const key of ['openingStoryboard','fullStoryboard']) {
      const d=storyboardDrafts.get(id+':'+key);if(!d?.dirty)continue;
      const rows=structuredClone(d.rows),status=panel.querySelector('[data-board-status="'+key+'"]');
      if(status)status.textContent='保存中…';
      try {
        const item=await api({action:'save_storyboard',id,storyboardKey:key,rows,versionId:d.versionId,expectedRevision:d.revision});
        d.revision=item[key].revision;d.dirty=JSON.stringify(d.rows)!==JSON.stringify(rows);
        if(selected?.id===id)adopt(item);
        if(status)status.textContent=d.dirty?'有未保存修改':'已保存到磁盘';
      } catch(e){if(status)status.textContent='保存失败，草稿已保留：'+e.message;throw e;}
    }
  }
  function storyboardPane(key,label) {
    const d=storyboardDraft(key),section=document.createElement('section');
    section.id='rewrite-pane-'+key;section.dataset.manuscriptPane=key;section.setAttribute('role','tabpanel');section.setAttribute('aria-labelledby','rewrite-tab-'+key);
    function draw() {
      const board=selected[key], versionControls=key==='openingStoryboard'?versionButtons(board,label)+'<div class="rewrite-board-versions"><span>'+esc(board.versions.find(v=>v.id===board.activeVersionId)?.label)+'</span><button type="button" data-board-new-version>＋ 新增版本</button><button type="button" data-board-rename-version>重命名版本</button></div>':'';
      section.innerHTML=versionControls+'<div class="rewrite-analysis-actions"><span role="status" data-board-status="'+key+'">'+(d.dirty?'有未保存修改':selected[key]?.updatedAt?'已保存到磁盘':'尚未填写')+'</span><button type="button" data-board-add>＋ 添加分镜</button><button type="button" data-board-save>保存分镜</button></div><p class="rewrite-muted">每镜1–4张关键帧；人工修改意见留空表示该分镜暂时不用修改。时间为设计目标，生成后按音频验收。</p><div class="rewrite-board-scroll"><table class="rewrite-board-table"><thead><tr><th>分镜／时码</th><th>口播台词</th><th>分镜图／关键帧（1–4张）</th><th>动画详细说明</th><th>人工修改意见</th></tr></thead><tbody>'+d.rows.map((r,i)=>'<tr data-board-row="'+i+'"><td><input aria-label="分镜名称" data-board-field="title" value="'+esc(r.title)+'"><input aria-label="时码" data-board-field="time" value="'+esc(r.time)+'"><textarea rows="4" aria-label="分镜画面" data-board-field="description">'+esc(r.description)+'</textarea><button type="button" data-board-remove="'+i+'">删除分镜</button></td><td><textarea rows="10" aria-label="口播台词" data-board-field="narration">'+esc(r.narration)+'</textarea></td><td><div class="rewrite-board-frames">'+r.frames.map(f=>'<a href="'+esc(f.url)+'" target="_blank" rel="noopener noreferrer"><img src="'+esc(f.url)+'" alt="'+esc(f.label)+'" loading="lazy"><span>'+esc(f.label)+'</span></a>').join('')+'</div><details><summary>编辑关键帧地址</summary><label>每行：名称 | 图片URL<textarea rows="4" aria-label="关键帧地址" data-board-frames>'+esc(r.frames.map(f=>f.label+' | '+f.url).join('\n'))+'</textarea></label></details></td><td><textarea rows="14" aria-label="动画详细说明" data-board-field="animation">'+esc(r.animation)+'</textarea><details><summary>生视频提示词</summary><textarea rows="12" aria-label="生视频提示词" data-board-field="prompt">'+esc(r.prompt)+'</textarea></details></td><td><textarea rows="10" aria-label="人工修改意见" placeholder="留空＝暂时不用修改" data-board-field="feedback">'+esc(r.feedback)+'</textarea></td></tr>').join('')+'</tbody></table></div>';
      let changing=false;
      async function versionAction(action,extra={}) {
        if(changing)return;changing=true;
        section.querySelectorAll('button,input,textarea').forEach(el=>el.disabled=true);
        try{await flushVersion();const item=await api({action,id:selected.id,expectedRevision:selected[key].revision,...extra});adopt(item);storyboardDrafts.delete(selected.id+':'+key);render();}
        catch(e){notice(e.message,true);}
        finally{changing=false;section.querySelectorAll('button,input,textarea').forEach(el=>el.disabled=false);}
      }
      if(key==='openingStoryboard') {
        bindVersionButtons(section,versionId=>{if(versionId!==board.activeVersionId)versionAction('select_storyboard_version',{versionId});});
        section.querySelector('[data-board-new-version]').onclick=()=>versionAction('create_storyboard_version');
        section.querySelector('[data-board-rename-version]').onclick=()=>{const v=board.versions.find(v=>v.id===board.activeVersionId);const name=prompt('版本名称',v.label);if(name?.trim())versionAction('rename_storyboard_version',{versionId:v.id,label:name.trim()});};
      }
      section.querySelectorAll('[data-board-field],[data-board-frames]').forEach(el=>el.oninput=()=>{
        const row=d.rows[Number(el.closest('[data-board-row]').dataset.boardRow)];
        if(el.hasAttribute('data-board-frames')) {
          const entries=el.value.split('\n').filter(x=>x.trim());
          if(entries.length>4){el.setCustomValidity('最多4张关键帧');el.reportValidity();return;}
          const frames=entries.map(line=>{const j=line.indexOf('|');return {label:j<0?'关键帧':line.slice(0,j).trim(),url:(j<0?line:line.slice(j+1)).trim()};});
          if(frames.some(f=>!(/^(https?:\/\/[^\s]+|\/assets\/[^\s]+|\/STASS\/api\/v1\/media\/[0-9a-f]{32})$/.test(f.url)))){el.setCustomValidity('请填写有效图片地址');el.reportValidity();return;}
          el.setCustomValidity('');row.frames=frames;
        } else row[el.dataset.boardField]=el.value;
        d.dirty=true;section.querySelector('[data-board-status]').textContent='有未保存修改 · 切换前会保存';
      });
      section.querySelector('[data-board-save]').onclick=async()=>{try{await flushVersion();draw();}catch(e){notice(e.message,true);}};
      section.querySelector('[data-board-add]').onclick=()=>{d.rows.push({id:crypto.randomUUID(),title:'新分镜',time:'',narration:'',description:'',animation:'',prompt:'',feedback:'',frames:[]});d.dirty=true;draw();};
      section.querySelectorAll('[data-board-remove]').forEach(b=>b.onclick=()=>{if(confirm('删除这个分镜？保存后记录历史。')){d.rows.splice(Number(b.dataset.boardRemove),1);d.dirty=true;draw();}});
    }
    draw();return section;
  }
  function bindManuscriptTabs() {
    const card=panel.querySelector('.rewrite-transcript-card');if(!card)return;
    const script=document.createElement('div');script.id='rewrite-pane-script';script.dataset.manuscriptPane='script';script.setAttribute('role','tabpanel');script.setAttribute('aria-labelledby','rewrite-tab-script');
    for(const child of [...card.children])script.append(child);
    card.append(script);
    const steps = {
      script:'文案迭代', ...analysisLabels, plotAnalysis:'原剧情亮点', referenceVideoAnalysis:'参考视频亮度',
      storyboardIteration:'分镜&素材迭代', videoIteration:'视频迭代'
    };
    function tabList(labels, label) {
      const list = document.createElement('div');
      list.className = 'rewrite-manuscript-tabs';
      list.setAttribute('role', 'tablist');
      list.setAttribute('aria-label', label);
      list.innerHTML = Object.entries(labels).map(([key, name], index) => {
        const marker = '<span class="rewrite-step-marker" aria-hidden="true">'+(index+1)+'</span>';
        return '<button type="button" id="rewrite-tab-'+key+'" role="tab" data-manuscript-tab="'+key+'" aria-controls="rewrite-pane-'+key+'">'+marker+'<span>'+esc(name)+'</span></button>';
      }).join('');
      return list;
    }
    const nav = tabList(steps, '视频制作步骤');
    card.before(nav);
    for (const key of ['plotAnalysis', 'referenceVideoAnalysis', 'storyboardIteration', 'videoIteration']) {
      const pane = document.createElement('section');
      pane.id = 'rewrite-pane-'+key;
      pane.dataset.manuscriptPane = key;
      pane.setAttribute('role', 'tabpanel');
      pane.setAttribute('aria-labelledby', 'rewrite-tab-'+key);
      pane.tabIndex = 0;
      card.append(pane);
    }
    const supplemental = panel.querySelector('[data-rewrite-supplemental]');
    const boards = card.querySelector('#rewrite-pane-storyboardIteration');
    const materials = materialStoryboardPane();
    boards.append(materials);
    for(const [key,label] of Object.entries(analysisLabels)) {
      const draft=analysisDraft(key), section=document.createElement('section');
      section.id='rewrite-pane-'+key;section.dataset.manuscriptPane=key;section.setAttribute('role','tabpanel');section.setAttribute('aria-labelledby','rewrite-tab-'+key);
      section.innerHTML='<div class="rewrite-analysis-actions"><span data-analysis-status="'+key+'" role="status">'+(draft.dirty?'有未保存修改':selected[key]?.updatedAt?'已保存到磁盘':'尚未填写')+'</span><button type="button" data-edit-analysis="'+key+'" aria-expanded="'+draft.editing+'">'+(draft.editing?'阅读分析':'编辑分析')+'</button><button type="button" data-save-analysis="'+key+'">保存分析</button></div><div class="rewrite-analysis-body" data-analysis-body="'+key+'"></div><label class="rewrite-analysis-editor" '+(draft.editing?'':'hidden')+'>'+label+'（支持标题、列表和 Markdown 表格）<textarea rows="24" aria-label="'+label+'正文"></textarea></label>'+(key==='keyframeAnalysis' && selected.assets?.length?'<details class="rewrite-analysis-evidence"><summary>查看原始关键帧拼图</summary><div class="rewrite-assets">'+assetCards()+'</div></details>':'');
      card.append(section);
      const editor=section.querySelector('textarea'),body=section.querySelector('.rewrite-analysis-body');editor.value=draft.text;body.hidden=draft.editing;
      showAnalysis(body,key,selected[key]?.text||'');
      editor.oninput=()=>{draft.text=editor.value;draft.dirty=true;analysisStatus(key,'有未保存修改 · 切换前会保存');};
      section.querySelector('[data-save-analysis]').onclick=async()=>{try{await flushAnalysis(); await flushStoryboards();}catch(error){notice(error.message,true);}};
      section.querySelector('[data-edit-analysis]').onclick=async()=>{
        try{await flushAnalysis();draft.editing=!draft.editing;body.hidden=draft.editing;section.querySelector('label').hidden=!draft.editing;const button=section.querySelector('[data-edit-analysis]');button.textContent=draft.editing?'阅读分析':'编辑分析';button.setAttribute('aria-expanded',String(draft.editing));if(draft.editing)editor.focus();}catch(error){notice(error.message,true);}
      };
    }
    const preference = 'skillto.rewrite.tab.'+selected.id;
    let pausePlot;
    let current = 'script';
    try {
      current = new URL(location.href).searchParams.get('rewriteTab') || localStorage.getItem(preference) || current;
    } catch (_error) {}
    function show(key) {
      if (['materialStoryboard', 'openingStoryboard', 'motionStoryboard', 'fullStoryboard'].includes(key)) {
        key = 'storyboardIteration';
      }
      current = Object.hasOwn(steps, key) ? key : 'script';
      for (const button of nav.children) {
        const active = button.dataset.manuscriptTab === current;
        button.setAttribute('aria-selected', String(active));
        button.tabIndex = active ? 0 : -1;
      }
      card.querySelectorAll('[data-manuscript-pane]').forEach(node => {
        node.hidden = ![current, 'materialStoryboard'].includes(node.dataset.manuscriptPane);
      });
      if (current === 'storyboardIteration') materials.mount();
      else materials.unmount();
      if (current === 'plotAnalysis') {
        pausePlot ??= renderPlot(card.querySelector('#rewrite-pane-plotAnalysis'), selected.plotAnalysis?.text);
      } else {
        pausePlot?.();
      }
      supplemental.hidden = current === 'plotAnalysis' || current === 'referenceVideoAnalysis' || current === 'videoIteration';
      if (current === 'script') refreshLineStats();
    }
    {
      const list = nav;
      list.onclick = async event => {
        const button = event.target.closest('[data-manuscript-tab]');
        if (!button) return;
        try {
          await flushVersion();
          show(button.dataset.manuscriptTab);
          const key = current === 'storyboardIteration' ? 'materialStoryboard' : current;
          try { localStorage.setItem(preference, key); } catch (_error) {}
          const url = new URL(location.href);
          url.searchParams.set('rewriteTab', key);
          history.replaceState(null, '', url);
        } catch (error) { notice(error.message, true); }
      };
      list.onkeydown = event => {
        const buttons = [...list.children];
        const index = buttons.indexOf(event.target);
        if (index < 0) return;
        const destinations = {
          ArrowRight:(index+1)%buttons.length, ArrowLeft:(index+buttons.length-1)%buttons.length,
          Home:0, End:buttons.length-1
        };
        if (!Object.hasOwn(destinations, event.key)) return;
        event.preventDefault();
        buttons[destinations[event.key]].focus();
        buttons[destinations[event.key]].click();
      };
    }
    show(current);
  }
  const comparisonViews=new Map();
  let leftSaveTimer=null, leftDirty=false, leftSaving=Promise.resolve(), leftDraft=null;
  function comparisonView() {
    if(!comparisonViews.has(selected.id)) {
      let saved={};try{saved=JSON.parse(localStorage.getItem('skillto.rewrite.compare.'+selected.id)||'{}')||{};}catch(_error){}
      const requestedLeft=new URL(location.href).searchParams.get('compareLeft');
      comparisonViews.set(selected.id,{enabled:Boolean(requestedLeft)||saved.enabled===true,leftId:requestedLeft||saved.leftId});
    }
    const view=comparisonViews.get(selected.id), versions=selected.transcriptVersions;
    if(!versions.some(v=>v.id===view.leftId))view.leftId=versions[Math.max(0,versions.findIndex(v=>v.id===activeVersion().id)-1)].id;
    return view;
  }
  function rememberComparison(){try{localStorage.setItem('skillto.rewrite.compare.'+selected.id,JSON.stringify(comparisonView()));}catch(_error){}}
  function comparisonHtml() {
    const view=comparisonView(), reference=selected.transcriptVersions.find(v=>v.id===view.leftId), version=activeVersion();
    const options=id=>selected.transcriptVersions.map(v=>'<option value="'+esc(v.id)+'" '+(v.id===id?'selected':'')+'>'+esc(v.label)+'</option>').join('');
    return '<section class="rewrite-compare" '+(view.enabled?'':'hidden')+' aria-label="双版本多行编辑"><div class="rewrite-dual-editors">'+
      '<label class="rewrite-dual-pane">左侧版本<select data-compare-left aria-label="左侧版本">'+options(reference.id)+'</select><textarea class="rewrite-compare-left-text" aria-label="左侧版本正文" wrap="off" spellcheck="false" '+(reference.id==='v0'?'readonly':'')+'></textarea><span class="rewrite-left-save-status" role="status">'+(reference.id==='v0'?'V0 原稿只读':'已自动保存')+'</span></label>'+
      '<label class="rewrite-dual-pane">右侧版本<select data-compare-right aria-label="右侧版本">'+options(version.id)+'</select><textarea class="rewrite-compare-right-text" aria-label="右侧版本正文" wrap="off" spellcheck="false" '+(version.id==='v0'?'readonly':'')+'></textarea><span class="rewrite-compare-summary" role="status">'+(version.id==='v0'?'V0 原稿只读':'已自动保存')+'</span></label></div></section>';
  }
  function remapComparisonAnnotations(before,after,annotations) {
    const old=before.split('\n'), next=after.split('\n');
    let prefix=0,suffix=0;
    while(prefix<old.length && prefix<next.length && old[prefix]===next[prefix])prefix++;
    while(suffix<old.length-prefix && suffix<next.length-prefix && old[old.length-1-suffix]===next[next.length-1-suffix])suffix++;
    return next.map((_,i)=>structuredClone(i<prefix?annotations[i]:i>=next.length-suffix?annotations[old.length-(next.length-i)]:i-prefix<old.length-prefix-suffix?annotations[i]:null)||{tags:[],remotionPrompt:''});
  }
  async function saveComparisonLeft() {
    clearTimeout(leftSaveTimer);
    if(!leftDirty || !leftDraft)return leftSaving;
    const draft={...leftDraft};leftDirty=false;
    const status=panel.querySelector('.rewrite-left-save-status');if(status)status.textContent='保存中…';
    leftSaving=leftSaving.then(async()=>{
      const version=selected.transcriptVersions.find(v=>v.id===draft.versionId);
      const item=await api({action:'save_version',id:draft.manuscriptId,versionId:draft.versionId,text:draft.text,prompt:version.prompt||'',lineAnnotations:remapComparisonAnnotations(version.text,draft.text,version.lineAnnotations||[])});
      if(selected?.id===draft.manuscriptId) {
        adopt(item);
        if(status && !leftDirty)status.textContent='已自动保存到磁盘';
      }
    });
    try{await leftSaving;}catch(error){leftSaving=Promise.resolve();leftDirty=true;if(status)status.textContent='保存失败，请重试';throw error;}
  }
  async function flushComparisonLeft(){clearTimeout(leftSaveTimer);await leftSaving;if(leftDirty)await saveComparisonLeft();}
  function bindComparison() {
    const view=comparisonView(), reference=selected.transcriptVersions.find(v=>v.id===view.leftId);
    const leftSelect=panel.querySelector('[data-compare-left]'),rightSelect=panel.querySelector('[data-compare-right]');
    const left=panel.querySelector('.rewrite-compare-left-text'),right=panel.querySelector('.rewrite-compare-right-text'),editor=panel.querySelector('.rewrite-version-text');
    panel.querySelector('.rewrite-transcript-card').classList.toggle('rewrite-comparing',view.enabled);
    left.value=reference.text;right.value=editor.value;
    leftDraft={manuscriptId:selected.id,versionId:reference.id,text:reference.text};leftDirty=false;
    panel.querySelector('[data-compare-toggle]').onclick=async()=>{try{await flushVersion();view.enabled=!view.enabled;rememberComparison();render();}catch(error){notice(error.message,true);}};
    let changing=false;
    async function choose(leftId,rightId) {
      if(changing)return;changing=true;leftSelect.disabled=rightSelect.disabled=true;
      try{await flushVersion();if(rightId!==activeVersion().id)adopt(await api({action:'select_version',id:selected.id,versionId:rightId}));view.leftId=leftId;rememberComparison();render();}
      catch(error){leftSelect.value=view.leftId;rightSelect.value=activeVersion().id;notice(error.message,true);}
      finally{changing=false;leftSelect.disabled=rightSelect.disabled=false;}
    }
    leftSelect.onchange=()=>choose(leftSelect.value,rightSelect.value);
    rightSelect.onchange=()=>choose(leftSelect.value,rightSelect.value);
    right.addEventListener('input',()=>{
      if(right.readOnly)return;
      editor.value=right.value;editor.dispatchEvent(new Event('input',{bubbles:true}));
      panel.querySelector('.rewrite-compare-summary').textContent='待保存';
      if(view.leftId===activeVersion().id){left.value=right.value;leftDraft.text=right.value;}
    });
    left.addEventListener('input',()=>{
      if(left.readOnly)return;
      if(view.leftId===activeVersion().id){right.value=left.value;right.dispatchEvent(new Event('input',{bubbles:true}));return;}
      leftDraft.text=left.value;leftDirty=true;
      panel.querySelector('.rewrite-left-save-status').textContent='待保存';
      clearTimeout(leftSaveTimer);leftSaveTimer=setTimeout(()=>saveComparisonLeft().catch(error=>notice(error.message,true)),600);
    });
    for(const input of [left,right])input.addEventListener('blur',()=>flushVersion().catch(error=>notice(error.message,true)));
  }

  function versionEditorHtml() {
    const version = activeVersion();
    if (!version) return '';
    const original = version.id === 'v0';
    const versionButtons = selected.transcriptVersions.map(item =>
      '<button type="button" data-version-choice="'+esc(item.id)+'" aria-pressed="'+(item.id===version.id)+'">'+esc(item.label)+'</button>').join('');
    return '<section class="rewrite-card rewrite-transcript-card"><div class="rewrite-editor-toolbar"><div class="rewrite-version-choices" role="group" aria-label="稿件版本">'+versionButtons+'</div><button type="button" data-new-version>＋ 新增版本</button><button type="button" data-compare-toggle>'+(comparisonView().enabled?'单版本编辑':'双版本编辑')+'</button><span class="rewrite-editor-meta"><span class="rewrite-version-status" role="status">'+(original?'原稿只读':'已自动保存')+'</span>'+(selected.videoDurationSeconds?' · '+timeLabel(Number(selected.videoDurationSeconds)):'')+'</span><button type="button" data-generate-voice>小与AI语音</button></div>'+
      '<details class="rewrite-voice-details" '+(version.voiceAudio?'':'hidden')+'><summary>语音播放与下载</summary>'+
      '<div class="rewrite-voice-panel"><span class="rewrite-voice-status" role="status">'+voiceStatusText(version.voiceAudio)+'</span>'+(version.voiceAudio ? (version.voiceAudio.segments?.length ? version.voiceAudio.segments : [{url:version.voiceAudio.url,label:version.voiceAudio.label || '完整音频'}]).map(segment=>'<div class="rewrite-voice-segment"><span>'+esc(segment.label)+(segment.characters?' · '+segment.characters+'字':'')+'</span><audio controls preload="none" src="'+esc(segment.url)+'"></audio><a href="'+esc(segment.url)+'" download>下载 WAV</a></div>').join('') : '')+'</div></details>'+
      comparisonHtml()+
      '<div class="rewrite-version-grid"><div class="rewrite-version-inputs"><label class="rewrite-script-label">稿件内容<textarea class="rewrite-version-text" rows="20" wrap="off" spellcheck="false" '+(original?'readonly':'')+'>'+esc(version.text)+'</textarea></label><details class="rewrite-prompt-details"><summary>版本 Prompt</summary><label><textarea aria-label="此版本的 Prompt" class="rewrite-version-prompt" rows="6" placeholder="记录生成或修改此版本使用的 Prompt" '+(original?'readonly':'')+'>'+esc(version.prompt || '')+'</textarea></label></details></div><div class="rewrite-line-type-panel"><p class="rewrite-line-caption" title="字数不计标点、空格和时间戳。起止时间仅供估算。">逐行标注 · 字数 / 时间</p><div class="rewrite-line-types" aria-label="稿件逐行类型"></div></div></div>'+
      '<dialog class="rewrite-remotion-dialog"><form method="dialog"><h3>Remotion Prompt</h3><p class="rewrite-remotion-line"></p><label>该行的 Remotion Prompt<textarea class="rewrite-remotion-prompt" rows="8" placeholder="描述这一行对应的 Remotion 画面、动画或镜头"></textarea></label><div class="rewrite-remotion-actions"><button type="button" data-remotion-cancel>取消</button><button type="button" data-remotion-save>保存 Prompt</button></div></form></dialog></section>';
  }
  function timeLabel(seconds) {
    if (!Number.isFinite(seconds)) return '—';
    const minutes = Math.floor(seconds / 60);
    return String(minutes).padStart(2,'0')+':'+(seconds % 60).toFixed(1).padStart(4,'0');
  }
  function lineStats(text, original) {
    const lines = text.split(/\r?\n/);
    const hasStamps = original && lines.some(line => /^\[\d{2}:\d{2}\]/.test(line));
    const rows = lines.map((line,index) => {
      const match = line.match(/^\[(\d{2}):(\d{2})\]\s*/);
      const body = match ? line.slice(match[0].length) : line;
      return {lineNo:index+1, chars:Array.from(body.replace(/[\s\p{P}\p{S}]/gu,'')).length,
        stamp:match ? Number(match[1])*60+Number(match[2]) : null, isMetadata:hasStamps && !match};
    });
    const duration = Number(selected.videoDurationSeconds);
    const total = rows.reduce((sum,row)=>sum+row.chars,0);
    let elapsed = 0;
    rows.forEach((row,index) => {
      if (hasStamps && row.stamp !== null) {
        row.start = row.stamp;
        row.end = rows.slice(index+1).find(next => next.stamp !== null)?.stamp ?? (duration > 0 ? duration : NaN);
      } else if (row.isMetadata) {
        row.start = row.end = NaN;
      } else {
        row.start = duration > 0 && total ? elapsed/total*duration : NaN;
        elapsed += row.chars;
        row.end = duration > 0 && total ? elapsed/total*duration : NaN;
      }
    });
    return rows;
  }
  function refreshLineStats() {
    const editor = panel.querySelector('.rewrite-version-text');
    const types = panel.querySelector('.rewrite-line-types');
    if (!editor || !types) return;
    const rows = lineStats(editor.value,activeVersion()?.id === 'v0');
    types.innerHTML = rows.map(row => {
      const annotation = lineAnnotationsDraft[row.lineNo-1] || {tags:[],remotionPrompt:''};
      const timing = timeLabel(row.start)+'–'+timeLabel(row.end);
      const tags = row.chars || annotation.tags.length ? Object.entries(lineTags) : [];
      return '<div class="rewrite-line-type-row" data-line="'+row.lineNo+'"><span class="rewrite-line-meta" title="'+row.chars+' 字 · '+timing+'">'+row.lineNo+' <small>'+row.chars+'字</small></span><span class="rewrite-line-time" title="'+timing+'">'+timeLabel(row.start)+'</span>'+tags.map(([key,label]) => '<button type="button" class="rewrite-line-tag '+(annotation.tags.includes(key)?'active':'')+'" data-tag="'+key+'" aria-pressed="'+annotation.tags.includes(key)+'" aria-label="第 '+row.lineNo+' 行 '+label+'">'+label+'</button>').join('')+
        (annotation.tags.includes('remotion')?'<button type="button" class="rewrite-remotion-edit" data-remotion-edit aria-label="编辑第 '+row.lineNo+' 行 Remotion Prompt">编辑</button>':'')+'</div>';
    }).join('');
    types.scrollTop = editor.scrollTop;
  }
  function reconcileAnnotations(nextLines) {
    const old = draftLines, annotations = lineAnnotationsDraft;
    if (old.length === nextLines.length) {draftLines = nextLines; return;}
    let prefix = 0, suffix = 0;
    while (prefix < old.length && prefix < nextLines.length && old[prefix] === nextLines[prefix]) prefix++;
    while (suffix < old.length-prefix && suffix < nextLines.length-prefix && old[old.length-1-suffix] === nextLines[nextLines.length-1-suffix]) suffix++;
    const middle = nextLines.length-prefix-suffix, oldMiddle = old.length-prefix-suffix;
    lineAnnotationsDraft = [...annotations.slice(0,prefix), ...Array.from({length:middle},(_,i) => i < oldMiddle ? annotations[prefix+i] : {tags:[],remotionPrompt:''}), ...annotations.slice(old.length-suffix)];
    draftLines = nextLines;
  }
  function queueVersionSave() {
    versionDirty = true;
    const status = panel.querySelector('.rewrite-version-status');
    if (status) status.textContent = '待保存';
    clearTimeout(versionTimer);
    versionTimer = setTimeout(() => {saveVersion().catch(error => notice(error.message,true));},600);
  }
  async function saveVersion() {
    clearTimeout(versionTimer);
    if (!versionDirty || !selected) return versionSaving;
    const manuscriptId = selected.id, versionId = activeVersion().id;
    const editor = panel.querySelector('.rewrite-version-text'), promptEditor = panel.querySelector('.rewrite-version-prompt');
    if (!editor || !promptEditor) return versionSaving;
    const text = editor.value, prompt = promptEditor.value, lineAnnotations = structuredClone(lineAnnotationsDraft);
    versionDirty = false;
    const status = panel.querySelector('.rewrite-version-status');
    if (status) status.textContent = '保存中…';
    versionSaving = versionSaving.then(async () => {
      const item = await api(versionId === 'v0' ? {action:'save_line_annotations',id:manuscriptId,versionId,lineAnnotations} : {action:'save_version',id:manuscriptId,versionId,text,prompt,lineAnnotations});
      if (selected?.id === manuscriptId) {
        const hadVoice = Boolean(activeVersion()?.voiceAudio);
        adopt(item);
        if (hadVoice && !activeVersion()?.voiceAudio && editor.isConnected) {
          const voicePanel = panel.querySelector('.rewrite-voice-panel');
          if (voicePanel) voicePanel.innerHTML = '<span class="rewrite-voice-status" role="status">稿件已修改，请重新生成语音</span>';
        }
        if (editor.isConnected && activeVersion()?.id === versionId) {
          if (editor.value !== text || promptEditor.value !== prompt || JSON.stringify(lineAnnotationsDraft) !== JSON.stringify(lineAnnotations)) {versionDirty = true; queueVersionSave();}
          else {
            if (status) status.textContent = '已自动保存';
            const comparisonStatus=panel.querySelector('.rewrite-compare-summary');
            if(comparisonStatus && comparisonView().enabled) comparisonStatus.textContent='已自动保存到磁盘';
          }
        }
      }
      return item;
    });
    try {return await versionSaving;} catch(error) {versionSaving = Promise.resolve(); versionDirty = true; if(status) status.textContent = '保存失败'; const comparisonStatus=panel.querySelector('.rewrite-compare-summary'); if(comparisonStatus)comparisonStatus.textContent='保存失败，修改仍在编辑区；请重试后再切换版本。'; throw error;}
  }
  async function flushVersion() {await checkMotionTable(true);clearTimeout(versionTimer); await flushComparisonLeft(); await versionSaving; if(versionDirty) await saveVersion(); await flushAnalysis(); await flushStoryboards();}
  async function requestVoice(body) {
    const response = await fetch('/api/rewrites/voice', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '小与语音生成失败');
    return result;
  }
  async function watchVoiceJob(manuscriptId,versionId,jobId='') {
    if (selected?.id !== manuscriptId || activeVersion()?.id !== versionId) return;
    const query = new URLSearchParams({id:manuscriptId,versionId});
    if (jobId) query.set('job',jobId);
    try {
      const response = await fetch('/api/rewrites/voice-status?'+query);
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || '语音状态读取失败');
      showVoiceState(result,manuscriptId,versionId);
    } catch(error) {
      const status = panel.querySelector('.rewrite-voice-status');
      if (status) status.textContent = error.message;
    }
  }
  function voiceStatusText(audio) {
    if (!audio) return '当前版本尚未生成语音';
    return audio.source === 'import' ? '已导入本版本口播' : '当前版本的小与语音已生成';
  }
  function showVoiceState(result,manuscriptId,versionId) {
    if (selected?.id !== manuscriptId || activeVersion()?.id !== versionId) return;
    const status = panel.querySelector('.rewrite-voice-status');
    const button = panel.querySelector('[data-generate-voice]');
    if (!status || !button) return;
    if (result.state === 'done' && result.audio) {
      button.disabled = false;
      if (activeVersion().voiceAudio?.url !== result.audio.url) {
        activeVersion().voiceAudio = result.audio;
        render();
      } else status.textContent = voiceStatusText(result.audio);
    } else if (result.state === 'error') {
      button.disabled = false;
      status.textContent = '生成失败：'+(result.error || '未知错误');
    } else if (result.state === 'stale') {
      button.disabled = false;
      status.textContent = result.error || '稿件已修改，请重新生成语音';
    } else if (result.state === 'queued' || result.state === 'running') {
      button.disabled = true;
      const voice = panel.querySelector('.rewrite-voice-details');
      if (voice) voice.hidden = false;
      status.textContent = result.state === 'queued' ? '小与语音排队中…' : '小与语音生成中，较长稿件可能需要几分钟…';
      clearTimeout(voicePollTimer);
      voicePollTimer = setTimeout(() => watchVoiceJob(manuscriptId,versionId,result.jobId),2000);
    }
  }
  function bindVersionEditor() {
    const editor = panel.querySelector('.rewrite-version-text');
    if (!editor) return;
    const promptEditor = panel.querySelector('.rewrite-version-prompt');
    const lineTypes = panel.querySelector('.rewrite-line-types');
    draftLines = editor.value.split(/\r?\n/);
    lineAnnotationsDraft = draftLines.map((_,i) => ({tags:[...(activeVersion().lineAnnotations?.[i]?.tags || [])],remotionPrompt:activeVersion().lineAnnotations?.[i]?.remotionPrompt || ''}));
    editor.addEventListener('input', () => {reconcileAnnotations(editor.value.split(/\r?\n/)); refreshLineStats(); queueVersionSave();});
    editor.addEventListener('blur', () => flushVersion().catch(error => notice(error.message,true)));
    editor.addEventListener('scroll', () => {lineTypes.scrollTop = editor.scrollTop;});
    lineTypes.addEventListener('scroll', () => {editor.scrollTop = lineTypes.scrollTop;});
    lineTypes.addEventListener('click', event => {
      const button = event.target.closest('button'), row = button?.closest('[data-line]');
      if (!row) return;
      const index = Number(row.dataset.line)-1, annotation = lineAnnotationsDraft[index];
      if (button.dataset.tag) {
        const tag = button.dataset.tag;
        annotation.tags = annotation.tags.includes(tag) ? annotation.tags.filter(item => item !== tag) : [...annotation.tags,tag];
        refreshLineStats(); queueVersionSave();
      } else if (button.hasAttribute('data-remotion-edit')) {
        const dialog = panel.querySelector('.rewrite-remotion-dialog');
        dialog.dataset.line = String(index);
        dialog.querySelector('.rewrite-remotion-line').textContent = '第 '+(index+1)+' 行：'+draftLines[index].slice(0,100);
        dialog.querySelector('.rewrite-remotion-prompt').value = annotation.remotionPrompt;
        dialog.showModal();
      }
    });
    const dialog = panel.querySelector('.rewrite-remotion-dialog');
    dialog.querySelector('[data-remotion-cancel]').onclick = () => dialog.close();
    dialog.querySelector('[data-remotion-save]').onclick = () => {
      lineAnnotationsDraft[Number(dialog.dataset.line)].remotionPrompt = dialog.querySelector('.rewrite-remotion-prompt').value;
      queueVersionSave(); dialog.close();
    };
    promptEditor.addEventListener('input', queueVersionSave);
    promptEditor.addEventListener('blur', () => flushVersion().catch(error => notice(error.message,true)));
    panel.querySelector('[data-generate-voice]').onclick = async () => {
      try {
        await flushVersion();
        const manuscriptId = selected.id, versionId = activeVersion().id;
        const voice = panel.querySelector('.rewrite-voice-details');
        voice.hidden = false;
        voice.open = true;
        panel.querySelector('.rewrite-voice-status').textContent = '正在提交小与语音任务…';
        showVoiceState(await requestVoice({id:manuscriptId,versionId}),manuscriptId,versionId);
      } catch(error) {const status=panel.querySelector('.rewrite-voice-status');if(status) status.textContent='生成失败：'+error.message;}
    };
    panel.querySelector('[data-new-version]').onclick = async () => {
      try {await flushVersion(); const baseId=activeVersion().id; adopt(await api({action:'create_version',id:selected.id,baseVersionId:baseId})); comparisonView().leftId=baseId; render(); notice('已新增 '+activeVersion().label);}
      catch(error) {notice(error.message,true);}
    };
    const choices = panel.querySelector('.rewrite-version-choices');
    const currentChoice = choices.querySelector('[aria-pressed="true"]');
    if (currentChoice && choices.scrollWidth > choices.clientWidth) choices.scrollLeft = currentChoice.offsetLeft;
    choices.onclick = async event => {
      const button = event.target.closest('[data-version-choice]');
      if (!button || button.dataset.versionChoice === activeVersion().id) return;
      const versionId = button.dataset.versionChoice;
      const buttons = [...choices.querySelectorAll('button')];
      const returnFocus = document.activeElement === button;
      buttons.forEach(item => item.disabled = true);
      try {
        await flushVersion();
        adopt(await api({action:'select_version',id:selected.id,versionId}));
        render();
        if (returnFocus) panel.querySelector('.rewrite-version-choices [aria-pressed="true"]')?.focus({preventScroll:true});
      } catch (error) {notice(error.message,true);}
      finally {buttons.forEach(item => item.disabled = false);}
    };
    refreshLineStats();
    bindComparison();
    watchVoiceJob(selected.id,activeVersion().id);
  }
  function detail() {
    if (!selected) return '<div class="rewrite-empty"><h2>选择稿件</h2><p>从左侧三级菜单打开稿件，或创建知识库、项目和稿件。</p></div>';
    const statusLabel = {research:'研究中',draft:'二创草稿',reviewed:'已复核'}[selected.status] || selected.status;
    const sourceUrl = /^https?:\/\//i.test(selected.sourceUrl || '') ? esc(selected.sourceUrl) : '';
    const source = '<p class="rewrite-video-source">视频来源 <span>'+(sourceUrl
      ? '<a href="'+sourceUrl+'" target="_blank" rel="noopener noreferrer">'+sourceUrl+'</a>'
      : '未填写')+'</span></p>';
    return '<div class="rewrite-heading"><div><p class="rewrite-path">'+esc(data.knowledgeBases.find(k => k.id === selected.knowledgeBaseId)?.name)+' / '+esc(data.knowledgeBases.find(k => k.id === selected.knowledgeBaseId)?.projects.find(p => p.id === selected.projectId)?.name)+'</p><h2>'+esc(selected.title)+' <details class="rewrite-source-info"><summary aria-label="原稿基础信息" title="悬浮查看原稿信息">ⓘ</summary><div><p>'+esc(selected.sourceAuthor)+' · '+esc(selected.sourcePublishedAt)+' · '+esc(statusLabel)+'</p>'+(selected.transcriptUrl?'<a href="'+esc(selected.transcriptUrl)+'" target="_blank" rel="noopener noreferrer">逐字稿文件 ↗</a>':'')+'<p>'+esc(selected.sourceNotes)+'</p></div></details></h2>'+source+'</div><div class="rewrite-actions"><button type="button" data-action="history">历史记录</button><button data-action="edit">编辑稿件</button><button data-action="delete">删除稿件</button></div></div>'+
      versionEditorHtml()+'<div data-rewrite-supplemental>'+
      keys.map(key => '<section class="rewrite-card"><div class="rewrite-card-head"><h3>'+names[key]+'</h3>'+hearts(key,selected.sections[key])+'</div><ul>'+lines(selected.sections[key].text)+'</ul>'+
        (key === 'cases' && selected.assets.length ? '<div class="rewrite-assets">'+assetCards()+'</div>' : '')+
        (key === 'similar' ? '<div class="rewrite-platforms">'+similarCards()+'</div>' : '')+
        (selected.sections[key].scoreNote ? '<p class="rewrite-score-note">评分说明：'+esc(selected.sections[key].scoreNote)+'</p>' : '')+'</section>').join('')+
      '<section class="rewrite-card"><h3>二创稿</h3><div class="rewrite-copy">'+esc(selected.secondCreation || '待撰写')+'</div></section></div>';
  }
  function openHistory() {
    const manuscriptId = selected.id;
    const dialog = document.createElement('dialog');
    dialog.className = 'rewrite-history';
    dialog.setAttribute('aria-labelledby', 'rewrite-history-title');
    dialog.innerHTML = '<header><h3 id="rewrite-history-title">稿件历史</h3><form method="dialog"><button autofocus>关闭</button></form></header>'+
      '<p role="status"></p><ol></ol><footer><button type="button" data-history-newer>较新一页</button>'+
      '<button type="button" data-history-older>较早一页</button><button type="button" data-history-retry hidden>重试</button></footer>';
    panel.append(dialog);
    const status = dialog.querySelector('[role="status"]');
    const list = dialog.querySelector('ol');
    const newer = dialog.querySelector('[data-history-newer]');
    const older = dialog.querySelector('[data-history-older]');
    const retry = dialog.querySelector('[data-history-retry]');
    const lifetime = new AbortController();
    const actions = {
      save_version:'保存文案', update:'编辑稿件', save_analysis:'保存分析', rate_analysis_highlight:'保存口播亮点评分', save_storyboard:'保存分镜',
      create_storyboard_version:'创建分镜版本', select_storyboard_version:'切换分镜版本',
      link_motion_storyboard:'关联 Motion 分镜表', create_motion_storyboard_version:'创建 Motion 分镜版本',
      select_motion_storyboard_version:'切换 Motion 分镜版本',
    };
    let cursors = [null], nextBefore = null;

    async function loadPage(target) {
      const before = target.at(-1);
      const query = new URLSearchParams({id: manuscriptId});
      if (before !== null) query.set('before', before);
      newer.disabled = older.disabled = true;
      retry.hidden = true;
      status.textContent = '正在读取历史…';
      try {
        const signal = AbortSignal.any([lifetime.signal, AbortSignal.timeout(15000)]);
        const response = await fetch('/api/rewrites/history?' + query, {signal});
        const result = await response.json();
        if (!response.ok) throw Error(result.error || '读取失败');
        if (!dialog.open || !dialog.isConnected) return;
        cursors = target;
        nextBefore = result.nextBefore;
        list.innerHTML = result.entries.map(entry => {
          const date = new Date(entry.at);
          const time = Number.isNaN(date.getTime()) ? entry.at : date.toLocaleString();
          const label = Object.hasOwn(actions, entry.action) ? actions[entry.action] : entry.action;
          const title = [time, label, entry.versionId?.toUpperCase()].filter(Boolean).join(' · ');
          return '<li><details><summary>' + esc(title) + '</summary><pre>' +
            esc(JSON.stringify(entry, null, 2)) + '</pre></details></li>';
        }).join('');
        list.scrollTop = 0;
        status.textContent = result.entries.length ? '第 ' + cursors.length + ' 页' : '暂无历史记录';
      } catch (error) {
        if (!dialog.open || !dialog.isConnected) return;
        status.textContent = error.name === 'TimeoutError' ? '读取历史超时，请重试。' : '读取历史失败：' + error.message;
        retry.onclick = () => loadPage(target);
        retry.hidden = false;
      } finally {
        newer.disabled = cursors.length === 1;
        older.disabled = nextBefore === null;
      }
    }
    dialog.addEventListener('close', () => { lifetime.abort(); dialog.remove(); }, {once:true});
    newer.onclick = () => loadPage(cursors.slice(0, -1));
    older.onclick = () => loadPage([...cursors, nextBefore]);
    dialog.showModal();
    loadPage(cursors);
  }
  function render() {
    if (!panel || !data) return;
    panel.querySelector('#rewrite-pane-materialStoryboard')?.unmount();
    clearTimeout(voicePollTimer);
    panel.className = 'workspace-section rewrite-section';
    window.StudioSerial?.refresh();
    panel.innerHTML = '<div class="rewrite-layout"><button type="button" class="rewrite-sidebar-toggle" aria-controls="rewrite-sidebar" aria-expanded="'+(!selected)+'">稿件目录</button><aside id="rewrite-sidebar" class="rewrite-sidebar">'+directoryControls()+'<button type="button" data-add="kb">＋ 新建知识库</button><nav id="rewrite-directory-tree" aria-label="知识库、项目和稿件"></nav></aside><main class="rewrite-main"><p class="rewrite-notice" role="status"></p>'+detail()+'</main></div>';
    const sidebarToggle = panel.querySelector('.rewrite-sidebar-toggle');
    const shade = document.createElement('button');
    shade.type = 'button';
    shade.className = 'rewrite-directory-shade';
    shade.setAttribute('aria-label', '关闭稿件目录');
    const sidebar = panel.querySelector('.rewrite-sidebar');
    sidebar.after(shade);
    shade.onclick = () => {
      sidebarToggle.setAttribute('aria-expanded', 'false');
      sidebarToggle.focus();
    };
    sidebarToggle.onclick = () => sidebarToggle.setAttribute('aria-expanded', String(sidebarToggle.getAttribute('aria-expanded') !== 'true'));
    bindDirectory(sidebar);
    panel.querySelectorAll('[data-rate]').forEach(node => node.onclick = async () => {try {await flushVersion(); await rate(node.dataset);} catch(error) {notice(error.message,true);}});
    if (selected) {
      bindVersionEditor();
      bindManuscriptTabs();
      const info=panel.querySelector('.rewrite-source-info');
      if(info){info.onmouseenter=()=>info.open=true;info.onmouseleave=()=>{if(!info.contains(document.activeElement))info.open=false;};info.addEventListener('keydown',e=>{if(e.key==='Escape'){info.open=false;info.querySelector('summary').focus();}});}

      panel.querySelector('[data-action="edit"]').onclick = async () => {try {await flushVersion(); edit();} catch(error) {notice(error.message,true);}};
      panel.querySelector('[data-action="delete"]').onclick = () => remove();
      panel.querySelector('[data-action="history"]').onclick = openHistory;
    }
  }
  function formField(name,label,value,rows=0) {
    return '<label>'+label+(rows ? '<textarea name="'+name+'" rows="'+rows+'">'+esc(value)+'</textarea>' : '<input name="'+name+'" '+(name==='videoDurationSeconds'?'type="number" min="0.001" max="86400" step="0.001" ':'')+'value="'+esc(value)+'">')+'</label>';
  }
  function formHtml(record) {
    const options = data.knowledgeBases.flatMap(kb => kb.projects.map(p => '<option value="'+esc(kb.id)+'|'+esc(p.id)+'" '+(kb.id === record.knowledgeBaseId && p.id === record.projectId ? 'selected':'')+'>'+esc(kb.name)+' / '+esc(p.name)+'</option>')).join('');
    const statuses = Object.entries(manuscriptStatuses).map(([value, label]) => `<option value="${value}" ${record.status === value ? 'selected' : ''}>${label}</option>`).join('');
    return '<form class="rewrite-form"><h2>'+(record.id?'编辑稿件':'新建稿件')+'</h2><label>所属项目<select name="location">'+options+'</select></label>'+formField('title','稿件标题',record.title)+formField('sourceUrl','原始视频 URL',record.sourceUrl)+formField('transcriptUrl','逐字稿文件链接',record.transcriptUrl)+formField('sourceAuthor','原作者',record.sourceAuthor)+formField('sourcePublishedAt','原发布时间',record.sourcePublishedAt)+
      '<label>状态<select name="status">'+statuses+'</select></label>'+formField('videoDurationSeconds','原视频时长（秒，用于逐行时间估算）',record.videoDurationSeconds ?? '')+formField('sourceNotes','来源与核实说明',record.sourceNotes,3)+(record.id?'':formField('transcript','V0 原稿（ASR／字幕 OCR；图文稿填页面 OCR）',record.transcript,16))+
      keys.map(key => '<fieldset><legend>'+names[key]+'</legend>'+formField('section_'+key,'逐条写，每行一点',record.sections[key].text,5)+formField('note_'+key,'评分说明',record.sections[key].scoreNote,2)+'</fieldset>').join('')+
      '<fieldset><legend>场景／截图</legend>'+formField('assets','每行：名称 | 图片链接 | 说明',record.assets.map(x => [x.label,x.url,x.note].join(' | ')).join('\n'),4)+'</fieldset>'+
      Object.entries(platforms).map(([key,label]) => '<fieldset><legend>'+label+'相似素材</legend>'+formField('similar_'+key,'每行：标题 | 原帖链接 | 相似观点 | 数据／核实状态',(record.similar[key]||[]).map(x => [x.title,x.url,x.point,x.evidence].join(' | ')).join('\n'),4)+'</fieldset>').join('')+
      formField('secondCreation','二创稿／改写角度',record.secondCreation,10)+
      '<div class="rewrite-form-actions"><button type="button" data-cancel>取消</button><button type="submit">保存到本地</button></div></form>';
  }
  function parseRows(text, count) {
    return text.split('\n').filter(x => x.trim()).map(line => {
      const values = line.split('|').map(x => x.trim());
      if (values.length < 2) throw new Error('列表行至少需要名称和链接，用 | 分隔');
      while (values.length < count) values.push('');
      return values;
    });
  }
  function edit(record = selected) {
    editing = true;
    panel.querySelector('.rewrite-main').innerHTML = '<p class="rewrite-notice" role="status"></p>'+formHtml(record);
    const form = panel.querySelector('.rewrite-form');
    form.querySelector('[data-cancel]').onclick = () => {editing=false; render();};
    form.onsubmit = async event => {
      event.preventDefault();
      try {
        const values = new FormData(form);
        const [knowledgeBaseId,projectId] = values.get('location').split('|');
        const duration = values.get('videoDurationSeconds').trim();
        const manuscript = {title:values.get('title'),status:values.get('status'),sourceUrl:values.get('sourceUrl'),transcriptUrl:values.get('transcriptUrl'),transcript:record.id?record.transcript:values.get('transcript'),videoDurationSeconds:duration?Number(duration):null,sourceAuthor:values.get('sourceAuthor'),sourcePublishedAt:values.get('sourcePublishedAt'),sourceNotes:values.get('sourceNotes'),
          sections:Object.fromEntries(keys.map(key => [key,{text:values.get('section_'+key),score:record.sections[key].score,scoreNote:values.get('note_'+key)}])),
          assets:parseRows(values.get('assets'),3).map(([label,url,note]) => ({label,url,note})),
          similar:Object.fromEntries(Object.keys(platforms).map(key => [key,parseRows(values.get('similar_'+key),4).map(([title,url,point,evidence]) => ({title,url,point,evidence}))])),
          secondCreation:values.get('secondCreation')};
        const item = await api({action:record.id?'update':'create',id:record.id,knowledgeBaseId,projectId,manuscript});
        setSelected(item.id); editing=false; await load(); notice('已保存到本地文件');
      } catch (error) { notice(error.message,true); }
    };
  }
  async function rate({rate,score}) {
    if (!selected) return;
    const manuscript = JSON.parse(JSON.stringify(selected));
    manuscript.sections[rate].score = score ? Number(score) : null;
    try { await api({action:'update',id:selected.id,manuscript}); await load(); notice('人工评分已保存'); }
    catch (error) { notice(error.message,true); }
  }
  async function add(info) {
    try {
      if (info.add === 'manuscript') {const record=blank(); record.knowledgeBaseId=info.kb;record.projectId=info.project;edit(record);return;}
      const name = prompt(info.add === 'kb' ? '知识库名称' : '项目名称');
      if (!name) return;
      await api({action:info.add === 'kb'?'create_kb':'create_project',name,knowledgeBaseId:info.kb});
      await load(); notice('已创建');
    } catch(error) {notice(error.message,true);}
  }
  async function hierarchy(info) {
    const kind=info.kind, op=info.op, id=info.id;
    try {
      if (op === 'rename') {
        const name=prompt(kind==='kb'?'知识库名称':'项目名称');
        if (!name) return;
        await api({action:kind==='kb'?'rename_kb':'rename_project',id,projectId:id,knowledgeBaseId:info.kb,name});
      } else {
        const label=kind==='kb'?'知识库':'项目';
        if (!confirm('删除'+label+'？请先删除其下的稿件和子项目。')) return;
        await api({action:kind==='kb'?'delete_kb':'delete_project',id,projectId:id,knowledgeBaseId:info.kb});
      }
      await load(); notice('已保存');
    } catch(error) {notice(error.message,true);}
  }
  async function remove() {
    if (!confirm('确定删除稿件“'+selected.title+'”？此操作不可撤销。')) return;
    try {await api({action:'delete',id:selected.id}); setSelected(null); await load(); notice('稿件已删除');}
    catch(error) {notice(error.message,true);}
  }
  window.addEventListener('workspace-section-change', event => {
    if (event.detail.section !== 'rewrites') {
      panel?.querySelector('#rewrite-pane-materialStoryboard')?.unmount();
      return;
    }
    if (event.detail.loading) return;
    panel=event.detail.panel; load().catch(error => {panel.textContent=error.message;});
  });
  window.addEventListener('popstate', () => {if (panel?.dataset.view === 'rewrites' && !editing) load().catch(()=>{});});
  window.addEventListener('beforeunload', event => {
    try{checkMotionTable();}catch(_){event.preventDefault();event.returnValue='';}
    if([...analysisDrafts.values(),...storyboardDrafts.values()].some(draft=>draft.dirty)){event.preventDefault();event.returnValue='';}
  });
  if (document.currentScript?.dataset.stassSection !== 'managed' &&
      new URL(location.href).searchParams.get('section') === 'rewrites') {
    panel = document.querySelector('.workspace-section');
    if (panel) load().catch(error => {panel.textContent=error.message;});
  }
})();
