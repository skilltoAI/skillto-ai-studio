/* Author migration for the authorized public 385712/S01 source. */
import { readFile, writeFile, mkdir, copyFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { parse } from 'acorn';
import { writeJson } from './package.mjs';

const [sourcePath, referencePath, demoPath, outPath] = process.argv.slice(2);
if (!outPath) throw new Error('extract-s01 SOURCE_TEMPLATE VERIFIED_INSTANCE DEMO_PHOTOS OUTPUT_DRAFT');
const source = resolve(sourcePath);
const reference = resolve(referencePath);
const demoPathFull = resolve(demoPath);
const output = resolve(outPath);
await mkdir(output,{recursive:false});
for (const folder of ['compositions','assets','licenses']) await mkdir(join(output,folder));
const input = (directory,path) => readFile(join(directory,path),'utf8');
const original = path => input(join(source,'core'),path);
const assigned = async (directory,path) => {
  const text = await input(directory,path);
  return JSON.parse(text.slice(text.indexOf('=')+1).trim().replace(/;$/,''));
};
function select(text,names) {
  const nodes = parse(text,{ecmaVersion:'latest'}).body;
  const found = new Set();
  const chunks = [];
  for (const node of nodes) {
    const ids = node.id ? [node.id.name] : (node.declarations || []).map(row => row.id.name);
    if (!ids.some(name => names.includes(name))) continue;
    chunks.push(text.slice(node.start,node.end));
    for (const id of ids) found.add(id);
  }
  if (!names.every(name => found.has(name))) throw new Error('Missing original declaration: '+names.filter(name => !found.has(name)).join(', '));
  return chunks.join('\n\n');
}
const tools = select(await original('lib.js'),['clamp','lerp','pr','hash','noise','EZ','mk','place','show','shake']);
const effects = select(await original('core.js'),[
  'beatPulse','smooth','TX','setTxt','stageBG','sparks','glow','stars','chars','charsAt','GLY','scrambleAt','dimLine',
  'dimAt','TRANS','tFlash','tCircle','transRender','wall3d','wallFrames','scanSweep','radialLines','shockRing','zoomPunch',
]);
const preserved = (await original('scenes/broll.js')).split(/\}\)\(\);/)[0].trim()+'})();\n'+await original('scenes/s01.js');
const sourceScene = (tools+'\n\n'+effects+'\n\n'+preserved)
  .replace(/^\s*TKF\.push\(.*\);\s*$/m, '')
  .replaceAll('window.CURRENT_UNIT','state.currentUnit')
  .replaceAll('window.SUBS_HIDE.push','state.captionWindows.push')
  .replaceAll('.motion\`','.stcomp\`')
  .replaceAll("'Geist Mono'","\${fonts.mono}")
  .replaceAll("background:#11141c","background:\${palette.surface}")
  .replaceAll("#141a3a 0%","#141a3a 0%")
  .replaceAll("#080b1c 55%","\${palette.background} 55%")
  .replaceAll("'#7DB2FF'","palette.accent")
  .replaceAll("'#F5B92E'","palette.warm");
