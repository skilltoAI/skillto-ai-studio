import {el as h,button,link,status,serialBadge,signal,content,root} from '/STASS/today/assets/today-common.js';
const params=new URLSearchParams(location.search), dialog=root.querySelector('dialog');
const pages={topics:'选题雷达',accounts:'赛道账号迭代',expand:'选题拓展',runs:'运行记录与费用'};
const icons=['M12 2a10 10 0 1 0 10 10 M12 6a6 6 0 1 0 6 6 M12 12 21 3 M12 12h.1',
 'M4 20v-3q0-4 6-4t6 4v3 M10 3a4 4 0 1 0 .1 0 M17 5q6 2 0 6 M18 14q4 1 3 6',
 'M3 19 19 3 M8 3h11v11 M3 6v15h15','M3 20h18 M5 16v-5 M12 16V3 M19 16V7'];
const page=Object.hasOwn(pages,params.get('view'))?params.get('view'):'topics';
let track=params.get('track')||'', filter=params.get('filter')||'', data;
const num=n=>n==null?'—':Number(n).toLocaleString('zh-CN');
const date=s=>s?new Date(s*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}):'—';
const likeDateFormat=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
const likeDate=s=>s?likeDateFormat.format(s*1000):'—';
const likeTime=s=>s?h('time',{class:'like-time',datetime:new Date(s*1000).toISOString()},likeDate(s)):'—';
const likePeriod=t=>t.likeStart?'点赞 > 6,000 · '+likeDate(t.likeStart)+' 至 '+likeDate(t.likeEnd):'暂无点赞 > 6,000 的视频发布时间';
const div=(cls,...kids)=>h('div',{class:cls},...kids);
const meta=(...kids)=>div('meta',...kids);
const empty=s=>div('empty',s);
const wrap=fn=>async e=>{try{await fn(e)}catch(err){if(err.name!=='AbortError'){status(err.message,true);if(dialog.open)dialog.querySelector('[role=status]').textContent=err.message}}};
const btn=(txt,fn,cls='')=>button(txt,wrap(fn),cls);
const main=(txt,fn)=>btn(txt,fn,'today-primary');
const href=(view,extra={})=>'/STASS/radar/?'+new URLSearchParams({track,view,...extra});
const external=(label,url)=>/^https:\/\/(www\.)?douyin\.com\//.test(url)||/^https?:\/\//.test(url)?h('a',{href:url,target:'_blank',rel:'noopener noreferrer',class:'title'},label+' ↗'):label;
const tag=t=>h('span',{class:'tag'+(['突发事件','高热','重点'].includes(t)?' hot':'')},t);
const title=(txt,fn)=>btn(txt,fn,'title');
const heading=(txt,...actions)=>h('h2',{class:'headline'},txt,div('actions',...actions));
const field=(label,name,value='',type='text')=>h('label',{},label,h('input',{name,value,type,required:true}));
const select=(name,options,value,change)=>h('select',{name,'aria-label':name,onchange:change||(()=>{})},
  options.map(([v,label])=>h('option',{value:v,selected:v===value},label)));
