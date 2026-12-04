import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdir, mkdtemp, copyFile, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { pack, withPackage, writeJson, check, schema } from './package.mjs';
import { compile, run, probe } from './project.mjs';
import { plan } from './plan.mjs';

const directory = dirname(fileURLToPath(import.meta.url));
async function fixture(root,id,overlay=false) {
  const draft=join(root,id);
  await mkdir(join(draft,'compositions'),{recursive:true});
  await mkdir(join(draft,'licenses'));
  const manifest={contractVersion:1,engineMajor:1,id,version:'1.0.0',title:id,description:'StComp integration test',
    width:320,height:180,fps:30,timing:{nativeFrames:150,minFrames:150,maxFrames:300,holdFrame:70},
    semantics:['枚举','案例'],themes:['科技'],overlay,media:{},
    compositions:[{id:'screen',entry:'compositions/main.mjs',startFrame:0,durationFrames:150,zIndex:0}],
    palette:{accent:{label:'Accent',usage:'label fill',default:overlay?'#EE2255':'#2345EF'}},fonts:{},
    keyframes:[0,78,149],licenses:['licenses/internal.txt'],source:{templateId:'fixture',groupId:id,license:'Test'}};
  const contentSchema={type:'object',properties:{title:{type:'string',maxLength:30},
    items:{type:'array',maxItems:3,items:{type:'string'}}},additionalProperties:false,required:['title']};
  const {writeFile}=await import('node:fs/promises');
  await writeJson(join(draft,'stcomp.json'),manifest);
  await writeJson(join(draft,'content.schema.json'),contentSchema);
  await writeJson(join(draft,'demo.json'),{content:{title:'Test'},media:{}});
  await writeFile(join(draft,'licenses/internal.txt'),'Test-generated artwork');
  await writeFile(join(draft,'compositions/main.mjs'),[
    'export function mount({root, content, palette}) {',
    '  const label = document.createElement("div");',
    '  label.style.cssText = "position:absolute;top:18px;left:25px;background:"+palette.accent+";padding:20px;color:white;font:26px Arial";',
    '  label.textContent = content.title;',
    '  root.appendChild(label);',
    '  return t => { label.style.transform = "translateX("+Math.round(16*t)+"px)"; };',
    '}',
  ].join('\n'));
  const release=await pack(draft,join(root,'packs'));
  return {release,manifest,contentSchema,rating: id==='first'?5:null,
    template:{id,version:manifest.version,digest:release.packageDigest}};
}
const picture = (row,index,startFrame,durationFrames=150,track=0) => ({
  id:'clip-'+index,template:row.template,startFrame,durationFrames,track,zIndex:track,
  content:{title:row.template.id+' '+index},media:{},
});
const call = (args, cwd) => run(process.execPath,[join(directory,'cli.mjs'),...args],cwd).then(JSON.parse);

test('StComp packages, binding validation, and semantic duration boundaries', async () => {
  const workspace=await mkdtemp(join(tmpdir(),'stcomp-contract-'));
  try {
    const first=await fixture(workspace,'first');
    const inspected=await call(['inspect',first.release.zip],workspace);
    assert.deepEqual(inspected.template,first.template);
    assert.match(first.release.zip,/[a-z][a-z0-9]{7}\.zip$/);
    const timeline={contractVersion:1,width:320,height:180,fps:30,durationFrames:150,instances:[picture(first,1,0)]};
    const injected=structuredClone(timeline);
    injected.instances[0].script='document.body.replaceChildren()';
    assert.throws(()=>check(schemaValue,injected,'unexpected field'),/unexpected field/);
    const planResult = await plan({width:320,height:180,fps:30,durationFrames:150,candidates:[first],
      segments:[{startFrame:0,endFrame:150,semantics:['枚举'],bindings:{first:{content:{title:'four',items:['1','2','3','4']},media:{}}}}]});
    assert.equal(planResult.ready,false);
    assert.equal(planResult.gaps[0].endFrame,150);
    await assert.rejects(()=>call(['render',first.release.zip],workspace),/no acceptance receipt/);
    const base=await withPackage(first.release.directory,pkg=>pkg.digest);
    assert.equal(base,first.template.digest);
    await withPackage(first.release.zip,async pkg => {
      const modified=structuredClone(timeline);
      modified.instances[0].content.script='bad';
      await assert.rejects(()=>compile(modified,[pkg],workspace,join(workspace,'bad')),/Invalid content/);
    });
  } finally {
    await rm(workspace,{recursive:true,force:true});
  }
});

const schemaValue = await schema('timeline');

test('60 and 80 second cross-template final videos with complete voice and overlay', {skip:!process.env.STCOMP_RENDER_TEST,timeout:600000},async () => {
  const workspace=process.env.STCOMP_RENDER_TEST;
  await mkdir(workspace,{recursive:true});
  const [first,second,third]=await Promise.all([fixture(workspace,'first'),fixture(workspace,'second'),fixture(workspace,'overlay',true)]);
  const records=[first,second,third];
  for (const record of records) {
    const accepted=await call(['validate',record.release.zip,'--at','0,50','--out',join(workspace,'receipts')],workspace);
    await copyFile(accepted.receiptFile,record.release.zip.replace(/\.zip$/,'.acceptance.json'));
  }
  const registry=join(workspace,'registry.json');
  await writeJson(registry,records.map(row=>({template:row.template,path:row.release.zip})));
  for (const seconds of [60,80]) {
    const durationFrames=seconds*30;
    const voice='voice-'+seconds+'.wav';
    await run('ffmpeg',['-hide_banner','-loglevel','error','-y','-f','lavfi','-i','sine=frequency=320:sample_rate=48000:duration='+seconds,join(workspace,voice)]);
    const instances=Array.from({length:seconds/5},(_,index)=>picture(index%2?second:first,index,index*150));
    instances.push(picture(third,instances.length,135,150,1));
    const data={contractVersion:1,width:320,height:180,fps:30,durationFrames,instances,
      voice:{file:voice,startFrame:0,durationFrames}};
    const project=join(workspace,'timeline-'+seconds+'.json');
    await writeJson(project,data);
    const result=await call(['render',project,'--registry',registry,'--out',join(workspace,'outputs')],workspace);
    assert.equal(result.video.frames,durationFrames);
    assert.equal(result.video.audioSeconds,seconds);
    const sample=await call(['frame',project,'--registry',registry,'--out',join(workspace,'outputs'),'--at','210,120,210'],workspace);
    assert.notDeepEqual(await readFile(sample.frames[0]),await readFile(sample.frames[1]));
    const resultMedia=await probe(result.video.file);
    assert.equal(resultMedia.streams[0].codec_name,'h264');
  }
});
