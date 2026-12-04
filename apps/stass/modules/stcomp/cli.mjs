#!/usr/bin/env node
import { readFile, writeFile, mkdir, mkdtemp, readdir, rm, copyFile } from 'node:fs/promises';
import { resolve, join, dirname, extname, basename } from 'node:path';
import { parseArgs } from 'node:util';
import { tmpdir } from 'node:os';
import { check, digest, json, pack, randomDirectory, schema, withPackage, writeJson } from './package.mjs';
import { compile, hf, probe } from './project.mjs';

const usage = 'stcomp inspect|validate|frame|render|timeline|pack|derive|plan TARGET [--out PATH] [--registry JSON] [--inputs DIR] [--at FRAMES] [--video] [--review]';
const {positionals,values} = parseArgs({allowPositionals:true, options:{
  out:{type:'string'},registry:{type:'string'},inputs:{type:'string'},at:{type:'string'},
  video:{type:'boolean'},review:{type:'boolean'},version:{type:'string'},purpose:{type:'string'},
  bindings:{type:'string'},
}});
const [command,target] = positionals;
const result = value => process.stdout.write(JSON.stringify({ok:true,...value})+'\n');
const reference = pkg => ({id:pkg.manifest.id,version:pkg.manifest.version,digest:pkg.digest});
const same = (a,b) => a?.id === b.id && a?.version === b.version && a?.digest === b.digest;
const receiptName = source => source.replace(/\.zip$/,'') + '.acceptance.json';
function defaultProject(pkg, bindings) {
  const m = pkg.manifest;
  if (!pkg.demo && !bindings) throw new Error('Supply a bindings JSON or a bundled demo');
  const demo = pkg.demo;
  return {contractVersion:1,title:m.title,width:m.width,height:m.height,fps:m.fps,durationFrames:m.timing.nativeFrames,
    instances:[{id:'example',template:reference(pkg),startFrame:0,durationFrames:m.timing.nativeFrames,
      track:0,zIndex:0,content:bindings?.content ?? demo?.content,
      palette:bindings?.palette ?? demo?.palette,fonts:bindings?.fonts ?? demo?.fonts,
      media:bindings?.media ?? Object.fromEntries(Object.entries(demo?.media || {}).map(([slot,files]) => [
        slot, files.map(file => ({file,kind:/\.(mp4|webm|mov|mkv)$/i.test(file)?'video':'image'})),
      ]))}]};
}
async function accept(path, pkg, receipt) {
  const record = await json(receipt || receiptName(path)).catch(() => {throw new Error('Template version has no acceptance receipt: ' + pkg.manifest.id);});
  if (record.engineMajor !== 1 || record.status !== 'accepted' || !same(record.template,reference(pkg))) {
    throw new Error('Acceptance receipt does not match the template version');
  }
}
async function frames(project, output, selections, fps) {
  await mkdir(output);
  const at = selections.map(frame => String(frame/fps)).join(',');
  await hf(['snapshot',project,'--at',at,'--output',output],project);
  const observed = (await readdir(output)).filter(file => file.endsWith('.png')).sort();
  const requested = observed.filter(file => /^frame-/.test(file)).slice(0,selections.length);
  if (requested.length !== selections.length) throw new Error('HyperFrames did not produce all requested snapshots');
  return requested.map(file => join(output,file));
}
async function video(project, output, timeline) {
  await hf(['render',project,'--fps',String(timeline.fps),'--workers','1','--output',output,'--json'],project);
  const info = await probe(output);
  const stream = info.streams.find(row => row.codec_type === 'video');
  const audioStream = info.streams.find(row => row.codec_type === 'audio');
  if (!stream || stream.width !== timeline.width || stream.height !== timeline.height ||
      Number(stream.nb_frames) !== timeline.durationFrames ||
      (timeline.voice && (!audioStream || Number(audioStream.duration) < timeline.durationFrames/timeline.fps-2/timeline.fps))) {
    throw new Error('Encoded video did not match the timeline or preserve the voice stream');
  }
  return {file:output,width:stream.width,height:stream.height,frames:Number(stream.nb_frames),audio:!!audioStream,
    audioSeconds:audioStream ? Number(audioStream.duration) : null};
}
const warnUnknown = list => {
  if (list.some(frame => !Number.isSafeInteger(frame) || frame < 0)) throw new Error('Invalid frame selection');
  return [...new Set(list)];
};
async function processProject(timeline, pkgs, {draftDemo=false, selected=[], makeVideo=false, checkFrames=false, engineTimeline=false} = {}) {
  const base = values.out ? resolve(values.out) : await mkdtemp(join(tmpdir(),'stcomp-output-'));
  await mkdir(base,{recursive:true});
  const location = await mkdtemp(join(base,'project-'));
  const project = join(location,'hyperframes');
  const report = await compile(timeline,pkgs,resolve(values.inputs || (extname(target) === '.json' ? dirname(target) : '.')),
    project,{draftDemo});
  const response = {project,timelineFile:join(project,'timeline.json'),report};
  if (engineTimeline) response.hyperframesTimeline = JSON.parse(await hf(['timeline',project,'--json'],project));
  if (checkFrames) {
    if (selected.some(frame => frame >= timeline.durationFrames)) throw new Error('Selected frame is outside this timeline');
    response.frames = await frames(project,join(location,'frames'),selected,timeline.fps);
  }
  if (makeVideo) response.video = await video(project,join(location,'video.mp4'),timeline);
  return response;
}
async function withRegistry(project, callback) {
  await check(await schema('timeline'),project,'Invalid timeline');
  if (!values.registry) throw new Error('Supply an accepted template registry');
  const registryPath = resolve(values.registry);
  const registry = await json(registryPath);
  const unique = [...new Map(project.instances.map(item => [JSON.stringify(item.template),item.template])).values()];
  const open = async (index, packages) => {
    if (index === unique.length) return callback(packages);
    const ref = unique[index];
    const entry = registry.find(row => same(row.template,ref));
    if (!entry) throw new Error('Template version absent from registry: ' + ref.id);
    const source = resolve(dirname(registryPath),entry.path);
    return withPackage(source, async pkg => {
      await accept(source,pkg,entry.receipt ? resolve(dirname(registryPath),entry.receipt) : null);
      return open(index+1,[...packages,pkg]);
    });
  };
  return open(0,[]);
}
async function main() {
  if (!target || positionals.length !== 2) throw new Error(usage);
  if (command === 'pack') return result(await pack(target,resolve(values.out || '.')));
  if (command === 'inspect') return withPackage(target,async pkg => result({
    template:reference(pkg),manifest:pkg.manifest,contentSchema:pkg.contentSchema,demo:pkg.demo,
  }),{draft:!!values.review});
  if (command === 'derive') {
    if (!/^\d+\.\d+\.\d+$/.test(values.version || '') || !values.purpose?.trim()) throw new Error('Supply --version and --purpose to derive a copy');
    return withPackage(target,async pkg => {
      await accept(resolve(target),pkg);
      if (pkg.manifest.version === values.version) throw new Error('Derived version must differ');
      const output = await randomDirectory(resolve(values.out || '.'));
      for (const path of Object.keys(pkg.files)) {
        if (path === 'stcomp.json') continue;
        await mkdir(dirname(join(output,path)),{recursive:true});
        await copyFile(join(pkg.root,path),join(output,path));
      }
      const parent = reference(pkg);
      await writeJson(join(output,'stcomp.json'),{...pkg.manifest,version:values.version,parent});
      const note = output + '.derivation.json';
      await writeJson(note,{parent,purpose:values.purpose,createdAt:new Date().toISOString(),files:pkg.files});
      return result({directory:output,note,parent});
    });
  }
  const selected = values.at ? warnUnknown(values.at.split(',').map(Number)) : null;
  if (command === 'validate' || (['frame','render'].includes(command) && extname(target) !== '.json')) {
    return withPackage(target,async pkg => {
      const bindings = values.bindings && await json(resolve(values.bindings));
      if (command !== 'validate' && !values.review) await accept(resolve(target),pkg);
      const timeline = defaultProject(pkg,bindings);
      const report = await processProject(timeline,[pkg],{draftDemo:!bindings,selected:selected || pkg.manifest.keyframes,
        checkFrames:command !== 'render',makeVideo:command === 'render' || !!values.video});
      if (command === 'validate') {
        const receipt = {status:'accepted',engineMajor:1,template:reference(pkg),checkedAt:new Date().toISOString(),
          frames:report.frames.length,video:report.video || null,
          changes:pkg.manifest.parent ? {parent:pkg.manifest.parent,files:pkg.files} : undefined};
        const file = join(dirname(report.project),'acceptance.json');
        await writeJson(file,receipt);
        return result({...report,receipt,receiptFile:file});
      }
      return result(report);
    });
  }
  if (['frame','render','timeline','check-project'].includes(command)) {
    const timeline = await json(resolve(target));
    return withRegistry(timeline,async pkgs => result(await processProject(timeline,pkgs,{
      selected:selected || [0],checkFrames:command==='frame',makeVideo:command==='render',engineTimeline:command==='timeline',
    })));
  }
  if (command === 'plan') {
    const {plan} = await import('./plan.mjs');
    const request = await json(resolve(target));
    const output = await plan(request);
    if (values.out) await writeJson(resolve(values.out),output);
    return result(output);
  }
  throw new Error(usage);
}
try {
  await main();
} catch (error) {
  process.stdout.write(JSON.stringify({ok:false,error:error.message,details:error.details || []})+'\n');
  process.exitCode = 1;
}