const states=['重点','非淘汰','淘汰'].map(x=>[x,x]);
async function api(action,args={}){
  const r=await fetch('/STASS/api/v1/radar/action',{method:'POST',headers:{'Content-Type':'application/json'},signal,body:JSON.stringify({action,track,...args})});
  const obj=await r.json();
  if(!r.ok)throw Error(r.status===409?'记录已更新，请刷新页面后重试':obj.error||'连接失败');
  return obj;
}
function show(name,...kids){
  dialog.replaceChildren(div('flex',h('h2',{},name),btn('关闭',()=>dialog.close())),h('div',{role:'status',class:'error'}),...kids);
  if(!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
}
function form(fields,save,caption='保存'){
  return h('form',{onsubmit:wrap(async e=>{
    e.preventDefault();const f=e.currentTarget,b=f.querySelector('[type=submit]');b.disabled=true;
    try{await save(Object.fromEntries(new FormData(f)))}finally{b.disabled=false}
  })},fields,h('button',{type:'submit',class:'today-primary'},caption));
}
function newTrack(){
  show('新建赛道',form([field('赛道名称','name')],async values=>{
    const t=await api('track',values); location.href=href('accounts',{track:t.id});
  }));
}
function edit(x){
  show(x?'编辑账号':'添加抖音账号',form([field('账号主页','url',x?.url,'url'),
    h('label',{},'账号名称（可选）',h('input',{name:'name',value:x?.name||''})),
    h('label',{},'状态',select('state',states,x?.state||'非淘汰')),
    meta('每轮双周迭代重新计算重点名单。淘汰后停止采集，历史记录保留。')],async values=>{
      await api('account',{...values,id:x?.id,revision:x?.revision});dialog.close();await load();
    }),x&&btn('从赛道移除',async()=>{if(confirm('确认移除此账号并保留历史？')){await api('remove',{id:x.id,revision:x.revision});dialog.close();await load()}}));
}
function table(headers,rows){
  if(!rows.length)return empty('当前条件下暂无记录');
  return div('scroll',h('table',{},h('thead',{},h('tr',{},headers.map(c=>h('th',{},c)))),
    h('tbody',{},rows.map(row=>h('tr',{},row.map(c=>h('td',{},c??'—')))))));
}
function videos(vs){
  return table(['编号','视频 / 作者','收藏','点赞','评论','转发','播放','发布时间'],vs.map(v=>[
    serialBadge(v.serial)||'—',div('',external(v.title||'查看原视频',v.url),meta(v.author||data.accounts.find(x=>x.sec===v.sec)?.name||'—')),
    ...['collect','like','comment','share'].map(k=>num(v[k])),v.play?num(v.play):h('span',{title:v.play===0?'官网原值 0，无法确认真实曝光':'平台未提供'},'—'),date(v.published)]));
}
async function account(x){
  const list=x.state==='淘汰'?[]:(await api('videos',{sec:x.sec})).videos;
  show(x.name,meta(serialBadge(x.serial),'  ',external('抖音主页',x.url)),div('explain',x.bio||''),div('explain',x.reason||'暂无排名'),
    btn('编辑账号',()=>edit(x)),heading('近 30 天视频'),videos(list.sort((a,b)=>b.collect-a.collect)));
}
async function detail(t){
  const ids=new Set(t.ids);
  const list=(await api('videos',{days:60})).videos.filter(v=>ids.has(v.id)).sort((a,b)=>b.collect-a.collect);
  show(t.title,meta(serialBadge(t.serial),'  ',t.alerts.map(tag)),div('explain',t.analysis||'暂无解读'),
    div('explain',t.eventDate,t.source?external('  核验来源',t.source):''),div('explain',[t.vendor,t.product,t.step,t.event].filter(Boolean).join(' · ')),
    div('explain','反常识  '+(t.hook||'—')+'　利益点  '+(t.benefit||'—')),meta('话术关键词  '+(t.words||'—')),
    div('topic',main('拓展这个选题',()=>{location.href=href('expand',{topic:t.id})}),meta('最早出现 '+date(t.first),' · 首次达标 '+date(t.crossed))),
    meta(likePeriod(t)),
    heading('原视频 · '+list.length+' 条'),videos(list));
}
function topicLine(t,i,compact=false){
  return div('topic',!compact&&h('b',{},String(i+1).padStart(2,'0')),div('',title(t.title,()=>detail(t)),
    meta(t.alerts.map(tag),t.count+' 条视频 · '+t.authors+' 个账号 · 最高收藏 '+num(t.top)),
    meta(likePeriod(t)),
    !compact&&t.analysis&&div('explain',t.analysis.slice(0,105))));
}
function overview(){
  const ts=data.topics,check={all:()=>true,new:t=>t.alerts.some(a=>['48小时新题','首次过线'].includes(a)),event:t=>!!t.event,hot:t=>t.hot};
  const groups=[['all','候选选题'],['new','新题与首次过线'],['event','突发与待核事件'],['hot','高热选题']];
  const ledger=div('statline',groups.map(([k,l])=>btn([l,h('strong',{},ts.filter(check[k]).length)],()=>{filter=k;render();document.querySelector('#list').scrollIntoView()})));
  const score=t=>Number(t.hot)+Number(check.new(t));
  const lead=[...ts].sort((a,b)=>score(b)-score(a)||b.total-a.total).slice(0,4);
  const events=ts.filter(check.event).slice(0,3),viral=data.accounts.filter(a=>a.viral&&a.state==='重点');
  const split=div('split',div('',heading('今日值得拍',meta('近 14 天 · 仅重点账号')),lead.length?lead.map((t,i)=>topicLine(t,i)):empty('尚无最高收藏超过 3,000 的候选选题')),
    div('aside',heading('事件追踪'),events.length?events.map(t=>topicLine(t,0,true)):empty('暂无突发事件'),heading('低粉爆款',meta('粉丝少于 3 万')),
    viral.length?viral.map(x=>div('topic',div('',title(x.name,()=>account(x)),meta(num(x.fans)+' 粉丝 · '+x.hits+' 条收藏过万')))):empty('本轮未发现达标账号')));
  const list=ts.filter(check[filter]||check.all);
  const cols=['编号','短视频题目话术','视频数','账号数','收藏中位数','最高收藏','总收藏','厂商','产品 / 模型','具体环节','事件','反常识','利益点','话术关键词','起始时间','截止时间'];
  const order=[0,1,14,15,...cols.slice(2,14).map((_,i)=>i+2)];
  const area=div('');let sort='total';
  const mask=JSON.parse(localStorage.getItem('radar-cols')||'[]');
  function draw(){
    const visible=order.filter(i=>!mask.includes(i));
    area.replaceChildren(table(visible.map(i=>cols[i]),list.sort((a,b)=>b[sort]-a[sort]).map(t=>{
      const row=[serialBadge(t.serial),
      div('',title(t.title,()=>detail(t)),meta(t.alerts.map(tag))),t.count,t.authors,num(t.median),num(t.top),num(t.total),
      ...['vendor','product','step','event','hook','benefit','words'].map(k=>t[k]||'—'),
      likeTime(t.likeStart),likeTime(t.likeEnd)];
      return visible.map(i=>row[i]);
    })));
  }
  draw();
  return [ledger,split,h('section',{id:'list'},heading('全部候选选题',select('预警',groups,filter||'all',e=>{filter=e.target.value;render()}),
    select('排序',[['total','总收藏 ↓'],['median','中位数 ↓'],['top','最高收藏 ↓'],['count','视频数 ↓'],['authors','账号数 ↓']],sort,e=>{sort=e.target.value;draw()}),
    btn('显示字段',()=>show('显示字段',div('stack',order.slice(2).map(i=>h('label',{},h('input',{type:'checkbox',checked:!mask.includes(i),
      onchange:e=>{if(e.target.checked)mask.splice(mask.indexOf(i),1);else mask.push(i);localStorage.setItem('radar-cols',JSON.stringify(mask));draw()}}),cols[i])))))),area)];
}

async function allVideos(){
  const list=(await api('videos')).videos.sort((a,b)=>b.published-a.published);
  show('赛道账号视频表',meta(serialBadge(data.tables.find(x=>x.tab==='videos').serial),' · 近 30 天 · '+list.length+' 条'),videos(list));
}
function accounts(){
  const xs=data.accounts.filter(a=>!filter||a.state===filter).sort((a,b)=>(a.rank||999)-(b.rank||999));
  return [heading('赛道账号表',btn('查看视频表',allVideos),select('状态',[['','全部账号 · '+data.accounts.length],...states],filter,e=>{filter=e.target.value;render()}),main('添加账号',()=>edit())),
    meta('近 30 天 · 每 14 天更新 · 点击账号查看作品与上榜依据'),
    table(['编号','账号','状态','排名','变化','粉丝','视频数','总收藏','收藏中位数','最高收藏','过万','上榜 / 淘汰原因','上次采集','操作'],
    xs.map(x=>[serialBadge(x.serial),div('',title(x.name,()=>account(x)),meta(x.gap||(x.complete===false?'覆盖不完整':x.source))),tag(x.state),x.rank,
      x.previousRank&&x.rank?x.previousRank-x.rank:'—',num(x.fans),x.count,num(x.total),num(x.median),num(x.top),x.hits,x.reason||'—',date(x.captured),btn('编辑',()=>edit(x))]))];
}
function rating(obj,redraw){
  const kind=obj.tab?'tables':'expansionRows',label=obj.name||obj.video.title||obj.videoId;
  const value=()=>obj.rating?.score||0;
  const stars=h('span',{class:'radar-stars',role:'slider',tabIndex:0,'aria-label':label+' 评分',
    'aria-valuemin':0,'aria-valuemax':5,'aria-valuenow':value(),'aria-valuetext':value()?value()+' 分':'未评分',
    title:'按半星打分，再次点击相同分值清除。方向键调整，Delete 清除。'},
    Array.from({length:5},()=>h('span',{},'★')));
  const paint=n=>stars.style.setProperty('--fill',n*20+'%');
  const pointer=e=>Math.min(5,Math.max(.5,Math.ceil(10*(e.clientX-stars.getBoundingClientRect().left)/stars.offsetWidth)/2));
  paint(value());
  async function save(change){
    if(obj.saving)return;
    obj.saving=true;
    stars.setAttribute('aria-busy','true');
    try{
      const args={kind,id:obj.id,revision:obj.revision,...change};
      await api('rate',{...args,dryRun:true});
      Object.assign(obj,await api('rate',args));
      redraw();
      document.getElementById('score-'+obj.id)?.focus({preventScroll:true});
      status('评分已保存');
    }finally{delete obj.saving;paint(value());stars.removeAttribute('aria-busy')}
  }
  stars.id='score-'+obj.id;
  stars.onpointermove=e=>{if(!obj.saving)paint(pointer(e))};
  stars.onpointerleave=()=>paint(value());
  stars.onclick=wrap(e=>save({score:pointer(e)===value()?null:pointer(e)}));
  stars.onkeydown=wrap(e=>{
    const delta={ArrowRight:.5,ArrowUp:.5,ArrowLeft:-.5,ArrowDown:-.5,Home:-5,Delete:-5,End:5}[e.key];
    if(delta==null)return;
    e.preventDefault();return save({score:Math.min(5,Math.max(0,value()+delta))||null});
  });
  const note=obj.rating?.note||'';
  const edit=btn(note?'查看理由':'写理由',()=>{
    if(obj.saving)return;
    show('评分说明',div('explain',label),form([
      h('label',{},'评分',select('score',[['','未评分'],...Array.from({length:10},(_,i)=>[String((i+1)/2),(i+1)/2+' 分'])],value()?String(value()):'')),
      h('label',{},'理由',h('textarea',{name:'note',value:note,rows:5,maxLength:2000}))
    ],async v=>{await save({score:Number(v.score)||null,note:v.note});dialog.close()}));
  },'rating-note');
  edit.title=note||'填写评分理由';
  return div('rating-box',stars,div('rating-caption',value()?value()+' 分':'未评分',edit));
}

const searchState={queued:'等待采集',running:'采集中',done:'已完成',partial:'部分完成',failed:'采集失败'};
function expansionTable(tab,batches,focusId){
  const records=new Map(data.expansionRows.filter(r=>r.tableId===tab.id).map(r=>[r.videoId,r]));
  let q=batches.find(x=>x.id===focusId)||batches[0],period='14',sort='collect',filterBy='all';
  const section=h('section',{class:'expansion-table','aria-label':tab.name});
  function draw(){
    const unique=new Map();
    for(const v of q.results||[]){
      if(v?.collect>3000&&v.published>=q.at-Number(period)*86400&&v.published<=q.at&&records.has(String(v.id)))
        unique.set(String(v.id),v);
    }
    const rows=[...unique].map(([id,v])=>({v,r:records.get(id)}));
    const score=x=>x.r.rating?.score;
    const shown=rows.filter(x=>filterBy==='all'||(filterBy==='rated'?!!score(x):!score(x)));
    shown.sort((a,b)=>{
      if(sort==='score'||sort==='asc'){
        if(!score(a)||!score(b))return !!score(b)-!!score(a);
        return (sort==='asc'?1:-1)*(score(a)-score(b));
      }
      const field=sort==='top5'?'collect':sort;
      return (b.v[field]??-1)-(a.v[field]??-1);
    });
    if(sort==='top5')shown.splice(5);
    const menu=(label,options,value,change)=>select(label,options,value,e=>{change(e.target.value);draw()});
    const controls=div('actions',
      menu('搜索批次',batches.map((b,i)=>[b.id,(i?'历史':'最新')+' · '+date(b.at)+' · '+searchState[b.status]]),q.id,id=>q=batches.find(b=>b.id===id)),
      menu('发布时间',[['14','近 14 天'],['7','近 7 天']],period,x=>period=x),
      menu('评分筛选',[['all','全部评分'],['rated','已评分'],['unrated','未评分']],filterBy,x=>filterBy=x),
      menu('排序',[['collect','收藏 ↓'],['top5','收藏 Top 5'],['like','点赞 ↓'],['comment','评论 ↓'],['share','转发 ↓'],['score','评分 ↓'],['asc','评分 ↑'],['published','发布时间 ↓']],sort,x=>sort=x));
    const explanation=h('details',{},h('summary',{},'搜索详情'),meta(serialBadge(q.serial),'  ',q.title),
      meta(q.keywords.join(' / ')),div('explain',q.note||searchState[q.status]));
    const head=btn('评分'+(sort==='score'?' ↓':sort==='asc'?' ↑':''),()=>{sort=sort==='score'?'asc':'score';draw()},'rating-sort');
    const grid=table(['编号','视频 / 作者',head,'收藏','点赞','评论','转发','播放','发布时间'],
      shown.map(({v,r})=>[serialBadge(r.serial),div('',external(v.title||'查看原片',v.url),meta(v.author||'—')),rating(r,draw),
        ...['collect','like','comment','share'].map(k=>num(v[k])),v.play?num(v.play):'—',date(v.published)]));
    grid.querySelector('th:nth-child(3)')?.setAttribute('aria-sort',sort==='score'?'descending':sort==='asc'?'ascending':'none');
    section.replaceChildren(div('flex',div('expansion-title',h('h2',{},tab.name),
      meta(serialBadge(tab.serial),'　',tag(searchState[q.status]),rows.length+' 条视频 · '+new Set(rows.map(x=>x.v.sec||x.v.author).filter(Boolean)).size+' 个账号 · '+batches.length+' 次拓展')),
      div('actions','选题评分',rating(tab,draw))),div('flex toolbar',controls,explanation),
      rows.length?grid:empty(({queued:'等待采集',running:'正在采集',failed:'采集失败，请查看搜索详情'})[q.status]||'本批次近 '+period+' 天没有收藏超过 3,000 的视频'));
    for(const [i,tr] of grid.querySelectorAll('tbody tr').entries())tr.id='row-'+shown[i].r.id;
  }
  draw();
  return section;
}
function expansion(){
  const t=data.topics.find(x=>x.id===params.get('topic'));
  const words=t?[t.product||t.vendor,t.step,t.event,t.title.split(/[，？：]/)[0]].filter(Boolean):[];
  const editWords=h('textarea',{name:'words',required:true,value:[...new Set(words)].join('\n'),placeholder:'每行一个关键词，可手动调整'});
  const label=field('要拓展的选题','title',t?.title);
  function suggest(){
    const text=label.querySelector('input').value.trim();
    if(!text)throw Error('请先输入选题');
    const core=(t?.product||text.match(/[a-zA-Z][a-zA-Z0-9. -]*/)?.[0]||text.slice(0,12)).trim();
    editWords.value=[...new Set([text,core+' 教程',core+' '+(t?.step||'实操'),core+' 案例'])].join('\n');
  }
  if(t&&words.length<2)suggest();
  const openSearch=()=>show('搜索条件',form([label,btn('生成关键词',suggest),h('label',{},'关键词 · 2–5 个',editWords),
    field('每组搜索最多页数（1–10）','pages',3,'number'),meta('搜索近 7 天和 14 天。官网逐页报价并扣费，采集结果仅保留收藏超过 3,000 的视频。')],
    async v=>{
      const args={title:v.title,keywords:v.words.split(/[，,\n]/),pages:v.pages,topicId:v.title.trim()===t?.title?t.id:undefined};
      await api('expand',{...args,dryRun:true});
      const q=await api('expand',args);location.href=href('expand',{batch:q.id});
    },'提交官网搜索'));
  const groups=data.tables.filter(x=>x.tab==='expand').map(tab=>({
    tab,batches:data.searches.filter(q=>tab.searchIds.includes(q.id))
  })).filter(x=>x.batches.length).sort((a,b)=>b.batches[0].at-a.batches[0].at);
  const row=data.expansionRows.find(x=>x.id===params.get('row'));
  const batch=row?.searchId||params.get('batch');
  const selected=row?.tableId||params.get('table')||groups.find(g=>g.tab.searchIds.includes(batch))?.tab.id;
  const area=div('expansion-list');
  function draw(id){
    area.replaceChildren(...groups.filter(g=>!id||g.tab.id===id).map(g=>expansionTable(g.tab,g.batches,batch)));
    if(!area.childElementCount)area.append(empty(id?'该选题拓展表不存在':'暂无拓展表。点击「新建拓展」搜索选题。'));
  }
  const picker=select('选择选题',[['','全部选题 · '+groups.length],...groups.map(g=>[g.tab.id,g.tab.name])],selected||'',e=>{
    const id=e.target.value;
    history.replaceState(null,'',href('expand',id?{table:id}:{}));draw(id);
  });
  draw(selected);
  if(t&&!dialog.open)openSearch();
  if(row)requestAnimationFrame(()=>document.getElementById('row-'+row.id)?.scrollIntoView({block:'center'}));
  return [div('flex expansion-tools',div('actions',h('h2',{},'选题拓展表'),picker),
    div('actions',btn('刷新结果',load),main('新建拓展',openSearch))),area];
}
function runs(){
  return [heading('官网采集与分析',btn('刷新',load)),meta('费用以官网回执为准 · 待结算项目显示为 —'),
    table(['编号','任务','时间','状态','覆盖','预计积分','实际扣费','退回','备注'],data.runs.map(r=>[serialBadge(r.serial),r.task,date(r.at),r.status,r.coverage,num(r.estimated),num(r.charged),num(r.refund),r.note]))];
}
function render(){
  const side=root.querySelector('nav');
  const nav=Object.entries(pages).map(([k,v],i)=>{
    const a=link(v,href(k));if(k===page)a.setAttribute('aria-current','page');
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');
    const p=document.createElementNS(svg.namespaceURI,'path');p.setAttribute('d',icons[i]);p.setAttribute('fill','none');p.setAttribute('stroke','currentColor');p.setAttribute('stroke-width',1.6);svg.append(p);a.prepend(svg);return a;
  });
  side.replaceChildren(div('today-side-title','选题雷达'),...nav,div('today-side-group','我的赛道'),
    ...data.tracks.map(t=>h('a',{href:href(page,{track:t.id}),'aria-current':t.id===track?'page':null},t.name)),btn('＋ 新建赛道',newTrack,'today-plain'));
  const tab=data.tables.find(x=>x.tab===page&&page!=='expand');
  const head=div('today-heading',div('',meta('工作台  /  ',data.tracks.find(x=>x.id===track)?.name||'我的赛道','  ',serialBadge(data.serial),tab&&serialBadge(tab.serial)),h('h1',{},pages[page])),
    div('actions',page==='topics'&&data.topics.length>0&&meta('更新于 '+date(data.topics[0].updated)),track&&select('切换赛道',data.tracks.map(t=>[t.id,t.name]),track,e=>location.href=href(page,{track:e.target.value})),
    page==='topics'&&track&&btn('重算指标',async()=>{await api('recompute');await load();status('已按最新库存重算现有选题')})));
  const area=track?({topics:overview,accounts,expand:expansion,runs})[page]():div('empty',main('创建第一个赛道',newTrack));
  const warning=data.tracks.find(x=>x.id===track)?.warning;
  content.replaceChildren(head,...(warning?[div('coverline',tag('覆盖不完整'),warning)]:[]),div('',area));
}
async function load(){
  if(page==='expand'){
    for(const k of ['table','batch','row'])params.delete(k);
    for(const [k,v] of new URLSearchParams(location.search))params.set(k,v);
  }
  data=await api('overview');track=data.track;
  render();
}
wrap(async()=>{
  await load();
  const id=params.get('id'),kind=params.get('kind');
  if(!id)return;
  if(kind==='accounts')return account(await api('get',{kind,id}));
  if(kind==='videos')return show('原视频',videos([await api('get',{kind,id})]));
  if(kind==='tables'){const t=await api('get',{kind,id});if(t.tab==='videos')return allVideos();location.replace(href(t.tab,t.tab==='expand'?{table:id}:{}));return}
  if(kind==='runs'){location.replace(href('runs'));return}
  if(kind==='searches'||kind==='expansionRows'){location.replace(href('expand',kind==='searches'?{batch:id}:{row:id}));return}
  if(!kind||kind==='topics')await detail(await api('get',{kind:'topics',id}));
})()
