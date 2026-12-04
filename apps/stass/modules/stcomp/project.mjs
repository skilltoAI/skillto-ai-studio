import { readFile, writeFile, mkdir, copyFile, readdir, realpath, lstat } from 'node:fs/promises';
import { join, resolve, relative as relativeTo, isAbsolute, dirname, extname } from 'node:path';
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { check, digest, relative, schema } from './package.mjs';

const require = createRequire(import.meta.url);
export const hyperframes = dirname(require.resolve('hyperframes/package.json'));
const runtime = new URL('./browser.js', import.meta.url);
const bindingKinds = {image: ['.png','.jpg','.jpeg','.webp','.avif'], video: ['.mp4','.webm','.mov','.mkv'], audio: ['.wav','.mp3','.aac','.m4a','.ogg','.flac','.mp4','.mov']};

export function run(exe, args, cwd) {
  return new Promise((resolveRun, reject) => {
    const child = spawn(exe, args, {cwd, windowsHide: true, env: {...process.env, HYPERFRAMES_TELEMETRY_DISABLED: '1', DO_NOT_TRACK: '1'}});
    let stdout = '', stderr = '';
    child.stdout.setEncoding('utf8').on('data', data => {stdout = (stdout + data).slice(-1024 * 1024);});
    child.stderr.setEncoding('utf8').on('data', data => {stderr = (stderr + data).slice(-1024 * 1024);});
    child.on('error', error => reject(new Error(exe + ': ' + error.message)));
    child.on('close', code => code === 0 ? resolveRun(stdout) :
      reject(new Error(exe + ' exited ' + code + '\n' + (stderr || stdout).slice(-12000))));
  });
}
export const hf = (args, cwd) => run(process.execPath, [join(hyperframes, 'bin/hyperframes.mjs'), ...args], cwd);
export const probe = async file => JSON.parse(await run('ffprobe',
  ['-v','error','-show_streams','-show_format','-of','json',file]));

export async function contained(root, file) {
  const base = await realpath(root);
  const named = join(base, relative(file));
  const actual = await realpath(named);
  const inside = relativeTo(base, actual);
  if (!inside || inside.startsWith('..') || isAbsolute(inside) || !(await lstat(named)).isFile()) {
    throw new Error('Asset must resolve to a regular file inside the input root: ' + file);
  }
  return actual;
}

function colorsAndFonts(manifest, palette, fonts) {
  const result = {palette: {}, fonts: {}};
  for (const [kind, settings] of Object.entries({palette, fonts})) {
    for (const key of Object.keys(settings || {})) {
      if (!Object.hasOwn(manifest[kind], key)) throw new Error('Unknown ' + kind + ' binding: ' + key);
    }
    for (const [key, role] of Object.entries(manifest[kind])) {
      const value = settings?.[key] ?? role.default;
      if (kind === 'fonts' && role.allowed && value !== role.default && !role.allowed.includes(value)) {
        throw new Error('Font not declared for ' + key);
      }
      result[kind][key] = value;
    }
  }
  return result;
}

const refMatches = (pkg, ref) => pkg.manifest.id === ref.id && pkg.manifest.version === ref.version && pkg.digest === ref.digest;
const packKey = ({id,version,digest:hash}) => [id,version,hash].join(':');
const sameAspect = (w,h,ratio) => {
  if (ratio === 'any') return true;
  const [a,b] = ratio.split(':').map(Number);
  return Math.abs(w / h - a / b) / (a / b) <= 0.02;
};
const overlap = (a,b) => a.startFrame < b.startFrame+b.durationFrames && b.startFrame < a.startFrame+a.durationFrames;
const attribute = value => String(value).replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;');
const jsJson = value => JSON.stringify(value).replaceAll('<','\\u003c').replaceAll('>','\\u003e');