const cue = Object.fromEntries(Object.entries(await assigned(reference,'native-anchors.js').catch(async () => {
  const text = await input(reference,'native-anchors.js');
  return JSON.parse(text.slice(text.indexOf('=')+1,text.lastIndexOf('};')+1));
})).slice(0,12));
const timing = await assigned(join(source,'core/data'),'timemap.js');
const beat = await assigned(join(source,'core/data'),'beats.js');
const reused = await assigned(reference,'user-input.js');
const layouts = await original('style.css');
const css = layouts.split('\n').filter(line => !/^(html,body|body)\{/.test(line)).join('\n')
  .replace('url(assets/grain.png)','url("__STCOMP_GRAIN__")')
  .replaceAll("background:#050607","background:var(--stcomp-background,#050607)")
  .replaceAll("'Geist Mono'","var(--stcomp-mono,'Geist Mono')");
await writeFile(join(output,'assets/stage.css'),css);
const header = [
  '/* Derived from public 385712/S01 and its overlapping A layer, MIT. See licenses. */',
  'const CUE = '+JSON.stringify(cue)+';',
  'const BEATS = '+JSON.stringify(beat.beats.filter(row => row[0] < 15))+';',
  'const BR = {A:'+JSON.stringify([timing.A[0],timing.A[0]+timing.A[1]])+'};',
  'const NATIVE_CUE = id => CUE[id];',
  'const O = t => t < '+timing.A[0]+' ? t : t + '+timing.INS[0][1]/60+';',
  'let fontsReady;',
  "const duration = 860/60;",
  'export async function mount({root,width,height,content,media,palette,fonts,assetUrl,stage}) {',
  "  fontsReady ||= Promise.all([['Noto Sans SC','noto.ttf','100 900'],['Anton','anton.ttf','400'],['Geist Mono','geist-mono.woff2','100 900']].map(async ([family,file,weight]) => {",
  "    const face = new FontFace(family,'url('+assetUrl('assets/'+file)+')',{weight});",
  "    document.fonts.add(await face.load());",
  "  }));",
  "  await fontsReady;",
  "  const style = await (await fetch(assetUrl('assets/stage.css'))).text();",
  "  root.style.setProperty('--stcomp-background',palette.background);",
  "  root.style.setProperty('--stcomp-mono',JSON.stringify(fonts.mono));",
  "  const layer = stage(root,width,height,style.replace('__STCOMP_GRAIN__',assetUrl('assets/grain.png')));",
  "  const $ = layer.element;",
  "  const state = {currentUnit:'A',captionWindows:[]};",
  "  const USER_INPUT = {selected:['A','S01']};",
  "  const RAW_TEXT = key => content[key];",
  "  const TEXT_GLOBAL = text => String(text ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('\"','&quot;');",
  "  const TEXT = key => TEXT_GLOBAL(RAW_TEXT(key));",
  "  const fxDraw = layer.draw;",
  "  const SOURCE_S = () => {}; // Audio events have been captured as the native isolated effects track.",
  "  function SC(start,end,background,_label,options={}) {",
  "    const scene = layer.scene(start,end,background,options);",
  "    if (!options.noGrid) stageBG(scene,options.gridOpt);",
  "    return scene;",
  "  }",
  "  function setFrame(image,name) {",
  "    const match = name.match(/^sc\\/wall2\\/(\\d+)\\/f_(\\d+)/);",
  "    if (!match) throw new Error('Undeclared scene image: '+name);",
  "    const asset = media.wall[Number(match[1])];",
  "    const url = asset.frames.length ? asset.frames[(Number(match[2])-1)%asset.frames.length] : asset.url;",
  "    if (image._source !== url) { image.src = url; image._source = url; }",
  "  }",
  "  const BG=palette.background, SILVER=palette.text, BLUE2=palette.accent, BLUE=palette.accent==='#7DB2FF'?'#2F7BFF':palette.accent, GOLD=palette.warm, DIM='rgba(233,236,239,.34)';",
  "  const AN = (size,col=SILVER,ls=0) => 'font:400 '+size+'px/.9 '+JSON.stringify(fonts.display)+',sans-serif;letter-spacing:'+ls+'px;color:'+col+';text-transform:uppercase';",
  "  const HV = (size,col=SILVER,ls=-2) => 'font:900 '+size+'px/1.04 '+JSON.stringify(fonts.title)+',sans-serif;letter-spacing:'+ls+'px;color:'+col;",
  "  const MONO = (size,col=DIM,ls=3) => 'font:500 '+size+'px '+JSON.stringify(fonts.mono)+',monospace;letter-spacing:'+ls+'px;color:'+col+';text-transform:uppercase';",
  "  const grad = stops => 'background:linear-gradient(180deg,'+stops+');background-clip:text;-webkit-background-clip:text;-webkit-text-fill-color:transparent;filter:drop-shadow(0 6px 0 rgba(0,0,0,.55)) drop-shadow(0 18px 30px rgba(0,0,0,.6))';",
  "  const METAL = grad('#fff 0%,'+SILVER+' 45%,#9AA2AA 100%');",
  "  const GOLDF = grad('#FFE58A 0%,'+GOLD+' 55%,#C98A10 100%');",
  "  const BLUEF = grad('#BFD9FF 0%,'+BLUE2+' 50%,#1F5FE0 100%');",
];
const trailer = [
  "  const label = document.createElement('div');",
  "  label.style.cssText='position:absolute;left:72px;top:40px;font:500 24px '+JSON.stringify(fonts.mono)+',monospace;letter-spacing:3px;color:#a5b2c0';",
  "  label.textContent = content.heading;",
  "  $('ov').append(label);",
  "  return time => {",
  "    layer.seek(time);",
  "    transRender(time);",
  "    $('grain').style.backgroundPosition = Math.floor(hash(Math.floor(time*24))*256)+'px 0';",
  "    $('fade').style.opacity = clamp((time-(duration-.5))/.45);",
  "  };",
  "}",
];
await writeFile(join(output,'compositions/s01.mjs'),header.join('\n')+'\n'+sourceScene+'\n'+trailer.join('\n')+'\n');
const sourceTextKeys = Object.keys(reused.content).filter(key => /^(A|S01)\.text\d{3}$/.test(key));
const content = Object.fromEntries(sourceTextKeys.map(key => [key,reused.content[key]]));
content.heading = '三个月的创作';
const slots = Object.fromEntries(['heading',...sourceTextKeys].map(key => [key,
  {type:'string',maxLength:key==='heading' ? 30 : /S01\.text0(3[5-8]|4[02569])$/.test(key) ? 12 : 30}]));
const photos = ['demo-1.png','demo-2.png','demo-3.png'];
for (const [index,file] of photos.entries()) await copyFile(join(demoPathFull,['card-01.png','card-02.png','card-03.png'][index]),join(output,'assets',file));
for (const [from,to] of [['NotoSansSC.ttf','noto.ttf'],['Anton-Regular.ttf','anton.ttf'],['GeistMono-normal-500.woff2','geist-mono.woff2']]) {
  await copyFile(join(reference,'fonts',from),join(output,'assets',to));
}
await copyFile(join(reference,'assets/grain.png'),join(output,'assets/grain.png'));
await copyFile(join(reference,'audio-output/native-sfx.wav'),join(output,'assets/actions.wav'));
const licenses = ['TEMPLATE-LICENSE.txt','THIRD-PARTY-NOTICES.md','OFL-NotoSansSC.txt','OFL-Geist.txt','OFL-Anton.txt'];
for (const path of licenses) await copyFile(join(source,'licenses',path),join(output,'licenses',path));
const color = (label,usage,value) => ({label,usage,default:value});
await writeJson(join(output,'content.schema.json'),{type:'object',properties:slots,required:Object.keys(slots),additionalProperties:false});
await writeJson(join(output,'demo.json'),{content,media:{wall:photos.map(path => 'assets/'+path)}});
await writeJson(join(output,'stcomp.json'),{
  contractVersion:1,engineMajor:1,id:'kinetic-s01',version:'1.0.0',title:'S01 · 空间卡片与 3D 作品墙',
  description:'空间卡片穿行、远近景深、3D 作品墙、多级标题砸入、进度条与光粒子。适合开场和多素材回顾。',
  width:1920,height:1080,fps:30,semantics:['案例展示','产品展示','强调','枚举','海量案例','数据增长'],themes:['科技','深色','未来感'],
  timing:{nativeFrames:430,minFrames:430,maxFrames:430},overlay:false,
  compositions:[{id:'spatial-wall',entry:'compositions/s01.mjs',startFrame:0,durationFrames:430,zIndex:0}],
  media:{wall:{label:'作品墙图片或视频',kinds:['image','video'],min:1,max:62,minWidth:160,minHeight:90,aspectRatios:['any'],reuse:true,positions:62}},
  palette:{
    background:color('背景','空间暗部和基础底色','#080B1C'),
    surface:color('卡片','浮动媒体卡的窗口底色','#11141C'),
    text:color('文字','高亮标题、辅助信息和银色渐变中段','#E9ECEF'),
    accent:color('主强调','科技蓝标题、辅助标签、光晕高光','#7DB2FF'),
    warm:color('次强调','金色数字与结尾阶段辅助文字','#F5B92E'),
  },
  fonts:{
    title:{label:'语义主标题',default:'Noto Sans SC',allowed:['Arial','Noto Sans SC','Anton']},
    display:{label:'数字与展示字',default:'Anton',allowed:['Arial','Noto Sans SC','Anton']},
    mono:{label:'说明与标签',default:'Geist Mono',allowed:['Geist Mono','Arial','Noto Sans SC']},
  },
  effects:[{file:'assets/actions.wav',startFrame:0,durationFrames:430,gain:1}],
  keyframes:[12,64,122,156,250,336,402,429],licenses:licenses.map(path => 'licenses/'+path),
  source:{url:'https://github.com/motiontemplates/385712',templateId:'385712',groupId:'S01',
    commit:'9dfbe7d7c6a6d4aa03f6f8e2f2285e631099faae',license:'MIT, with OFL font notices',
    notes:'原生14.33秒。场景组含 A 作品墙与 S01 浮动卡片时间重叠。品牌签名属于原交付外层，样例使用 StComp 标准入口。'},
});
console.log(output);
