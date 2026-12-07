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
    heading('原视频 · '+list.length+' 条'),videos(list));
}
function topicLine(t,i,compact=false){
  return div('topic',!compact&&h('b',{},String(i+1).padStart(2,'0')),div('',title(t.title,()=>detail(t)),
    meta(t.alerts.map(tag),t.count+' 条视频 · '+t.authors+' 个账号 · 最高收藏 '+num(t.top)),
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
  const cols=['编号','短视频题目话术','视频数','账号数','收藏中位数','最高收藏','总收藏','厂商','产品 / 模型','具体环节','事件','反常识','利益点','话术关键词'];
  const area=div('');let sort='total';
  const mask=JSON.parse(localStorage.getItem('radar-cols')||'[]');
  function draw(){
    const visible=(_,i)=>!mask.includes(i);
    area.replaceChildren(table(cols.filter(visible),list.sort((a,b)=>b[sort]-a[sort]).map(t=>[serialBadge(t.serial),
      div('',title(t.title,()=>detail(t)),meta(t.alerts.map(tag))),t.count,t.authors,num(t.median),num(t.top),num(t.total),
      ...['vendor','product','step','event','hook','benefit','words'].map(k=>t[k]||'—')].filter(visible))));
  }
  draw();
  return [ledger,split,h('section',{id:'list'},heading('全部候选选题',select('预警',groups,filter||'all',e=>{filter=e.target.value;render()}),
    select('排序',[['total','总收藏 ↓'],['median','中位数 ↓'],['top','最高收藏 ↓'],['count','视频数 ↓'],['authors','账号数 ↓']],sort,e=>{sort=e.target.value;draw()}),
    btn('显示字段',()=>show('显示字段',div('stack',cols.slice(2).map((c,i)=>h('label',{},h('input',{type:'checkbox',checked:!mask.includes(i+2),
      onchange:e=>{if(e.target.checked)mask.splice(mask.indexOf(i+2),1);else mask.push(i+2);localStorage.setItem('radar-cols',JSON.stringify(mask));draw()}}),c)))))),area)];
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
  return div('split',div('',heading('拓展记录',btn('刷新结果',load)),data.searches.length?data.searches.map(q=>{
    const rows=q.results||[];
    return div('topic',div('',h('strong',{},q.title),meta(date(q.at),' · ',q.keywords.join(' / ')),
      meta(({queued:'等待采集',running:'采集中',done:'已完成',partial:'部分完成',failed:'采集失败'})[q.status],q.note||''),
      ...[7,14].map(days=>{const top=rows.filter(v=>v.published>=q.at-days*86400&&v.published<=q.at&&v.collect>3000).sort((a,b)=>b.collect-a.collect).slice(0,5);
        return top.length?div('',heading('近 '+days+' 天 · Top '+top.length),videos(top)):null})));
  }):empty('选中一个题目，或输入需要研究的主题。')),
  div('aside',heading('搜索条件'),form([label,btn('生成关键词',suggest),h('label',{},'关键词 · 2–5 个',editWords),
    field('每组搜索最多页数（1–10）','pages',3,'number'),meta('搜索近 7 天和 14 天。官网逐页报价并扣费，采集结果仅保留收藏超过 3,000 的视频。')],
    async v=>{await api('expand',{title:v.title,keywords:v.words.split(/[，,\n]/),pages:v.pages});location.href=href('expand')},'提交官网搜索')));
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
  const tab=data.tables.find(x=>x.tab===page);
  const head=div('today-heading',div('',meta('工作台  /  ',data.tracks.find(x=>x.id===track)?.name||'我的赛道','  ',serialBadge(data.serial),tab&&serialBadge(tab.serial)),h('h1',{},pages[page])),
    div('actions',page==='topics'&&data.topics.length>0&&meta('更新于 '+date(data.topics[0].updated)),track&&select('切换赛道',data.tracks.map(t=>[t.id,t.name]),track,e=>location.href=href(page,{track:e.target.value})),
    page==='topics'&&track&&btn('重算指标',async()=>{await api('recompute');await load();status('已按最新库存重算现有选题')})));
  const area=track?({topics:overview,accounts,expand:expansion,runs})[page]():div('empty',main('创建第一个赛道',newTrack));
  const warning=data.tracks.find(x=>x.id===track)?.warning;
  content.replaceChildren(head,...(warning?[div('coverline',tag('覆盖不完整'),warning)]:[]),div('',area));
}
async function load(){
  data=await api('overview');track=data.track;
  render();
}
wrap(async()=>{
  await load();
  const id=params.get('id'),kind=params.get('kind');
  if(!id)return;
  if(kind==='accounts')return account(await api('get',{kind,id}));
  if(kind==='videos')return show('原视频',videos([await api('get',{kind,id})]));
  if(kind==='tables'){const t=await api('get',{kind,id});if(t.tab==='videos')return allVideos();location.replace(href(t.tab));return}
  if(kind==='runs'||kind==='searches'){location.replace(href(kind==='runs'?'runs':'expand'));return}
  if(!kind||kind==='topics')await detail(await api('get',{kind:'topics',id}));
})()