export async function compile(timeline, packages, input, output, {draftDemo = false} = {}) {
  check(await schema('timeline'), timeline, 'Invalid timeline');
  const {width,height,fps,durationFrames} = timeline;
  if (width % 2 || height % 2) throw new Error('Video dimensions must be even');
  await mkdir(output);
  const packMap = new Map(packages.map(pkg => [packKey({...pkg.manifest,digest:pkg.digest}),pkg]));
  const copied = new Set();
  const materialCache = new Map();
  const materialReport = [];
  const audioReport = [];
  const picture = [];
  const sound = [];
  const unpacked = [];

  async function asset(root, binding) {
    const path = await contained(root, binding.file);
    const key = JSON.stringify([path, binding.kind, binding.sourceStartSeconds, binding.sourceEndSeconds]);
    if (!materialCache.has(key)) {
      const ext = extname(path).toLowerCase();
      if (!bindingKinds[binding.kind]?.includes(ext)) throw new Error('Unsupported media type: ' + binding.file);
      const info = await probe(path);
      const stream = info.streams.find(stream => stream.codec_type === (binding.kind === 'audio' ? 'audio' : 'video'));
      if (!stream) throw new Error('Missing expected media stream: ' + binding.file);
      const hash = digest(await readFile(path));
      const url = 'assets/input/' + hash + ext;
      await mkdir(join(output,'assets/input'), {recursive:true});
      if (!copied.has(url)) {
        await copyFile(path,join(output,url));
        if (digest(await readFile(join(output,url))) !== hash) throw new Error('Media changed while compiling: ' + binding.file);
        copied.add(url);
      }
      const duration = Number(stream.duration || info.format.duration || 0);
      const selectionStart = binding.kind === 'video' ? binding.sourceStartSeconds ?? 0 : 0;
      const selectionEnd = binding.kind === 'video' ? binding.sourceEndSeconds ?? duration : duration;
      if (binding.kind === 'video' && (selectionStart >= selectionEnd || selectionEnd > duration+.02)) {
        throw new Error('Media selection outside source duration: ' + binding.file);
      }
      let frames = [];
      if (binding.kind === 'video') {
        const frameDir = 'assets/input/' + hash + '-' + digest(JSON.stringify([selectionStart,selectionEnd])).slice(0,12);
        await mkdir(join(output,frameDir), {recursive:true});
        await run('ffmpeg',['-hide_banner','-loglevel','error','-y','-ss',String(selectionStart),'-i',path,'-t',String(selectionEnd-selectionStart),'-an','-vf',
          "fps=12,scale=w='min(640,iw)':h=-2",'-frames:v','30','-q:v','3',join(output,frameDir,'%03d.jpg')]);
        frames = (await readdir(join(output,frameDir))).sort().map(name => frameDir + '/' + name);
        if (!frames.length) throw new Error('Video has no usable sample frames: ' + binding.file);
      }
      materialCache.set(key,{kind:binding.kind,url,frames,hash,width:stream.width,height:stream.height,
        duration,sourceStartSeconds:selectionStart,sourceEndSeconds:selectionEnd});
    }
    const result = materialCache.get(key);
    if (binding.sha256 && binding.sha256 !== result.hash) throw new Error('Media integrity mismatch: ' + binding.file);
    return result;
  }
  async function install(pkg) {
    const directory = 'templates/' + pkg.digest;
    if (!copied.has(directory)) {
      for (const [path, expected] of Object.entries(pkg.files)) {
        if (!path.startsWith('assets/') && !path.startsWith('compositions/')) continue;
        const data = await readFile(join(pkg.root,path));
        if (digest(data) !== expected) throw new Error('Template changed while compiling');
        const target = join(output,directory,path);
        await mkdir(dirname(target),{recursive:true});
        await writeFile(target,data,{flag:'wx'});
      }
      copied.add(directory);
    }
    return directory;
  }
  const ids = new Set();
  const sorted = [...timeline.instances].sort((a,b) => a.zIndex-b.zIndex || a.track-b.track || a.id.localeCompare(b.id));
  for (const item of sorted) {
    if (ids.has(item.id) || item.startFrame + item.durationFrames > durationFrames) throw new Error('Invalid instance: ' + item.id);
    ids.add(item.id);
    const pkg = packMap.get(packKey(item.template));
    if (!pkg || !refMatches(pkg,item.template)) throw new Error('Unresolved template version: ' + item.id);
    const m = pkg.manifest;
    if (!m.overlay && item.track !== 0) throw new Error('Non-overlay template must be on the main track: ' + item.id);
    if (item.track === 0 && unpacked.some(row => row.track === 0 && overlap(row,item))) throw new Error('Main track overlaps at ' + item.id);
    if (m.width * height !== m.height * width) throw new Error('Template aspect ratio mismatch: ' + item.id);
    const source = item.sourceStartFrame || 0;
    const length = item.durationFrames * m.fps / fps;
    if (length < m.timing.minFrames || source + length > m.timing.maxFrames || source >= m.timing.nativeFrames) {
      throw new Error('Duration outside template contract: ' + item.id);
    }
    check(pkg.contentSchema,item.content,'Invalid content for ' + item.id);
    const media = {};
    for (const key of Object.keys(item.media)) if (!Object.hasOwn(m.media,key)) throw new Error('Unknown media slot: ' + key);
    for (const [key,slot] of Object.entries(m.media)) {
      const entries = item.media[key] || [];
      if (entries.length < slot.min || entries.length > slot.max) throw new Error('Media count out of range: ' + item.id + '/' + key);
      const rows = [];
      for (const entry of entries) {
        if (!slot.kinds.includes(entry.kind)) throw new Error('Invalid media kind: ' + key);
        const row = await asset(draftDemo ? pkg.root : input,entry);
        if (row.width < slot.minWidth || row.height < slot.minHeight ||
          !slot.aspectRatios.some(ratio => sameAspect(row.width,row.height,ratio))) throw new Error('Media dimensions outside contract: ' + entry.file);
        rows.push(row);
      }
      const positions = slot.positions ?? rows.length;
      if (rows.length && ((positions > rows.length && !slot.reuse) || rows.length > positions)) throw new Error('Slot positions cannot be filled: ' + key);
      const mapping = rows.length ? Array.from({length:positions}, (_,index) => index % rows.length) : [];
      media[key] = mapping.map(index => rows[index]);
      materialReport.push({instanceId:item.id,slot:key,distinct:new Set(rows.map(row => row.hash)).size,
        positions:mapping,inputs:entries.map((entry,index) => ({...entry,sha256:rows[index].hash,
          sampleTimes:rows[index].frames.map((_,frame) => rows[index].sourceStartSeconds + frame / 12)}))});
    }
    const select = (settings,allowed) => Object.fromEntries(Object.entries(settings || {}).filter(([key]) => Object.hasOwn(allowed,key)));
    const theme = colorsAndFonts(m, {...select(timeline.palette,m.palette),...item.palette},
      {...select(timeline.fonts,m.fonts),...item.fonts});
    const directory = await install(pkg);
    picture.push({...item, ...theme, media, directory, width:m.width, height:m.height,
      templateFps:m.fps, timing:m.timing, compositions:m.compositions});
    unpacked.push(item);
    const native = m.timing.nativeFrames;
    const hold = m.timing.holdFrame ?? native;
    const extra = Math.max(0,source+length-native);
    for (const effect of m.effects || []) {
      const effectStart = effect.startFrame + (effect.startFrame >= hold ? extra : 0);
      const visibleStart = Math.max(source,effectStart);
      const visibleEnd = Math.min(source+length,effectStart+effect.durationFrames);
      if (visibleEnd > visibleStart) sound.push({url:directory+'/'+effect.file,
        start:item.startFrame/fps+(visibleStart-source)/m.fps, duration:(visibleEnd-visibleStart)/m.fps,
        offset:(visibleStart-effectStart)/m.fps,gain:effect.gain ?? 1});
    }
  }
  for (const [role, track] of [
    ...(timeline.voice ? [['voice',timeline.voice]] : []),
    ...(timeline.originalAudio || []).map(track => ['original',track]),
  ]) {
    const row = await asset(input,{...track,kind:'audio'});
    const offset = track.sourceStartSeconds ?? 0;
    const start = track.startFrame/fps, requested = track.durationFrames/fps;
    const remaining = row.duration - offset;
    if (track.startFrame + track.durationFrames > durationFrames || remaining <= 0 ||
        requested - remaining > 1/fps || (role === 'voice' && remaining - requested > 1/fps) ||
        (role === 'voice' && (track.startFrame !== 0 || track.durationFrames !== durationFrames || offset))) {
      throw new Error('Audio duration or offset outside timeline: ' + track.file);
    }
    sound.push({url:row.url, start, duration:Math.min(remaining,requested), offset, gain:track.gain ?? 1});
    audioReport.push({role,...track,sha256:row.hash,seconds:row.duration});
  }

  const gsap = join(hyperframes,'dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js');
  await copyFile(gsap,join(output,'gsap.js'));
  await copyFile(runtime,join(output,'stcomp-browser.js'));
  await copyFile(new URL('./stage.js',import.meta.url),join(output,'stcomp-stage.js'));
  const tracks = sound.map((item,index) => '<audio id="audio-' + index + '" class="clip" src="' +
    attribute(item.url) + '" data-start="' + item.start + '" data-duration="' + item.duration +
    '" data-playback-start="' + item.offset + '" data-volume="' + item.gain +
    '" data-track-index="' + (65 + index) + '"></audio>').join('\n');
  const groups = picture.map((item,index) => '<div class="clip stcomp-group" id="group-' + index +
    '" data-start="' + item.startFrame/fps + '" data-duration="' + item.durationFrames/fps +
    '" data-track-index="' + item.track + '" style="z-index:' + item.zIndex + '"></div>').join('\n');
  const index = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>StComp</title>' +
    '<style>html,body{margin:0;padding:0;overflow:hidden}#stcomp-root{position:relative;overflow:hidden;background:#000}' +
    '.stcomp-group{position:absolute;inset:0;overflow:hidden}.stcomp-layer{position:absolute;left:0;top:0;transform-origin:0 0}' +
    '</style><script src="gsap.js"></script></head><body><main id="stcomp-root" data-composition-id="stcomp-root" data-start="0" ' +
    'data-width="' + width + '" data-height="' + height + '" data-duration="' + durationFrames/fps + '" style="width:' + width +
    'px;height:' + height + 'px">' + groups + tracks + '</main><script id="stcomp-data" type="application/json">' +
    jsJson({picture,width,height,fps,durationFrames}) + '</script><script src="stcomp-browser.js"></script></body></html>';
  await writeFile(join(output,'index.html'),index,{flag:'wx'});
  await writeFile(join(output,'timeline.json'),JSON.stringify(timeline,null,2)+'\n',{flag:'wx'});
  const report = {durationFrames,fps,width,height,materials:materialReport,audio:audioReport,
    templates:unpacked.map(item => item.template)};
  await writeFile(join(output,'bindings.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  return report;
}
